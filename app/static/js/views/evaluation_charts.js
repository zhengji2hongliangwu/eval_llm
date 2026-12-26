/* 评测多模型可视化对比与 SwanLab 同步状态 */
import { escapeHtml, fmtScore, scoreClass, metricLabel } from "../ui.js";
import { KEY_METRICS } from "./evaluation_summary.js";

function syncHtml(sync) {
  const parts = [];
  if (sync && sync.ok) {
    if (sync.mode === "online" && sync.url) {
      parts.push('<span class="badge green"><span class="dot"></span>SwanLab 已同步</span>');
      parts.push(`<a class="btn sm" href="${escapeHtml(sync.url)}" target="_blank" rel="noreferrer">查看 SwanLab</a>`);
    } else if (sync.mode === "offline") {
      parts.push('<span class="badge amber">已存本地 SwanLab</span>');
      if (sync.local_path) {
        parts.push(`<span class="mono cell-sub" title="${escapeHtml(sync.local_path)}">${escapeHtml(sync.local_path)}</span>`);
      }
    }
  } else if (sync && sync.ok === false) {
    parts.push('<span class="badge red">SwanLab 同步失败</span>');
  } else {
    parts.push('<span class="badge gray">未同步 SwanLab</span>');
  }
  parts.push('<button class="btn sm" id="chart-swanlab-upload" type="button">上传 SwanLab</button>');
  return `<div class="swanlab-sync">${parts.join("")}</div>`;
}

