"""评测任务接口：创建、查询、样本明细、取消、删除与导出。"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, Request

from .. import database as db
from ..schemas import EvaluationIn, EvaluationRenameIn
from ..services.datasets import get_dataset
from ..services.evaluation_rerun import RerunError, create_rerun
from ..services.evaluation_resume import resume_evaluation
from ..services.evaluator import build_run_summary
from ..services.jobs import jobs
from ..services.models import get_model_row, model_to_config
from ..services.sample_labels import parse_label_filters
from ..services.sample_metric_filters import parse_metric_filters
from .evaluation_export import export_evaluation

router = APIRouter(prefix="/api/evaluations", tags=["evaluations"])

def _public_snapshot(snapshot: Any) -> Any:
    if isinstance(snapshot, list):
        return [_public_snapshot(x) for x in snapshot]
    if isinstance(snapshot, dict):
        return {k: v for k, v in snapshot.items() if k != "api_key"}
    return snapshot

def _brief(row: Any) -> Dict[str, Any]:
    config = db.jloads(row["config"], {}) or {}
    progress = db.jloads(row["progress"], {}) or {}
    summary = db.jloads(row["summary"], {}) or {}
    snapshots = db.jloads(row["models_snapshot"], []) or []
    return {
        "id": row["id"],
        "name": row["name"],
        "dataset_id": row["dataset_id"],
        "dataset_name": row["dataset_name"],
        "status": row["status"],
        "progress": progress,
        "error": row["error"],
        "model_names": [m.get("name") or m.get("model") for m in snapshots],
        "model_ids": [m.get("model_id") for m in snapshots],
        "leaderboard": summary.get("leaderboard") or [],
        "config": config,
        "swanlab_sync": db.jloads(row["swanlab"], {}) if "swanlab" in row.keys() else {},
        "pinned": bool(row["pinned"]) if "pinned" in row.keys() else False,
        "sort_order": int(row["sort_order"] or 0) if "sort_order" in row.keys() else 0,
        "created_at": row["created_at"],
        "started_at": row["started_at"],
        "finished_at": row["finished_at"],
    }


def _detail(row: Any) -> Dict[str, Any]:
    config = db.jloads(row["config"], {}) or {}
    progress = db.jloads(row["progress"], {}) or {}
    summary = db.jloads(row["summary"], {}) or {}
    snapshots = db.jloads(row["models_snapshot"], []) or []
    judge = db.jloads(row["judge_snapshot"], None)
    if row["status"] in ("pending", "running") or not summary:
        try:
            summary = build_run_summary(row["id"], snapshots, config)
        except Exception:  # noqa: BLE001
            summary = summary or {}
    dataset = get_dataset(row["dataset_id"])
    dataset_ids = config.get("dataset_ids") or [row["dataset_id"]]
    datasets = []
    for did in dataset_ids:
        ds = get_dataset(int(did))
        if ds:
            datasets.append(ds)
    out = _brief(row)
    out.update({
        "summary": summary,
        "progress": progress,
        "models_snapshot": _public_snapshot(snapshots),
        "judge_snapshot": _public_snapshot(judge),
        "dataset": dataset or (datasets[0] if datasets else None),
        "datasets": datasets,
    })
    return out


@router.get("")
def api_list_evaluations(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    with db.db_read() as conn:
        total = conn.execute("SELECT COUNT(*) FROM evaluations").fetchone()[0]
        rows = conn.execute(
            "SELECT * FROM evaluations ORDER BY COALESCE(pinned,0) DESC, COALESCE(sort_order,0) ASC, id DESC "
            "LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
    return {"total": total, "items": [_brief(r) for r in rows]}


@router.post("")
def api_create_evaluation(payload: EvaluationIn):
    dataset_ids = []
    for did in list(payload.dataset_ids or []) + ([payload.dataset_id] if payload.dataset_id else []):
        if did and int(did) not in dataset_ids:
            dataset_ids.append(int(did))
    if not dataset_ids:
        raise HTTPException(400, "至少选择一个数据集")
    datasets = []
    for did in dataset_ids:
        ds = get_dataset(did)
        if not ds:
            raise HTTPException(404, f"数据集不存在: {did}")
        datasets.append(ds)
    dataset = datasets[0]

    models_cfg = []
    seen = set()
    for model_id in payload.model_ids:
        if model_id in seen:
            continue
        seen.add(model_id)
        row = get_model_row(model_id)
        if not row:
            raise HTTPException(400, f"模型配置不存在: {model_id}")
        cfg = model_to_config(row, include_secret=True)
        cfg["model_id"] = model_id
        models_cfg.append(cfg)
    if not models_cfg:
        raise HTTPException(400, "至少选择一个模型")

    judge_cfg = None
    if payload.judge_model_id:
        judge_row = get_model_row(payload.judge_model_id)
        if not judge_row:
            raise HTTPException(400, f"Judge 模型不存在: {payload.judge_model_id}")
        judge_cfg = model_to_config(judge_row, include_secret=True)
        judge_cfg["model_id"] = payload.judge_model_id
    if (payload.enable_self_condition or payload.enable_llm_judge or payload.use_agent_reply_judge) and not judge_cfg:
        raise HTTPException(400, "启用 SelfCondition / LLMJudge / Agent 回复合理性指标时必须选择 Judge 模型")

    if payload.use_llm_consistency is None and payload.use_llm_reasonableness is None:
        llm_consistency = llm_reasonableness = bool(payload.use_llm_judge)
    else:
        llm_consistency = bool(payload.use_llm_consistency)
        llm_reasonableness = bool(payload.use_llm_reasonableness)
    valid_dims = ("accuracy", "relevance", "completeness", "clarity", "instruction")
    judge_dims = [d for d in payload.llm_judge_dims if d in valid_dims]
    config = {
        "config_version": 2,
        "dataset_ids": dataset_ids,
        "dataset_names": [ds["name"] for ds in datasets],
        "max_samples": max(0, int(payload.max_samples)),
        "cutmode": payload.cutmode,
        "keepmode": payload.keepmode,
        "split_tools_policy": payload.split_tools_policy,
        "concurrency": max(1, min(32, int(payload.concurrency))),
        "timeout": float(payload.timeout),
        "metric_selection": {
            "bleu": bool(payload.use_bleu),
            "rouge": bool(payload.use_rouge),
            "tool": bool(payload.use_tool_metrics),
            "json": bool(payload.use_json_metrics),
            "agent": bool(payload.use_agent_metrics),
            "agent_judge": bool(payload.use_agent_reply_judge),
            "llm_consistency": llm_consistency,
            "llm_reasonableness": llm_reasonableness,
            "llm": llm_consistency and llm_reasonableness,
        },
        "enable_self_condition": bool(payload.enable_self_condition),
        "enable_llm_judge": bool(payload.enable_llm_judge),
        "llm_judge_overall": bool(payload.llm_judge_overall),
        "llm_judge_dims": judge_dims,
        "judge_max_tokens": max(0, int(payload.judge_max_tokens)),
        "judge_context_chars": max(0, int(payload.judge_context_chars)),
        "judge_only_chat": bool(payload.judge_only_chat),
        "judge_mode": "self+" if payload.enable_self_condition and payload.enable_llm_judge else (
            "self" if payload.enable_self_condition else ("llm" if payload.enable_llm_judge else "")
        ),
    }
    now = db.now_iso()
    dataset_name = "、".join(ds["name"] for ds in datasets)
    with db.db_session() as conn:
        cur = conn.execute(
            """INSERT INTO evaluations(name, dataset_id, dataset_name, models_snapshot, judge_snapshot,
               config, status, progress, summary, created_at)
               VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (
                payload.name.strip() or f"{dataset['name']} 评测",
                dataset_ids[0], dataset_name,
                db.jdumps(models_cfg), db.jdumps(judge_cfg),
                db.jdumps(config), "pending", db.jdumps({"total": 0, "done": 0, "percent": 0}),
                db.jdumps({}), now,
            ),
        )
        run_id = cur.lastrowid
    jobs.submit(run_id)
    return {"id": run_id, "status": "pending"}


