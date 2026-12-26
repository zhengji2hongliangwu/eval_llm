import { api } from "../api.js";
import { openModelModal } from "./model_form_modal.js";
import {
  icon, setHeader, escapeHtml, toast, confirmDialog, emptyHtml,
  loadingHtml, formatDate,
} from "../ui.js";

let modelsCache = [];

export async function render(root) {
  setHeader({
    title: "模型配置",
    subtitle: "配置 OpenAI 兼容接口或演示模型，一键测试连通性",
    actions: [
      { label: "刷新", icon: "refresh", onClick: () => load() },
      { label: "新建模型", icon: "plus", className: "primary", onClick: () => openModelModal(null, load) },
    ],
  });
  root.innerHTML = loadingHtml();

  async function load() {
    try {
      modelsCache = await api.get("/models");
    } catch (err) {
      root.innerHTML = `<div class="alert error">${icon("alert")}<div>${escapeHtml(err.message)}</div></div>`;
      return;
    }
    draw();
  }

  function draw() {
    if (!modelsCache.length) {
      root.innerHTML = `<section class="card">${emptyHtml("model", "还没有模型配置", "添加一个 OpenAI 兼容模型（vLLM / SGLang / 云端 API），或使用内置演示模型体验流程。",
        `<button class="btn primary" id="empty-add-model">${icon("plus")}<span>新建模型</span></button>`)}</section>`;
      root.querySelector("#empty-add-model")?.addEventListener("click", () => openModelModal(null, load));
      return;
    }
    root.innerHTML = `
      <div class="grid-3">
        ${modelsCache.map((m) => {
          const isMock = m.provider === "mock";
          const statusBadge = m.test_status === "passed"
            ? `<span class="badge green"><span class="dot"></span>连接通过</span>`
            : m.test_status === "failed"
              ? `<span class="badge red"><span class="dot"></span>连接失败</span>`
              : `<span class="badge gray"><span class="dot"></span>未测试</span>`;
          return `<article class="card model-card">
            <div class="model-top">
              <div class="model-title">
                <span class="model-avatar ${isMock ? "mock" : ""}">${icon(isMock ? "spark" : "cpu")}</span>
                <div style="min-width:0">
                  <h3 title="${escapeHtml(m.name)}">${escapeHtml(m.name)}</h3>
                  <div class="cell-sub mono">${escapeHtml(m.model || "—")}</div>
                </div>
              </div>
              ${statusBadge}
            </div>
            <div class="model-meta">
              <div class="mrow"><span>接口类型</span><span>${isMock ? "演示模拟" : "OpenAI 兼容"}</span></div>
              ${!isMock ? `<div class="mrow"><span>Base URL</span><span class="mono" title="${escapeHtml(m.base_url)}">${escapeHtml(m.base_url || "—")}</span></div>` : ""}
              <div class="mrow"><span>API Key</span><span class="mono">${m.has_api_key ? escapeHtml(m.api_key_masked) : "未设置"}</span></div>
              <div class="mrow"><span>参数</span><span>temperature ${m.temperature ?? "—"} · max_tokens ${m.max_tokens ?? "—"}${Object.keys(m.params || {}).length ? ` · 其他 ${Object.keys(m.params || {}).length} 项` : ""}${m.prompt_prefix || m.prompt_suffix ? " · 含消息前后缀" : ""}</span></div>
              <div class="mrow"><span>最近测试</span><span>${m.tested_at ? formatDate(m.tested_at) : "—"}</span></div>
            </div>
            ${m.test_message ? `<div class="cell-sub" title="${escapeHtml(m.test_message)}" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${escapeHtml(m.test_message)}</div>` : ""}
            <div class="model-foot">
              <button class="btn sm" data-test="${m.id}">${icon("activity")}<span>测试连接</span></button>
              <div class="flex">
                <button class="btn ghost sm" data-edit="${m.id}">${icon("edit")}<span>编辑</span></button>
                <button class="btn ghost sm danger" data-delete="${m.id}" data-name="${escapeHtml(m.name)}">${icon("trash")}<span>删除</span></button>
              </div>
            </div>
          </article>`;
        }).join("")}
      </div>`;

    root.querySelectorAll("[data-edit]").forEach((btn) => btn.addEventListener("click", () => {
      const model = modelsCache.find((m) => m.id === Number(btn.dataset.edit));
      if (model) openModelModal(model, load);
    }));
    root.querySelectorAll("[data-delete]").forEach((btn) => btn.addEventListener("click", async () => {
      const ok = await confirmDialog({
        title: "删除模型配置",
        message: `确定删除「${btn.dataset.name}」吗？历史评测快照不受影响。`,
        confirmText: "删除",
      });
      if (!ok) return;
      try {
        await api.del(`/models/${btn.dataset.delete}`);
        toast("模型配置已删除", "success");
        await load();
      } catch (err) {
        toast(err.message, "error");
      }
    }));
    root.querySelectorAll("[data-test]").forEach((btn) => btn.addEventListener("click", async () => {
      const original = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = `<span class="spinner"></span><span>测试中…</span>`;
      try {
        const res = await api.post(`/models/${btn.dataset.test}/test`);
        toast(res.message, res.ok ? "success" : "error");
        await load();
      } catch (err) {
        toast(err.message, "error");
        btn.disabled = false;
        btn.innerHTML = original;
      }
    }));
  }


  await load();
  return () => {};
}