const RADAR_COLORS = ["#6366f1", "#0ea5e9", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6", "#ec4899", "#14b8a6"];
const SHORT_LABELS = {
  ToolCallUseAccuracy: "工具调用", ToolFormatAccuracy: "工具格式",
  ToolCategoryNameAccuracy: "工具名称", ToolParamValueAccuracy: "工具参数",
  JSONFormatAccuracy: "JSON格式", JSONFieldAccuracy: "JSON字段", JSONValueAccuracy: "JSON值",
  JSONExactMatch: "JSON精确", RouterCategoryAccuracy: "路由类别", RouterCategoryF1: "路由F1",
  RouterAppMentionAccuracy: "App提及",
  LLMConsistency: "内容一致", LLMReasonableness: "回答合理", LLMJudge: "LLM综合",
  LLMJudgeAccuracy: "准确性", LLMJudgeRelevance: "相关性", LLMJudgeCompleteness: "完整性",
  LLMJudgeClarity: "清晰度", LLMJudgeInstruction: "指令遵循",
  "Rouge-L-F": "ROUGE-L", "BLEU-1": "BLEU-1", ExactMatch: "精确匹配", SelfCondition: "自我认知",
};
const LLM_DIM_METRICS = [
  "LLMJudgeAccuracy", "LLMJudgeRelevance", "LLMJudgeCompleteness",
  "LLMJudgeClarity", "LLMJudgeInstruction",
];

function radarHtml(models, metricKeys, title = "多模型指标雷达图") {
  const axes = metricKeys.filter((key) =>
    models.some((m) => m.metrics && m.metrics[key] !== null && m.metrics[key] !== undefined));
  if (axes.length < 3) return "";
  const cx = 160, cy = 150, radius = 92, n = axes.length;
  const angle = (i) => (-Math.PI / 2) + (i * 2 * Math.PI) / n;
  const point = (r, i) => [cx + r * Math.cos(angle(i)), cy + r * Math.sin(angle(i))];
  const grid = [0.25, 0.5, 0.75, 1].map((lv) =>
    `<polygon points="${axes.map((_, i) => point(radius * lv, i).map((v) => v.toFixed(1)).join(",")).join(" ")}" fill="none" stroke="var(--border)" stroke-width="1"/>`).join("");
  const spokes = axes.map((_, i) => {
    const [x, y] = point(radius, i);
    return `<line x1="${cx}" y1="${cy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" stroke="var(--border)" stroke-width="1"/>`;
  }).join("");
  const labels = axes.map((key, i) => {
    const [x, y] = point(radius + 20, i);
    const anchor = Math.abs(x - cx) < 8 ? "middle" : (x > cx ? "start" : "end");
    const text = SHORT_LABELS[key] || key;
    return `<text x="${x.toFixed(1)}" y="${(y + 3).toFixed(1)}" text-anchor="${anchor}" font-size="9.5" fill="var(--muted)">${escapeHtml(text)}</text>`;
  }).join("");
  const polygons = models.map((m, idx) => {
    const color = RADAR_COLORS[idx % RADAR_COLORS.length];
    const pts = axes.map((key, i) => {
      const raw = m.metrics?.[key];
      const val = raw === null || raw === undefined ? 0 : Math.max(0, Math.min(1, Number(raw) || 0));
      return point(radius * val, i).map((v) => v.toFixed(1)).join(",");
    }).join(" ");
    return `<polygon points="${pts}" fill="${color}" fill-opacity="0.14" stroke="${color}" stroke-width="2"/>`;
  }).join("");
  const legend = models.map((m, idx) =>
    `<span class="radar-legend-item"><i style="background:${RADAR_COLORS[idx % RADAR_COLORS.length]}"></i>${escapeHtml(m.name)}</span>`).join("");
  return `<div class="radar-wrap">
    <div class="chart-title" style="text-align:center">${escapeHtml(title)}</div>
    <svg viewBox="0 0 320 265" role="img" aria-label="${escapeHtml(title)}">${grid}${spokes}${polygons}${labels}</svg>
    <div class="radar-legend">${legend}</div>
  </div>`;
}

export function buildChartsHtml(models, sync = {}) {
  if (!models || !models.length) return "";
  const overallRows = models.map((m) => {
    const pct = Math.max(0, Math.min(100, Number(m.overall_score || 0) * 100));
    return `<div class="chart-row">
      <span class="chart-name" title="${escapeHtml(m.name)}">${escapeHtml(m.name)}</span>
      <div class="chart-track"><div class="chart-fill" style="width:${pct}%"></div></div>
      <span class="chart-val ${scoreClass(m.overall_score)}">${fmtScore(m.overall_score)}</span>
    </div>`;
  }).join("");
  const metricKeys = KEY_METRICS.filter((key) =>
    models.some((m) => m.metrics && m.metrics[key] !== null && m.metrics[key] !== undefined));
  const dimKeys = LLM_DIM_METRICS.filter((key) =>
    models.some((m) => m.metrics && m.metrics[key] !== null && m.metrics[key] !== undefined));
  const mainKeys = metricKeys.filter((key) => !LLM_DIM_METRICS.includes(key));
  const radars = [];
  const mainRadar = radarHtml(models, mainKeys, "综合指标雷达图");
  if (mainRadar) radars.push(mainRadar);
  const dimRadar = radarHtml(models, dimKeys, "LLM 综合评分五维雷达图");
  if (dimRadar) radars.push(dimRadar);
  const metricCards = metricKeys.map((key) => {
    const rows = models.map((m) => {
      const val = m.metrics?.[key];
      const pct = val === null || val === undefined ? 0 : Math.max(0, Math.min(100, Number(val) * 100));
      return `<div class="chart-row small">
        <span class="chart-name" title="${escapeHtml(m.name)}">${escapeHtml(m.name)}</span>
        <div class="chart-track"><div class="chart-fill alt" style="width:${pct}%"></div></div>
        <span class="chart-val">${fmtScore(val)}</span>
      </div>`;
    }).join("");
    return `<div class="chart-card">
      <div class="chart-title">${escapeHtml(metricLabel(key))}</div>${rows}
    </div>`;
  }).join("");
  const bars = `<div><div class="chart-title">综合分对比</div>${overallRows}</div>`;
  const top = radars.length
    ? `<div class="chart-top"><div class="chart-radars">${radars.map((r) => `<div class="chart-radar">${r}</div>`).join("")}</div>${bars}</div>`
    : bars;
  return `<section class="card card-pad mb-16">
    <div class="card-head">
      <div>
        <h3 class="card-title">多模型可视化对比</h3>
        <div class="card-sub">雷达图 / 条形图与同步到 SwanLab 的表格、雷达图数据一致</div>
      </div>
      ${syncHtml(sync)}
    </div>
    ${top}
    ${metricCards ? `<div class="chart-grid mt-16">${metricCards}</div>` : ""}
  </section>`;
}
