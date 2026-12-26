"""SwanLab 结果上报：优先云端上传，远端不可用/报错时自动回退保存到本地 SwanLab（offline 模式）。"""
from __future__ import annotations

import os
import threading
from typing import Any, Dict

from .. import database as db
from ..settings import settings
from .evaluator import build_run_summary

_lock = threading.Lock()


class SwanlabError(Exception):
    pass


def _normalize_mode(mode: str) -> str:
    value = (mode or settings.swanlab_mode or "online").strip().lower()
    if value in ("cloud", "online", ""):
        return "online"
    if value in ("local", "offline", "disabled"):
        return value
    return "online"


def _resolve_params(token: str, project: str, workspace: str, mode: str, experiment_name: str) -> Dict[str, str]:
    return {
        "token": (token or settings.swanlab_token or "").strip(),
        "project": (project or settings.swanlab_project or "eval-studio").strip(),
        "workspace": (workspace if workspace is not None else settings.swanlab_workspace or "").strip(),
        "mode": _normalize_mode(mode),
        "experiment_name": (experiment_name or "").strip(),
    }


def _collect_metrics(summary: Dict[str, Any]) -> Dict[str, Any]:
    metrics: Dict[str, Any] = {}
    for model in summary.get("models") or []:
        mname = str(model.get("name") or model.get("key") or "model")
        if model.get("overall_score") is not None:
            metrics[f"{mname}/overall_score"] = model["overall_score"]
        for key, value in (model.get("metrics") or {}).items():
            if value is not None:
                metrics[f"{mname}/{key}"] = value
        if model.get("latency_avg_ms") is not None:
            metrics[f"{mname}/latency_avg_ms"] = model["latency_avg_ms"]
        tokens = model.get("tokens") or {}
        if tokens.get("total_tokens"):
            metrics[f"{mname}/total_tokens"] = tokens["total_tokens"]
        for ch, info in (model.get("channels") or {}).items():
            for key, value in (info.get("metrics") or {}).items():
                if value is not None:
                    metrics[f"{mname}/{ch}/{key}"] = value
    if summary.get("total_samples"):
        metrics["evaluation/total_samples"] = summary["total_samples"]
    return metrics


_CHART_COLORS = [
    "#6366f1", "#0ea5e9", "#10b981", "#f59e0b", "#ef4444",
    "#8b5cf6", "#ec4899", "#14b8a6", "#84cc16", "#f97316",
]


