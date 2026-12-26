/* UI 工具：Toast、Modal、格式化与通用片段（图标见 icons.js） */
import { state } from "./api.js";
import { icon } from "./icons.js";

export { icon } from "./icons.js";


export function escapeHtml(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function formatDate(value) {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return String(value);
  return d.toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
}

export function formatBytes(bytes) {
  const n = Number(bytes || 0);
  if (!n) return "0 B";
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(2)} MB`;
}

export function fmtScore(value) {
  if (value === null || value === undefined || value === "" || Number.isNaN(Number(value))) return "—";
  return `${(Number(value) * 100).toFixed(1)}%`;
}

export function fmtRaw(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  return Number(value).toFixed(4);
}

export function scoreClass(value) {
  if (value === null || value === undefined) return "";
  const v = Number(value);
  if (v >= 0.7) return "good";
  if (v >= 0.4) return "mid";
  return "bad";
}

export function metricLabel(key) {
  return state.meta?.metric_labels?.[key] || key;
}

const STATUS_META = {
  pending: { label: "等待中", cls: "gray" },
  running: { label: "运行中", cls: "indigo running" },
  completed: { label: "已完成", cls: "green" },
  failed: { label: "失败", cls: "red" },
  cancelled: { label: "已取消", cls: "amber" },
};

export function statusBadge(status) {
  const meta = STATUS_META[status] || { label: status || "未知", cls: "gray" };
  return `<span class="badge ${meta.cls}"><span class="dot"></span>${escapeHtml(meta.label)}</span>`;
}

export function sourceBadge(type) {
  const map = {
    upload: ["上传", "indigo"],
    local: ["本地路径", "cyan"],
    minio: ["MinIO", "amber"],
    s3: ["S3", "amber"],
    aliyun_oss: ["阿里云 OSS", "amber"],
    url: ["URL", "gray"],
    example: ["示例", "green"],
  };
  const [label, cls] = map[type] || [type || "文件", "gray"];
  return `<span class="badge ${cls}">${escapeHtml(label)}</span>`;
}

export function channelBadge(channel) {
  const map = { tool: "amber", chat: "cyan", router: "indigo", self_condition: "indigo" };
  return `<span class="badge ${map[channel] || "gray"}">${escapeHtml(channel || "chat")}</span>`;
}

export function setHeader({ title, subtitle = "", actions = [] }) {
  const titleEl = document.getElementById("page-title");
  const subEl = document.getElementById("page-subtitle");
  const actionsEl = document.getElementById("topbar-actions");
  if (titleEl) titleEl.textContent = title;
  if (subEl) subEl.textContent = subtitle;
  if (!actionsEl) return;
  actionsEl.innerHTML = "";
  actions.forEach((act) => {
    if (!act) return;
    let el;
    if (act.href) {
      el = document.createElement("a");
      el.href = act.href;
      el.className = `btn ${act.className || ""}`;
      if (act.download) el.setAttribute("download", "");
      if (act.target) el.setAttribute("target", act.target);
    } else {
      el = document.createElement("button");
      el.type = "button";
      el.className = `btn ${act.className || ""}`;
      if (act.onClick) el.addEventListener("click", act.onClick);
    }
    if (act.id) el.id = act.id;
    el.innerHTML = `${act.icon ? icon(act.icon) : ""}<span>${escapeHtml(act.label)}</span>`;
    actionsEl.appendChild(el);
  });
}

export function setActiveNav(key) {
  document.querySelectorAll(".nav a").forEach((a) => {
    a.classList.toggle("active", a.dataset.nav === key);
  });
}

export function toast(message, type = "info", duration = 3600) {
  const root = document.getElementById("toast-root");
  if (!root) return;
  const iconName = type === "success" ? "check" : type === "error" ? "alert" : "info";
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.innerHTML = `${icon(iconName)}<div>${escapeHtml(message)}</div>`;
  root.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transform = "translateX(12px)";
    el.style.transition = "all .2s";
    setTimeout(() => el.remove(), 220);
  }, duration);
}

export function closeModal() {
  const root = document.getElementById("modal-root");
  if (root) root.innerHTML = "";
  document.body.style.overflow = "";
}

export function openModal({ title, body = "", footer = "", size = "", onMount }) {
  const root = document.getElementById("modal-root");
  root.innerHTML = `
    <div class="modal-backdrop" data-modal-backdrop>
      <div class="modal ${size}" role="dialog" aria-modal="true">
        <div class="modal-head">
          <h3>${escapeHtml(title)}</h3>
          <button class="modal-close" type="button" data-modal-close aria-label="关闭">${icon("x")}</button>
        </div>
        <div class="modal-body">${body}</div>
        ${footer ? `<div class="modal-foot">${footer}</div>` : ""}
      </div>
    </div>`;
  document.body.style.overflow = "hidden";
  root.querySelectorAll("[data-modal-close]").forEach((btn) => btn.addEventListener("click", closeModal));
  root.querySelector("[data-modal-backdrop]")?.addEventListener("mousedown", (e) => {
    if (e.target === e.currentTarget) closeModal();
  });
  if (onMount) onMount(root.querySelector(".modal"), closeModal);
  return closeModal;
}

export function confirmDialog({ title = "确认操作", message, confirmText = "确认", danger = true }) {
  return new Promise((resolve) => {
    let settled = false;
    const done = (value) => {
      if (settled) return;
      settled = true;
      closeModal();
      resolve(value);
    };
    openModal({
      title,
      body: `<p style="margin:0;color:var(--text-2);line-height:1.7">${escapeHtml(message)}</p>`,
      footer: `
        <button type="button" class="btn" data-confirm-cancel>取消</button>
        <button type="button" class="btn ${danger ? "danger" : "primary"}" data-confirm-ok>${escapeHtml(confirmText)}</button>`,
      onMount(modal) {
        modal.querySelector("[data-confirm-cancel]").addEventListener("click", () => done(false));
        modal.querySelector("[data-confirm-ok]").addEventListener("click", () => done(true));
      },
    });
  });
}

export function loadingHtml(text = "加载中…") {
  return `<div class="loading"><span class="spinner"></span><span>${escapeHtml(text)}</span></div>`;
}

export function emptyHtml(iconName, title, desc = "", actionHtml = "") {
  return `<div class="empty">
    <div class="empty-icon">${icon(iconName)}</div>
    <strong>${escapeHtml(title)}</strong>
    ${desc ? `<p>${escapeHtml(desc)}</p>` : ""}
    ${actionHtml ? `<div class="mt-8">${actionHtml}</div>` : ""}
  </div>`;
}

export function prettyJson(value) {
  if (value === null || value === undefined) return "";
  if (typeof value === "string") {
    try {
      return JSON.stringify(JSON.parse(value), null, 2);
    } catch {
      return value;
    }
  }
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}

export function renderMessages(messages, { showTools = true } = {}) {
  if (!Array.isArray(messages) || !messages.length) {
    return `<span class="muted">（无消息）</span>`;
  }
  return messages
    .map((m) => {
      const role = m?.role || "user";
      const content = m?.content || "";
      const calls = m?.tool_calls;
      const callNames = (calls || []).map((c) => c?.function?.name || c?.name).filter(Boolean);
      const toolsHtml = showTools && calls && calls.length
        ? `<div class="msg-tools">
            <div class="chips" style="margin-bottom:6px">
              <span class="faint" style="font-size:11px">工具调用</span>
              ${callNames.map((n) => `<span class="chip mono">${escapeHtml(n)}</span>`).join("")}
            </div>
            <details class="fold"><summary>查看工具调用参数（${calls.length}）</summary><pre class="code-block">${escapeHtml(prettyJson(calls))}</pre></details>
          </div>`
        : "";
      const extra = [];
      if (m?.name) extra.push(`name=${m.name}`);
      if (m?.tool_call_id) extra.push(`id=${m.tool_call_id}`);
      return `<div class="msg">
        <span class="msg-role ${escapeHtml(role)}">${escapeHtml(role)}</span>
        <div class="msg-body">${escapeHtml(content)}${extra.length ? `<div class="faint" style="font-size:11px;margin-top:4px">${escapeHtml(extra.join(" · "))}</div>` : ""}${toolsHtml}</div>
      </div>`;
    })
    .join("");
}

export function metricCard(key, value, count = null, extraClass = "") {
  const label = metricLabel(key);
  const pct = value === null || value === undefined ? 0 : Math.max(0, Math.min(100, Number(value) * 100));
  return `<div class="metric-card ${extraClass}">
    <div class="m-top"><span>${escapeHtml(label)}</span></div>
    <div class="m-val">${fmtScore(value)}</div>
    <div class="progress thin"><i style="width:${pct}%"></i></div>
    <div class="m-foot"><span class="mono">${escapeHtml(key)}</span>${count !== null ? ` · ${count} 条有效样本` : ` · 原始值 ${fmtRaw(value)}`}</div>
  </div>`;
}

export function progressBar(percent, cls = "") {
  const p = Math.max(0, Math.min(100, Number(percent || 0)));
  return `<div class="progress ${cls}"><i style="width:${p}%"></i></div>`;
}

export function debounce(fn, wait = 250) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), wait);
  };
}
