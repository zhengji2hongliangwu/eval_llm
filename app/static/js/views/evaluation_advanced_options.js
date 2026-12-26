/* 评测高级设置字段：LLM 综合评分输出项/细则 + LLM 打分参数 + 多轮切分工具集策略（支持预填） */
const JUDGE_DIM_DEFS = [
  ["accuracy", "准确性"], ["relevance", "相关性"], ["completeness", "完整性"],
  ["clarity", "清晰度"], ["instruction", "指令遵循"],
];

export function llmJudgeConfigHtml(d = {}) {
  const dims = Array.isArray(d.llmJudgeDims) ? d.llmJudgeDims : [];
  const dimChecks = JUDGE_DIM_DEFS.map(([key, label]) =>
    `<label class="check-inline"><input type="checkbox" data-judge-dim="${key}" ${dims.includes(key) ? "checked" : ""} /> ${label}</label>`).join("");
  return `<div class="judge-config ${d.enableLlmJudge ? "" : "hide"}" id="judge-config">
          <div class="judge-config-head">LLM 综合评分输出项（至少保留一项）</div>
          <div class="judge-config-opts">
            <label class="check-inline"><input type="checkbox" id="ef-judge-overall" ${d.llmJudgeOverall !== false ? "checked" : ""} /> 综合总分（LLMJudge）</label>
            ${dimChecks}
          </div>
          <div class="hint">仅勾选项会输出 0-5 整数分（归一化到 0-1 计入指标），并展示评分理由</div>
          <details class="fold">
            <summary>查看 LLM 综合评分（LLMJudge）评分细则</summary>
            <div class="hint" style="margin-top:6px;line-height:1.7">
              五维细则：准确性 / 相关性 / 完整性 / 清晰度与连贯性 / 指令与格式遵循。<br>
              0-5 分档：5=五维优秀；4=轻微瑕疵；3=部分正确或明显不足；2=明显错误或答非所问；1=基本无关；0=完全错误/空白/拒答。<br>
              评分要求：不给小数、不因篇幅长加分、不因风格偏好扣分；先核对参考答案再综合打分。
            </div>
          </details>
        </div>`;
}

export function advancedOptionsHtml(d = {}) {
  const maxTok = d.judgeMaxTokens ?? 800;
  const ctxChars = d.judgeContextChars ?? 8000;
  const onlyChat = d.judgeOnlyChat === true;
  const policy = d.splitToolsPolicy || "auto";
  return `
        <div class="field full">
          <label>LLM 打分与多轮工具集高级设置</label>
          <div class="form-grid">
            <div class="field">
              <label>打分模型最大输出 Tokens</label>
              <input class="input" id="ef-judge-maxtok" type="number" min="0" max="32768" value="${maxTok}" />
              <div class="hint">0=使用打分模型自身 max_tokens</div>
            </div>
            <div class="field">
              <label>打分输入上下文截断字符数</label>
              <input class="input" id="ef-judge-ctx" type="number" min="0" max="200000" value="${ctxChars}" />
              <div class="hint">0=不截断</div>
            </div>
            <div class="field">
              <label>打分样本范围</label>
              <select class="select" id="ef-judge-scope">
                <option value="false" ${!onlyChat ? "selected" : ""}>全部样本（工具样本有文本参考时也打分，默认）</option>
                <option value="true" ${onlyChat ? "selected" : ""}>仅 chat 样本</option>
              </select>
            </div>
            <div class="field">
              <label>多轮切分工具集策略</label>
              <select class="select" id="ef-split-tools-policy">
                <option value="auto" ${policy === "auto" ? "selected" : ""}>auto（逐轮优先+自动回退）</option>
                <option value="inherit" ${policy === "inherit" ? "selected" : ""}>inherit（所有轮沿用顶层 tools）</option>
                <option value="empty" ${policy === "empty" ? "selected" : ""}>empty（非末轮无逐轮信息时不传工具）</option>
              </select>
              <div class="hint">缺少 tools_by_turn / gold.turns[].tools 时生效</div>
            </div>
          </div>
        </div>`;
}