def _build_echarts_payload(swanlab: Any, summary: Dict[str, Any]) -> Dict[str, Any]:
    """复用旧版 swanlablog 的思路：生成 SwanLab ECharts 汇总表格与雷达图。"""
    artifacts: Dict[str, Any] = {}
    models = summary.get("models") or []
    if not models:
        return artifacts
    try:
        echarts = getattr(swanlab, "echarts", None)
        if not echarts:
            return artifacts
        metric_keys: list = []
        for m in models:
            for k, v in (m.get("metrics") or {}).items():
                if v is not None and k not in metric_keys:
                    metric_keys.append(k)
        if not metric_keys:
            return artifacts

        table = echarts.Table()
        table.add(
            ["Model", "Overall", *metric_keys],
            [[m.get("name") or m.get("key"), m.get("overall_score"),
              *[((m.get("metrics") or {}).get(k)) for k in metric_keys]] for m in models],
        )
        artifacts["evaluation/summary_table"] = table
        radar = echarts.Radar()
        radar.add_schema(schema=[{"name": k, "max": 1} for k in metric_keys])
        for idx, m in enumerate(models):
            met = m.get("metrics") or {}
            vals = [0.0 if met.get(k) is None else float(met.get(k) or 0) for k in metric_keys]
            radar.add(str(m.get("name") or m.get("key")), [vals], color=_CHART_COLORS[idx % len(_CHART_COLORS)])
        artifacts["evaluation/radar"] = radar

        channels = []
        for m in models:
            for ch in (m.get("channels") or {}).keys():
                if ch not in channels:
                    channels.append(ch)
        if channels:
            ch_table = echarts.Table()
            ch_rows = []
            for m in models:
                for ch, info in (m.get("channels") or {}).items():
                    ch_rows.append([
                        m.get("name") or m.get("key"), ch, info.get("sample_count"),
                        info.get("overall_score"), db.jdumps(info.get("metrics") or {}),
                    ])
            ch_table.add(["Model", "Channel", "Samples", "Overall", "Metrics"], ch_rows)
            artifacts["evaluation/channel_table"] = ch_table
            for ch in channels:
                axes: list = []
                for m in models:
                    info = (m.get("channels") or {}).get(ch) or {}
                    for k, v in (info.get("metrics") or {}).items():
                        if v is not None and k not in axes:
                            axes.append(k)
                if len(axes) < 3:
                    continue
                ch_radar = echarts.Radar()
                ch_radar.add_schema(schema=[{"name": k, "max": 1} for k in axes])
                for idx, m in enumerate(models):
                    info = (m.get("channels") or {}).get(ch) or {}
                    met = info.get("metrics") or {}
                    vals = [0.0 if met.get(k) is None else float(met.get(k) or 0) for k in axes]
                    ch_radar.add(str(m.get("name") or m.get("key")), [vals], color=_CHART_COLORS[idx % len(_CHART_COLORS)])
                artifacts[f"evaluation/radar_{ch}"] = ch_radar
    except Exception:  # noqa: BLE001
        return artifacts
    return artifacts


def _run_swanlab(swanlab: Any, params: Dict[str, str], exp_name: str, exp_config: Dict[str, Any],
                 metrics: Dict[str, Any], run_mode: str, summary: Dict[str, Any]) -> Dict[str, Any]:
    """在指定模式下初始化 SwanLab 并写入指标/表格/雷达图；online 返回 url，offline 返回本地目录。"""
    init_kwargs: Dict[str, Any] = {
        "project": params["project"],
        "name": exp_name,
        "mode": run_mode,
        "config": exp_config,
        "reinit": True,
        "log_dir": str(settings.data_dir / "swanlab"),
    }
    if params["workspace"]:
        init_kwargs["workspace"] = params["workspace"]
    if run_mode == "online":
        init_kwargs["on_online_error"] = "raise"
    run = swanlab.init(**init_kwargs)
    artifacts = _build_echarts_payload(swanlab, summary)
    payload: Dict[str, Any] = dict(metrics)
    payload.update(artifacts)
    if payload:
        swanlab.log(payload)
    finish = getattr(swanlab, "finish", None)
    if callable(finish):
        finish()
    url, local_path, run_id = "", "", ""
    try:
        url = str(getattr(run, "url", "") or "")
    except Exception:  # noqa: BLE001
        url = ""
    try:
        local_path = str(getattr(run, "dir", "") or "")
    except Exception:  # noqa: BLE001
        local_path = ""
    try:
        run_id = str(getattr(run, "id", "") or "")
    except Exception:  # noqa: BLE001
        run_id = ""
    return {"url": url, "local_path": local_path, "run_id": run_id, "charts_count": len(artifacts)}


def _save_sync_info(run_id: int, info: Dict[str, Any]) -> None:
    try:
        with db.db_session() as conn:
            conn.execute("UPDATE evaluations SET swanlab=? WHERE id=?", (db.jdumps(info), run_id))
    except Exception:  # noqa: BLE001
        pass


