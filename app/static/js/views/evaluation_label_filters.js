/* 评测详情：标签指标筛选面板（渲染与事件绑定） */
import { icon, escapeHtml } from "../ui.js";

function optionHtml(value, label, selected) {
  return `<option value="${escapeHtml(value)}" ${selected ? "selected" : ""}>${escapeHtml(label)}</option>`;
}

export function labelFilterHtml(summary, filters) {
  const axes = summary?.label_options?.axes || [];
  if (!axes.length) {
    return `<section class="card card-pad mb-16">
      <div class="card-head"><div>
        <h3 class="card-title">${icon("chart")} 标签指标筛选</h3>
        <div class="card-sub">当前数据未包含标签 meta；重新导出带标签的 openai_eval 并导入后即可按路由、场景、泛化维度、工具等筛选指标。</div>
      </div></div>
    </section>`;
  }
  const active = Object.entries(filters || {}).filter(([, v]) => v);
  const axisLabel = (key) => axes.find((a) => a.key === key)?.label || key;
  const valueLabel = (key, value) => axes.find((a) => a.key === key)?.values?.find((x) => x.key === value)?.label || value;
  const selects = axes.map((axis) => `<label style="display:flex;flex-direction:column;gap:4px;font-size:12px;min-width:0">
    <span class="muted">${escapeHtml(axis.label)}</span>
    <select class="select" data-label-filter="${escapeHtml(axis.key)}">
      <option value="">全部</option>
      ${axis.values.map((v) => optionHtml(v.key, `${v.label}（${v.count}）`, filters[axis.key] === v.key)).join("")}
    </select>
  </label>`).join("");
  const chips = active.map(([key, value]) => `<span class="chip">${escapeHtml(axisLabel(key))}：${escapeHtml(valueLabel(key, value))}</span>`).join("");
  return `<section class="card card-pad mb-16">
    <div class="card-head">
      <div>
        <h3 class="card-title">${icon("chart")} 标签指标筛选</h3>
        <div class="card-sub">按数据类型/阶段、路由大类、产品场景、泛化维度、工具、语言等标签筛选后，下方模型成绩、指标分与样本列表同步更新</div>
      </div>
      <div class="flex">
        ${active.length ? '<button class="btn sm" id="clear-label-filters">清空标签筛选</button>' : ""}
      </div>
    </div>
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(185px,1fr));gap:10px 12px;margin-top:12px">${selects}</div>
    ${active.length ? `<div class="chips" style="margin-top:12px;gap:6px">${chips}</div>` : ""}
    <div class="card-sub" style="margin-top:10px">当前标签筛选样本：${summary.total_samples ?? 0} / ${summary.all_samples ?? 0} 个模型样本</div>
  </section>`;
}

export function bindLabelFilters(root, filters, { onClear, onChange }) {
  root.querySelector("#clear-label-filters")?.addEventListener("click", onClear);
  root.querySelectorAll("[data-label-filter]").forEach((select) => {
    select.addEventListener("change", () => {
      const axis = select.dataset.labelFilter;
      if (select.value) filters[axis] = select.value;
      else delete filters[axis];
      onChange();
    });
  });
}
