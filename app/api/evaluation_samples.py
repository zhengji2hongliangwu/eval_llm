"""评测任务样本明细与按标签筛选后的指标接口。"""
from __future__ import annotations

from typing import Any, List, Optional

from fastapi import APIRouter, HTTPException, Query, Request

from .. import database as db
from ..services.evaluator import build_run_summary
from ..services.sample_labels import (
    build_label_facets, filter_rows_by_labels, parse_label_filters,
)
from ..services.sample_metric_filters import (
    apply_metric_filters, build_metric_filter_options, parse_metric_filters,
)

router = APIRouter(prefix="/api/evaluations", tags=["evaluations"])

SAMPLE_JSON_FIELDS = (
    "gold", "meta", "input_messages", "tools", "reference", "prediction", "metrics", "extra",
)


def _sample_item(row: Any) -> dict:
    return db.row_to_dict(row, SAMPLE_JSON_FIELDS)


@router.get("/{run_id}/samples")
def api_get_evaluation_samples(
    run_id: int,
    request: Request,
    model_key: Optional[str] = None,
    channel: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    label_filters = parse_label_filters(request.query_params)
    metric_filters = parse_metric_filters(request.query_params)
    with db.db_read() as conn:
        exists = conn.execute("SELECT id FROM evaluations WHERE id=?", (run_id,)).fetchone()
        if not exists:
            raise HTTPException(404, "评测任务不存在")
        where = ["evaluation_id=?"]
        params: List[Any] = [run_id]
        if model_key:
            where.append("model_key=?")
            params.append(model_key)
        if channel:
            where.append("channel=?")
            params.append(channel)
        clause = " AND ".join(where)
        base_rows = conn.execute(
            f"SELECT * FROM evaluation_samples WHERE {clause} ORDER BY model_key, sample_index",
            params,
        ).fetchall()
    label_options = build_label_facets(base_rows)
    label_rows = filter_rows_by_labels(base_rows, label_filters)
    rows = apply_metric_filters(label_rows, metric_filters)
    total = len(rows)
    start = max(0, (page - 1) * page_size)
    items = [_sample_item(row) for row in rows[start:start + page_size]]
    return {
        "total": total, "page": page, "page_size": page_size, "items": items,
        "label_options": label_options, "filters": label_filters,
        "metric_filter_options": build_metric_filter_options(label_rows),
        "metric_filters": metric_filters,
    }


@router.get("/{run_id}/metrics")
def api_get_evaluation_metrics(run_id: int, request: Request):
    """按标签筛选后重新聚合各模型指标；返回标签筛选项与筛选后的汇总。"""
    with db.db_read() as conn:
        row = conn.execute("SELECT * FROM evaluations WHERE id=?", (run_id,)).fetchone()
    if not row:
        raise HTTPException(404, "评测任务不存在")
    snapshots = db.jloads(row["models_snapshot"], []) or []
    config = db.jloads(row["config"], {}) or {}
    filters = parse_label_filters(request.query_params)
    metric_filters = parse_metric_filters(request.query_params)
    try:
        summary = build_run_summary(
            run_id, snapshots, config, filters=filters, metric_filters=metric_filters,
        )
    except Exception:  # noqa: BLE001
        summary = {}
    if not summary:
        summary = db.jloads(row["summary"], {}) or {}
    return summary
