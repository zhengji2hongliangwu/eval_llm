/* 综合成绩评分口径说明：列表页提示条与详情页弹窗 */
import { icon, openModal } from "../ui.js";

const RULE_ROWS = [
  ["路由模型（router）", "RouterCategoryAccuracy 与 RouterAppMentionAccuracy 同时为 1（类别与 App 提及同时正确）"],
  ["Agent 工具调用（tool）", "ToolCallUseAccuracy、ToolFormatAccuracy、ToolCategoryNameAccuracy、ToolParamValueAccuracy 中所有非空项均为 1"],
  ["Agent 任务规划与输出契约", "ToolCallUseAccuracy、AgentFormatAccuracy、AgentDoneAccuracy、AgentDisplayTtsConsistency 中所有非空项均为 1（纯文本样本仅前两项适用）"],
  ["其它 / 通用评测", "无上述任务级指标时回退：该样本可用核心指标的平均值（如纯文本、LLM Judge 等）"],
];

export function scoringBriefHtml() {
  return `<div class="alert info mb-16" data-scoring-brief>
    ${icon("info")}
    <div class="grow">
      <div><strong>综合成绩说明：</strong>综合成绩 = 单样本全部适用核心指标同时通过的样本占比（任务级严格口径，与阶段汇报一致）。</div>
      <div style="margin-top:3px">路由看类别与 App 提及；工具调用看调用必要性 / 格式 / 名称 / 参数；任务规划看格式、done、Display/TTS 一致性与无冗余工具调用。</div>
    </div>
    <button type="button" class="btn sm" data-scoring-guide>${icon("info")}<span>评分口径</span></button>
  </div>`;
}

function scoringGuideBodyHtml() {
  const rows = RULE_ROWS.map(([type, rule]) => `<tr><td>${type}</td><td>${rule}</td></tr>`).join("");
  return `
    <div class="card-sub mb-12" style="line-height:1.7">
      综合成绩（评测列表中的「综合成绩」、详情页中的「综合分」）用于衡量单个请求是否整体可用，与阶段汇报中的
      「指令识别综合准确率 / 工具调用联合准确率 / 单任务规划成功率」采用同一套计算方式。
    </div>
    <h4 style="margin:0 0 6px">一、综合成绩计算方式</h4>
    <p style="margin:0 0 8px;color:var(--text-2);line-height:1.7">
      对每条有效样本，先按下列适用核心指标判断是否通过：<strong>所有非空适用指标同时为 1 才计为通过（1），否则计为未通过（0）</strong>；
      综合成绩 = 通过样本数 / 有效样本数。
    </p>
    <div class="table-wrap mb-16"><table class="data">
      <thead><tr><th>评测类型</th><th>适用核心指标（非空项全部为 1 才通过）</th></tr></thead>
      <tbody>${rows}</tbody>
    </table></div>
    <h4 style="margin:0 0 6px">二、分项指标与分母说明</h4>
    <ul style="margin:0 0 10px;padding-left:20px;color:var(--text-2);line-height:1.8">
      <li>分项指标按各自的有效样本独立统计，分母可能不同。例如模型未调用工具时，ToolCallUseAccuracy 记 0，而格式 / 名称 / 参数指标不适用（不参与分母）。</li>
      <li>ToolParamValueAccuracy 在参考参数缺少 required 时跳过，不参与计算；用户话语未给出具体数字时，同方向同量级的数值差异视为合理。</li>
      <li>综合成绩只采用任务级核心指标；BLEU / ROUGE / ExactMatch / LLM Judge 等其它指标单独展示，不混入综合成绩。</li>
    </ul>
    <h4 style="margin:0 0 6px">三、筛选、通道与展示</h4>
    <ul style="margin:0 0 10px;padding-left:20px;color:var(--text-2);line-height:1.8">
      <li>按标签或指标条件筛选后，综合成绩基于筛选后的样本重新计算；详情页「通道拆分」中的综合分按该通道内样本同口径计算。</li>
      <li>页面按 1 位小数展示（四舍五入）；与精确值存在 0.1 个百分点差异时，以「通过数 / 有效样本数」的精确值为准。</li>
      <li>未产生有效指标或未完成的样本不计入综合成绩分母。</li>
    </ul>
    <div class="alert info" style="margin:0">
      ${icon("info")}
      <div>示例：某工具调用评测 2000 条样本中，1957 条适用核心指标全部通过，43 条未通过（未调用工具 18、工具名/组合不一致 21、参数不一致 4），综合成绩 = 1957 / 2000 = 97.85%，页面展示为 97.9%。</div>
    </div>`;
}

export function openScoringGuide() {
  openModal({
    title: "综合成绩评分口径说明",
    size: "lg",
    body: scoringGuideBodyHtml(),
  });
}

export function bindScoringGuide(container = document) {
  container.querySelectorAll("[data-scoring-guide]").forEach((btn) => {
    btn.onclick = (e) => {
      e.preventDefault();
      e.stopPropagation();
      openScoringGuide();
    };
  });
}
