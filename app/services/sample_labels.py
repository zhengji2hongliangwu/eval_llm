"""样本标签解析、筛选与标签口径统计。

fibo_llm_eval 导出的 `meta` 包含路由、产品场景、阶段、泛化维度、实际调用工具等标签；
本模块统一把这些标签转成可筛选的 axes / values，并支持按标签过滤 evaluation_samples。
"""
from __future__ import annotations

from collections import Counter
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .. import database as db

DIM_AXIS_LABELS = {
    "speaker": "说话人对象",
    "tone": "语气/情绪",
    "scene": "场景/环境",
    "asr_noise": "ASR/口语噪声",
    "time_expression": "时间表达",
    "utterance_genre": "表达体裁/句式",
    "context_state": "会话上下文状态",
    "distractor": "干扰与复杂表达",
    "occupation": "职业/工作语境",
}
STAGE_LABELS = {"router": "仅路由模型", "agent": "仅 Agent 后续", "both": "双阶段"}
ROUTE_LABELS = {
    "app": "App 操作",
    "chat": "闲聊",
    "general_knowledge": "通用知识",
    "temporal_knowledge": "时效知识",
    "stop": "停止",
    "volume": "音量",
    "screen": "屏幕",
    "brightness": "屏幕亮度",
    "chassis": "底盘移动",
    "system": "系统",
    "navigate": "页面导航",
    "recommend": "推荐",
    "robot": "机器人",
    "clarify": "澄清（非运行时）",
    "manipulator": "机械臂（非运行时）",
}
SIMPLE_AXES: List[Tuple[str, str]] = [
    ("stage_type", "数据类型/阶段"),
    ("route_category", "路由大类"),
    ("source_intent", "产品场景"),
    ("locale", "语言"),
    ("app_mention", "App"),
    ("used_tool", "实际调用工具"),
    ("expected_tool", "期望工具"),
    ("multi_turn", "单轮/多轮"),
    ("generation_mode", "生成模式"),
    ("generation_model", "生成模型"),
    ("prompt_key", "提示词模板"),
]
FILTER_ALIASES = {
    "stage": "stage_type",
    "stage_type": "stage_type",
    "category": "route_category",
    "route_category": "route_category",
    "route_category_key": "route_category",
    "intent_code": "source_intent",
    "source_intent": "source_intent",
    "product_scene": "source_intent",
    "locale": "locale",
    "app_mention": "app_mention",
    "tool": "used_tool",
    "used_tool": "used_tool",
    "used_tools": "used_tool",
    "expected_tool": "expected_tool",
    "expected_tools": "expected_tool",
    "multi_turn": "multi_turn",
    "generation_mode": "generation_mode",
    "generation_model": "generation_model",
    "prompt_key": "prompt_key",
}


def row_meta(row: Any) -> Dict[str, Any]:
    if row is None:
        return {}
    try:
        raw = row["meta"]
    except Exception:
        raw = row.get("meta") if isinstance(row, dict) else None
    meta = db.jloads(raw, {})
    return meta if isinstance(meta, dict) else {}


def _as_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(x) for x in value if str(x or "").strip()]
    text = str(value).strip()
    return [text] if text else []


def sample_label_values(meta: Dict[str, Any]) -> Dict[str, List[str]]:
    """把 meta 转成 axis -> values（同一轴多值，如多路由/多工具）。"""
    out: Dict[str, List[str]] = {}
    stage = str(meta.get("stage_type") or "").strip()
    if not stage:
        stages = set(_as_list(meta.get("target_stages")))
        if "router" in stages and "agent" in stages:
            stage = "both"
        elif "router" in stages:
            stage = "router"
        elif "agent" in stages:
            stage = "agent"
    if stage:
        out["stage_type"] = [stage]
    for axis, keys in (
        ("route_category", ("route_category", "route_categories")),
        ("source_intent", ("source_intent", "intent_code")),
        ("locale", ("locale",)),
        ("app_mention", ("app_mention", "app_mentions")),
        ("used_tool", ("used_tools", "used_tool")),
        ("expected_tool", ("expected_tools", "expected_tool")),
        ("generation_mode", ("generation_mode",)),
        ("generation_model", ("generation_model",)),
        ("prompt_key", ("prompt_key", "multiturn_prompt_key")),
    ):
        vals: List[str] = []
        for key in keys:
            vals.extend(_as_list(meta.get(key)))
        vals = [v for v in dict.fromkeys(vals) if v]
        if vals:
            out[axis] = vals
    if "multi_turn" in meta:
        out["multi_turn"] = ["true" if meta.get("multi_turn") else "false"]
    dims = meta.get("dimensions") if isinstance(meta.get("dimensions"), dict) else {}
    for dim_key, item in dims.items():
        if isinstance(item, dict):
            key = str(item.get("key") or "").strip()
        else:
            key = str(item or "").strip()
        if key:
            out[f"dim:{dim_key}"] = [key]
    return out


