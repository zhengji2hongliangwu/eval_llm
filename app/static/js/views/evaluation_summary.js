/* 评测详情：模型成绩对比与指标明细区块 */
import {
  icon, escapeHtml, progressBar, fmtScore, metricLabel, metricCard, channelBadge, scoreClass,
} from "../ui.js";

export const KEY_METRICS = [
  "ToolCallUseAccuracy", "ToolFormatAccuracy", "ToolCategoryNameAccuracy", "ToolParamValueAccuracy",
  "JSONFormatAccuracy", "JSONFieldAccuracy", "JSONValueAccuracy", "JSONExactMatch",
  "RouterCategoryAccuracy", "RouterCategoryF1", "RouterAppMentionAccuracy",
  "LLMConsistency", "LLMReasonableness",
  "Rouge-L-F", "BLEU-1", "ExactMatch", "SelfCondition", "LLMJudge",
  "LLMJudgeAccuracy", "LLMJudgeRelevance", "LLMJudgeCompleteness",
  "LLMJudgeClarity", "LLMJudgeInstruction",
];

export function buildLeaderboardHtml(models, summary) {
  if (!models.length) return "";
  const metricKeys = KEY_METRICS.filter((key) => models.some(
    (m) => m.metrics && m.metrics[key] !== undefined && m.metrics[key] !== null
  ));
  const bestByMetric = {};
  metricKeys.forEach((key) => {
    const vals = models
      .map((m) => ({ key: m.key, v: m.metrics?.[key] }))
      .filter((x) => x.v !== null && x.v !== undefined);
    if (vals.length) {
      bestByMetric[key] = vals.reduce((a, b) => (Number(b.v) > Number(a.v) ? b : a)).key;
    }
  });
  const bestOverall = (summary.leaderboard || [])[0]?.key;
  return `
    <div class="card card-pad mb-16">
      <div class="card-head">
        <div>
          <h3 class="card-title">${icon("chart")} 模型成绩对比</h3>
          <div class="card-sub">综合分 = 单样本全部适用核心指标同时通过的任务级严格口径（与汇报口径一致）；绿色高亮为该项最高分</div>
        </div>
      </div>
      <div class="table-wrap"><table class="data">
        <thead><tr>
          <th>模型</th>
          <th title="单样本全部适用核心指标同时通过的任务级严格口径">综合分</th>
          ${metricKeys.map((key) => `<th title="${escapeHtml(metricLabel(key))}">${escapeHtml(metricLabel(key))}</th>`).join("")}
          <th>耗时 / Tokens</th>
        </tr></thead>
        <tbody>${models.map((m) => `
          <tr>
            <td>
              <div class="cell-main">${escapeHtml(m.name)} ${m.key === bestOverall && models.length > 1 ? '<span class="badge green" style="margin-left:4px">最佳</span>' : ""}</div>
              <div class="cell-sub mono">${escapeHtml(m.model || m.provider || "")}</div>
            </td>
            <td>
              <strong style="font-size:16px">${fmtScore(m.overall_score)}</strong>
              <div class="mt-8" style="width:86px">${progressBar((m.overall_score || 0) * 100)}</div>
            </td>
            ${metricKeys.map((key) => {
              const val = m.metrics?.[key];
              const best = bestByMetric[key] === m.key && val !== null && val !== undefined && models.length > 1;
              return `<td><span class="score-chip ${scoreClass(val)}">${fmtScore(val)}</span>${best ? ' <span class="faint" style="font-size:11px">★</span>' : ""}</td>`;
            }).join("")}
            <td class="cell-sub">
              <div>延迟 ${m.latency_avg_ms !== null && m.latency_avg_ms !== undefined ? `${m.latency_avg_ms} ms` : "—"}</div>
              <div>Tokens ${m.tokens?.total_tokens || 0}</div>
            </td>
          </tr>`).join("")}</tbody>
      </table></div>
    </div>`;
}

export function buildModelDetailHtml(models) {
  return models.map((m) => {
    const metricEntries = Object.entries(m.metrics || {}).filter(([, v]) => v !== null && v !== undefined);
    const channels = Object.entries(m.channels || {});
    const channelHtml = channels.length > 1 ? `
      <div class="mt-16">
        <div class="card-title" style="font-size:13.5px;margin-bottom:8px">${icon("layers")} 通道拆分</div>
        <div class="grid-2">
          ${channels.map(([ch, info]) => {
            const chKeys = KEY_METRICS.filter((k) => info.metrics?.[k] !== undefined && info.metrics?.[k] !== null);
            return `<div class="metric-card">
              <div class="m-top"><span>${channelBadge(ch)} ${info.sample_count} 条</span><strong>${fmtScore(info.overall_score)}</strong></div>
              <div class="chips mt-12">${chKeys.map((k) => `<span class="score-chip ${scoreClass(info.metrics[k])}">${escapeHtml(metricLabel(k))} ${fmtScore(info.metrics[k])}</span>`).join("") || '<span class="faint">—</span>'}</div>
            </div>`;
          }).join("")}
        </div>
      </div>` : "";
    return `<section class="card card-pad mb-16">
      <div class="card-head">
        <div>
          <h3 class="card-title">${icon("cpu")} ${escapeHtml(m.name)}</h3>
          <div class="card-sub">${m.sample_count} 条样本 · 成功 ${m.completed} · 失败 ${m.failed} · 平均延迟 ${m.latency_avg_ms ?? "—"} ms · Tokens ${m.tokens?.total_tokens || 0}</div>
        </div>
        <div class="flex">
          ${channels.map(([ch, info]) => `<span class="chip">${escapeHtml(ch)} ${info.sample_count}</span>`).join("")}
          <span class="badge indigo">综合 ${fmtScore(m.overall_score)}</span>
        </div>
      </div>
      ${metricEntries.length
        ? `<div class="metric-grid">${metricEntries.map(([key, val]) => metricCard(key, val, m.metric_counts?.[key] ?? null)).join("")}</div>`
        : '<div class="muted">暂无指标数据</div>'}
      ${channelHtml}
    </section>`;
  }).join("");
}
