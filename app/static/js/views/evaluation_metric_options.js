/* 评测指标选择卡片（BLEU / ROUGE / 工具 / LLM 语义两维度分别可选） */
export function metricOptionsHtml(d = {}) {
  const card = (key, title, desc, checked) => `<label class="check-card metric-check ${checked ? "selected" : ""}" id="card-${key}">
      <input type="checkbox" id="ef-${key}" ${checked ? "checked" : ""} />
      <div><strong>${title}</strong><span>${desc}</span></div>
    </label>`;
  return `<div class="grid-2">
    ${card("bleu", "BLEU", "BLEU-1 ~ BLEU-4 文本 n-gram 精确度（默认不选）", Boolean(d.useBleu))}
    ${card("rouge", "ROUGE", "ROUGE-1/2/L 精确率、召回率、F1 与 ExactMatch（默认不选）", Boolean(d.useRouge))}
    ${card("tool", "工具调用指标", "工具调用判断 / 格式 / 名称 / 参数值四项准确率", d.useToolMetrics !== false)}
    ${card("json", "JSON 结构化输出校验（默认）", "按参考 JSON 校验格式 / 字段 / 值 / 完全匹配；路由数据额外给出类别与 App 提及指标", d.useJsonMetrics !== false)}
    ${card("agent", "Agent 输出契约指标（默认）", "动作类 JSON 字段/类型、done 判断、display 与 tts 一致性；纯文本类校验纯文本契约", d.useAgentMetrics !== false)}
    ${card("agent-judge", "Agent 回复合理性（AgentReplyReasonableness）", "打分模型评估回复是否合理（不要求与参考措辞一致），需 Judge 模型（0-1）", Boolean(d.useAgentJudge))}
    ${card("llm-consistency", "LLM 内容一致性（LLMConsistency）", "打分模型评估回答与参考答案核心事实/结论是否一致（0-1）", Boolean(d.useLlmConsistency))}
    ${card("llm-reasonableness", "LLM 回答合理性（LLMReasonableness）", "打分模型评估相关性/连贯性/完整性/指令遵循（0-1）", Boolean(d.useLlmReasonableness))}
  </div>`;
}
