"""通用数据集格式辅助：文本归一化、ShareGPT conversations 与 Alpaca 字段。"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple

_PROMPT_FIELDS = ("prompt", "input", "question", "query", "text", "instruction", "user")
_CONVERSATION_FIELDS = ("conversations", "conversation")
_SHAREGPT_ROLES = {
    "human": "user",
    "user": "user",
    "gpt": "assistant",
    "bot": "assistant",
    "assistant": "assistant",
    "system": "system",
    "tool": "tool",
    "observation": "tool",
}


class DatasetParseError(Exception):
    """数据集格式错误。"""


def content_to_text(content: Any) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, dict):
        for key in ("text", "content", "value", "display"):
            if content.get(key) is not None:
                return content_to_text(content[key])
        return str(content)
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                parts.append(str(item.get("text") or item.get("content") or ""))
            else:
                parts.append(str(item))
        return "\n".join(p for p in parts if p)
    return str(content)


def first_field(record: Dict[str, Any], names: Tuple[str, ...]) -> Any:
    for name in names:
        if name in record and record[name] is not None and record[name] != "":
            return record[name]
    return None


def conversation_items(record: Dict[str, Any]) -> Optional[List[Any]]:
    """读取 ShareGPT 风格 conversations/conversation 数组（支持 JSON 字符串）。"""
    for key in _CONVERSATION_FIELDS:
        raw = record.get(key)
        if raw is None or raw == "":
            continue
        if isinstance(raw, str):
            try:
                raw = json.loads(raw)
            except Exception as exc:
                raise DatasetParseError(f"conversations 不是合法 JSON: {exc}") from exc
        if isinstance(raw, list):
            return raw
        raise DatasetParseError("conversations 必须是数组")
    return None


def normalize_sharegpt_messages(items: List[Any]) -> List[Dict[str, Any]]:
    """把 ShareGPT / 通用 from-value 对话转为内部 OpenAI messages。

    兼容 human/gpt/system/tool 角色，以及 function_call / observation 工具轨迹。
    """
    messages: List[Dict[str, Any]] = []
    call_seq = 0
    last_call_id = ""
    for item in items:
        if not isinstance(item, dict):
            continue
        role_raw = str(item.get("from") or item.get("role") or "user").strip().lower()
        value = item.get("value") if "value" in item else item.get("content")
        if role_raw in ("function_call", "tool_call"):
            call = value
            if isinstance(call, str):
                try:
                    call = json.loads(call)
                except Exception:
                    call = {"name": call, "arguments": {}}
            if not isinstance(call, dict) or not str(call.get("name") or "").strip():
                continue
            call_seq += 1
            call_id = str(call.get("id") or f"call_{call_seq}")
            args = call.get("arguments")
            if not isinstance(args, str):
                args = json.dumps(args if args is not None else {}, ensure_ascii=False)
            last_call_id = call_id
            messages.append({
                "role": "assistant",
                "content": "",
                "tool_calls": [{
                    "id": call_id,
                    "type": "function",
                    "function": {"name": str(call["name"]).strip(), "arguments": args},
                }],
            })
            continue
        if role_raw in ("observation", "tool_response", "function_response"):
            data = value
            if isinstance(data, str):
                try:
                    data = json.loads(data)
                except Exception:
                    data = None
            content = data.get("content") if isinstance(data, dict) and data.get("content") is not None else value
            msg: Dict[str, Any] = {"role": "tool", "content": content_to_text(content)}
            if isinstance(data, dict):
                if data.get("name"):
                    msg["name"] = str(data["name"])
                if data.get("call_id") or data.get("tool_call_id"):
                    msg["tool_call_id"] = str(data.get("call_id") or data.get("tool_call_id"))
            if "tool_call_id" not in msg and last_call_id:
                msg["tool_call_id"] = last_call_id
            messages.append(msg)
            continue
        role = _SHAREGPT_ROLES.get(role_raw, role_raw)
        if role not in ("user", "assistant", "system", "tool"):
            role = "user"
        messages.append({"role": role, "content": content_to_text(value)})
    return messages


def prompt_from_fields(record: Dict[str, Any]) -> Any:
    """通用问答/Alpaca 字段抽取：instruction 为主，input 作为补充上下文。"""
    instruction = record.get("instruction")
    if instruction is not None and content_to_text(instruction).strip():
        prompt = content_to_text(instruction).strip()
        extra = record.get("input")
        extra_text = "" if isinstance(extra, dict) else content_to_text(extra).strip()
        if extra_text and extra_text != prompt:
            return f"{prompt}\n\n{extra_text}"
        return prompt
    return first_field(record, _PROMPT_FIELDS)
