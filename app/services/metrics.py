"""指标门面：组合文本/工具指标并提供样本指标与汇总聚合。"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .dataset_normalize import message_tool_calls, strip_tool_blocks
from .metrics_text import (
    bleu_ngram,
    compute_text_metrics,
    tokenize,
)
from .metrics_agent import AGENT_DETERMINISTIC_METRICS, display_or_text, evaluate_agent_contract
from .metrics_json import JSON_METRICS, compute_json_metrics
from .metrics_tool import compute_tool_metrics


BLEU_METRICS = ["BLEU-1", "BLEU-2", "BLEU-3", "BLEU-4"]
ROUGE_METRICS = [
    "Rouge-1-P", "Rouge-1-R", "Rouge-1-F",
    "Rouge-2-P", "Rouge-2-R", "Rouge-2-F",
    "Rouge-L-P", "Rouge-L-R", "Rouge-L-F",
    "ExactMatch",
]
DEFAULT_METRIC_SELECTION = {"bleu": True, "rouge": True, "tool": True, "json": True, "agent": True, "llm": False}


def compute_sample_metrics(
    reference: Optional[Dict[str, Any]],
    prediction: Dict[str, Any],
    channel: str = "chat",
    tools: Optional[List[Any]] = None,
    gold: Optional[Dict[str, Any]] = None,
    selection: Optional[Dict[str, Any]] = None,
    meta: Optional[Dict[str, Any]] = None,
    user_text: str = "",
) -> Dict[str, Optional[float]]:
    sel = {**DEFAULT_METRIC_SELECTION, **(selection or {})}
    metrics: Dict[str, Optional[float]] = {}
    agent_metrics: Dict[str, Optional[float]] = {}
    agent_detail: Dict[str, Any] = {}
    if sel.get("agent", True):
        agent_metrics, agent_detail = evaluate_agent_contract(reference, prediction, meta)
    agent_kind = agent_detail.get("expected_contract")
    ref_content = strip_tool_blocks(str((reference or {}).get("content") or ""))
    pred_content = strip_tool_blocks(str((prediction or {}).get("content") or ""))
    if agent_kind:
        ref_content = display_or_text(reference)
        pred_content = display_or_text(prediction)
    wanted_text = (BLEU_METRICS if sel.get("bleu") else []) + (ROUGE_METRICS if sel.get("rouge") else [])
    if wanted_text:
        if reference is not None:
            text_metrics = compute_text_metrics(pred_content, ref_content)
            for name in wanted_text:
                metrics[name] = text_metrics.get(name)
        else:
            for name in wanted_text:
                metrics[name] = None

    if sel.get("tool"):
        expected_tools: Optional[List[str]] = None
        if isinstance(gold, dict):
            raw_expected = gold.get("expected_tools")
            if isinstance(raw_expected, list):
                expected_tools = [str(x) for x in raw_expected if x]
        ref_calls = message_tool_calls(reference or {})
        pred_calls = message_tool_calls(prediction or {})
        if channel == "tool" or tools or ref_calls or pred_calls or expected_tools is not None:
            tool_metrics = compute_tool_metrics(
                reference, prediction, tools=tools, expected_tools=expected_tools,
                user_text=user_text,
            )
            ref_names = {str((c.get("function") or {}).get("name") or "") for c in ref_calls}
            ref_names.discard("")
            if not ref_names and expected_tools:
                ref_names = set(expected_tools)
            schema_names = _tool_schema_names(tools)
            # 多轮切分时若该轮参考/金标期望的工具不在当前 tools Schema 中（如数据只保存了最后一轮 tools），
            # 依赖 Schema 的格式/名称/参数指标无法公平判定，置空跳过而非记 0
            if ref_names and not ref_names.issubset(schema_names):
                for name in ("ToolFormatAccuracy", "ToolCategoryNameAccuracy", "ToolParamValueAccuracy"):
                    if name in tool_metrics:
                        tool_metrics[name] = None
            metrics.update(tool_metrics)
    if sel.get("json") and agent_kind != "action_json":
        json_metrics = compute_json_metrics(
            reference, prediction, is_router=(channel == "router"), gold=gold,
        )
        metrics.update(json_metrics)
    if agent_metrics:
        metrics.update(agent_metrics)
    return metrics


def _tool_schema_names(tools: Optional[List[Any]]) -> set:
    names = set()
    for tool in tools or []:
        if not isinstance(tool, dict):
            continue
        fn = tool.get("function") if isinstance(tool.get("function"), dict) else {}
        name = str(fn.get("name") or tool.get("name") or "").strip()
        if name:
            names.add(name)
    return names


TEXT_METRICS = [
    "BLEU-1", "BLEU-2", "BLEU-3", "BLEU-4",
    "Rouge-1-F", "Rouge-2-F", "Rouge-L-F", "ExactMatch",
]
TOOL_METRICS = [
    "ToolCallUseAccuracy", "ToolFormatAccuracy",
    "ToolCategoryNameAccuracy", "ToolParamValueAccuracy",
]
LLM_CHAT_METRICS = ["LLMConsistency", "LLMReasonableness"]
LLM_JUDGE_DIM_METRICS = [
    "LLMJudgeAccuracy", "LLMJudgeRelevance", "LLMJudgeCompleteness",
    "LLMJudgeClarity", "LLMJudgeInstruction",
]
ALL_METRICS = [
    "BLEU-1", "BLEU-2", "BLEU-3", "BLEU-4",
    "Rouge-1-P", "Rouge-1-R", "Rouge-1-F",
    "Rouge-2-P", "Rouge-2-R", "Rouge-2-F",
    "Rouge-L-P", "Rouge-L-R", "Rouge-L-F",
    "ExactMatch",
    "ToolCallUseAccuracy", "ToolFormatAccuracy",
    "ToolCategoryNameAccuracy", "ToolParamValueAccuracy",
    *JSON_METRICS,
    *AGENT_DETERMINISTIC_METRICS, "AgentReplyReasonableness",
    "LLMConsistency", "LLMReasonableness",
    "SelfCondition", "LLMJudge", *LLM_JUDGE_DIM_METRICS,
]
METRIC_LABELS = {
    "BLEU-1": "BLEU-1",
    "BLEU-2": "BLEU-2",
    "BLEU-3": "BLEU-3",
    "BLEU-4": "BLEU-4",
    "Rouge-1-P": "ROUGE-1 精确率",
    "Rouge-1-R": "ROUGE-1 召回率",
    "Rouge-1-F": "ROUGE-1 F1",
    "Rouge-2-P": "ROUGE-2 精确率",
    "Rouge-2-R": "ROUGE-2 召回率",
    "Rouge-2-F": "ROUGE-2 F1",
    "Rouge-L-P": "ROUGE-L 精确率",
    "Rouge-L-R": "ROUGE-L 召回率",
    "Rouge-L-F": "ROUGE-L F1",
    "ExactMatch": "完全匹配",
    "ToolCallUseAccuracy": "工具调用判断",
    "ToolFormatAccuracy": "工具格式准确",
    "ToolCategoryNameAccuracy": "工具名称准确",
    "ToolParamValueAccuracy": "工具参数准确",
    "JSONFormatAccuracy": "JSON 格式准确",
    "JSONFieldAccuracy": "JSON 字段准确",
    "JSONValueAccuracy": "JSON 值准确",
    "JSONExactMatch": "JSON 完全匹配",
    "RouterCategoryAccuracy": "路由类别准确",
    "RouterCategoryF1": "路由类别 F1",
    "RouterAppMentionAccuracy": "路由 App 提及准确",
    "AgentFormatAccuracy": "Agent 输出格式准确",
    "AgentDoneAccuracy": "Agent done 判断准确",
    "AgentDisplayTtsConsistency": "Agent display/tts 一致性",
    "AgentReplyReasonableness": "Agent 回复合理性",
    "LLMConsistency": "LLM 内容一致性",
    "LLMReasonableness": "LLM 回答合理性",
    "SelfCondition": "自我认知一致性",
    "LLMJudge": "LLM 综合评分",
    "LLMJudgeAccuracy": "LLM 准确性",
    "LLMJudgeRelevance": "LLM 相关性",
    "LLMJudgeCompleteness": "LLM 完整性",
    "LLMJudgeClarity": "LLM 清晰度",
    "LLMJudgeInstruction": "LLM 指令遵循",
}


def aggregate_metrics(metric_dicts: List[Dict[str, Any]]) -> Dict[str, Any]:
    """对多条样本的指标求均值，忽略 None / 非数值。"""
    sums: Dict[str, float] = {}
    counts: Dict[str, int] = {}
    for metrics in metric_dicts:
        for key, value in (metrics or {}).items():
            if value is None or isinstance(value, bool):
                continue
            try:
                num = float(value)
            except (TypeError, ValueError):
                continue
            sums[key] = sums.get(key, 0.0) + num
            counts[key] = counts.get(key, 0) + 1
    means = {key: round(sums[key] / counts[key], 4) for key in sums if counts.get(key)}
    ordered = {key: means[key] for key in ALL_METRICS if key in means}
    for key in means:
        if key not in ordered:
            ordered[key] = means[key]
    return {"metrics": ordered, "metric_counts": counts}
