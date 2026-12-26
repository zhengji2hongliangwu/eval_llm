"""Agent 输出契约指标：动作类 action_json 与纯文本回复。

动作类契约（fibo_llm_eval 生成数据）要求最终 assistant 输出：
{"done": true|false, "content": {"display": "...", "tts": "..."}}
- AgentFormatAccuracy：JSON 可解析、字段/类型齐全（done 为 bool，content 仅含 display/tts 非空字符串）；
- AgentDoneAccuracy：done 布尔值与参考答案一致；
- AgentDisplayTtsConsistency：display 与 tts 去除空白/标点后一致。

纯文本契约（chat / general_knowledge / temporal_knowledge 等）：
- AgentFormatAccuracy：非空纯文本，且不是动作类 JSON 包裹。
"""
from __future__ import annotations

import difflib
import re
from typing import Any, Dict, Optional, Tuple

from .dataset_normalize import message_tool_calls
from .metrics_json import parse_json_output

AGENT_DETERMINISTIC_METRICS = [
    "AgentFormatAccuracy", "AgentDoneAccuracy", "AgentDisplayTtsConsistency",
]
# display/tts 允许口头表达/数字写法略有差异（如 20 vs twenty、20% vs 百分之二十、轻微措辞改写），
# 但主体内容必须一致；归一化文本相似度低于该阈值判为不一致。
DISPLAY_TTS_CONSISTENCY_THRESHOLD = 0.65
_SPOKEN_NOISE_RE = re.compile(r"[\s，。！？；：、,.!?;:\"'“”‘’()（）\[\]【】{}<>《》~`…—\-_]+")


def is_agent_meta(meta: Any) -> bool:
    if not isinstance(meta, dict):
        return False
    if str(meta.get("dataset") or "").strip().lower() == "agent":
        return True
    if str(meta.get("stage_type") or "").strip().lower() == "agent":
        return True
    stages = meta.get("target_stages")
    return isinstance(stages, list) and any(str(x).strip().lower() == "agent" for x in stages)


def _is_action_like(data: Any) -> bool:
    if not isinstance(data, dict):
        return False
    content = data.get("content")
    return "done" in data and isinstance(content, dict) and ("display" in content or "tts" in content)


def expected_contract_kind(reference: Optional[Dict[str, Any]], meta: Any = None) -> Optional[str]:
    """判断当前样本的 Agent 输出契约：action_json / text / None（非 Agent 或工具调用参考）。"""
    ref = reference or {}
    if message_tool_calls(ref):
        return None
    ref_text = str(ref.get("content") or "")
    data, ok = parse_json_output(ref_text)
    if ok and _is_action_like(data):
        return "action_json"
    if ref_text.strip() and is_agent_meta(meta):
        return "text"
    return None


def normalize_spoken_text(text: Any) -> str:
    return _SPOKEN_NOISE_RE.sub("", str(text or "").strip().lower())


def display_tts_consistency(display: Any, tts: Any) -> Tuple[bool, float]:
    """判断 display 与 tts 是否一致；返回 (是否一致, 归一化相似度)。"""
    a = normalize_spoken_text(display)
    b = normalize_spoken_text(tts)
    if not a or not b:
        return False, 0.0
    if a == b:
        return True, 1.0
    ratio = round(difflib.SequenceMatcher(None, a, b).ratio(), 4)
    return ratio >= DISPLAY_TTS_CONSISTENCY_THRESHOLD, ratio


def display_or_text(message: Optional[Dict[str, Any]]) -> str:
    """提取自然语言 display 文本；非 action_json 时退回普通 content。"""
    if not isinstance(message, dict):
        return ""
    display = str(message.get("display") or "").strip()
    if display:
        return display
    text = str(message.get("content") or "")
    data, ok = parse_json_output(text)
    if ok and _is_action_like(data):
        inner = data.get("content") or {}
        display = str(inner.get("display") or "").strip()
        if display:
            return display
    return text


def _validate_action(data: Any, parsed_ok: bool) -> Tuple[bool, str]:
    if not parsed_ok or not isinstance(data, dict):
        return False, "not_valid_json_object"
    if set(data.keys()) != {"done", "content"}:
        return False, "top_level_keys_must_be_done_and_content"
    if type(data.get("done")) is not bool:
        return False, "done_must_be_bool"
    content = data.get("content")
    if not isinstance(content, dict):
        return False, "content_must_be_object"
    if set(content.keys()) != {"display", "tts"}:
        return False, "content_keys_must_be_display_and_tts"
    if not isinstance(content.get("display"), str) or not content["display"].strip():
        return False, "display_must_be_non_empty_string"
    if not isinstance(content.get("tts"), str) or not content["tts"].strip():
        return False, "tts_must_be_non_empty_string"
    return True, ""


def _validate_text(text: str) -> Tuple[bool, str]:
    if not str(text or "").strip():
        return False, "empty_text"
    data, ok = parse_json_output(text)
    if ok and _is_action_like(data):
        return False, "text_contract_but_got_action_json"
    return True, ""


def evaluate_agent_contract(
    reference: Optional[Dict[str, Any]],
    prediction: Optional[Dict[str, Any]],
    meta: Any = None,
) -> Tuple[Dict[str, Optional[float]], Dict[str, Any]]:
    """返回 Agent 确定性指标与明细；非 Agent 样本返回 ({}, {})。"""
    kind = expected_contract_kind(reference, meta)
    if not kind:
        return {}, {}
    pred_text = str((prediction or {}).get("content") or "")
    pred_data, pred_parsed = parse_json_output(pred_text)
    metrics: Dict[str, Optional[float]] = {
        "AgentFormatAccuracy": 0.0,
        "AgentDoneAccuracy": None,
        "AgentDisplayTtsConsistency": None,
    }
    detail: Dict[str, Any] = {"expected_contract": kind}
    if kind == "action_json":
        ref_data, _ = parse_json_output(str((reference or {}).get("content") or ""))
        ok, err = _validate_action(pred_data, pred_parsed)
        metrics["AgentFormatAccuracy"] = 1.0 if ok else 0.0
        detail["format_ok"] = ok
        detail["format_error"] = err

        ref_done = ref_data.get("done") if isinstance(ref_data, dict) and type(ref_data.get("done")) is bool else None
        pred_done = pred_data.get("done") if isinstance(pred_data, dict) and type(pred_data.get("done")) is bool else None
        metrics["AgentDoneAccuracy"] = 1.0 if (ref_done is not None and pred_done == ref_done) else 0.0
        detail["done_expected"] = ref_done
        detail["done_predicted"] = pred_done

        inner = pred_data.get("content") if isinstance(pred_data, dict) and isinstance(pred_data.get("content"), dict) else {}
        display = inner.get("display") if isinstance(inner.get("display"), str) else None
        tts = inner.get("tts") if isinstance(inner.get("tts"), str) else None
        consistent, similarity = display_tts_consistency(display, tts)
        metrics["AgentDisplayTtsConsistency"] = 1.0 if consistent else 0.0
        detail["display_tts_consistent"] = consistent
        detail["display_tts_similarity"] = similarity
        if display is not None:
            detail["display"] = display[:300]
        if tts is not None:
            detail["tts"] = tts[:300]
    else:
        ok, err = _validate_text(pred_text)
        metrics["AgentFormatAccuracy"] = 1.0 if ok else 0.0
        detail["format_ok"] = ok
        detail["format_error"] = err
    return metrics, detail
