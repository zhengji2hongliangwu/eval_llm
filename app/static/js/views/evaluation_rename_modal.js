/* 评测任务重命名弹窗 */
import { api } from "../api.js";
import { icon, escapeHtml, toast, openModal } from "../ui.js";

export function openRenameModal(evaluation, onSaved = null) {
  openModal({
    title: "重命名评测任务",
    body: `
      <div class="alert error hide mb-16" id="er-error"></div>
      <div class="field">
        <label>任务名称 <span class="req">*</span></label>
        <input class="input" id="er-name" value="${escapeHtml(evaluation.name || "")}" placeholder="请输入任务名称" />
      </div>`,
    footer: `
      <button type="button" class="btn" data-modal-close>取消</button>
      <button type="button" class="btn primary" id="er-submit">${icon("check")}<span>保存</span></button>`,
    onMount(modal, close) {
      const input = modal.querySelector("#er-name");
      const errBox = modal.querySelector("#er-error");
      const showErr = (msg) => { errBox.textContent = msg; errBox.classList.remove("hide"); };
      setTimeout(() => { input.focus(); input.select(); }, 30);
      async function submit() {
        const name = input.value.trim();
        if (!name) { showErr("任务名称不能为空"); return; }
        const btn = modal.querySelector("#er-submit");
        const original = btn.innerHTML;
        btn.disabled = true;
        btn.innerHTML = `<span class="spinner"></span><span>保存中…</span>`;
        try {
          await api.put(`/evaluations/${evaluation.id}`, { name });
          toast("任务名称已更新", "success");
          close();
          if (onSaved) await onSaved(name);
        } catch (err) {
          showErr(err.message);
          btn.disabled = false;
          btn.innerHTML = original;
        }
      }
      modal.querySelector("#er-submit").addEventListener("click", submit);
      input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); submit(); } });
    },
  });
}
