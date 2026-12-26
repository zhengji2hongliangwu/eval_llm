"""评测结果汇总：按模型与通道聚合指标、综合分与 token 统计。"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .. import database as db
from .metrics import LLM_JUDGE_DIM_METRICS, METRIC_LABELS, aggregate_metrics
from .sample_labels import build_label_facets, filter_rows_by_labels
from .sample_metric_filters import apply_metric_filters

OVERALL_METRIC_KEYS = [
    "ToolCallUseAccuracy",
    "ToolFormatAccuracy",
    "ToolCategoryNameAccuracy",
    "ToolParamValueAccuracy",
    "JSONFormatAccuracy", "JSONValueAccuracy",
    "RouterCategoryAccuracy", "RouterCategoryF1", "RouterAppMentionAccuracy",
    "AgentFormatAccuracy", "AgentDoneAccuracy", "AgentDisplayTtsConsistency",
    "AgentReplyReasonableness",
    "LLMConsistency",
    "LLMReasonableness",
    "Rouge-L-F",
    "BLEU-1",
    "ExactMatch",
    "SelfCondition",
    "LLMJudge",
]


ROUTER_SCORE_KEYS = ["RouterCategoryAccuracy", "RouterAppMentionAccuracy"]
TOOL_SCORE_KEYS = [
    "ToolCallUseAccuracy", "ToolFormatAccuracy",
    "ToolCategoryNameAccuracy", "ToolParamValueAccuracy",
]
AGENT_SCORE_KEYS = [
    "ToolCallUseAccuracy", "AgentFormatAccuracy",
    "AgentDoneAccuracy", "AgentDisplayTtsConsistency",
]
AGENT_SPECIFIC_KEYS = ["AgentFormatAccuracy", "AgentDoneAccuracy", "AgentDisplayTtsConsistency"]


def _passed_all(metrics: Dict[str, Any], keys: List[str]) -> bool:
    return all(abs(float(metrics[k]) - 1.0) < 1e-9 for k in keys)


def _strict_sample_score(metrics: Dict[str, Any]) -> Optional[float]:
    """任务级严格口径：单样本全部适用核心指标同时通过计 1，否则计 0；无任务级指标返回 None。"""
    router_keys = [k for k in ROUTER_SCORE_KEYS if metrics.get(k) is not None]
    if router_keys:
        return 1.0 if _passed_all(metrics, router_keys) else 0.0
    if any(metrics.get(k) is not None for k in AGENT_SPECIFIC_KEYS):
        keys = [k for k in AGENT_SCORE_KEYS if metrics.get(k) is not None]
        return 1.0 if _passed_all(metrics, keys) else 0.0
    tool_keys = [k for k in TOOL_SCORE_KEYS if metrics.get(k) is not None]
    if tool_keys:
        return 1.0 if _passed_all(metrics, tool_keys) else 0.0
    return None


def _generic_sample_score(metrics: Dict[str, Any]) -> Optional[float]:
    """无任务级核心指标的样本（如纯文本/LLM Judge 评测）回退为可用指标均值。"""
    vals = [
        metrics[k] for k in OVERALL_METRIC_KEYS
        if k in metrics and metrics[k] is not None
    ]
    # 未勾选综合总分但勾选了分维度时，用分维度均值参与综合分
    if metrics.get("LLMJudge") is None:
        dim_vals = [metrics.get(k) for k in LLM_JUDGE_DIM_METRICS if metrics.get(k) is not None]
        if dim_vals:
            vals.append(round(sum(dim_vals) / len(dim_vals), 4))
    return sum(vals) / len(vals) if vals else None


def _overall_score(sample_metrics: List[Dict[str, Any]]) -> Optional[float]:
    """综合成绩 = 任务级严格口径通过率；与汇报中的综合/联合/规划成功率一致。"""
    scores: List[float] = []
    for metrics in sample_metrics:
        score = _strict_sample_score(metrics)
        if score is None:
            score = _generic_sample_score(metrics)
        if score is not None:
            scores.append(score)
    return round(sum(scores) / len(scores), 4) if scores else None


def build_run_summary(
    evaluation_id: int,
    models_snapshot: List[Dict[str, Any]],
    config: Optional[Dict[str, Any]] = None,
    filters: Optional[Dict[str, List[str]]] = None,
    metric_filters: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """从 evaluation_samples 聚合每个模型的指标、通道拆分与综合分；支持按标签/指标条件筛选子集。"""
    with db.db_read() as conn:
        all_rows = conn.execute(
            "SELECT * FROM evaluation_samples WHERE evaluation_id=? ORDER BY model_key, sample_index",
            (evaluation_id,),
        ).fetchall()
    label_options = build_label_facets(all_rows)
    rows = apply_metric_filters(filter_rows_by_labels(all_rows, filters), metric_filters)
    grouped: Dict[str, List[Any]] = {}
    for row in rows:
        grouped.setdefault(row["model_key"], []).append(row)

    models_out = []
    for cfg in models_snapshot or []:
        key = str(cfg.get("key") or "")
        items = grouped.get(key, [])
        # 每条样本的 metrics JSON 只解析一次，同时用于总指标与通道拆分
        row_metrics = [(r, db.jloads(r["metrics"], {}) or {}) for r in items]
        agg = aggregate_metrics([m for _, m in row_metrics])
        metrics = agg["metrics"]
        overall = _overall_score([m for _, m in row_metrics])

        channel_groups: Dict[str, List[Dict[str, Any]]] = {}
        for r, m in row_metrics:
            channel_groups.setdefault(r["channel"] or "chat", []).append(m)
        channels_out = {}
        for ch, ch_metric_dicts in channel_groups.items():
            ch_agg = aggregate_metrics(ch_metric_dicts)
            ch_metrics = ch_agg["metrics"]
            channels_out[ch] = {
                "sample_count": len(ch_metric_dicts),
                "metrics": ch_metrics,
                "metric_counts": ch_agg["metric_counts"],
                "overall_score": _overall_score(ch_metric_dicts),
            }

        latencies = [float(r["latency_ms"] or 0) for r in items if r["latency_ms"]]
        tokens = {
            "prompt_tokens": sum(int(r["prompt_tokens"] or 0) for r in items),
            "completion_tokens": sum(int(r["completion_tokens"] or 0) for r in items),
            "total_tokens": sum(int(r["total_tokens"] or 0) for r in items),
        }
        failed = sum(1 for r in items if r["error"])
        models_out.append({
            "key": key,
            "model_id": cfg.get("id"),
            "name": cfg.get("name") or cfg.get("model") or key,
            "model": cfg.get("model", ""),
            "provider": cfg.get("provider", ""),
            "base_url": cfg.get("base_url", ""),
            "temperature": cfg.get("temperature"),
            "sample_count": len(items),
            "completed": len(items) - failed,
            "failed": failed,
            "metrics": metrics,
            "metric_counts": agg["metric_counts"],
            "overall_score": overall,
            "channels": channels_out,
            "latency_avg_ms": round(sum(latencies) / len(latencies), 2) if latencies else None,
            "tokens": tokens,
        })

    leaderboard = sorted(
        [m for m in models_out if m.get("overall_score") is not None],
        key=lambda x: x["overall_score"],
        reverse=True,
    )
    return {
        "models": models_out,
        "leaderboard": [{"key": m["key"], "name": m["name"], "overall_score": m["overall_score"]} for m in leaderboard],
        "metric_labels": METRIC_LABELS,
        "total_samples": len(rows),
        "all_samples": len(all_rows),
        "filters": filters or {},
        "metric_filters": metric_filters or [],
        "label_options": label_options,
        "config": config or {},
    }