def _axis_label(axis: str) -> str:
    for key, label in SIMPLE_AXES:
        if key == axis:
            return label
    if axis.startswith("dim:"):
        dim_key = axis[4:]
        return f"泛化维度·{DIM_AXIS_LABELS.get(dim_key, dim_key)}"
    return axis


def _value_label(axis: str, value: str) -> str:
    if axis == "stage_type":
        return STAGE_LABELS.get(value, value)
    if axis == "route_category":
        return ROUTE_LABELS.get(value, value)
    if axis == "multi_turn":
        return "多轮" if value == "true" else "单轮"
    return value


def build_label_facets(rows: Iterable[Any]) -> Dict[str, Any]:
    """统计当前评测样本可用的标签轴和标签值数量。"""
    counts: Dict[str, Counter] = {}
    value_labels: Dict[str, Dict[str, str]] = {}
    for row in rows:
        meta = row_meta(row)
        vals = sample_label_values(meta)
        dims = meta.get("dimensions") if isinstance(meta.get("dimensions"), dict) else {}
        for axis, values in vals.items():
            counter = counts.setdefault(axis, Counter())
            for value in values:
                counter[value] += 1
                if axis.startswith("dim:") and value not in value_labels.get(axis, {}):
                    dim_key = axis[4:]
                    item = dims.get(dim_key) if isinstance(dims, dict) else None
                    label = item.get("label") if isinstance(item, dict) else ""
                    value_labels.setdefault(axis, {})[value] = str(label or value)
    order = {axis: idx for idx, (axis, _) in enumerate(SIMPLE_AXES)}
    axes = []
    for axis in sorted(counts, key=lambda a: (order.get(a, 999), a)):
        vals = []
        for value, count in sorted(counts[axis].items(), key=lambda kv: (-kv[1], kv[0])):
            label = value_labels.get(axis, {}).get(value) or _value_label(axis, value)
            vals.append({"key": value, "value": value, "label": label, "count": count})
        axes.append({"key": axis, "label": _axis_label(axis), "values": vals})
    return {"axes": axes}


def parse_label_filters(query_params: Any) -> Dict[str, List[str]]:
    """解析标签筛选参数：支持单值/多值 OR，以及 dim_<key>=value。"""
    filters: Dict[str, List[str]] = {}
    if query_params is None:
        return filters
    multi_items = getattr(query_params, "multi_items", None)
    pairs = list(multi_items()) if callable(multi_items) else list(dict(query_params).items())
    for raw_key, raw_value in pairs:
        key = str(raw_key)
        values = [str(v).strip() for v in str(raw_value).split(",") if str(v).strip()]
        if not values:
            continue
        if key.startswith("dim_") or key.startswith("dim:"):
            axis = f"dim:{key[4:]}"
        else:
            axis = FILTER_ALIASES.get(key)
        if not axis:
            continue
        bucket = filters.setdefault(axis, [])
        for value in values:
            if axis == "multi_turn":
                value = value.lower()
            if value not in bucket:
                bucket.append(value)
    return filters


def row_matches_filters(row: Any, filters: Optional[Dict[str, List[str]]]) -> bool:
    """判断单条样本是否满足全部标签条件（同轴多值为 OR，不同轴为 AND）。"""
    if not filters:
        return True
    values = sample_label_values(row_meta(row))
    for axis, wanted in filters.items():
        if not wanted:
            continue
        row_vals = values.get(axis) or []
        if not any(v in wanted for v in row_vals):
            return False
    return True


def filter_rows_by_labels(rows: Iterable[Any], filters: Optional[Dict[str, List[str]]]) -> List[Any]:
    """按标签过滤样本行；无筛选条件时原样返回。"""
    if not filters:
        return list(rows)
    return [row for row in rows if row_matches_filters(row, filters)]
