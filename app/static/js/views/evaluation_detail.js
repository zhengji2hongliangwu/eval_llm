/* 评测详情页：编排加载、进度、汇总与样本区块（运行中增量刷新，避免打断筛选操作） */
import { api } from "../api.js";
import { icon, setHeader, escapeHtml, statusBadge, formatDate, toast, confirmDialog, loadingHtml } from "../ui.js";
import { samplesSectionHtml, bindSampleSection, updateSamplesPanel } from "./evaluation_samples.js";
import { labelFilterHtml, bindLabelFilters } from "./evaluation_label_filters.js";
import { openRenameModal } from "./evaluation_rename_modal.js";
import { buildRerunPrefill } from "./evaluation_form_prefill.js";
import { openCreateModal } from "./evaluation_create_modal.js";
import { openSwanlabModal } from "./swanlab_modal.js";
import { makeLabelSig, affixNoticeHtml, statusMessageHtml, progressCardHtml, summaryHtml } from "./evaluation_detail_parts.js";
import { bindScoringGuide } from "./scoring_guide.js";

let pollTimer = null;

export async function render(root, params = {}) {
  if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
  const runId = Number(params.id);
  const st = {
    modelKey: "", channel: "", page: 1, pageSize: 10, expanded: new Set(), lastData: null,
    filters: {}, metricFilters: [], shellSig: "", labelSig: "", headerSig: "", totalPages: 1,
  };

  function labelQuery(state) {
    const qs = new URLSearchParams();
    Object.entries(state.filters || {}).forEach(([key, value]) => {
      if (value) qs.set(key, value);
    });
    (state.metricFilters || []).forEach((f) => {
      const isNullOp = f.op === "isnull" || f.op === "notnull";
      qs.append("metric_filter", isNullOp ? `${f.metric}:${f.op}` : `${f.metric}:${f.op}:${f.value}`);
    });
    return qs;
  }

  function filterQuery(state, includePaging = false) {
    const qs = labelQuery(state);
    if (includePaging) {
      qs.set("page", String(state.page));
      qs.set("page_size", String(state.pageSize));
    }
    if (state.modelKey) qs.set("model_key", state.modelKey);
    if (state.channel) qs.set("channel", state.channel);
    return qs;
  }

  if (!runId) {
    setHeader({ title: "评测详情", subtitle: "" });
    root.innerHTML = `<div class="alert error">${icon("alert")}<div>无效的评测任务 ID</div></div>`;
    return () => {};
  }
  root.innerHTML = loadingHtml("加载评测详情…");

  async function loadAll() {
    if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
    let data;
    try {
      data = await api.get(`/evaluations/${runId}`);
    } catch (err) {
      root.innerHTML = `<div class="alert error">${icon("alert")}<div>${escapeHtml(err.message)}</div></div>`;
      return;
    }
    st.lastData = data;
    const labelQs = filterQuery(st, false);
    let summary = data.summary || {};
    try {
      const qs = labelQs.toString();
      summary = await api.get(`/evaluations/${runId}/metrics${qs ? `?${qs}` : ""}`);
      st.lastSummary = summary;
    } catch (err) {
      toast(`加载标签指标失败：${err.message}`, "error");
    }
    const qs = filterQuery(st, true);
    let samples = { total: 0, items: [] };
    try {
      samples = await api.get(`/evaluations/${runId}/samples?${qs.toString()}`);
    } catch (err) {
      toast(`加载样本失败：${err.message}`, "error");
    }
    draw(data, samples, summary);
    if (data.status === "pending" || data.status === "running") {
      pollTimer = setTimeout(loadAll, 1600);
    }
  }

  function exportHref(kind, format) {
    const qs = labelQuery(st).toString();
    return `/api/evaluations/${runId}/export?format=${format}&kind=${kind}${qs ? `&${qs}` : ""}`;
  }

  function headerActions(data) {
    const active = data.status === "pending" || data.status === "running";
    const filtered = Object.values(st.filters || {}).some(Boolean) || (st.metricFilters || []).length > 0;
    const prefix = filtered ? "导出筛选" : "导出";
    const actions = [
      { label: "返回列表", icon: "arrowLeft", href: "#/evaluations" },
      { label: `${prefix}样本 CSV`, icon: "download", href: exportHref("samples", "csv"), download: true },
      { label: `${prefix} JSONL`, icon: "download", href: exportHref("samples", "jsonl"), download: true },
      { label: `${prefix}汇总 CSV`, icon: "download", href: exportHref("summary", "csv"), download: true },
    ];
    if (active) actions.push({ label: "取消评测", icon: "stop", className: "danger", onClick: cancelRun });
    else {
      if (data.status === "cancelled" || data.status === "failed") {
        actions.push({ label: "继续评测", icon: "play", onClick: resumeRun });
      }
      actions.push({ label: "重新评测", icon: "refresh", onClick: rerunRun });
      actions.push({ label: "删除任务", icon: "trash", className: "danger", onClick: deleteRun });
    }
    actions.push({ label: "重命名", icon: "edit", onClick: renameRun });
    return actions;
  }

  async function renameRun() {
    if (!st.lastData) return;
    openRenameModal({ id: runId, name: st.lastData.name }, loadAll);
  }

  async function rerunRun() {
    if (!st.lastData) return;
    try {
      await openCreateModal(buildRerunPrefill(st.lastData));
    } catch (err) {
      toast(err.message, "error");
    }
  }

  async function resumeRun() {
    try {
      await api.post(`/evaluations/${runId}/resume`);
      toast("已继续评测：跳过已完成样本，仅补跑剩余与失败样本", "success");
      await loadAll();
    } catch (err) {
      toast(err.message, "error");
    }
  }

  async function cancelRun() {
    try {
      const res = await api.post(`/evaluations/${runId}/cancel`);
      toast(res.message || "已发送取消信号", "info");
      await loadAll();
    } catch (err) {
      toast(err.message, "error");
    }
  }

  async function deleteRun() {
    if (!st.lastData) return;
    const ok = await confirmDialog({
      title: "删除评测任务",
      message: `确定删除评测「${st.lastData.name}」及其全部样本结果吗？此操作不可恢复。`,
      confirmText: "删除",
    });
    if (!ok) return;
    try {
      await api.del(`/evaluations/${runId}`);
      toast("评测任务已删除", "success");
      location.hash = "#/evaluations";
    } catch (err) {
      toast(err.message, "error");
    }
  }

  const labelCallbacks = {
    onClear: () => {
      Object.keys(st.filters).forEach((key) => delete st.filters[key]);
      st.page = 1;
      loadAll();
    },
    onChange: () => {
      st.page = 1;
      loadAll();
    },
  };

  function draw(data, samples, summary) {
    const active = data.status === "pending" || data.status === "running";
    const models = summary.models || [];
    const allModels = data.summary?.models || models;
    const modelKeys = allModels.map((m) => m.key);
    if (st.modelKey && !modelKeys.includes(st.modelKey)) st.modelKey = "";
    if (st.channel && !allModels.some((m) => Object.keys(m.channels || {}).includes(st.channel))) st.channel = "";
    const channelsForFilter = [...new Set(allModels.flatMap((m) => Object.keys(m.channels || {})))];
    const totalPages = Math.max(1, Math.ceil((samples.total || 0) / st.pageSize));
    const filtered = Object.values(st.filters || {}).some(Boolean) || (st.metricFilters || []).length > 0;

    const headerSig = JSON.stringify([
      data.name, data.dataset_name, data.created_at, data.status, filtered,
      Object.entries(st.filters || {}).filter(([, v]) => v), st.metricFilters || [],
    ]);
    if (headerSig !== st.headerSig) {
      setHeader({
        title: data.name,
        subtitle: `${data.dataset_name || "数据集"} · 创建于 ${formatDate(data.created_at)}`,
        actions: headerActions(data),
      });
      st.headerSig = headerSig;
    }

    const shellSig = JSON.stringify([data.status, modelKeys]);
    if (!root.querySelector("#detail-shell") || shellSig !== st.shellSig) {
      const dsList = (data.datasets && data.datasets.length) ? data.datasets : (data.dataset ? [data.dataset] : []);
      const dsCount = dsList.length || (data.config?.dataset_ids?.length || 1);
      const dsSampleTotal = dsList.reduce((n, d) => n + Number(d.sample_count || 0), 0) || (summary.total_samples || 0);
      root.innerHTML = `
      <div id="detail-shell">
        <div class="detail-head">
          <div>
            <a class="breadcrumb" href="#/evaluations">${icon("arrowLeft")} 返回评测列表</a>
            <h2>${escapeHtml(data.name)}</h2>
            <div class="detail-meta">
              ${statusBadge(data.status)}
              <span>${icon("database")} ${escapeHtml(data.dataset_name || "—")}</span>
              <span>·</span>
              <span>创建 ${formatDate(data.created_at)}</span>
              ${data.started_at ? `<span>· 开始 ${formatDate(data.started_at)}</span>` : ""}
              ${data.finished_at ? `<span>· 结束 ${formatDate(data.finished_at)}</span>` : ""}
              <span>· 数据集样本 ${dsSampleTotal} 条（${dsCount} 个数据集）</span>
            </div>
          </div>
        </div>
        <div id="detail-top-slot">${affixNoticeHtml(data)}${statusMessageHtml(data)}${progressCardHtml(data)}</div>
        <div id="label-filter-slot">${labelFilterHtml(summary, st.filters)}</div>
        <div id="summary-slot">${summaryHtml(models, summary, active, data)}</div>
        <div id="samples-slot">${samplesSectionHtml({ samples, models, channelsForFilter, st, active, totalPages })}</div>
      </div>`;
      const summarySlot = root.querySelector("#summary-slot");
      if (summarySlot) {
        summarySlot.onclick = (e) => {
          if (e.target.closest("#chart-swanlab-upload")) openSwanlabModal(runId, loadAll);
        };
      }
      bindLabelFilters(root, st.filters, labelCallbacks);
      bindScoringGuide(summarySlot || root);
      bindSampleSection(root, st, loadAll, totalPages);
      st.shellSig = shellSig;
      st.labelSig = makeLabelSig(summary, st.filters);
      return;
    }

    // 运行中只更新动态区域，不整页重绘，保证筛选控件可正常操作
    const topSlot = root.querySelector("#detail-top-slot");
    if (topSlot) topSlot.innerHTML = `${affixNoticeHtml(data)}${statusMessageHtml(data)}${progressCardHtml(data)}`;
    const labelSig = makeLabelSig(summary, st.filters);
    if (labelSig !== st.labelSig) {
      const labelSlot = root.querySelector("#label-filter-slot");
      if (labelSlot) labelSlot.innerHTML = labelFilterHtml(summary, st.filters);
      bindLabelFilters(root, st.filters, labelCallbacks);
      st.labelSig = labelSig;
    }
    const summarySlot = root.querySelector("#summary-slot");
    if (summarySlot) {
      summarySlot.innerHTML = summaryHtml(models, summary, active, data);
      bindScoringGuide(summarySlot);
    }
    updateSamplesPanel(root, { samples, st, active, totalPages, loadAll });
  }

  await loadAll();
  return () => {
    if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
  };
}
