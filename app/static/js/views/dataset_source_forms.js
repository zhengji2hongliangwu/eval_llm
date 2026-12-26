/* 数据集接入表单：上传 / 本地路径（云存储见 dataset_cloud_form.js） */
import { api } from "../api.js";
import { icon, escapeHtml, formatBytes, toast } from "../ui.js";
import { cloudPanelHtml, bindCloudForm } from "./dataset_cloud_form.js";

export function sourcePanelHtml(meta) {
  const roots = (meta.local_file_roots || []).join("\n");
  const firstRoot = (meta.local_file_roots || ["/app/data/local"])[0];
  return `
    <section class="card card-pad">
      <div class="card-head">
        <div>
          <h3 class="card-title">${icon("upload")} 接入数据集</h3>
          <div class="card-sub">支持格式：JSONL（messages / prompt+reference）、JSON、CSV、TXT / Markdown；自动识别工具调用通道</div>
        </div>
        <div class="tabs" id="source-tabs">
          <button class="tab active" data-tab="upload">上传文件</button>
          <button class="tab" data-tab="local">本地路径</button>
          <button class="tab" data-tab="cloud">云存储 / URL</button>
        </div>
      </div>

      <div class="source-pane" data-pane="upload">
        <div class="dropzone" id="dropzone">
          <input type="file" id="file-input" class="hide" accept=".jsonl,.json,.csv,.txt,.md,.markdown,.ndjson" />
          <div class="dz-icon">${icon("upload")}</div>
          <strong id="dz-title">点击选择文件，或拖拽到此处</strong>
          <span id="dz-desc">支持 JSONL / JSON / CSV / TXT / Markdown，单个文件最大 ${meta.max_upload_mb}MB</span>
        </div>
        <div class="form-grid mt-16">
          <div class="field">
            <label>数据集名称</label>
            <input class="input" id="upload-name" placeholder="留空则使用文件名" />
          </div>
          <div class="field">
            <label>通道类型</label>
            <select class="select" id="upload-channel">
              <option value="">自动识别</option>
              <option value="chat">chat</option>
              <option value="tool">tool</option>
              <option value="self_condition">self_condition</option>
            </select>
            <div class="hint">含 tool_calls 的样本会自动标记为 tool 通道</div>
          </div>
        </div>
        <div class="flex mt-16" style="justify-content:flex-end">
          <button class="btn primary" id="upload-submit">${icon("upload")}<span>上传并解析</span></button>
        </div>
      </div>

      <div class="source-pane hide" data-pane="local">
        <div class="form-grid">
          <div class="field full">
            <label>服务器/容器内文件路径 <span class="req">*</span></label>
            <input class="input mono" id="local-path" placeholder="${escapeHtml(firstRoot)}/my_dataset.jsonl" />
            <div class="hint">出于安全考虑，仅允许读取以下根目录内的文件：<br><code>${escapeHtml(roots)}</code></div>
          </div>
          <div class="field">
            <label>数据集名称</label>
            <input class="input" id="local-name" placeholder="留空则使用文件名" />
          </div>
          <div class="field">
            <label>通道类型</label>
            <select class="select" id="local-channel">
              <option value="">自动识别</option>
              <option value="chat">chat</option>
              <option value="tool">tool</option>
              <option value="self_condition">self_condition</option>
            </select>
          </div>
        </div>
        <div class="flex mt-16" style="justify-content:flex-end">
          <button class="btn primary" id="local-submit">${icon("folder")}<span>读取并解析</span></button>
        </div>
      </div>

      ${cloudPanelHtml(meta)}
    </section>`;
}

export function bindSourceForms(root, meta, onImported) {
  const cloud = meta.cloud_defaults || {};
  const panes = [...root.querySelectorAll(".source-pane")];
  const tabs = [...root.querySelectorAll("#source-tabs .tab")];
  function switchTab(tab) {
    tabs.forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
    panes.forEach((p) => p.classList.toggle("hide", p.dataset.pane !== tab));
  }
  tabs.forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.tab)));

  let selectedFile = null;
  const dropzone = root.querySelector("#dropzone");
  const fileInput = root.querySelector("#file-input");
  const dzTitle = root.querySelector("#dz-title");
  const dzDesc = root.querySelector("#dz-desc");
  function pickFile(file) {
    selectedFile = file || null;
    if (selectedFile) {
      dropzone.classList.add("has-file");
      dzTitle.textContent = selectedFile.name;
      dzDesc.textContent = `${formatBytes(selectedFile.size)} · 点击可重新选择`;
      const nameInput = root.querySelector("#upload-name");
      if (!nameInput.value) nameInput.placeholder = selectedFile.name.replace(/\.[^.]+$/, "");
    } else {
      dropzone.classList.remove("has-file");
      dzTitle.textContent = "点击选择文件，或拖拽到此处";
      dzDesc.textContent = `支持 JSONL / JSON / CSV / TXT / Markdown，单个文件最大 ${meta.max_upload_mb}MB`;
    }
  }
  dropzone.addEventListener("click", () => fileInput.click());
  fileInput.addEventListener("change", () => pickFile(fileInput.files[0]));
  ["dragenter", "dragover"].forEach((ev) => dropzone.addEventListener(ev, (e) => {
    e.preventDefault();
    dropzone.classList.add("drag-over");
  }));
  ["dragleave", "drop"].forEach((ev) => dropzone.addEventListener(ev, (e) => {
    e.preventDefault();
    dropzone.classList.remove("drag-over");
  }));
  dropzone.addEventListener("drop", (e) => pickFile(e.dataTransfer.files[0]));

  const withLoading = async (btn, fn) => {
    const original = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner"></span><span>处理中…</span>`;
    try {
      await fn();
    } catch (err) {
      toast(err.message, "error");
    } finally {
      btn.disabled = false;
      btn.innerHTML = original;
    }
  };

  root.querySelector("#upload-submit").addEventListener("click", (e) => withLoading(e.currentTarget, async () => {
    if (!selectedFile) throw new Error("请先选择要上传的文件");
    const fd = new FormData();
    fd.append("file", selectedFile);
    const name = root.querySelector("#upload-name").value.trim();
    const channel = root.querySelector("#upload-channel").value;
    if (name) fd.append("name", name);
    if (channel) fd.append("channel", channel);
    const ds = await api.upload("/datasets/upload", fd);
    toast(`数据集「${ds.name}」导入成功，共 ${ds.sample_count} 条`, "success");
    pickFile(null);
    fileInput.value = "";
    root.querySelector("#upload-name").value = "";
    await onImported();
  }));

  root.querySelector("#local-submit").addEventListener("click", (e) => withLoading(e.currentTarget, async () => {
    const path = root.querySelector("#local-path").value.trim();
    if (!path) throw new Error("请输入本地文件路径");
    const ds = await api.post("/datasets/local", {
      path,
      name: root.querySelector("#local-name").value.trim() || null,
      channel: root.querySelector("#local-channel").value || null,
    });
    toast(`数据集「${ds.name}」导入成功，共 ${ds.sample_count} 条`, "success");
    root.querySelector("#local-path").value = "";
    root.querySelector("#local-name").value = "";
    await onImported();
  }));

  bindCloudForm(root, meta, onImported, withLoading);
}
