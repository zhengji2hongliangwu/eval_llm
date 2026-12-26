/* SwanLab 结果上传弹窗 */
import { api, state, loadMeta } from "../api.js";
import { icon, escapeHtml, toast, openModal } from "../ui.js";

export async function openSwanlabModal(presetRunId = null, onPushed = null) {
  let evaluations = [];
  let meta = state.meta || (await loadMeta().catch(() => null));
  try {
    const res = await api.get("/evaluations?limit=100");
    evaluations = (res.items || []).filter((ev) => ev.status !== "pending" && ev.status !== "running");
  } catch (err) {
    toast(err.message, "error");
    return;
  }
  if (!evaluations.length) {
    toast("暂无已完成评测任务，请先完成评测", "info");
    return;
  }
  const defaults = meta?.swanlab_defaults || {};
  const selectedId = Number(presetRunId) || evaluations[0].id;
  const options = evaluations.map((ev) => `<option value="${ev.id}" ${ev.id === selectedId ? "selected" : ""}>#${ev.id} · ${escapeHtml(ev.name)}（${escapeHtml(ev.status)}）</option>`).join("");
  const defaultExp = `${evaluations.find((ev) => ev.id === selectedId)?.name || "evaluation"}-#${selectedId}`;

  openModal({
    title: "上传结果到 SwanLab",
    size: "lg",
    body: `
      <div class="alert error hide mb-16" id="sw-error"></div>
      <div class="form-grid">
        <div class="field full">
          <label>评测任务 <span class="req">*</span></label>
          <select class="select" id="sw-eval">${options}</select>
          <div class="hint">只列出已完成/已取消的评测任务</div>
        </div>
        <div class="field">
          <label>实验名称</label>
          <input class="input" id="sw-exp" value="${escapeHtml(defaultExp)}" />
        </div>
        <div class="field">
          <label>项目名称</label>
          <input class="input" id="sw-project" value="${escapeHtml(defaults.project || "eval-studio")}" />
        </div>
        <div class="field">
          <label>工作空间（可选）</label>
          <input class="input" id="sw-workspace" value="${escapeHtml(defaults.workspace || "")}" placeholder="留空使用默认工作空间" />
        </div>
        <div class="field">
          <label>SwanLab Token（留空用默认）</label>
          <input class="input mono" id="sw-token" type="password" autocomplete="new-password"
            placeholder="${defaults.token_configured ? "服务端已配置默认 Token，可留空" : "请输入 API Key"}" />
        </div>
      </div>`,
    footer: `
      <button type="button" class="btn" data-modal-close>取消</button>
      <button type="button" class="btn primary" id="sw-submit">${icon("cloud")}<span>上传到 SwanLab</span></button>`,
    onMount(modal, close) {
      const errBox = modal.querySelector("#sw-error");
      const showErr = (msg) => { errBox.textContent = msg; errBox.classList.remove("hide"); };
      modal.querySelector("#sw-eval").addEventListener("change", (e) => {
        const ev = evaluations.find((x) => x.id === Number(e.target.value));
        if (ev) modal.querySelector("#sw-exp").value = `${ev.name}-#${ev.id}`;
      });
      modal.querySelector("#sw-submit").addEventListener("click", async (e) => {
        errBox.classList.add("hide");
        const runId = Number(modal.querySelector("#sw-eval").value || 0);
        const payload = {
          experiment_name: modal.querySelector("#sw-exp").value.trim(),
          project: modal.querySelector("#sw-project").value.trim(),
          workspace: modal.querySelector("#sw-workspace").value.trim(),
          mode: defaults.mode || "cloud",
        };
        const token = modal.querySelector("#sw-token").value.trim();
        if (token) payload.token = token;
        const btn = e.currentTarget;
        const original = btn.innerHTML;
        btn.disabled = true;
        btn.innerHTML = `<span class="spinner"></span><span>上传中…</span>`;
        try {
          const res = await api.post(`/evaluations/${runId}/swanlab`, payload);
          if (res.mode === "offline") {
            toast(res.message || `已保存到本地 SwanLab：${res.local_path || ""}`, "success", 8000);
          } else {
            toast(`已上传到 SwanLab（${res.metrics_count} 项指标）`, "success", 5000);
            if (res.url) window.open(res.url, "_blank");
          }
          close();
          if (onPushed) await onPushed(res);
        } catch (err) {
          showErr(err.message);
          btn.disabled = false;
          btn.innerHTML = original;
        }
      });
    },
  });
}
