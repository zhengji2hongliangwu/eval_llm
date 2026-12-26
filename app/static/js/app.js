/* 单页应用入口：主题、导航与 Hash 路由 */
import { state, loadMeta } from "./api.js";
import { closeModal, setActiveNav, setHeader, icon, escapeHtml, toast } from "./ui.js";
import * as dashboard from "./views/dashboard.js";
import * as datasets from "./views/datasets.js";
import * as models from "./views/models.js";
import * as evaluations from "./views/evaluations.js";
import * as evaluationDetail from "./views/evaluation_detail.js";
import { openSwanlabModal } from "./views/swanlab_modal.js";

let currentCleanup = null;

function applyTheme() {
  document.documentElement.setAttribute("data-theme", state.theme === "dark" ? "dark" : "light");
}

function parseHash() {
  const raw = (location.hash || "").replace(/^#/, "") || "/dashboard";
  const [pathPart, queryPart] = raw.split("?");
  const segments = pathPart.split("/").filter(Boolean);
  const query = new URLSearchParams(queryPart || "");
  const root = segments[0] || "dashboard";
  if (root === "datasets") return { name: "datasets", nav: "datasets", params: { query } };
  if (root === "models") return { name: "models", nav: "models", params: { query } };
  if (root === "evaluations") {
    if (segments[1]) return { name: "evaluation_detail", nav: "evaluations", params: { id: segments[1], query } };
    return { name: "evaluations", nav: "evaluations", params: { query } };
  }
  return { name: "dashboard", nav: "dashboard", params: { query } };
}

const VIEWS = {
  dashboard,
  datasets,
  models,
  evaluations,
  evaluation_detail: evaluationDetail,
};

async function route() {
  closeModal();
  if (typeof currentCleanup === "function") {
    try { currentCleanup(); } catch (_) { /* ignore */ }
    currentCleanup = null;
  }
  const { name, nav, params } = parseHash();
  setActiveNav(nav);
  const root = document.getElementById("view");
  if (!root) return;
  try {
    const view = VIEWS[name] || VIEWS.dashboard;
    const cleanup = await view.render(root, params);
    currentCleanup = typeof cleanup === "function" ? cleanup : null;
  } catch (err) {
    console.error(err);
    setHeader({ title: "页面出错了", subtitle: "" });
    root.innerHTML = `<div class="alert error">${icon("alert")}<div>页面渲染失败：${escapeHtml(err.message || String(err))}</div></div>`;
    toast(err.message || "页面渲染失败", "error");
  }
}

async function bootstrap() {
  applyTheme();
  document.getElementById("theme-toggle")?.addEventListener("click", () => {
    state.theme = state.theme === "dark" ? "light" : "dark";
    localStorage.setItem("eval-studio-theme", state.theme);
    applyTheme();
  });
  document.getElementById("swanlab-open")?.addEventListener("click", () => openSwanlabModal());
  try {
    await loadMeta();
  } catch (err) {
    console.warn("加载平台元信息失败", err);
  }
  window.addEventListener("hashchange", route);
  if (!location.hash) location.hash = "#/dashboard";
  else await route();
}

bootstrap();
