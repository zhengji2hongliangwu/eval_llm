import { api, state } from "../api.js";
import {
  icon, setHeader, escapeHtml, statusBadge, progressBar, fmtScore,
  formatDate, toast, emptyHtml, loadingHtml, channelBadge,
} from "../ui.js";
import { openScoringGuide } from "./scoring_guide.js";

export async function render(root) {
  setHeader({
    title: "概览",
    subtitle: "数据集、模型与评测任务的一站式工作台",
    actions: [
      { label: "评分口径", icon: "info", onClick: openScoringGuide },
      { label: "上传数据集", icon: "upload", onClick: () => { location.hash = "#/datasets"; } },
      { label: "新建评测", icon: "plus", className: "primary", onClick: () => { location.hash = "#/evaluations?new=1"; } },
    ],
  });
  root.innerHTML = loadingHtml();

  async function draw() {
    let data;
    try {
      data = await api.get("/dashboard");
    } catch (err) {
      root.innerHTML = `<div class="alert error">${icon("alert")}<div>${escapeHtml(err.message)}</div></div>`;
      return;
    }
    const stats = data.stats || {};
    const statDefs = [
      { label: "数据集", value: stats.datasets, foot: "支持上传 / 本地 / 云存储", icon: "database", color: "#6366f1" },
      { label: "模型配置", value: stats.models, foot: `${stats.models_tested || 0} 个已测试通过`, icon: "model", color: "#0ea5e9" },
      { label: "评测任务", value: stats.evaluations, foot: "支持多模型对比", icon: "chart", color: "#10b981" },
      { label: "运行中", value: stats.running, foot: "线程池后台执行", icon: "activity", color: "#f59e0b" },
    ];
    const recent = data.recent_evaluations || [];
    const datasets = data.recent_datasets || [];
    const examples = data.examples || state.meta?.examples || [];

    const recentHtml = recent.length
      ? `<div class="list">${recent.map((ev) => {
          const progress = ev.progress || {};
          const top = (ev.leaderboard || [])[0];
          const pct = ev.status === "running" || ev.status === "pending" ? progress.percent || 0 : ev.status === "completed" ? 100 : 0;
          return `<a class="list-row" href="#/evaluations/${ev.id}">
            <span class="list-icon">${icon("chart")}</span>
            <div class="list-main">
              <div class="list-title">${escapeHtml(ev.name)}</div>
              <div class="list-sub">
                <span>${escapeHtml(ev.dataset_name || "数据集")}</span>
                <span>·</span>
                <span>${ev.model_names.map(escapeHtml).join(" / ") || "—"}</span>
                <span>·</span>
                <span>${formatDate(ev.created_at)}</span>
              </div>
              ${ev.status === "running" || ev.status === "pending" ? `<div class="mt-8">${progressBar(pct)}</div>` : ""}
            </div>
            <div class="list-right">
              ${statusBadge(ev.status)}
              <div class="cell-sub">${top ? `${escapeHtml(top.name)} · ${fmtScore(top.overall_score)}` : `模型数 ${ev.model_names.length}`}</div>
            </div>
          </a>`;
        }).join("")}</div>`
      : emptyHtml("chart", "还没有评测任务", "先载入示例数据集，再一键发起评测体验完整流程。",
          `<button class="btn primary sm" id="hero-example-btn">${icon("spark")}<span>载入示例数据</span></button>`);

    const datasetHtml = datasets.length
      ? `<div class="list">${datasets.map((ds) => `<div class="list-row">
          <span class="list-icon">${icon("database")}</span>
          <div class="list-main">
            <div class="list-title">${escapeHtml(ds.name)}</div>
            <div class="list-sub">
              <span>${ds.sample_count} 条</span>
              <span>·</span>
              <span>${Object.entries(ds.channels || {}).map(([ch, n]) => `${ch}:${n}`).join(" / ") || "—"}</span>
              <span>·</span>
              <span>${formatDate(ds.created_at)}</span>
            </div>
          </div>
          <a class="btn ghost sm" href="#/datasets">查看</a>
        </div>`).join("")}</div>`
      : emptyHtml("database", "暂无数据集", "上传 JSONL / JSON / CSV / TXT/Markdown 文件，或从 MinIO / OSS 拉取。");

    root.innerHTML = `
      <section class="hero">
        <div>
          <span class="hero-kicker">${icon("spark")} LLM Evaluation Platform</span>
          <h2>把模型评估做成清晰、可对比、可复现的工作流</h2>
          <p>多来源接入评测数据，一键对比多个 OpenAI 兼容模型；工具调用准确率、BLEU / ROUGE、ExactMatch 与 LLM Judge 指标自动汇总，结果可导出 CSV / JSONL。</p>
          <div class="hero-actions">
            <button class="btn primary" id="hero-upload-btn">${icon("upload")}<span>接入数据集</span></button>
            <button class="btn" id="hero-eval-btn">${icon("plus")}<span>新建评测</span></button>
            <a class="btn" href="/docs" target="_blank">${icon("code")}<span>API 文档</span></a>
          </div>
        </div>
        <div class="hero-steps">
          <div class="hero-step"><span class="num">1</span><div><strong>接入数据</strong><span>上传文件 / 本地路径 / MinIO / S3 / 阿里云 OSS</span></div></div>
          <div class="hero-step"><span class="num">2</span><div><strong>配置模型</strong><span>OpenAI 兼容接口，支持多模型同场对比</span></div></div>
          <div class="hero-step"><span class="num">3</span><div><strong>发起评测</strong><span>自动调用、打分、汇总与导出报告</span></div></div>
        </div>
      </section>

      <section class="stats-grid">
        ${statDefs.map((s) => `<div class="card stat-card" style="--accent:${s.color};--accent-glow:${s.color}22">
          <div class="stat-top"><span>${s.label}</span><span class="stat-icon">${icon(s.icon)}</span></div>
          <div class="stat-value">${s.value ?? 0}</div>
          <div class="stat-foot">${escapeHtml(s.foot)}</div>
        </div>`).join("")}
      </section>

      <div class="grid-main">
        <section class="card card-pad">
          <div class="card-head">
            <div>
              <h3 class="card-title">${icon("clock")} 最近评测</h3>
              <div class="card-sub">点击可查看指标对比与样本明细</div>
            </div>
            <a class="btn ghost sm" href="#/evaluations">全部任务 ${icon("arrowRight")}</a>
          </div>
          ${recentHtml}
        </section>
        <div style="display:flex;flex-direction:column;gap:18px">
          <section class="card card-pad">
            <div class="card-head">
              <div>
                <h3 class="card-title">${icon("rocket")} 快速开始</h3>
                <div class="card-sub">三步体验完整评估流程</div>
              </div>
            </div>
            <div class="flex" style="flex-direction:column;align-items:stretch;gap:9px">
              <button class="btn" id="quick-example-btn">${icon("spark")}<span>载入示例数据集（${examples.length} 个）</span></button>
              <a class="btn" href="#/models">${icon("model")}<span>配置评测模型</span></a>
              <a class="btn" href="#/evaluations?new=1">${icon("play")}<span>发起一次评测</span></a>
            </div>
            <div class="alert info mt-16">${icon("info")}<div>导入示例后可先用内置「演示模型（Mock）」离线跑通流程，再切换真实 OpenAI 兼容模型。</div></div>
          </section>
          <section class="card card-pad">
            <div class="card-head">
              <div>
                <h3 class="card-title">${icon("database")} 最近数据集</h3>
              </div>
              <a class="btn ghost sm" href="#/datasets">管理</a>
            </div>
            ${datasetHtml}
          </section>
        </div>
      </div>

      <div class="section-title"><h2>平台能力</h2></div>
      <div class="grid-3" style="grid-template-columns:repeat(4,minmax(0,1fr))">
        <div class="card cap-card"><span class="cap-icon">${icon("layers")}</span><div><h4>多源数据接入</h4><p>本地上传、允许目录路径、MinIO / S3、阿里云 OSS 与 HTTP URL。</p></div></div>
        <div class="card cap-card"><span class="cap-icon">${icon("cpu")}</span><div><h4>多模型同场对比</h4><p>一次评测选择多个模型，自动按模型与通道汇总成绩单。</p></div></div>
        <div class="card cap-card"><span class="cap-icon">${icon("gauge")}</span><div><h4>丰富指标体系</h4><p>工具调用 4 项指标、BLEU / ROUGE、ExactMatch、SelfCondition 与 LLM Judge。</p></div></div>
        <div class="card cap-card"><span class="cap-icon">${icon("download")}</span><div><h4>结果可追溯导出</h4><p>逐样本指标与预测可导出 CSV / JSONL，便于二次分析与复现。</p></div></div>
      </div>
    `;

    const loadExamples = async (btn) => {
      const original = btn.innerHTML;
      btn.disabled = true;
      btn.innerHTML = `<span class="spinner"></span><span>导入中…</span>`;
      try {
        const res = await api.post("/datasets/example", {});
        toast(res.count ? `已导入 ${res.count} 个示例数据集` : "示例数据集已存在", "success");
        await draw();
      } catch (err) {
        toast(err.message, "error");
        btn.disabled = false;
        btn.innerHTML = original;
      }
    };
    root.querySelector("#hero-upload-btn")?.addEventListener("click", () => { location.hash = "#/datasets"; });
    root.querySelector("#hero-eval-btn")?.addEventListener("click", () => { location.hash = "#/evaluations?new=1"; });
    root.querySelector("#quick-example-btn")?.addEventListener("click", (e) => loadExamples(e.currentTarget));
    root.querySelector("#hero-example-btn")?.addEventListener("click", (e) => loadExamples(e.currentTarget));
  }

  await draw();
  return () => {};
}
