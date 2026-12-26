"""评测执行器：加载数据集 → 并发调用模型 → 写入样本与汇总。"""
from __future__ import annotations

import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional

from .. import database as db
from ..settings import settings
from .dataset_parser import load_samples, prepare_eval_samples
from .run_summary import build_run_summary
from .sample_eval import CancelledError, _evaluate_one

def _dataset_samples_path(dataset_id: int) -> Path:
    return settings.datasets_dir / str(dataset_id) / "samples.jsonl"


def _insert_sample_row(evaluation_id: int, model_key: str, model_name: str, sample_index: int,
                       sample: Dict[str, Any], result: Dict[str, Any]) -> None:
    with db.db_session() as conn:
        conn.execute(
            """INSERT INTO evaluation_samples(
                evaluation_id, model_key, model_name, sample_index, sample_uid, dataset_id, dataset_name,
                source_index, channel,
                gold, meta, input_messages, tools, reference, prediction, metrics, extra, latency_ms,
                prompt_tokens, completion_tokens, total_tokens, error, created_at
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                evaluation_id, model_key, model_name, sample_index,
                sample.get("sample_uid", ""), int(sample.get("dataset_id") or 0),
                str(sample.get("dataset_name") or ""),
                int(sample.get("source_index") or 0),
                sample.get("channel", "chat"), db.jdumps(sample.get("gold") or {}),
                db.jdumps(sample.get("meta") or {}),
                db.jdumps(sample.get("input_messages") or []),
                db.jdumps(sample.get("tools") or []),
                db.jdumps(sample.get("reference") or {}),
                db.jdumps(result.get("prediction") or {}),
                db.jdumps(result.get("metrics") or {}),
                db.jdumps(result.get("extra") or {}),
                float(result.get("latency_ms") or 0),
                int(result.get("prompt_tokens") or 0),
                int(result.get("completion_tokens") or 0),
                int(result.get("total_tokens") or 0),
                str(result.get("error") or ""),
                db.now_iso(),
            ),
        )


def _update_progress(evaluation_id: int, progress: Dict[str, Any]) -> None:
    with db.db_session() as conn:
        conn.execute(
            "UPDATE evaluations SET progress=? WHERE id=?",
            (db.jdumps(progress), evaluation_id),
        )


def run_evaluation(run_id: int, cancel_event: threading.Event) -> None:
    """后台评测任务主流程（由 jobs.JobManager 在线程池中执行）。"""
    with db.db_read() as conn:
        eval_row = conn.execute("SELECT * FROM evaluations WHERE id=?", (run_id,)).fetchone()
        if not eval_row:
            return
    config = db.jloads(eval_row["config"], {}) or {}
    dataset_ids = [int(x) for x in (config.get("dataset_ids") or [eval_row["dataset_id"]]) if x]
    dataset_rows = []
    with db.db_read() as conn:
        for did in dataset_ids:
            row = conn.execute("SELECT id, name FROM datasets WHERE id=?", (did,)).fetchone()
            if row:
                dataset_rows.append((int(row["id"]), str(row["name"])))
    if not dataset_rows:
        with db.db_session() as conn:
            conn.execute(
                "UPDATE evaluations SET status='failed', error=?, finished_at=? WHERE id=?",
                ("数据集不存在或已被删除", db.now_iso(), run_id),
            )
        return

    models_snapshot = db.jloads(eval_row["models_snapshot"], []) or []
    judge_snapshot = db.jloads(eval_row["judge_snapshot"], None)
    timeout = float(config.get("timeout") or settings.default_timeout)
    concurrency = max(1, min(32, int(config.get("concurrency") or 4)))
    started_at = db.now_iso()

    with db.db_session() as conn:
        conn.execute(
            "UPDATE evaluations SET status='running', started_at=?, error='' WHERE id=?",
            (started_at, run_id),
        )

    try:
        cutmode = str(config.get("cutmode") or "assistant")
        keepmode = str(config.get("keepmode") or "all")
        tools_policy = str(config.get("split_tools_policy") or "auto")
        prepared = []
        for did, dname in dataset_rows:
            raw_samples = load_samples(_dataset_samples_path(did))
            for item in prepare_eval_samples(
                raw_samples, cutmode=cutmode, keepmode=keepmode, max_samples=0, tools_policy=tools_policy,
            ):
                item["dataset_id"] = did
                item["dataset_name"] = dname
                if len(dataset_rows) > 1:
                    item["sample_uid"] = f"{did}-{item.get('sample_uid') or ''}"
                prepared.append(item)
        max_samples = int(config.get("max_samples") or 0)
        if max_samples > 0:
            prepared = prepared[:max_samples]
        if not prepared:
            raise RuntimeError("数据集切分后没有可用样本")
        total = len(prepared) * max(1, len(models_snapshot))
        existing_by_model: Dict[str, set] = {}
        with db.db_read() as conn:
            for row in conn.execute(
                "SELECT model_key, sample_index FROM evaluation_samples WHERE evaluation_id=? AND error=''",
                (run_id,),
            ).fetchall():
                existing_by_model.setdefault(str(row["model_key"]), set()).add(int(row["sample_index"]))
        resumed_done = sum(
            len({i for i in existing_by_model.get(str(m.get("key") or f"m{m.get('id')}"), set())
                 if 1 <= i <= len(prepared)})
            for m in models_snapshot
        )
        progress = {
            "total": total,
            "done": resumed_done,
            "percent": round(resumed_done * 100 / total, 2) if total else 100,
            "current_model": "",
            "current_sample": 0,
            "failed": 0,
        }
        _update_progress(run_id, progress)
        last_write = time.time()

        for model_cfg in models_snapshot:
            if cancel_event.is_set():
                break
            model_key = str(model_cfg.get("key") or f"m{model_cfg.get('id')}")
            model_name = str(model_cfg.get("name") or model_cfg.get("model") or model_key)
            progress["current_model"] = model_name
            progress["current_sample"] = 0
            _update_progress(run_id, progress)

            done_idx = existing_by_model.get(model_key, set())
            pending_idx = [idx for idx in range(1, len(prepared) + 1) if idx not in done_idx]
            if not pending_idx:
                continue
            executor = ThreadPoolExecutor(max_workers=concurrency, thread_name_prefix=f"eval-{run_id}")
            futures = {
                executor.submit(
                    _evaluate_one, model_cfg, judge_snapshot, prepared[idx - 1], config, timeout, cancel_event
                ): idx
                for idx in pending_idx
            }
            try:
                for future in as_completed(futures):
                    if cancel_event.is_set():
                        for f in futures:
                            f.cancel()
                        break
                    sample_index = futures[future]
                    sample = prepared[sample_index - 1]
                    try:
                        result = future.result()
                    except CancelledError:
                        break
                    except Exception as exc:  # noqa: BLE001
                        result = {
                            "prediction": {"role": "assistant", "content": "", "tool_calls": None},
                            "metrics": {},
                            "extra": {"exception": traceback.format_exc()[-1200:]},
                            "latency_ms": 0,
                            "prompt_tokens": 0,
                            "completion_tokens": 0,
                            "total_tokens": 0,
                            "error": str(exc)[:500],
                        }
                        progress["failed"] = int(progress.get("failed") or 0) + 1
                    _insert_sample_row(run_id, model_key, model_name, sample_index, sample, result)
                    progress["done"] = int(progress.get("done") or 0) + 1
                    progress["current_sample"] = sample_index
                    progress["percent"] = round(progress["done"] * 100 / total, 2) if total else 100
                    now = time.time()
                    if now - last_write >= 0.3 or progress["done"] >= total:
                        _update_progress(run_id, progress)
                        last_write = now
            finally:
                executor.shutdown(wait=not cancel_event.is_set(), cancel_futures=True)

        summary = build_run_summary(run_id, models_snapshot, config)
        final_status = "cancelled" if cancel_event.is_set() else "completed"
        final_error = "用户取消评测，已保留部分结果" if cancel_event.is_set() else ""
        with db.db_session() as conn:
            conn.execute(
                "UPDATE evaluations SET status=?, progress=?, summary=?, error=?, finished_at=? WHERE id=?",
                (
                    final_status, db.jdumps(progress), db.jdumps(summary), final_error,
                    db.now_iso(), run_id,
                ),
            )
        if settings.swanlab_auto_push:
            try:
                from .swanlab_export import auto_push_if_enabled
                threading.Thread(target=auto_push_if_enabled, args=(run_id,), daemon=True,
                                 name=f"swanlab-push-{run_id}").start()
            except Exception:  # noqa: BLE001
                pass
    except Exception as exc:  # noqa: BLE001
        error_msg = str(exc)[:800]
        try:
            summary = build_run_summary(run_id, models_snapshot, config)
        except Exception:  # noqa: BLE001
            summary = {}
        with db.db_session() as conn:
            conn.execute(
                "UPDATE evaluations SET status='failed', summary=?, error=?, finished_at=? WHERE id=?",
                (db.jdumps(summary), error_msg, db.now_iso(), run_id),
            )
