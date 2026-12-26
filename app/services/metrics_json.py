"""结构化 JSON 输出校验指标：通用 JSON 指标 + Router 路由字段指标。

与工具调用指标类似的思路：
- JSONFormatAccuracy：输出是否为合法 JSON，且键集合/类型与参考 JSON 一致；
- JSONFieldAccuracy：顶层键集合 F1；
- JSONValueAccuracy：按参考字段逐项比较（标量精确匹配、标量列表按集合 F1、嵌套对象递归）；
- JSONExactMatch：规范化 JSON 完全相等；
- RouterCategoryAccuracy / RouterCategoryF1 / RouterAppMentionAccuracy：路由样本专项指标。
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

JSON_METRICS = [
    "JSONFormatAccuracy", "JSONFieldAccuracy", "JSONValueAccuracy", "JSONExactMatch",
    "RouterCategoryAccuracy", "RouterCategoryF1", "RouterAppMentionAccuracy",
]
ROUTER_JSON_METRICS = [
    "RouterCategoryAccuracy", "RouterCategoryF1", "RouterAppMentionAccuracy",
]
_MISSING = object()


def _strip_fence(text: Any) -> str:
    s = str(text or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", s)
        s = re.sub(r"\s*```$", "", s).strip()
    return s


def parse_json_output(text: Any) -> Tuple[Optional[Any], bool]:
    """严格解析 JSON 输出；仅容忍首尾空白与 Markdown 代码块包裹。"""
    s = _strip_fence(text)
    if not s:
        return None, False
    try:
        return json.loads(s), True
    except Exception:  # noqa: BLE001
        return None, False


def _json_type(value: Any) -> str:
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    if value is None:
        return "null"
    return "other"


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _norm_scalar(value: Any) -> Any:
    if isinstance(value, bool):
        return ("bool", value)
    if isinstance(value, (int, float)):
        return ("number", float(value))
    if isinstance(value, str):
        return ("string", value.strip().lower())
    return (type(value).__name__, value)


def _norm_list(value: Any) -> List[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    out: List[str] = []
    for item in value:
        if isinstance(item, str):
            s = item.strip().lower()
            if s and s not in out:
                out.append(s)
        elif item is not None:
            s = _canonical(item)
            if s not in out:
                out.append(s)
    return out


def _list_f1(ref: List[Any], pred: List[Any]) -> float:
    if _canonical(ref) == _canonical(pred):
        return 1.0
    if not all(not isinstance(x, (dict, list)) for x in ref + pred):
        return 0.0
    r = set(_norm_list(ref))
    p = set(_norm_list(pred))
    if not r and not p:
        return 1.0
    inter = len(r & p)
    prec = inter / len(p) if p else 0.0
    rec = inter / len(r) if r else 0.0
    return round(2 * prec * rec / (prec + rec), 4) if (prec + rec) else 0.0


def _field_similarity(ref: Any, pred: Any) -> float:
    if pred is _MISSING:
        return 0.0
    if isinstance(ref, dict):
        if not isinstance(pred, dict):
            return 0.0
        if not ref:
            return 1.0 if not pred else 0.0
        return round(sum(_field_similarity(ref[k], pred.get(k, _MISSING)) for k in ref) / len(ref), 4)
    if isinstance(ref, list):
        if not isinstance(pred, list):
            return 0.0
        return _list_f1(ref, pred)
    if isinstance(ref, (dict, list)) != isinstance(pred, (dict, list)):
        return 0.0
    return 1.0 if _norm_scalar(ref) == _norm_scalar(pred) else 0.0


def _compute_generic(ref: Any, pred: Any) -> Dict[str, float]:
    metrics = {
        "JSONFormatAccuracy": 0.0, "JSONFieldAccuracy": 0.0,
        "JSONValueAccuracy": 0.0, "JSONExactMatch": 0.0,
    }
    if pred is None or _json_type(ref) != _json_type(pred):
        return metrics
    metrics["JSONExactMatch"] = 1.0 if _canonical(ref) == _canonical(pred) else 0.0
    if isinstance(ref, dict):
        ref_keys = set(ref)
        pred_keys = set(pred)
        inter = len(ref_keys & pred_keys)
        prec = inter / len(pred_keys) if pred_keys else 0.0
        rec = inter / len(ref_keys) if ref_keys else 1.0
        if prec + rec:
            metrics["JSONFieldAccuracy"] = round(2 * prec * rec / (prec + rec), 4)
        elif not ref_keys and not pred_keys:
            metrics["JSONFieldAccuracy"] = 1.0
        missing = ref_keys - pred_keys
        extra = pred_keys - ref_keys
        type_ok = all(_json_type(ref[k]) == _json_type(pred[k]) for k in (ref_keys & pred_keys))
        metrics["JSONFormatAccuracy"] = 1.0 if not missing and not extra and type_ok else 0.0
        if ref_keys:
            metrics["JSONValueAccuracy"] = round(
                sum(_field_similarity(ref[k], pred.get(k, _MISSING)) for k in ref_keys) / len(ref_keys), 4)
        else:
            metrics["JSONValueAccuracy"] = 1.0 if not pred_keys else 0.0
    else:
        sim = round(_field_similarity(ref, pred), 4)
        metrics["JSONFormatAccuracy"] = 1.0
        metrics["JSONFieldAccuracy"] = 1.0
        metrics["JSONValueAccuracy"] = sim
    return metrics


def _compute_router(ref: Any, pred: Any) -> Optional[Dict[str, float]]:
    if not isinstance(ref, dict) or "category" not in ref:
        return None
    zeros = {
        "RouterCategoryAccuracy": 0.0,
        "RouterCategoryF1": 0.0,
        "RouterAppMentionAccuracy": 0.0,
    }
    if not isinstance(pred, dict):
        return zeros
    ref_cats = set(_norm_list(ref.get("category")))
    pred_cats = set(_norm_list(pred.get("category"))) if "category" in pred else set()
    inter = len(ref_cats & pred_cats)
    prec = inter / len(pred_cats) if pred_cats else 0.0
    rec = inter / len(ref_cats) if ref_cats else 1.0
    if not ref_cats and not pred_cats:
        f1 = 1.0
    elif not ref_cats or not pred_cats:
        f1 = 0.0
    else:
        f1 = round(2 * prec * rec / (prec + rec), 4) if (prec + rec) else 0.0
    ref_apps = set(_norm_list(ref.get("app_mention")))
    pred_apps = set(_norm_list(pred.get("app_mention"))) if "app_mention" in pred else set()
    app_acc = 0.0
    if "app_mention" in pred:
        app_acc = 1.0 if ref_apps == pred_apps else 0.0
    return {
        "RouterCategoryAccuracy": 1.0 if (ref_cats == pred_cats and "category" in pred) else 0.0,
        "RouterCategoryF1": f1,
        "RouterAppMentionAccuracy": app_acc,
    }


def compute_json_metrics(
    reference: Optional[Dict[str, Any]],
    prediction: Optional[Dict[str, Any]],
    *,
    is_router: bool = False,
    gold: Optional[Dict[str, Any]] = None,
) -> Dict[str, float]:
    """仅当参考答案是合法 JSON（或 router 金标可构造）时计算 JSON 指标。"""
    ref_text = str((reference or {}).get("content") or "")
    ref, _ = parse_json_output(ref_text)
    if ref is None and is_router and isinstance(gold, dict) and gold.get("category") is not None:
        cats = gold.get("category")
        cats = [cats] if isinstance(cats, str) else (cats or [])
        ref = {"category": cats, "app_mention": gold.get("app_mention") or []}
    if ref is None:
        return {}
    pred_text = str((prediction or {}).get("content") or "")
    pred, _ = parse_json_output(pred_text)
    metrics = _compute_generic(ref, pred)
    router_scores = _compute_router(ref, pred)
    if router_scores:
        metrics.update(router_scores)
    return metrics