@router.put("/{run_id}")
def api_rename_evaluation(run_id: int, payload: EvaluationRenameIn):
    """修改评测任务名称（运行中也可修改）。"""
    name = (payload.name or "").strip()
    if not name:
        raise HTTPException(400, "任务名称不能为空")
    with db.db_read() as conn:
        exists = conn.execute("SELECT id FROM evaluations WHERE id=?", (run_id,)).fetchone()
    if not exists:
        raise HTTPException(404, "评测任务不存在")
    with db.db_session() as conn:
        conn.execute("UPDATE evaluations SET name=? WHERE id=?", (name[:200], run_id))
    return {"ok": True, "id": run_id, "name": name[:200]}


@router.get("/{run_id}")
def api_get_evaluation(run_id: int):
    with db.db_read() as conn:
        row = conn.execute("SELECT * FROM evaluations WHERE id=?", (run_id,)).fetchone()
    if not row:
        raise HTTPException(404, "评测任务不存在")
    return _detail(row)


@router.post("/{run_id}/rerun")
def api_rerun_evaluation(run_id: int):
    """按原评测配置重新评测（使用最新模型配置，创建新任务，保留历史记录）。"""
    try:
        new_id = create_rerun(run_id)
    except RerunError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
    jobs.submit(new_id)
    return {"id": new_id, "status": "pending", "source_id": run_id}


