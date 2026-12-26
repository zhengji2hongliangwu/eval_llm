"""评测样本预处理：多轮对话切分、逐轮 gold/tools 对齐与 input/reference 分离。"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .dataset_normalize import DatasetParseError, message_tool_calls, normalize_tool_calls

# ---------------------------------------------------------------- 评测切分

def _cut_sample(sample: Dict[str, Any], cutmode: str, keepmode: str) -> List[Dict[str, Any]]:
    messages = sample.get("messages") or []
    if not isinstance(messages, list) or not messages:
        return [{**sample, "messages": [], "_turn_index": 0, "_is_final_cut": True}]

    def should_cut(msg: Dict[str, Any]) -> bool:
        if msg.get("role") != "assistant":
            return False
        if cutmode == "tool_call":
            return bool(message_tool_calls(msg)) or "<tool_call>" in str(msg.get("content") or "")
        return True

    cut_indices = [i for i, msg in enumerate(messages) if should_cut(msg)]
    if not cut_indices:
        return [{**sample, "_turn_index": 0, "_is_final_cut": True}]

    if keepmode == "first":
        selected = [(0, cut_indices[0])]
    elif keepmode == "last":
        selected = [(len(cut_indices) - 1, cut_indices[-1])]
    else:
        selected = list(enumerate(cut_indices))
    out = []
    for ordinal, cut_idx in selected:
        out.append({
            **sample,
            "messages": [dict(m) for m in messages[: cut_idx + 1]],
            "_turn_index": ordinal,
            "_is_final_cut": cut_idx == cut_indices[-1] and cut_idx == len(messages) - 1,
        })
    return out


def _match_gold_turn(gold: Any, input_messages: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """按最后一条 user 文本匹配 gold.turns 中对应轮次，避免所有切分共用最后一轮金标。"""
    if not isinstance(gold, dict):
        return None
    turns = gold.get("turns")
    if not isinstance(turns, list) or not turns:
        return None
    last_user = ""
    for msg in reversed(input_messages):
        if msg.get("role") == "user":
            last_user = str(msg.get("content") or "").strip()
            break
    if not last_user:
        return None
    for turn in turns:
        if isinstance(turn, dict) and str(turn.get("user") or "").strip() == last_user:
            return turn
    return None


def _turn_gold(base_gold: Any, matched_turn: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not isinstance(base_gold, dict):
        return {}
    if not isinstance(matched_turn, dict):
        return base_gold
    out = dict(base_gold)
    if "expected_tools" in matched_turn:
        exp = matched_turn.get("expected_tools")
        out["expected_tools"] = [str(x) for x in exp if x] if isinstance(exp, list) else []
    if "tool_calls" in matched_turn:
        out["tool_calls"] = matched_turn.get("tool_calls") or []
    if matched_turn.get("turn") is not None:
        out["turn"] = matched_turn.get("turn")
    return out


def _enrich_reference(reference: Optional[Dict[str, Any]], matched_turn: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """参考消息未携带 tool_calls 但 gold.turns 有期望调用时，补全参考工具调用，便于前端展示与工具指标一致。"""
    if not isinstance(reference, dict) or not isinstance(matched_turn, dict):
        return reference
    if message_tool_calls(reference):
        return reference
    turn_calls = matched_turn.get("tool_calls")
    if not isinstance(turn_calls, list) or not turn_calls:
        return reference
    calls = normalize_tool_calls(turn_calls)
    if not calls:
        return reference
    return {**reference, "tool_calls": calls}


def _resolve_cut_tools(
    sample: Dict[str, Any],
    cut_item: Dict[str, Any],
    reference: Optional[Dict[str, Any]],
    matched_turn: Optional[Dict[str, Any]],
    policy: str = "auto",
) -> List[Any]:
    """确定当前切分轮次应发送给模型的工具集。

    policy:
    - auto（默认）：逐轮显式字段优先（gold.turns[].tools → tools_by_turn → 参考消息 tools），
      缺失时非最终轮且金标明确无需调用工具则空，否则沿用顶层 tools；
    - inherit：始终沿用样本顶层 tools；
    - empty：有逐轮显式字段则使用，否则仅最终助手轮用顶层 tools，其余轮次空工具集。
    """
    if policy == "inherit":
        return sample.get("tools") or []
    if isinstance(matched_turn, dict):
        for key in ("tools", "tool_defs"):
            if isinstance(matched_turn.get(key), list):
                return matched_turn[key]
    by_turn = sample.get("tools_by_turn")
    if not isinstance(by_turn, list):
        by_turn = sample.get("turn_tools")
    turn_index = int(cut_item.get("_turn_index") or 0)
    if isinstance(by_turn, list) and 0 <= turn_index < len(by_turn):
        val = by_turn[turn_index]
        if isinstance(val, list):
            return val
        if val is None:
            return []
    if isinstance(reference, dict) and isinstance(reference.get("tools"), list):
        return reference["tools"]
    if policy == "empty":
        return (sample.get("tools") or []) if cut_item.get("_is_final_cut") else []
    if not cut_item.get("_is_final_cut") and isinstance(matched_turn, dict):
        expected = matched_turn.get("expected_tools")
        ref_calls = message_tool_calls(reference or {})
        if isinstance(expected, list) and not expected and not ref_calls:
            return []
    return sample.get("tools") or []


def prepare_eval_samples(
    raw_samples: List[Dict[str, Any]],
    cutmode: str = "assistant",
    keepmode: str = "all",
    max_samples: int = 0,
    tools_policy: str = "auto",
) -> List[Dict[str, Any]]:
    """把原始样本切分为评测样本：分离 input_messages 与 reference，并按轮次对齐 gold 与 tools。"""
    if cutmode not in ("assistant", "tool_call"):
        raise DatasetParseError("cutmode 只支持 assistant 或 tool_call")
    if keepmode not in ("first", "last", "all"):
        raise DatasetParseError("keepmode 只支持 first、last 或 all")
    if tools_policy not in ("auto", "inherit", "empty"):
        raise DatasetParseError("tools_policy 只支持 auto、inherit 或 empty")

    prepared: List[Dict[str, Any]] = []
    for src_index, sample in enumerate(raw_samples):
        for part_no, cut_item in enumerate(_cut_sample(sample, cutmode, keepmode)):
            messages = [dict(m) for m in (cut_item.get("messages") or [])]
            reference: Optional[Dict[str, Any]] = None
            if messages and messages[-1].get("role") == "assistant":
                reference = messages[-1]
                input_messages = messages[:-1]
            else:
                input_messages = messages
            normalized_input = []
            last_call_ids: List[str] = []
            for msg in input_messages:
                m = {k: v for k, v in msg.items() if k in ("role", "content", "tool_calls", "tool_call_id", "name")}
                if m.get("role") == "tool_response":
                    m["role"] = "tool"
                calls = m.get("tool_calls")
                if m.get("role") == "assistant" and calls:
                    last_call_ids = [str(c.get("id") or f"call_{idx + 1}") for idx, c in enumerate(calls)]
                    for idx, c in enumerate(calls):
                        if not c.get("id"):
                            c["id"] = last_call_ids[idx]
                elif m.get("role") == "tool" and not m.get("tool_call_id") and last_call_ids:
                    m["tool_call_id"] = last_call_ids[0]
                normalized_input.append(m)
            base_gold = cut_item.get("gold") or {}
            matched_turn = _match_gold_turn(base_gold, normalized_input)
            reference = _enrich_reference(reference, matched_turn)
            tools = _resolve_cut_tools(sample, cut_item, reference, matched_turn, tools_policy)
            request_tools = tools
            # assistant 切点且参考为最终文本 / 动作 JSON 时，评测的是工具执行后的最终回复；
            # 若继续向被测模型提供工具，模型会重复发起工具调用而不是输出最终回复，导致格式指标失真。
            if (
                cutmode == "assistant"
                and tools_policy != "inherit"
                and isinstance(reference, dict)
                and not message_tool_calls(reference)
            ):
                request_tools = []
            prepared.append({
                "sample_uid": f"{src_index + 1}-{part_no + 1}",
                "source_index": src_index,
                "sample_id": str(sample.get("id") or f"sample-{src_index + 1}"),
                "input_messages": normalized_input,
                "reference": reference,
                "tools": tools,
                "request_tools": request_tools,
                "channel": str(cut_item.get("channel") or "chat"),
                "gold": _turn_gold(base_gold, matched_turn),
                "meta": cut_item.get("meta") or {},
                "turn_index": int(cut_item.get("_turn_index") or 0),
            })
            if max_samples and max_samples > 0 and len(prepared) >= max_samples:
                return prepared
    return prepared
