"""模型级用户消息前后缀拼接（如路由模型需要固定指令前缀）。"""
from __future__ import annotations

from typing import Any, Dict, List


def apply_prompt_affixes(messages: List[Dict[str, Any]], model_cfg: Dict[str, Any]) -> List[Dict[str, Any]]:
    """把模型级前缀/后缀拼到最后一条 user 消息（已包含时不重复拼接）。"""
    prefix = str(model_cfg.get("prompt_prefix") or "")
    suffix = str(model_cfg.get("prompt_suffix") or "")
    if not prefix and not suffix:
        return messages
    out = [dict(m) if isinstance(m, dict) else m for m in (messages or [])]
    for msg in reversed(out):
        if isinstance(msg, dict) and msg.get("role") == "user":
            content = str(msg.get("content") or "")
            if prefix and not content.startswith(prefix):
                content = prefix + content
            if suffix and not content.endswith(suffix):
                content = content + suffix
            msg["content"] = content
            break
    return out
