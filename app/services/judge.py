"""LLM Judge 指标：SelfCondition（自我认知一致性）、通用 LLMJudge 与 Chat 语义评测。"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from .judge_prompts import CHAT_JUDGE_PROMPT, LLM_JUDGE_PROMPT, SELF_CONDITION_PROMPT
from .llm_client import call_model


def _extract_json_objects(text: str) -> List[Dict[str, Any]]:
    """从可能夹杂解释文字的模型输出中提取完整 JSON 对象（括号配对扫描）。"""
    objects: List[Dict[str, Any]] = []
    start = -1
    depth = 0
    in_str = False
    escaped = False
    for idx, ch in enumerate(text):
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            if depth == 0:
                start = idx
            depth += 1
        elif ch == "}" and depth > 0:
            depth -= 1
            if depth == 0 and start >= 0:
                try:
                    data = json.loads(text[start:idx + 1])
                    if isinstance(data, dict):
                        objects.append(data)
                except Exception:  # noqa: BLE001
                    pass
                start = -1
    return objects


def _parse_json(raw: str) -> Optional[Dict[str, Any]]:
    s = (raw or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s)
        s = re.sub(r"\s*```$", "", s)
    try:
        data = json.loads(s)
        if isinstance(data, dict):
            return data
    except Exception:  # noqa: BLE001
        pass
    objects = _extract_json_objects(s)
    if objects:
        return objects[-1]
    return None


def _user_content(messages: List[Dict[str, Any]], max_chars: int = 8000) -> str:
    parts = []
    for msg in messages:
        if msg.get("role") in ("user", "system") and msg.get("content"):
            parts.append(f"[{msg.get('role')}] {msg.get('content')}")
    if not parts:
        parts = [str(m.get("content") or "") for m in messages[-3:] if isinstance(m, dict)]
    text = "\n".join(parts)
    if max_chars and max_chars > 0:
        return text[:max_chars]
    return text


def run_self_condition(
    judge_cfg: Dict[str, Any],
    reference: Optional[Dict[str, Any]],
    prediction: Dict[str, Any],
    timeout: float = 60.0,
    *,
    max_tokens: Optional[int] = None,
) -> Tuple[Optional[float], Dict[str, Any]]:
    prompt = SELF_CONDITION_PROMPT.format(
        ref_message=str((reference or {}).get("content") or ""),
        res_message=str((prediction or {}).get("content") or ""),
    )
    try:
        result = call_model(
            judge_cfg,
            [
                {"role": "system", "content": "你是一个专业的评估专家，负责评估模型输出和参考输出对自我认知的一致性。"},
                {"role": "user", "content": prompt},
            ],
            timeout=timeout,
            max_tokens_override=max_tokens,
            apply_affixes=False,
        )
        content = str((result.get("message") or {}).get("content") or "")
        data = _parse_json(content)
        if not data or "score" not in data:
            return None, {"error": f"无法解析 SelfCondition 结果: {content[:200]}"}
        score = float(data.get("score"))
        return (1.0 if score >= 1 else 0.0), {
            "raw": content[:500],
            "reason": str(data.get("reason") or "")[:200],
        }
    except Exception as exc:  # noqa: BLE001
        return None, {"error": f"SelfCondition 调用失败: {str(exc)[:200]}"}


LLM_JUDGE_DIM_MAP = {
    "accuracy": "LLMJudgeAccuracy",
    "relevance": "LLMJudgeRelevance",
    "completeness": "LLMJudgeCompleteness",
    "clarity": "LLMJudgeClarity",
    "instruction": "LLMJudgeInstruction",
}


def _display_text_for_judge(message: Optional[Dict[str, Any]]) -> str:
    """对话合理性打分优先使用自然语言 display 文本；动作类 action_json 仅作为运行时契约保留。"""
    text = str((message or {}).get("content") or "").strip()
    display = str((message or {}).get("display") or "").strip()
    if display:
        return display
    if not text:
        return ""
    if text.startswith("{"):
        try:
            data = json.loads(text)
            if isinstance(data, dict):
                inner = data.get("content")
                if isinstance(inner, dict) and str(inner.get("display") or "").strip():
                    return str(inner.get("display")).strip()
                if isinstance(inner, str) and inner.strip():
                    return inner.strip()
                if str(data.get("display") or "").strip():
                    return str(data.get("display")).strip()
        except Exception:  # noqa: BLE001
            return text
    return text


def _clamp_1_5(value: Any) -> Optional[float]:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    return max(1.0, min(5.0, num))


def _clamp_0_5(value: Any) -> Optional[float]:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    return max(0.0, min(5.0, num))


def run_chat_judge(
    judge_cfg: Dict[str, Any],
    messages: List[Dict[str, Any]],
    reference: Optional[Dict[str, Any]],
    prediction: Dict[str, Any],
    timeout: float = 60.0,
    *,
    max_tokens: Optional[int] = None,
    context_chars: int = 8000,
) -> Tuple[Dict[str, Optional[float]], Dict[str, Any]]:
    """Chat 语义评测：一次调用输出内容一致性与回答合理性（1-5 归一化到 0-1）。"""
    ref_text = _display_text_for_judge(reference)
    prompt = CHAT_JUDGE_PROMPT.format(
        user_content=_user_content(messages, context_chars),
        ref_content=ref_text or "（无参考答案）",
        res_content=_display_text_for_judge(prediction),
    )
    empty: Dict[str, Optional[float]] = {"LLMConsistency": None, "LLMReasonableness": None}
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
            return empty, {"error": f"无法解析 ChatJudge 结果: {content[:200]}"}
        consistency = _clamp_1_5(data.get("consistency"))
        reasonableness = _clamp_1_5(data.get("reasonableness"))
        scores = {
            "LLMConsistency": round((consistency - 1) / 4, 4) if consistency is not None else None,
            "LLMReasonableness": round((reasonableness - 1) / 4, 4) if reasonableness is not None else None,
        }
        if scores["LLMConsistency"] is None and scores["LLMReasonableness"] is None:
            return empty, {"error": f"ChatJudge 结果缺少分数: {content[:200]}"}
        reasons_raw = data.get("reasons") if isinstance(data.get("reasons"), dict) else {}
        fallback_reason = str(data.get("reason") or "")[:500]
        return scores, {
            "consistency_raw": consistency,
            "reasonableness_raw": reasonableness,
            "reasons": {
                "consistency": str(reasons_raw.get("consistency") or fallback_reason)[:300],
                "reasonableness": str(reasons_raw.get("reasonableness") or fallback_reason)[:300],
            },
            "reason": fallback_reason,
        }
    except Exception as exc:  # noqa: BLE001
        return empty, {"error": f"ChatJudge 调用失败: {str(exc)[:200]}"}


def run_llm_judge(
    judge_cfg: Dict[str, Any],
    messages: List[Dict[str, Any]],
    reference: Optional[Dict[str, Any]],
    prediction: Dict[str, Any],
    timeout: float = 60.0,
    *,
    max_tokens: Optional[int] = None,
    context_chars: int = 8000,
) -> Tuple[Dict[str, Optional[float]], Dict[str, Any]]:
    """LLM 综合评分：一次调用输出总分与五维度得分（0-5 归一化到 0-1）及各自理由。"""
    prompt = LLM_JUDGE_PROMPT.format(
        user_content=_user_content(messages, context_chars),
        ref_content=_display_text_for_judge(reference) or "（无参考答案）",
        res_content=_display_text_for_judge(prediction),
    )
    empty: Dict[str, Optional[float]] = {"LLMJudge": None, **{v: None for v in LLM_JUDGE_DIM_MAP.values()}}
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
            return empty, {"error": f"无法解析 LLMJudge 结果: {content[:200]}"}
        overall = _clamp_0_5(data.get("score"))
        dims_raw = data.get("dimensions") if isinstance(data.get("dimensions"), dict) else {}
        reasons_raw = data.get("reasons") if isinstance(data.get("reasons"), dict) else {}
        fallback_reason = str(data.get("reason") or "")[:500]
        dims: Dict[str, Optional[float]] = {}
        for short, key in LLM_JUDGE_DIM_MAP.items():
            val = _clamp_0_5(dims_raw.get(short))
            if val is None and overall is not None:
                val = overall
            dims[key] = val
        if overall is None:
            vals = [v for v in dims.values() if v is not None]
            overall = round(sum(vals) / len(vals), 4) if vals else None
        if overall is None and all(v is None for v in dims.values()):
            return empty, {"error": f"LLMJudge 结果缺少分数: {content[:200]}"}
        scores: Dict[str, Optional[float]] = {
            "LLMJudge": round(overall / 5.0, 4) if overall is not None else None,
        }
        for key, val in dims.items():
            scores[key] = round(val / 5.0, 4) if val is not None else None
        info = {
            "score": overall,
            "reason": fallback_reason,
            "dimensions": {short: dims[key] for short, key in LLM_JUDGE_DIM_MAP.items()},
            "reasons": {
                short: str(reasons_raw.get(short) or fallback_reason)[:300]
                for short in LLM_JUDGE_DIM_MAP
            },
        }
        return scores, info
    except Exception as exc:  # noqa: BLE001
        return empty, {"error": f"LLMJudge 调用失败: {str(exc)[:200]}"}
