/* 评测详情：样本结果列表区块（支持运行中增量刷新，避免重绘打断筛选操作） */
import { icon, escapeHtml, emptyHtml } from "../ui.js";
import { sampleRowHtml } from "./evaluation_sample_row.js";

const METRIC_FILTER_OPS = [
  ["lt", "< 小于"], ["lte", "≤ 小于等于"], ["eq", "= 等于"], ["ne", "≠ 不等于"],
  ["gt", "> 大于"], ["gte", "≥ 大于等于"], ["isnull", "为空 / 缺失"], ["notnull", "不为空"],
];
const OP_SYMBOL = {
  lt: "<", lte: "≤", eq: "=", ne: "≠", gt: ">", gte: "≥", isnull: "为空", notnull: "不为空",
};

function metricFilterBarHtml(samples, st) {
  const options = samples.metric_filter_options || [];
  const active = st.metricFilters || [];
  if (!options.length && !active.length) return "";
  const optionMap = Object.fromEntries(options.map((o) => [o.key, o]));
  const labelOf = (key) => optionMap[key]?.label || key;
  const chips = active.map((f, idx) => {
    const val = f.op === "isnull" || f.op === "notnull" ? "" : ` ${f.value}`;
    return `<button class="btn sm" data-remove-mf="${idx}" title="点击移除">${escapeHtml(labelOf(f.metric))} ${OP_SYMBOL[f.op] || f.op}${escapeHtml(val)} ×</button>`;
  }).join("");
  return `<div class="metric-filter-bar" id="metric-filter-bar">
    <span class="muted" style="font-size:12px">指标得分筛选</span>
    <select class="select" id="mf-metric">
      ${options.map((o) => `<option value="${escapeHtml(o.key)}">${escapeHtml(o.label)}（${o.count}）</option>`).join("")}
    </select>
    <select class="select" id="mf-op">
      ${METRIC_FILTER_OPS.map(([op, label]) => `<option value="${op}">${escapeHtml(label)}</option>`).join("")}
    </select>
    <input class="input" id="mf-value" type="number" step="0.01" placeholder="分数阈值 0~1" />
    <button class="btn sm primary" id="mf-add">${icon("check")}<span>添加筛选</span></button>
    ${active.length ? `<button class="btn sm" id="mf-clear">清空指标筛选</button>` : ""}
    ${chips ? `<div class="chips" style="gap:6px">${chips}</div>` : ""}
  </div>`;
}

function isFiltered(st) {
  return Object.values(st.filters || {}).some(Boolean) || (st.metricFilters || []).length > 0;
}

function emptyListHtml(st, active) {
  const filtered = isFiltered(st);
  return emptyHtml("chart", active ? "样本评测中…" : (filtered ? "当前筛选条件下无样本" : "暂无样本结果"),
    active ? "随评测进行，结果会实时出现在这里。" : (filtered ? "可调整或清空指标 / 标签筛选条件后重试。" : "该任务没有产生样本记录。"));
}

export function samplesSectionHtml({ samples, models, channelsForFilter, st, active, totalPages }) {
  const items = samples.items || [];
  st.totalPages = totalPages;
  st.metricBarSig = JSON.stringify([(samples.metric_filter_options || []).map((o) => o.key), st.metricFilters || []]);
  return `
    <section class="card card-pad">
      <div class="card-head">
        <div>
          <h3 class="card-title">${icon("file")} 样本结果</h3>
          <div class="card-sub">点击任意样本展开输入、参考答案、模型输出与逐项指标</div>
        </div>
      </div>
      <div class="toolbar">
        ${models.length > 1 ? `<select class="select" id="filter-model">
          <option value="">全部模型</option>
          ${models.map((m) => `<option value="${escapeHtml(m.key)}" ${st.modelKey === m.key ? "selected" : ""}>${escapeHtml(m.name)}</option>`).join("")}
        </select>` : ""}
        ${channelsForFilter.length > 1 ? `<select class="select" id="filter-channel">
          <option value="">全部通道</option>
          ${channelsForFilter.map((ch) => `<option value="${ch}" ${st.channel === ch ? "selected" : ""}>${escapeHtml(ch)}</option>`).join("")}
        </select>` : ""}
        <select class="select" id="filter-size">
          ${[10, 20, 50].map((n) => `<option value="${n}" ${st.pageSize === n ? "selected" : ""}>每页 ${n} 条</option>`).join("")}
        </select>
        <div class="grow"></div>
        <span class="muted" id="samples-total-count" style="font-size:12px">共 ${samples.total || 0} 条</span>
      </div>
      <div id="mf-bar-slot">${metricFilterBarHtml(samples, st)}</div>
      <div id="samples-list">${items.length ? items.map((item) => sampleRowHtml(item, st)).join("") : emptyListHtml(st, active)}</div>
      <div class="pagination">
        <span id="samples-page-info">共 ${samples.total || 0} 条样本 · 第 ${st.page} / ${totalPages} 页</span>
        <div class="flex">
          <button class="btn sm" id="prev-page" ${st.page <= 1 ? "disabled" : ""}>${icon("arrowLeft")}<span>上一页</span></button>
          <button class="btn sm" id="next-page" ${st.page >= totalPages ? "disabled" : ""}><span>下一页</span>${icon("arrowRight")}</button>
        </div>
      </div>
    </section>`;
}

