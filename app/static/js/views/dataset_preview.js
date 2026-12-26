/* 数据集预览弹窗：解析预览（检索/分页/可编辑）/ 原始数据（可编辑）/ 导出下载 */
import { api } from "../api.js";
import {
  icon, escapeHtml, channelBadge, openModal, loadingHtml, renderMessages, prettyJson, toast,
} from "../ui.js";
import { metaChipsHtml } from "./sample_meta_labels.js";

export async function showPreview(dataset, onUpdated = null) {
  let modalEl = null;
  let current = dataset;
  let samples = [];
  let indices = [];
  let query = "";
  let channel = "";
  let page = 1;
  let pageSize = 20;
  let total = 0;
  let totalAll = 0;
  let totalPages = 1;
  let rawText = "";
  let rawLoaded = false;
  let tab = "parsed";
  let editingIndex = -1;

  openModal({
    title: `预览 · ${dataset.name}`,
    size: "xl",
    body: `
      <div class="toolbar" style="margin-bottom:14px">
        <div class="tabs" id="pv-tabs">
          <button type="button" class="tab active" data-tab="parsed">解析预览</button>
          <button type="button" class="tab" data-tab="raw">原始数据</button>
        </div>
        <div class="grow"></div>
        <a class="btn sm" href="/api/datasets/${dataset.id}/download?kind=raw" download>${icon("download")}<span>下载原始文件</span></a>
        <a class="btn sm" href="/api/datasets/${dataset.id}/download?kind=samples" download>${icon("download")}<span>下载标准化 JSONL</span></a>
      </div>
      <div id="pv-content">${loadingHtml("加载样本预览…")}</div>`,
    footer: `<button type="button" class="btn" data-modal-close>关闭</button>`,
    onMount(modal) {
      modalEl = modal;
      modal.querySelectorAll("#pv-tabs .tab").forEach((btn) => {
        btn.addEventListener("click", () => {
          tab = btn.dataset.tab;
          modal.querySelectorAll("#pv-tabs .tab").forEach((b) => b.classList.toggle("active", b === btn));
          draw();
        });
      });
    },
  });

  function infoHtml() {
    const ch = Object.entries(current.channels || {}).map(([k, v]) => `${k}=${v}`).join("，") || "—";
    return `<div class="alert info mb-16">${icon("info")}<div>共 ${current.sample_count} 条样本；通道分布：${escapeHtml(ch)}</div></div>`;
  }

  async function loadSamples(retry = true) {
    const qs = new URLSearchParams({ limit: String(pageSize), page: String(page), q: query });
    if (channel) qs.set("channel", channel);
    const res = await api.get(`/datasets/${current.id}/preview?${qs.toString()}`);
    samples = res.samples || [];
    indices = res.indices || samples.map((_, i) => (page - 1) * pageSize + i);
    total = res.total ?? samples.length;
    totalAll = res.total_all ?? total;
    totalPages = res.total_pages ?? 1;
    if (res.dataset) current = res.dataset;
    if (page > totalPages && retry) {
      page = totalPages;
      return loadSamples(false);
    }
  }

  async function notifyUpdated() {
    if (onUpdated) await onUpdated();
  }

  async function saveSample(index, text) {
    let sample;
    try {
      sample = JSON.parse(text);
    } catch (err) {
      toast(`不是合法 JSON：${err.message}`, "error");
      return;
    }
    try {
      await api.put(`/datasets/${current.id}/samples/${index}`, { sample });
      toast("样本已保存", "success");
      editingIndex = -1;
      await loadSamples();
      await notifyUpdated();
      draw();
    } catch (err) {
      toast(err.message, "error");
    }
  }

  function sampleHtml(sample, fileIndex) {
    const editing = editingIndex === fileIndex;
    const chipsHtml = metaChipsHtml(sample.meta);
    return `<div class="preview-sample" data-sample="${fileIndex}">
      <div class="preview-head">
        <div class="flex"><strong>#${fileIndex + 1}</strong><span class="chip mono">${escapeHtml(sample.id || `sample-${fileIndex + 1}`)}</span></div>
        <div class="flex">
          ${channelBadge(sample.channel || "chat")}
          <span class="faint">${(sample.messages || []).length} 条消息</span>
          <button class="btn ghost sm" data-edit-sample="${fileIndex}">${icon(editing ? "x" : "edit")}<span>${editing ? "取消" : "编辑"}</span></button>
        </div>
      </div>
      ${chipsHtml}
      ${editing
        ? `<textarea class="textarea" style="min-height:220px" id="pv-sample-editor">${escapeHtml(prettyJson(sample))}</textarea>
           <div class="flex mt-8" style="justify-content:flex-end">
             <button class="btn primary sm" data-save-sample="${fileIndex}">${icon("check")}<span>保存样本</span></button>
           </div>`
        : `${renderMessages(sample.messages || [])}
           ${sample.meta && Object.keys(sample.meta).length ? `<details class="fold mt-8"><summary>样本标签 Meta（路由 / 场景 / 泛化维度 / 工具等）</summary><pre class="code-block">${escapeHtml(prettyJson(sample.meta))}</pre></details>` : ""}
           ${sample.gold && Object.keys(sample.gold).length ? `<details class="fold mt-8"><summary>样本金标 Gold</summary><pre class="code-block">${escapeHtml(prettyJson(sample.gold))}</pre></details>` : ""}
           ${sample.tools?.length ? `<details class="fold mt-8"><summary>工具定义（${sample.tools.length}）</summary><pre class="code-block">${escapeHtml(prettyJson(sample.tools))}</pre></details>` : ""}`}
    </div>`;
  }

  function searchBarHtml() {
    const channels = Object.keys(current.channels || {});
    return `<div class="toolbar" style="gap:8px;margin-bottom:10px">
      <input class="input" id="pv-search" style="flex:1;min-width:220px" placeholder="搜索样本内容 / ID / 标签（模糊匹配）" value="${escapeHtml(query)}" />
      <select class="select" id="pv-channel" style="width:auto;min-width:120px">
        <option value="">全部通道</option>
        ${channels.map((c) => `<option value="${escapeHtml(c)}" ${channel === c ? "selected" : ""}>${escapeHtml(c)}（${Number(current.channels?.[c] || 0)}）</option>`).join("")}
      </select>
      <select class="select" id="pv-page-size" style="width:auto;min-width:104px">
        ${[10, 20, 50].map((n) => `<option value="${n}" ${pageSize === n ? "selected" : ""}>每页 ${n} 条</option>`).join("")}
      </select>
      <button class="btn sm primary" id="pv-search-btn">${icon("search")}<span>检索</span></button>
      ${(query || channel) ? `<button class="btn sm" id="pv-reset">${icon("x")}<span>清空</span></button>` : ""}
    </div>
    <div class="flex between mb-12 muted" style="font-size:12.5px">
      <span>匹配 ${total} / 共 ${totalAll} 条 · 第 ${page} / ${totalPages} 页</span>
      <span>${editingIndex >= 0 ? "编辑中：修改 JSON 后点击「保存样本」" : "点击「编辑」可直接修改样本 JSON"}</span>
    </div>`;
  }

  function bindParsed() {
    const box = modalEl.querySelector("#pv-content");
    const searchInput = box.querySelector("#pv-search");
    const runSearch = async () => {
      query = (searchInput?.value || "").trim();
      channel = box.querySelector("#pv-channel")?.value || "";
      page = 1;
      editingIndex = -1;
      try {
        await loadSamples();
        draw();
      } catch (err) {
        toast(err.message, "error");
      }
    };
    box.querySelector("#pv-search-btn")?.addEventListener("click", runSearch);
    searchInput?.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); runSearch(); }
    });
    box.querySelector("#pv-channel")?.addEventListener("change", runSearch);
    box.querySelector("#pv-reset")?.addEventListener("click", async () => {
      query = "";
      channel = "";
      page = 1;
      editingIndex = -1;
      try {
        await loadSamples();
        draw();
      } catch (err) {
        toast(err.message, "error");
      }
    });
    box.querySelector("#pv-page-size")?.addEventListener("change", async (e) => {
      pageSize = Number(e.target.value) || 20;
      page = 1;
      try {
        await loadSamples();
        draw();
      } catch (err) {
        toast(err.message, "error");
      }
    });
    const turnPage = async (nextPage) => {
      if (nextPage < 1 || nextPage > totalPages || nextPage === page) return;
      page = nextPage;
      editingIndex = -1;
      try {
        await loadSamples();
        draw();
      } catch (err) {
        toast(err.message, "error");
      }
    };
    box.querySelector("#pv-prev")?.addEventListener("click", () => turnPage(page - 1));
    box.querySelector("#pv-next")?.addEventListener("click", () => turnPage(page + 1));
    box.querySelectorAll("[data-edit-sample]").forEach((btn) => btn.addEventListener("click", () => {
      const idx = Number(btn.dataset.editSample);
      editingIndex = editingIndex === idx ? -1 : idx;
      draw();
    }));
    box.querySelectorAll("[data-save-sample]").forEach((btn) => btn.addEventListener("click", () => {
      const idx = Number(btn.dataset.saveSample);
      const editor = box.querySelector("#pv-sample-editor");
      saveSample(idx, editor ? editor.value : "");
    }));
  }

  async function drawRaw() {
    const box = modalEl.querySelector("#pv-content");
    if (!box) return;
    if (!rawLoaded) {
      box.innerHTML = loadingHtml("加载原始数据…");
      try {
        const res = await api.get(`/datasets/${current.id}/raw`);
        rawText = res.content || "";
        rawLoaded = true;
        if (res.truncated) toast("原始文件较大，仅加载前 400000 个字符", "info");
      } catch (err) {
        box.innerHTML = `<div class="alert error">${icon("alert")}<div>${escapeHtml(err.message)}</div></div>`;
        return;
      }
    }
    box.innerHTML = `
      ${infoHtml()}
      <div class="field">
        <label>原始数据（可直接编辑，保存后自动重新解析为样本）</label>
        <textarea class="textarea" style="min-height:380px" id="pv-raw-editor" spellcheck="false">${escapeHtml(rawText)}</textarea>
      </div>
      <div class="flex mt-12" style="justify-content:space-between">
        <span class="hint">支持 JSONL / JSON / CSV / TXT / Markdown，保存前会校验格式</span>
        <button class="btn primary" id="pv-save-raw">${icon("check")}<span>保存修改</span></button>
      </div>`;
    box.querySelector("#pv-save-raw").addEventListener("click", async (e) => {
      const editor = box.querySelector("#pv-raw-editor");
      const btn = e.currentTarget;
      const original = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = `<span class="spinner"></span><span>保存中…</span>`;
      try {
        const updated = await api.put(`/datasets/${current.id}/raw`, { content: editor.value });
        if (updated) current = { ...current, ...updated };
        rawText = editor.value;
        rawLoaded = true;
        toast("原始数据已保存并重新解析", "success");
        await loadSamples();
        await notifyUpdated();
        draw();
      } catch (err) {
        toast(err.message, "error", 5000);
        btn.disabled = false;
        btn.innerHTML = original;
      }
    });
  }

  function draw() {
    const box = modalEl?.querySelector("#pv-content");
    if (!box) return;
    if (tab === "raw") { drawRaw(); return; }
    const emptyText = (query || channel) ? "（当前检索条件下无样本）" : "（暂无样本）";
    box.innerHTML = `
      ${infoHtml()}
      ${searchBarHtml()}
      ${samples.length ? samples.map((s, i) => sampleHtml(s, indices[i])).join("") : `<div class="muted">${emptyText}</div>`}
      <div class="pagination">
        <span>共 ${totalAll} 条样本 · 当前匹配 ${total} 条 · 第 ${page} / ${totalPages} 页</span>
        <div class="flex">
          <button class="btn sm" id="pv-prev" ${page <= 1 ? "disabled" : ""}>${icon("arrowLeft")}<span>上一页</span></button>
          <button class="btn sm" id="pv-next" ${page >= totalPages ? "disabled" : ""}><span>下一页</span>${icon("arrowRight")}</button>
        </div>
      </div>`;
    bindParsed();
  }

  try {
    await loadSamples();
    draw();
  } catch (err) {
    const box = modalEl?.querySelector("#pv-content");
    if (box) box.innerHTML = `<div class="alert error">${icon("alert")}<div>${escapeHtml(err.message)}</div></div>`;
  }
}
