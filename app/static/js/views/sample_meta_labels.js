/* 样本 meta 标签转可读 chips（评测详情与数据集预览共用） */
import { escapeHtml } from "../ui.js";

const STAGE_LABELS = { router: "仅路由模型", agent: "仅 Agent 后续", both: "双阶段" };

export function metaLabelChips(meta, limit = 12) {
  if (!meta || typeof meta !== "object") return [];
  const chips = [];
  if (meta.stage_type) chips.push(`阶段: ${STAGE_LABELS[meta.stage_type] || meta.stage_type}`);
  const routes = Array.isArray(meta.route_category)
    ? meta.route_category
    : (meta.route_category ? [meta.route_category] : []);
  routes.forEach((c) => chips.push(`路由: ${c}`));
  if (meta.source_intent) chips.push(`场景: ${meta.source_intent}`);
  if (meta.locale) chips.push(`语言: ${meta.locale}`);
  if (meta.multi_turn !== undefined) chips.push(meta.multi_turn ? "多轮" : "单轮");
  const dims = meta.dimensions && typeof meta.dimensions === "object" ? meta.dimensions : {};
  Object.entries(dims).forEach(([dim, item]) => {
    const value = item && typeof item === "object" ? (item.label || item.key) : item;
    if (value) chips.push(`${dim}: ${value}`);
  });
  (Array.isArray(meta.used_tools) ? meta.used_tools : []).forEach((t) => chips.push(`工具: ${t}`));
  (Array.isArray(meta.app_mention) ? meta.app_mention : []).forEach((a) => chips.push(`App: ${a}`));
  return chips.slice(0, limit);
}

export function metaChipsHtml(meta, limit = 12) {
  const chips = metaLabelChips(meta, limit);
  if (!chips.length) return "";
  return `<div class="flex wrap mt-8" style="gap:4px">${
    chips.map((c) => `<span class="chip" style="font-size:11px;padding:2px 6px">${escapeHtml(c)}</span>`).join("")
  }</div>`;
}
