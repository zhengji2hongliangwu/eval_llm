"""Agent 回复合理性 LLM 评审：只评回复是否合理，不要求与参考措辞一致。"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from .judge import _clamp_1_5, _display_text_for_judge, _parse_json
from .judge_prompts import AGENT_REPLY_JUDGE_PROMPT
from .llm_client import call_model
from .metrics_agent import display_or_text


def _agent_context(messages: List[Dict[str, Any]], max_chars: int = 8000) -> str:
    parts: List[str] = []
    for msg in messages or []:
        if not isinstance(msg, dict):
            continue
        role = str(msg.get("role") or "")
        content = ""
        if role in ("user", "tool"):
            content = str(msg.get("content") or "")
        elif role == "assistant":
            calls = msg.get("tool_calls") or []
            if calls:
                names = []
                for call in calls:
                    fn = call.get("function") if isinstance(call, dict) and isinstance(call.get("function"), dict) else {}
                    names.append(f"{fn.get('name', '')}({str(fn.get('arguments') or '')[:160]})")
                content = "[工具调用] " + "; ".join(names)
            elif str(msg.get("content") or "").strip():
                content = display_or_text(msg)
        if content:
            parts.append(f"[{role}] {content[:1200]}")
    text = "\n".join(parts)
    if max_chars and max_chars > 0:
        return text[:max_chars]
    return text


def run_agent_reply_judge(
    judge_cfg: Dict[str, Any],
    messages: List[Dict[str, Any]],
    reference: Optional[Dict[str, Any]],
    prediction: Dict[str, Any],
    timeout: float = 60.0,
    *,
    max_tokens: Optional[int] = None,
    context_chars: int = 8000,
) -> Tuple[Optional[float], Dict[str, Any]]:
    prompt = AGENT_REPLY_JUDGE_PROMPT.format(
        agent_context=_agent_context(messages, context_chars),
        ref_content=_display_text_for_judge(reference) or "（无参考答案）",
        res_content=_display_text_for_judge(prediction) or "（空回复）",
    )
    try:
        result = call_model(
            judge_cfg,
            [
                {"role": "system", "content": "你是严格的模型评测专家，只输出合法 JSON。"},
                {"role": "user", "content": prompt},
            ],
            timeout=timeout,
            max_tokens_override=max_tokens,
            apply_affixes=False,
        )
        content = str((result.get("message") or {}).get("content") or "")
        data = _parse_json(content)
        if not data:
            return None, {"error": f"无法解析 AgentJudge 结果: {content[:200]}"}
        raw = _clamp_1_5(data.get("score"))
        if raw is None:
            return None, {"error": f"AgentJudge 结果缺少分数: {content[:200]}"}
        return round((raw - 1) / 4, 4), {
            "score": raw,
            "reason": str(data.get("reason") or "")[:300],
        }
    except Exception as exc:  # noqa: BLE001
        return None, {"error": f"AgentJudge 调用失败: {str(exc)[:200]}"}
