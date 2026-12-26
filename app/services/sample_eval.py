"""单个评测样本执行：调用被测模型并计算文本/工具/Judge 指标。"""
from __future__ import annotations

import threading
from typing import Any, Dict, Optional

from .judge import LLM_JUDGE_DIM_MAP, run_chat_judge, run_llm_judge, run_self_condition
from .judge_agent import run_agent_reply_judge
from .llm_client import call_model
from .metrics import compute_sample_metrics
from .metrics_agent import evaluate_agent_contract
from .prompt_affixes import apply_prompt_affixes

class CancelledError(Exception):
    pass


def prediction_format(prediction: Dict[str, Any]) -> str:
    """标注预测输出形态，便于把工具标记泄漏/空回答与正常文本回答分开统计。"""
    content = str((prediction or {}).get("content") or "")
    if "<｜" in content or "DSML" in content:
        return "dsml_tool_markup"
    if content.strip():
        return "text"
    if (prediction or {}).get("tool_calls"):
        return "tool_calls_only"
    return "empty"


def _evaluate_one(
    model_cfg: Dict[str, Any],
    judge_cfg: Optional[Dict[str, Any]],
    sample: Dict[str, Any],
    config: Dict[str, Any],
    timeout: float,
    cancel_event: threading.Event,
) -> Dict[str, Any]:
    if cancel_event.is_set():
        raise CancelledError()
    input_messages = sample["input_messages"]
    eff_messages = apply_prompt_affixes(input_messages, model_cfg)
    reply = call_model(
        model_cfg,
        input_messages,
        sample.get("request_tools", sample.get("tools") or []),
        timeout=timeout,
        cancel_event=cancel_event,
    )
    prediction = reply["message"]
    reference = sample.get("reference")
    channel = sample.get("channel") or "chat"
    selection = config.get("metric_selection") or {
        "bleu": True, "rouge": True, "tool": True, "llm": False,
    }
    meta = sample.get("meta") or {}
    user_text = next(
        (str(m.get("content") or "") for m in reversed(input_messages) if m.get("role") == "user"),
        "",
    )
    metrics = compute_sample_metrics(
        reference, prediction, channel,
        sample.get("tools") or [], gold=sample.get("gold") or {},
        selection=selection, meta=meta, user_text=user_text,
    )
    extra: Dict[str, Any] = {"prediction_format": prediction_format(prediction)}
    _, agent_detail = evaluate_agent_contract(reference, prediction, meta)
    if agent_detail:
        extra["agent_contract"] = agent_detail
    if model_cfg.get("prompt_prefix") or model_cfg.get("prompt_suffix"):
        extra["prompt_affix"] = {
            "prefix": str(model_cfg.get("prompt_prefix") or ""),
            "suffix": str(model_cfg.get("prompt_suffix") or ""),
            "applied": eff_messages != input_messages,
        }

    if cancel_event.is_set():
        raise CancelledError()

    # 文本类 LLM 打分的生效范围：
    # - judge_only_chat=True：仅 chat 样本；
    # - 默认（False）：chat 样本有文本即打分；工具样本仅当存在文本参考答案时打分（空文本/纯 tool_calls 跳过）
    ref_text = str((reference or {}).get("content") or "").strip()
    pred_text = str((prediction or {}).get("content") or "").strip()
    cfg_version = int(config.get("config_version") or 1)
    judge_only_chat = bool(config.get("judge_only_chat", False)) and cfg_version >= 2
    if judge_only_chat:
        allow_judge = channel != "tool"
    elif channel == "tool":
        allow_judge = bool(ref_text)
    else:
        allow_judge = bool(ref_text or pred_text)
    judge_max_tokens = config.get("judge_max_tokens", 800)
    judge_max_tokens = 800 if judge_max_tokens is None else int(judge_max_tokens)
    judge_ctx = config.get("judge_context_chars", 8000)
    judge_ctx = 8000 if judge_ctx is None else int(judge_ctx)
    judge_kwargs = {
        "max_tokens": None if judge_max_tokens <= 0 else judge_max_tokens,
        "context_chars": judge_ctx,
    }
    want_consistency = bool(selection.get("llm_consistency", selection.get("llm", False)))
    want_reasonableness = bool(selection.get("llm_reasonableness", selection.get("llm", False)))
    if (want_consistency or want_reasonableness) and allow_judge:
        if not judge_cfg:
            if want_consistency:
                metrics["LLMConsistency"] = None
            if want_reasonableness:
                metrics["LLMReasonableness"] = None
            extra["llm_chat_judge"] = {"error": "未选择 judge 模型"}
        else:
            scores, info = run_chat_judge(
                judge_cfg, sample["input_messages"], reference, prediction,
                timeout=timeout, **judge_kwargs,
            )
            if want_consistency:
                metrics["LLMConsistency"] = scores.get("LLMConsistency")
            if want_reasonableness:
                metrics["LLMReasonableness"] = scores.get("LLMReasonableness")
            extra["llm_chat_judge"] = info

    if selection.get("agent_judge") and agent_detail.get("expected_contract") and allow_judge:
        if not judge_cfg:
            metrics["AgentReplyReasonableness"] = None
            extra["agent_judge"] = {"error": "未选择 judge 模型"}
        else:
            score, info = run_agent_reply_judge(
                judge_cfg, sample["input_messages"], reference, prediction,
                timeout=timeout, **judge_kwargs,
            )
            metrics["AgentReplyReasonableness"] = score
            extra["agent_judge"] = info

    if config.get("enable_self_condition") and allow_judge:
        if not judge_cfg:
            extra["self_condition"] = {"error": "未选择 judge 模型"}
            metrics["SelfCondition"] = None
        else:
            score, info = run_self_condition(
                judge_cfg, reference, prediction, timeout=timeout, max_tokens=judge_kwargs["max_tokens"]
            )
            metrics["SelfCondition"] = score
            extra["self_condition"] = info

    judge_dims = [d for d in (config.get("llm_judge_dims") or []) if d in LLM_JUDGE_DIM_MAP]
    want_overall = bool(config.get("llm_judge_overall", True))
    # 开启 LLM 综合评分但既未勾选总分也未勾选维度时，默认输出全部五个维度，保证每个维度都有分数
    if config.get("enable_llm_judge") and not want_overall and not judge_dims:
        judge_dims = list(LLM_JUDGE_DIM_MAP.keys())
    if config.get("enable_llm_judge") and allow_judge and (want_overall or judge_dims):
        selected_keys = (["LLMJudge"] if want_overall else []) + [LLM_JUDGE_DIM_MAP[d] for d in judge_dims]
        if not judge_cfg:
            for key in selected_keys:
                metrics[key] = None
            extra["llm_judge"] = {"error": "未选择 judge 模型"}
        else:
            scores, info = run_llm_judge(
                judge_cfg, sample["input_messages"], reference, prediction,
                timeout=timeout, **judge_kwargs,
            )
            for key in selected_keys:
                metrics[key] = scores.get(key)
            extra["llm_judge"] = info

    usage = reply.get("usage") or {}
    return {
        "prediction": prediction,
        "metrics": metrics,
        "extra": extra,
        "latency_ms": float(reply.get("latency_ms") or 0),
        "prompt_tokens": int(usage.get("prompt_tokens") or 0),
        "completion_tokens": int(usage.get("completion_tokens") or 0),
        "total_tokens": int(usage.get("total_tokens") or 0),
        "error": "",
    }