@router.post("/{run_id}/resume")
def api_resume_evaluation(run_id: int):
    """继续评测已取消/失败的任务：跳过已成功样本，只补跑未完成与失败样本。"""
    try:
        res = resume_evaluation(run_id)
    except RerunError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
    jobs.submit(run_id)
    return res


@router.post("/{run_id}/cancel")
def api_cancel_evaluation(run_id: int):
    with db.db_read() as conn:
        row = conn.execute("SELECT status FROM evaluations WHERE id=?", (run_id,)).fetchone()
    if not row:
        raise HTTPException(404, "评测任务不存在")
    if row["status"] not in ("pending", "running"):
        return {"ok": True, "status": row["status"], "message": "任务已结束，无需取消"}
    cancelled = jobs.cancel(run_id)
    if not cancelled:
        with db.db_session() as conn:
            conn.execute(
                "UPDATE evaluations SET status='cancelled', error=?, finished_at=? WHERE id=?",
                ("用户取消耗时任务未在执行中", db.now_iso(), run_id),
            )
    return {"ok": True, "status": "running" if cancelled else "cancelled", "message": "已发送取消信号" if cancelled else "已取消"}


@router.delete("/{run_id}")
def api_delete_evaluation(run_id: int):
    with db.db_read() as conn:
        row = conn.execute("SELECT status FROM evaluations WHERE id=?", (run_id,)).fetchone()
    if not row:
        raise HTTPException(404, "评测任务不存在")
    if row["status"] in ("pending", "running"):
        raise HTTPException(409, "评测正在运行，请先取消任务并等待结束再删除")
    with db.db_session() as conn:
        conn.execute("DELETE FROM evaluations WHERE id=?", (run_id,))
    return {"ok": True}



@router.get("/{run_id}/export")
def api_export_evaluation(
    run_id: int,
    request: Request,
    format: str = Query("csv", pattern="^(csv|jsonl)$"),
    kind: str = Query("samples", pattern="^(samples|summary)$"),
):
    return export_evaluation(
        run_id, format, kind,
        filters=parse_label_filters(request.query_params),
        metric_filters=parse_metric_filters(request.query_params),
    )
