"""工具调用类指标：调用判断、格式、名称、参数值准确性。

兼容两类参考来源：
1. `messages` 最后一条 assistant 的参考工具调用（eval_llm 原生）；
2. fibo_llm_eval 的 `gold.expected_tools`（无参考答案消息时仍可评测是否调用/不调用工具）。
提供 `tools` 参数时，ToolFormatAccuracy 按工具 Schema（工具存在 + required 字段齐全）校验，
ToolParamValueAccuracy 在参考参数不完整（缺 required）时跳过，避免误罚正确模型。
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple

from .dataset_normalize import message_tool_calls

TOOL_METRIC_KEYS = [
    "ToolCallUseAccuracy", "ToolFormatAccuracy",
    "ToolCategoryNameAccuracy", "ToolParamValueAccuracy",
]


def _parse_args(arguments: Any) -> Optional[Dict[str, Any]]:
    if isinstance(arguments, dict):
        return arguments
    if arguments is None or arguments == "":
        return {}
    try:
        data = json.loads(arguments)
        return data if isinstance(data, dict) else {"value": data}
    except Exception:
        return None


def _schema_map(tools: Optional[List[Any]]) -> Dict[str, Dict[str, Any]]:
    """从 tools 列表提取 name -> {required, properties}，兼容 OpenAI 与简化格式。"""
    out: Dict[str, Dict[str, Any]] = {}
    for tool in tools or []:
        if not isinstance(tool, dict):
            continue
        fn = tool.get("function") if isinstance(tool.get("function"), dict) else {}
        name = str(fn.get("name") or tool.get("name") or "").strip()
        if not name:
            continue
        params = fn.get("parameters") if fn else tool.get("params")
        if not isinstance(params, dict):
            params = tool.get("params") if isinstance(tool.get("params"), dict) else {}
        props = params.get("properties") if isinstance(params.get("properties"), dict) else {}
        required = params.get("required") if isinstance(params.get("required"), list) else []
        out[name] = {
            "required": {str(x) for x in required},
            "properties": dict(props),
        }
    return out


def _normalize_args_with_defaults(args: Dict[str, Any], info: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """参数比较时补齐 Schema 默认值：省略可选参数与显式写 default 视为等价。"""
    out = dict(args or {})
    if not info:
        return out
    for key, prop in (info.get("properties") or {}).items():
        if isinstance(prop, dict) and "default" in prop and key not in out:
            out[str(key)] = prop.get("default")
    return out


def _args_equivalent(
    ref_args: Dict[str, Any],
    pred_args: Dict[str, Any],
    info: Optional[Dict[str, Any]],
    user_text: str = "",
) -> bool:
    """参数等价判断：默认值等价；自然语言未给具体数值时允许同方向/量级的数值差异。"""
    if not info or not str(user_text or "").strip():
        return _normalize_args_with_defaults(ref_args, info) == _normalize_args_with_defaults(pred_args, info)
    required = set(info.get("required") or [])
    explicit_number = any(ch.isdigit() for ch in str(user_text or ""))
    for key in set(ref_args.keys()) | set(pred_args.keys()):
        in_ref = key in ref_args
        in_pred = key in pred_args
        if key in required:
            if not in_ref or not in_pred:
                return False
        elif not in_ref or not in_pred:
            # 参考未给出可选参数时，不强制模型必须省略或补全
            continue
        rv = ref_args.get(key)
        pv = pred_args.get(key)
        if rv == pv:
            continue
        if (
            not explicit_number
            and isinstance(rv, (int, float)) and not isinstance(rv, bool)
            and isinstance(pv, (int, float)) and not isinstance(pv, bool)
            and rv != 0 and pv != 0 and (rv > 0) == (pv > 0)
        ):
            # 自然语言只说“一点/稍微/太亮”等未给数字时，同方向的不同数值视为合理
            continue
        return False
    return True


def _structurally_valid(calls: List[Dict[str, Any]]) -> bool:
    for call in calls:
        fn = call.get("function") if isinstance(call, dict) else None
        if not isinstance(call, dict) or not call.get("id") or not call.get("type") or not isinstance(fn, dict):
            return False
        if not fn.get("name") or "arguments" not in fn:
            return False
        if _parse_args(fn.get("arguments")) is None:
            return False
    return True


def _format_ok(
    pred_calls: List[Dict[str, Any]],
    ref_calls: List[Dict[str, Any]],
    schema: Dict[str, Dict[str, Any]],
) -> bool:
    """只校验预测调用的结构/Schema 合法性；数量与工具名由名称/参数指标评估。"""
    if not _structurally_valid(pred_calls):
        return False
    if not schema:
        return True
    for call in pred_calls:
        fn = call.get("function") or {}
        name = str(fn.get("name") or "")
        info = schema.get(name)
        if not info:
            return False
        args = _parse_args(fn.get("arguments")) or {}
        props = set((info.get("properties") or {}).keys())
        if not info["required"].issubset(set(args.keys())):
            return False
        if props and not set(args.keys()).issubset(props):
            return False
    return True


def _ref_complete(call: Dict[str, Any], schema: Dict[str, Dict[str, Any]]) -> bool:
    if not schema:
        return True
    fn = call.get("function") or {}
    name = str(fn.get("name") or "")
    info = schema.get(name)
    if not info:
        return False
    args = _parse_args(fn.get("arguments")) or {}
    return info["required"].issubset(set(args.keys()))


def _gold_only_metrics(
    expected_tools: List[str],
    pred_calls: List[Dict[str, Any]],
    schema: Dict[str, Dict[str, Any]],
) -> Dict[str, Optional[float]]:
    metrics: Dict[str, Optional[float]] = {k: None for k in TOOL_METRIC_KEYS}
    metrics["ToolCallUseAccuracy"] = 1.0 if bool(pred_calls) == bool(expected_tools) else 0.0
    if not pred_calls:
        return metrics
    metrics["ToolFormatAccuracy"] = 1.0 if _format_ok(pred_calls, [], schema) else 0.0
    pred_names = {str((c.get("function") or {}).get("name") or "") for c in pred_calls}
    metrics["ToolCategoryNameAccuracy"] = 1.0 if set(expected_tools) == pred_names else 0.0
    return metrics


def compute_tool_metrics(
    ref_message: Optional[Dict[str, Any]],
    pred_message: Dict[str, Any],
    tools: Optional[List[Any]] = None,
    expected_tools: Optional[List[str]] = None,
    user_text: str = "",
) -> Dict[str, Optional[float]]:
    ref_calls = message_tool_calls(ref_message or {})
    pred_calls = message_tool_calls(pred_message or {})
    schema = _schema_map(tools)
    metrics: Dict[str, Optional[float]] = {k: None for k in TOOL_METRIC_KEYS}

    ref_has_content = bool(str((ref_message or {}).get("content") or "").strip())
    if not ref_calls and expected_tools and not ref_has_content:
        return _gold_only_metrics([str(x) for x in expected_tools if x], pred_calls, schema)
    if not ref_calls:
        metrics["ToolCallUseAccuracy"] = 1.0 if not pred_calls else 0.0
        return metrics
    if not pred_calls:
        metrics["ToolCallUseAccuracy"] = 0.0
        return metrics

    metrics["ToolCallUseAccuracy"] = 1.0
    metrics["ToolFormatAccuracy"] = 1.0 if _format_ok(pred_calls, ref_calls, schema) else 0.0

    ref_names = [str((c.get("function") or {}).get("name") or "") for c in ref_calls]
    pred_names = [str((c.get("function") or {}).get("name") or "") for c in pred_calls]
    metrics["ToolCategoryNameAccuracy"] = 1.0 if set(ref_names) == set(pred_names) else 0.0

    # 参考工具参数缺 required 时（如比例调节无法推导绝对百分比），跳过参数值指标
    if not all(_ref_complete(call, schema) for call in ref_calls):
        return metrics
    ref_by_name: Dict[str, List[Dict[str, Any]]] = {}
    for call in ref_calls:
        fn = call.get("function") or {}
        ref_by_name.setdefault(str(fn.get("name") or ""), []).append(_parse_args(fn.get("arguments")) or {})
    pred_by_name: Dict[str, List[Dict[str, Any]]] = {}
    for call in pred_calls:
        fn = call.get("function") or {}
        pred_by_name.setdefault(str(fn.get("name") or ""), []).append(_parse_args(fn.get("arguments")) or {})
    param_ok = True
    if set(ref_by_name.keys()) != set(pred_by_name.keys()):
        param_ok = False
    else:
        for name, ref_args_list in ref_by_name.items():
            pred_args_list = pred_by_name.get(name, [])
            if len(ref_args_list) != len(pred_args_list):
                param_ok = False
                break
            info = schema.get(name)
            for ref_args, pred_args in zip(ref_args_list, pred_args_list):
                if not _args_equivalent(ref_args, pred_args, info, user_text):
                    param_ok = False
                    break
    metrics["ToolParamValueAccuracy"] = 1.0 if param_ok else 0.0
    return metrics
