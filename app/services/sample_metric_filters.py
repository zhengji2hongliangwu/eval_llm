"""样本指标得分筛选：按指标值条件过滤样本（支持多个条件 AND）。"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional

from .. import database as db
from .metrics import ALL_METRICS, METRIC_LABELS

FILTER_OPS = ("lt", "lte", "eq", "ne", "gt", "gte", "isnull", "notnull")


def _row_metrics(row: Any) -> Dict[str, Any]:
    try:
        raw = row["metrics"]
    except Exception:  # noqa: BLE001
        raw = None
    if isinstance(raw, dict):
        return raw
    try:
        data = db.jloads(raw, {}) or {}
    except Exception:  # noqa: BLE001
        data = {}
    return data if isinstance(data, dict) else {}


def parse_metric_filters(query_params: Any) -> List[Dict[str, Any]]:
    """解析 metric_filter 参数：metric:op[:value]，可重复出现多个（AND）。"""
    filters: List[Dict[str, Any]] = []
    if query_params is None:
        return filters
    multi_items = getattr(query_params, "multi_items", None)
    pairs = list(multi_items()) if callable(multi_items) else list(dict(query_params).items())
    for raw_key, raw_value in pairs:
        if str(raw_key) not in ("metric_filter", "mf"):
            continue
        parts = str(raw_value).split(":", 2)
        if len(parts) < 2:
            continue
        metric = parts[0].strip()
        if metric not in ALL_METRICS:
            continue
        op = parts[1].strip().lower()
        if op not in FILTER_OPS:
            continue
        value: Optional[float] = None
        if op not in ("isnull", "notnull"):
            if len(parts) < 3:
                continue
            try:
                value = float(parts[2])
            except (TypeError, ValueError):
                continue
        filters.append({"metric": metric, "op": op, "value": value})
    return filters


def metrics_match_filters(metrics: Dict[str, Any], filters: Optional[List[Dict[str, Any]]]) -> bool:
    """判断单条样本指标是否满足全部指标筛选条件。"""
    if not filters:
        return True
    for item in filters:
        raw = (metrics or {}).get(item["metric"])
        is_null = raw is None
        op = item["op"]
        if op == "isnull":
            if not is_null:
                return False
            continue
        if op == "notnull":
            if is_null:
                return False
            continue
        if is_null or isinstance(raw, bool):
            return False
        try:
            val = float(raw)
        except (TypeError, ValueError):
            return False
        target = float(item["value"])
        if op == "lt":
            ok = val < target
        elif op == "lte":
            ok = val <= target
        elif op == "eq":
            ok = abs(val - target) <= 1e-6
        elif op == "ne":
            ok = abs(val - target) > 1e-6
        elif op == "gt":
            ok = val > target
        elif op == "gte":
            ok = val >= target
        else:
            ok = False
        if not ok:
            return False
    return True


def apply_metric_filters(rows: Iterable[Any], filters: Optional[List[Dict[str, Any]]]) -> List[Any]:
    rows_list = list(rows)
    if not filters:
        return rows_list
    return [row for row in rows_list if metrics_match_filters(_row_metrics(row), filters)]


def build_metric_filter_options(rows: Iterable[Any]) -> List[Dict[str, Any]]:
    """返回当前样本中实际出现的指标，用于前端指标筛选下拉框。"""
    counts: Dict[str, int] = {}
    null_counts: Dict[str, int] = {}
    for row in rows:
        for key, value in _row_metrics(row).items():
            counts.setdefault(key, 0)
            null_counts.setdefault(key, 0)
            if value is None:
                null_counts[key] += 1
            else:
                counts[key] += 1
    ordered = [k for k in ALL_METRICS if k in counts]
    ordered += sorted(k for k in counts if k not in ALL_METRICS)
    return [
        {
            "key": key,
            "label": METRIC_LABELS.get(key, key),
            "count": counts.get(key, 0),
            "null_count": null_counts.get(key, 0),
        }
        for key in ordered
    ]
