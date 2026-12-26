"""数据集解析公共工具：消息/工具调用归一化与记录标准化。"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

from .dataset_generic import (
    DatasetParseError,
    content_to_text as _content_to_text,
    conversation_items as _conversation_items,
    first_field as _first_field,
    normalize_sharegpt_messages as _normalize_sharegpt_messages,
    prompt_from_fields as _prompt_from_fields,
)

_TOOL_BLOCK_RE = re.compile(r"<tool_call>\s*(.*?)\s*</tool_call>", re.S)
_ROLE_MAP = {
    "human": "user",
    "user": "user",
    "gpt": "assistant",
    "bot": "assistant",
    "assistant": "assistant",
    "system": "system",
    "developer": "system",
    "tool": "tool",
    "tool_response": "tool",
    "function_response": "tool",
    "observation": "tool",
}
_REF_FIELDS = ("reference", "answer", "expected", "target", "output", "completion", "response", "label")
_SYSTEM_FIELDS = ("system", "system_prompt")


def normalize_tool_calls(calls: Any) -> List[Dict[str, Any]]:
    """统一工具调用为 OpenAI 兼容格式：{id,type,function:{name,arguments}}。"""
    if isinstance(calls, str):
        try:
            calls = json.loads(calls)
        except Exception:
            calls = []
    if not isinstance(calls, list):
        return []
    out: List[Dict[str, Any]] = []
    for idx, call in enumerate(calls):
        if not isinstance(call, dict):
            continue
        fn = call.get("function") if isinstance(call.get("function"), dict) else {}
        name = str(call.get("name") or fn.get("name") or "").strip()
        if not name:
            continue
        args = fn.get("arguments") if fn else call.get("arguments")
        if isinstance(args, (dict, list)):
            args = json.dumps(args, ensure_ascii=False)
        elif args is None:
            args = "{}"
        elif not isinstance(args, str):
            args = str(args)
        out.append({
            "id": str(call.get("id") or f"call_{idx + 1}"),
            "type": str(call.get("type") or "function"),
            "function": {"name": name, "arguments": args},
        })
    return out


def extract_tool_calls_from_content(content: str) -> List[Dict[str, Any]]:
    calls = []
    for idx, match in enumerate(_TOOL_BLOCK_RE.findall(content or "")):
        raw = match.strip()
        try:
            data = json.loads(raw)
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        name = str(data.get("name") or "").strip()
        if not name:
            continue
        args = data.get("arguments")
        if not isinstance(args, str):
            args = json.dumps(args if args is not None else {}, ensure_ascii=False)
        calls.append({
            "id": f"call_{idx + 1}",
            "type": "function",
            "function": {"name": name, "arguments": args},
        })
    return calls


def message_tool_calls(message: Dict[str, Any]) -> List[Dict[str, Any]]:
    """从消息的 tool_calls 字段或 content 内 <tool_call> 解析工具调用。"""
    calls = normalize_tool_calls(message.get("tool_calls"))
    if calls:
        return calls
    if message.get("role") == "assistant":
        return extract_tool_calls_from_content(str(message.get("content") or ""))
    return []


def strip_tool_blocks(content: str) -> str:
    return _TOOL_BLOCK_RE.sub("", content or "").strip()


def normalize_message(raw: Any) -> Optional[Dict[str, Any]]:
    if not isinstance(raw, dict):
        return None
    role_raw = str(raw.get("role") or "user").strip().lower()
    role = _ROLE_MAP.get(role_raw, role_raw if role_raw in ("user", "assistant", "system", "tool") else "user")
    msg: Dict[str, Any] = {
        "role": role,
        "content": _content_to_text(raw.get("content")),
    }
    if role == "assistant":
        calls = normalize_tool_calls(raw.get("tool_calls"))
        if calls:
            msg["tool_calls"] = calls
    elif "tool_calls" in raw and raw["tool_calls"]:
        calls = normalize_tool_calls(raw.get("tool_calls"))
        if calls:
            msg["tool_calls"] = calls
    if role == "tool":
        for key in ("tool_call_id", "name"):
            if raw.get(key):
                msg[key] = str(raw[key])
    if isinstance(raw.get("tools"), list):
        msg["tools"] = raw["tools"]
    return msg


def _infer_channel(messages: List[Dict[str, Any]], tools: List[Any], explicit: str = "") -> str:
    if explicit:
        return explicit
    for msg in messages:
        if msg.get("role") == "assistant":
            if message_tool_calls(msg):
                return "tool"
            if _TOOL_BLOCK_RE.search(msg.get("content") or ""):
                return "tool"
    return "tool" if tools else "chat"


def _parse_tools(raw: Any) -> List[Any]:
    if raw is None or raw == "":
        return []
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            return []
    return raw if isinstance(raw, list) else []


def normalize_record(
    record: Any,
    index: int,
    channel_override: str = "",
) -> Dict[str, Any]:
    if not isinstance(record, dict):
        raise DatasetParseError(f"第 {index + 1} 条数据不是 JSON 对象")

    explicit_channel = str(record.get("channel") or "").strip()
    sample_id = str(record.get("id") or record.get("sample_id") or record.get("uid") or f"sample-{index + 1}")
    tools = _parse_tools(record.get("tools"))

    if "messages" in record and record.get("messages") is not None:
        raw_messages = record["messages"]
        if isinstance(raw_messages, str):
            try:
                raw_messages = json.loads(raw_messages)
            except Exception as exc:
                raise DatasetParseError(f"第 {index + 1} 条 messages 不是合法 JSON: {exc}") from exc
        if not isinstance(raw_messages, list):
            raise DatasetParseError(f"第 {index + 1} 条 messages 必须是数组")
        messages = [m for m in (normalize_message(x) for x in raw_messages) if m]
    elif (conversation_items := _conversation_items(record)) is not None:
        messages = _normalize_sharegpt_messages(conversation_items)
    else:
        prompt = _prompt_from_fields(record)
        reference = _first_field(record, _REF_FIELDS)
        system = _first_field(record, _SYSTEM_FIELDS)
        if prompt is None and reference is None:
            raise DatasetParseError(f"第 {index + 1} 条缺少 messages / conversations 或 prompt/reference 字段")
        messages = []
        if system is not None:
            messages.append({"role": "system", "content": _content_to_text(system)})
        if prompt is not None:
            messages.append({"role": "user", "content": _content_to_text(prompt)})
        if reference is not None and _content_to_text(reference):
            messages.append({"role": "assistant", "content": _content_to_text(reference)})

    if not messages:
        raise DatasetParseError(f"第 {index + 1} 条 messages 为空")

    # 简易问答格式且 reference 为空时，至少保证有 input 消息
    channel = _infer_channel(messages, tools, channel_override or explicit_channel)
    meta: Dict[str, Any] = {}
    if isinstance(record.get("meta"), dict):
        meta = record["meta"]
    if record.get("subset"):
        meta["subset"] = record["subset"]
    gold = record.get("gold")
    if not isinstance(gold, dict):
        gold = meta.get("gold") if isinstance(meta.get("gold"), dict) else {}
    if not gold and channel != "router" and isinstance(meta.get("expected_tools"), list):
        # fibo openai_eval 导出把期望工具写在 meta.expected_tools，补齐为 gold 供工具指标使用
        gold = {"expected_tools": [str(x) for x in meta["expected_tools"] if str(x or "").strip()]}
    result = {
        "id": sample_id,
        "messages": messages,
        "tools": tools,
        "channel": channel,
        "gold": gold,
        "meta": meta,
    }
    by_turn = record.get("tools_by_turn") if isinstance(record.get("tools_by_turn"), list) else record.get("turn_tools")
    if isinstance(by_turn, list):
        result["tools_by_turn"] = by_turn
    return result