def push_evaluation_to_swanlab(
    run_id: int,
    *,
    token: str = "",
    project: str = "",
    workspace: str = "",
    mode: str = "",
    experiment_name: str = "",
) -> Dict[str, Any]:
    with db.db_read() as conn:
        row = conn.execute("SELECT * FROM evaluations WHERE id=?", (run_id,)).fetchone()
    if not row:
        raise SwanlabError("评测任务不存在")
    if row["status"] in ("pending", "running"):
        raise SwanlabError("评测尚未完成，请等待结束后再上传到 SwanLab")

    config = db.jloads(row["config"], {}) or {}
    snapshots = db.jloads(row["models_snapshot"], []) or []
    summary = db.jloads(row["summary"], {}) or {}
    if not summary:
        summary = build_run_summary(run_id, snapshots, config)

    params = _resolve_params(token, project, workspace, mode, experiment_name)
    if not params["project"]:
        raise SwanlabError("缺少 SwanLab 项目名称")
    if params["mode"] == "online" and not params["token"]:
        raise SwanlabError("缺少 SwanLab Token")
    exp_name = params["experiment_name"] or f"{row['name']}-#{run_id}"

    try:
        import swanlab  # type: ignore
    except Exception as exc:  # noqa: BLE001
        raise SwanlabError("未安装 swanlab 依赖，请先安装 requirements-platform.txt 中的 swanlab") from exc

    metrics = _collect_metrics(summary)
    exp_config = {
        "evaluation_id": run_id,
        "evaluation_name": row["name"],
        "datasets": config.get("dataset_names") or [],
        "cutmode": config.get("cutmode"),
        "keepmode": config.get("keepmode"),
        "metric_selection": config.get("metric_selection"),
        "models": [m.get("name") for m in (summary.get("models") or [])],
    }
    now = db.now_iso()
    base = {
        "experiment_name": exp_name,
        "project": params["project"],
        "workspace": params["workspace"],
        "metrics_count": len(metrics),
        "synced_at": now,
    }
    online_error = ""
    with _lock:
        if params["mode"] == "online":
            old_key = os.environ.get("SWANLAB_API_KEY")
            os.environ["SWANLAB_API_KEY"] = params["token"]
            try:
                info = _run_swanlab(swanlab, params, exp_name, exp_config, metrics, "online", summary)
                result = {**base, "ok": True, "mode": "online", "fallback": False,
                          "url": info["url"], "charts_count": info.get("charts_count", 0)}
                _save_sync_info(run_id, result)
                return result
            except Exception as exc:  # noqa: BLE001
                online_error = str(exc)[:300]
            finally:
                if old_key is None:
                    os.environ.pop("SWANLAB_API_KEY", None)
                else:
                    os.environ["SWANLAB_API_KEY"] = old_key
        # 远端失败或显式 offline/local：回退保存到本地 SwanLab（offline 模式，可后续 swanlab sync 上传）
        try:
            info = _run_swanlab(swanlab, params, exp_name, exp_config, metrics, "offline", summary)
        except Exception as exc:  # noqa: BLE001
            raise SwanlabError(f"SwanLab 上传失败且本地保存失败: {str(exc)[:300]}") from exc
        result = {
            **base,
            "ok": True,
            "mode": "offline",
            "fallback": bool(online_error or params["mode"] == "online"),
            "url": "",
            "local_path": info["local_path"],
            "experiment_id": info["run_id"],
            "charts_count": info.get("charts_count", 0),
            "message": (
                f"远程 SwanLab 不可用（{online_error}），已保存到本地 SwanLab：{info['local_path']}"
                if online_error else f"已保存到本地 SwanLab：{info['local_path']}"
            ),
        }
        _save_sync_info(run_id, result)
        return result


def auto_push_if_enabled(run_id: int) -> None:
    """评测完成后按配置自动上传；任何异常都忽略，不影响评测主流程。"""
    if not settings.swanlab_auto_push:
        return
    try:
        push_evaluation_to_swanlab(run_id)
    except Exception:  # noqa: BLE001
        try:
            _save_sync_info(run_id, {"ok": False, "error": "自动上传 SwanLab 失败", "synced_at": db.now_iso()})
        except Exception:  # noqa: BLE001
            pass