function bindMetricBar(root, st, loadAll) {
  const bar = root.querySelector("#metric-filter-bar");
  if (!bar) return;
  const addMetricFilter = () => {
    const metric = bar.querySelector("#mf-metric")?.value;
    const op = bar.querySelector("#mf-op")?.value || "lt";
    const raw = (bar.querySelector("#mf-value")?.value || "").trim();
    if (!metric) return;
    const isNullOp = op === "isnull" || op === "notnull";
    if (!isNullOp && (raw === "" || Number.isNaN(Number(raw)))) return;
    if (!Array.isArray(st.metricFilters)) st.metricFilters = [];
    st.metricFilters.push({ metric, op, value: isNullOp ? "" : String(Number(raw)) });
    st.page = 1;
    loadAll();
  };
  bar.querySelector("#mf-add")?.addEventListener("click", addMetricFilter);
  bar.querySelector("#mf-value")?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") { e.preventDefault(); addMetricFilter(); }
  });
  bar.querySelector("#mf-clear")?.addEventListener("click", () => {
    st.metricFilters = [];
    st.page = 1;
    loadAll();
  });
  bar.querySelectorAll("[data-remove-mf]").forEach((el) => {
    el.addEventListener("click", () => {
      st.metricFilters.splice(Number(el.dataset.removeMf), 1);
      st.page = 1;
      loadAll();
    });
  });
}

export function bindSampleSection(root, st, loadAll, totalPages) {
  root.querySelector("#filter-model")?.addEventListener("change", (e) => {
    st.modelKey = e.target.value; st.page = 1; loadAll();
  });
  root.querySelector("#filter-channel")?.addEventListener("change", (e) => {
    st.channel = e.target.value; st.page = 1; loadAll();
  });
  root.querySelector("#filter-size")?.addEventListener("change", (e) => {
    st.pageSize = Number(e.target.value); st.page = 1; loadAll();
  });
  root.querySelector("#prev-page")?.addEventListener("click", () => {
    if (st.page > 1) { st.page -= 1; loadAll(); }
  });
  root.querySelector("#next-page")?.addEventListener("click", () => {
    if (st.page < (st.totalPages || totalPages)) { st.page += 1; loadAll(); }
  });
  bindMetricBar(root, st, loadAll);
  const listBox = root.querySelector("#samples-list");
  if (listBox) {
    listBox.onclick = (e) => {
      const toggle = e.target.closest("[data-toggle-sample]");
      if (!toggle) return;
      const id = Number(toggle.dataset.toggleSample);
      if (st.expanded.has(id)) st.expanded.delete(id); else st.expanded.add(id);
      toggle.closest(".sample-row")?.classList.toggle("open");
    };
  }
}

export function updateSamplesPanel(root, { samples, st, active, totalPages, loadAll }) {
  st.totalPages = totalPages;
  const items = samples.items || [];
  const box = root.querySelector("#samples-list");
  if (box) {
    if (!items.length) {
      box.innerHTML = emptyListHtml(st, active);
    } else {
      const existing = new Map();
      box.querySelectorAll(".sample-row").forEach((el) => existing.set(Number(el.dataset.sampleRow), el));
      const nodes = items.map((item) => {
        const el = existing.get(item.id);
        if (el) { existing.delete(item.id); return el; }
        const tmp = document.createElement("div");
        tmp.innerHTML = sampleRowHtml(item, st);
        return tmp.firstElementChild;
      });
      box.querySelectorAll(":scope > :not(.sample-row)").forEach((el) => el.remove());
      existing.forEach((el) => el.remove());
      nodes.forEach((el, idx) => {
        if (box.children[idx] !== el) box.insertBefore(el, box.children[idx] || null);
      });
    }
  }
  const info = root.querySelector("#samples-page-info");
  if (info) info.textContent = `共 ${samples.total || 0} 条样本 · 第 ${st.page} / ${totalPages} 页`;
  const totalEl = root.querySelector("#samples-total-count");
  if (totalEl) totalEl.textContent = `共 ${samples.total || 0} 条`;
  const prev = root.querySelector("#prev-page");
  const next = root.querySelector("#next-page");
  if (prev) prev.disabled = st.page <= 1;
  if (next) next.disabled = st.page >= totalPages;
  const sig = JSON.stringify([(samples.metric_filter_options || []).map((o) => o.key), st.metricFilters || []]);
  if (sig !== st.metricBarSig) {
    const slot = root.querySelector("#mf-bar-slot");
    if (slot) slot.innerHTML = metricFilterBarHtml(samples, st);
    st.metricBarSig = sig;
    bindMetricBar(root, st, loadAll);
  }
}
