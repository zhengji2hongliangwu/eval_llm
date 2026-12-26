import { api } from "../api.js";
import { openCreateModal } from "./evaluation_create_modal.js";
import { openRenameModal } from "./evaluation_rename_modal.js";
import { buildRerunPrefill } from "./evaluation_form_prefill.js";
import { bindEvaluationOrdering } from "./evaluation_list_order.js";
import { scoringBriefHtml, bindScoringGuide } from "./scoring_guide.js";
import {
  icon, setHeader, escapeHtml, statusBadge, progressBar, fmtScore, formatDate,
  toast, confirmDialog, emptyHtml, loadingHtml,
} from "../ui.js";

let pollTimer = null;

export async function render(root, params = {}) {
  if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }

  setHeader({
    title: "评测任务",
    subtitle: "选择一个数据集与多个模型，一键发起评测并对比指标",
    actions: [
      { label: "刷新", icon: "refresh", onClick: () => loadList() },
      { label: "新建评测", icon: "plus", className: "primary", onClick: () => openCreateModal() },
    ],
  });

  root.innerHTML = `
    ${scoringBriefHtml()}
    <section class="card" id="eval-list-card">${loadingHtml()}</section>
  `;
  bindScoringGuide(root);

  async function loadList() {
    if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
    const card = root.querySelector("#eval-list-card");
    if (!card) return;
    let data;
    try {
      data = await api.get("/evaluations?limit=100");
    } catch (err) {
      card.innerHTML = `<div class="alert error">${icon("alert")}<div>${escapeHtml(err.message)}</div></div>`;
      return;
    }
    const items = data.items || [];
    if (!items.length) {
      card.innerHTML = emptyHtml("chart", "还没有评测任务", "导入数据集并配置模型后，创建第一个评测任务。",
        `<div class="flex" style="justify-content:center"><button class="btn primary" id="empty-create-eval">${icon("plus")}<span>新建评测</span></button><a class="btn" href="#/datasets">${icon("upload")}<span>先接入数据集</span></a></div>`);
      card.querySelector("#empty-create-eval")?.addEventListener("click", () => openCreateModal());
      return;
    }
    card.innerHTML = `<div class="table-wrap"><table class="data">
      <thead><tr><th class="drag-col"></th><th>任务</th><th>数据集</th><th>模型</th><th>状态 / 进度</th><th title="单样本全部适用核心指标同时通过的任务级严格口径">综合成绩</th><th>创建时间</th><th></th></tr></thead>
      <tbody>${items.map((ev) => {
        const progress = ev.progress || {};
        const active = ev.status === "running" || ev.status === "pending";
        const pct = ev.status === "completed" ? 100 : (progress.percent || 0);
        const leaders = ev.leaderboard || [];
        const leaderHtml = leaders.length
          ? leaders.slice(0, 2).map((l, i) => `<div class="cell-sub"><span class="score-chip ${i === 0 ? "good" : ""}">${fmtScore(l.overall_score)}</span> ${escapeHtml(l.name)}</div>`).join("")
          : `<span class="faint">—</span>`;
        return `<tr data-eval-row="${ev.id}" data-pinned="${ev.pinned ? "1" : "0"}" draggable="true" class="${ev.pinned ? "is-pinned" : ""}">
          <td class="drag-cell"><span class="drag-handle" title="拖动调整顺序（置顶任务与普通任务分别排序）">${icon("grip")}</span></td>
          <td>
            <div class="cell-title-row">
              <a class="cell-main" href="#/evaluations/${ev.id}">${escapeHtml(ev.name)}</a>
              ${ev.pinned ? `<span class="pin-badge">${icon("pin")}置顶</span>` : ""}
            </div>
            <div class="cell-sub">${active ? `处理中 ${progress.done || 0}/${progress.total || 0}` : formatDate(ev.created_at)}</div>
          </td>
          <td>${escapeHtml(ev.dataset_name || "—")}</td>
          <td><div class="chips">${(ev.model_names || []).map((n) => `<span class="chip">${escapeHtml(n)}</span>`).join("") || "—"}</div></td>
          <td style="min-width:160px">
            ${statusBadge(ev.status)}
            ${active ? `<div class="mt-8">${progressBar(pct)}<div class="cell-sub mt-8">${ev.status === "pending" ? "排队中…" : `${pct.toFixed(0)}% · ${escapeHtml(progress.current_model || "")}`}</div></div>` : ""}
            ${ev.status === "failed" && ev.error ? `<div class="cell-sub" title="${escapeHtml(ev.error)}" style="color:var(--danger)">${escapeHtml(ev.error.slice(0, 40))}</div>` : ""}
          </td>
          <td>${leaderHtml}</td>
          <td class="nowrap muted">${formatDate(ev.created_at)}</td>
          <td><div class="row-actions">
            <a class="btn sm" href="#/evaluations/${ev.id}">${icon("eye")}<span>详情</span></a>
            <button class="btn ghost sm ${ev.pinned ? "pin-btn-active" : ""}" data-pin="${ev.id}" title="${ev.pinned ? "取消置顶" : "置顶"}">${icon("pin")}</button>
            <button class="btn ghost sm" data-rename="${ev.id}" title="重命名">${icon("edit")}</button>
            ${active ? `<button class="btn sm danger" data-cancel="${ev.id}">${icon("stop")}<span>取消</span></button>` : `${ev.status === "cancelled" || ev.status === "failed" ? `<button class="btn sm" data-resume="${ev.id}">${icon("play")}<span>继续评测</span></button>` : ""}<button class="btn sm" data-rerun="${ev.id}">${icon("refresh")}<span>重新评测</span></button><button class="btn sm danger" data-delete="${ev.id}" data-name="${escapeHtml(ev.name)}">${icon("trash")}<span>删除</span></button>`}
          </div></td>
        </tr>`;
      }).join("")}</tbody>
    </table></div>`;

    card.querySelectorAll("[data-cancel]").forEach((btn) => btn.addEventListener("click", async () => {
      try {
        await api.post(`/evaluations/${btn.dataset.cancel}/cancel`);
        toast("已发送取消信号", "info");
        await loadList();
      } catch (err) {
        toast(err.message, "error");
      }
    }));
    card.querySelectorAll("[data-resume]").forEach((btn) => btn.addEventListener("click", async () => {
      btn.disabled = true;
      try {
        await api.post(`/evaluations/${btn.dataset.resume}/resume`);
        toast("已继续评测：跳过已完成样本，仅补跑剩余与失败样本", "success");
        await loadList();
      } catch (err) {
        toast(err.message, "error");
        btn.disabled = false;
      }
    }));
    card.querySelectorAll("[data-rename]").forEach((btn) => btn.addEventListener("click", () => {
      const ev = items.find((x) => x.id === Number(btn.dataset.rename));
      if (ev) openRenameModal(ev, loadList);
    }));
    card.querySelectorAll("[data-rerun]").forEach((btn) => btn.addEventListener("click", async () => {
      const original = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = `<span class="spinner"></span><span>加载中…</span>`;
      try {
        const detail = await api.get(`/evaluations/${btn.dataset.rerun}`);
        await openCreateModal(buildRerunPrefill(detail));
      } catch (err) {
        toast(err.message, "error");
      } finally {
        btn.disabled = false;
        btn.innerHTML = original;
      }
    }));
    card.querySelectorAll("[data-delete]").forEach((btn) => btn.addEventListener("click", async () => {
      const ok = await confirmDialog({
        title: "删除评测任务",
        message: `确定删除评测「${btn.dataset.name}」及其所有样本结果吗？`,
        confirmText: "删除",
      });
      if (!ok) return;
      try {
        await api.del(`/evaluations/${btn.dataset.delete}`);
        toast("评测任务已删除", "success");
        await loadList();
      } catch (err) {
        toast(err.message, "error");
      }
    }));

    bindEvaluationOrdering({ card, items, reload: loadList });

    if (items.some((ev) => ev.status === "pending" || ev.status === "running")) {
      pollTimer = setTimeout(loadList, 2000);
    }
  }


  await loadList();
  if (params?.query?.get?.("new") === "1") {
    setTimeout(() => openCreateModal(), 60);
  }
  return () => {
    if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; }
  };
}
