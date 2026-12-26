/* 评测表单预填：新建默认值 / 从已有评测详情生成"重新评测"配置 */

export const LLM_JUDGE_DIM_KEYS = ["accuracy", "relevance", "completeness", "clarity", "instruction"];

export function buildPrefillDefaults(prefill, datasets, models) {
  const p = prefill || {};
  const datasetIds = (p.datasetIds || []).filter((id) => datasets.some((d) => d.id === id));
  const modelIds = (p.modelIds || []).filter((id) => models.some((m) => m.id === id));
  const judgeExists = models.some((m) => m.id === p.judgeModelId);
  const judgeModelId = p.judgeModelId === undefined
    ? (models.length ? (models[1] || models[0]).id : "")
    : (judgeExists ? p.judgeModelId : "");
  return {
    title: p.isRerun ? "重新评测" : "新建评测任务",
    name: p.name ?? "",
    datasetIds: datasetIds.length ? datasetIds : datasets.slice(0, 1).map((d) => d.id),
    modelIds: modelIds.length ? modelIds : models.slice(0, 1).map((m) => m.id),
    judgeModelId,
    maxSamples: p.maxSamples ?? 0,
    cutmode: p.cutmode || "assistant",
    keepmode: p.keepmode || "all",
    concurrency: p.concurrency ?? 4,
    timeout: p.timeout ?? 60,
    useBleu: p.useBleu ?? false,
    useRouge: p.useRouge ?? false,
    useToolMetrics: p.useToolMetrics ?? true,
    useJsonMetrics: p.useJsonMetrics ?? true,
    useAgentMetrics: p.useAgentMetrics ?? true,
    useAgentJudge: p.useAgentJudge ?? false,
    useLlmConsistency: p.useLlmConsistency ?? false,
    useLlmReasonableness: p.useLlmReasonableness ?? false,
    enableSelfCondition: p.enableSelfCondition ?? false,
    enableLlmJudge: p.enableLlmJudge ?? true,
    llmJudgeOverall: p.llmJudgeOverall ?? true,
    llmJudgeDims: p.llmJudgeDims ?? LLM_JUDGE_DIM_KEYS,
    judgeMaxTokens: p.judgeMaxTokens ?? 800,
    judgeContextChars: p.judgeContextChars ?? 8000,
    judgeOnlyChat: p.judgeOnlyChat ?? false,
    splitToolsPolicy: p.splitToolsPolicy || "auto",
  };
}

export function buildRerunPrefill(detail) {
  const cfg = detail.config || {};
  const metric = cfg.metric_selection || { bleu: true, rouge: true, tool: true, llm: false };
  const datasetIds = (cfg.dataset_ids && cfg.dataset_ids.length ? cfg.dataset_ids : [detail.dataset_id])
    .map(Number).filter(Boolean);
  const modelIds = (detail.models_snapshot || []).map((m) => Number(m.model_id)).filter(Boolean);
  const judge = detail.judge_snapshot || null;
  const isNewConfig = Number(cfg.config_version || 0) >= 2;
  return {
    isRerun: true,
    name: detail.name || "",
    datasetIds,
    modelIds,
    judgeModelId: judge && judge.model_id ? Number(judge.model_id) : 0,
    maxSamples: cfg.max_samples ?? 0,
    cutmode: cfg.cutmode || "assistant",
    keepmode: cfg.keepmode || "all",
    concurrency: cfg.concurrency ?? 4,
    timeout: cfg.timeout ?? 60,
    useBleu: Boolean(metric.bleu),
    useRouge: Boolean(metric.rouge),
    useToolMetrics: metric.tool !== false,
    useJsonMetrics: metric.json !== false,
    useAgentMetrics: metric.agent !== false,
    useAgentJudge: Boolean(metric.agent_judge),
    useLlmConsistency: Boolean(metric.llm_consistency ?? metric.llm),
    useLlmReasonableness: Boolean(metric.llm_reasonableness ?? metric.llm),
    enableSelfCondition: Boolean(cfg.enable_self_condition),
    enableLlmJudge: Boolean(cfg.enable_llm_judge),
    llmJudgeOverall: cfg.llm_judge_overall !== false,
    llmJudgeDims: Array.isArray(cfg.llm_judge_dims) && cfg.llm_judge_dims.length
      ? cfg.llm_judge_dims.map(String) : LLM_JUDGE_DIM_KEYS,
    judgeMaxTokens: cfg.judge_max_tokens ?? 800,
    judgeContextChars: cfg.judge_context_chars ?? 8000,
    judgeOnlyChat: isNewConfig ? Boolean(cfg.judge_only_chat) : false,
    splitToolsPolicy: cfg.split_tools_policy || "auto",
  };
}
