/* 评测详情页：状态提示、进度卡、汇总与标签签名等纯渲染片段 */
import { icon, escapeHtml, statusBadge, progressBar, emptyHtml } from "../ui.js";
import { buildLeaderboardHtml, buildModelDetailHtml } from "./evaluation_summary.js";
import { buildChartsHtml } from "./evaluation_charts.js";
import { scoringBriefHtml } from "./scoring_guide.js";

export function makeLabelSig(summary, filters) {
  const axes = summary?.label_options?.axes || [];
  return JSON.stringify([
    axes.map((a) => [a.key, (a.values || []).map((v) => v.key)]),
    Object.entries(filters || {}).filter(([, v]) => v),
  ]);
}

export function statusMessageHtml(data) {
  const canResume = data.status === "cancelled" || data.status === "failed";
  const hint = canResume ? " 可点击右上角「继续评测」从断点继续，已成功样本不会重跑。" : "";
  if (data.status === "failed") {
    return `<div class="alert error mb-16">${icon("alert")}<div>${escapeHtml(data.error || "评测失败")}${hint}</div></div>`;
  }
  if (data.status === "cancelled") {
    return `<div class="alert warn mb-16">${icon("info")}<div>${escapeHtml(data.error || "任务已取消，展示已完成的样本结果")}${hint}</div></div>`;
  }
  return "";
}

export function progressCardHtml(data) {
  if (data.status !== "pending" && data.status !== "running") return "";
  const progress = data.progress || {};
  return `
      <section class="card run-progress-card">
        <div class="run-progress-top">
          <div>
            <div class="flex">${statusBadge(data.status)}<strong>评测进行中</strong></div>
            <div class="card-sub">${data.status === "pending" ? "任务排队中，等待后台线程池调度…" : `正在评测：${escapeHtml(progress.current_model || "—")} · 第 ${progress.current_sample || 0} 条样本`}</div>
          </div>
          <div class="big-percent">${Number(progress.percent || 0).toFixed(1)}%</div>
        </div>
        ${progressBar(progress.percent || 0)}
        <div class="flex between mt-12 muted" style="font-size:12.5px">
          <span>已完成 ${progress.done || 0} / ${progress.total || 0} 个模型样本</span>
          <span>失败 ${progress.failed || 0} 条 · 进度与结果每 1.6 秒自动更新（不打断筛选操作）</span>
        </div>
      </section>`;
}

export function affixNoticeHtml(data) {
  const lines = (data.models_snapshot || []).map((m) => {
    const parts = [];
    if (m.prompt_prefix) parts.push(`前缀「<span class="mono" style="white-space:pre-wrap">${escapeHtml(m.prompt_prefix)}</span>」`);
    if (m.prompt_suffix) parts.push(`后缀「<span class="mono" style="white-space:pre-wrap">${escapeHtml(m.prompt_suffix)}</span>」`);
    return parts.length ? `<div><strong>${escapeHtml(m.name || m.model || "")}</strong>：${parts.join("，")}</div>` : "";
  }).filter(Boolean);
  if (!lines.length) return "";
  return `<div class="alert info mb-16">${icon("info")}<div>
    <div>评测时对最后一条 user 消息额外附加以下内容（样本详情中会标记「含评测附加」）：</div>
    ${lines.join("")}
  </div></div>`;
}

export function summaryHtml(models, summary, active, data) {
  const leaderboard = buildLeaderboardHtml(models, summary)
    || (!active ? `<div class="card">${emptyHtml("chart", "暂无指标汇总", "任务完成或产生样本后，这里会展示模型指标对比。")}</div>` : "");
  return `${scoringBriefHtml()}${leaderboard}${buildChartsHtml(models, data.swanlab_sync || {})}${buildModelDetailHtml(models)}`;
}
