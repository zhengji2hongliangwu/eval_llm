/* 数据集页面：接入表单 + 数据集列表 */
import { api, state, loadMeta } from "../api.js";
import {
  icon, setHeader, escapeHtml, formatBytes, formatDate, sourceBadge, channelBadge,
  toast, confirmDialog, emptyHtml, loadingHtml,
} from "../ui.js";
import { sourcePanelHtml, bindSourceForms } from "./dataset_source_forms.js";
import { showPreview } from "./dataset_preview.js";

export async function render(root) {
  const meta = state.meta || (await loadMeta());

  setHeader({
    title: "数据集",
    subtitle: "支持本地上传、本地路径、MinIO / S3、阿里云 OSS 与 HTTP URL，自动解析为评测样本",
    actions: [
      { label: "载入示例数据", icon: "spark", onClick: () => importExamples() },
      { label: "刷新", icon: "refresh", onClick: () => loadList() },
    ],
  });

  root.innerHTML = `
    ${sourcePanelHtml(meta)}
    <div class="section-title">
      <h2>我的数据集</h2>
      <span class="muted" id="dataset-count"></span>
    </div>
    <section class="card" id="dataset-list-card">${loadingHtml()}</section>
  `;

  bindSourceForms(root, meta, loadList);

  async function importExamples() {
    try {
      const res = await api.post("/datasets/example", {});
      toast(res.count ? `已导入 ${res.count} 个示例数据集` : "示例数据集已存在", res.count ? "success" : "info");
      await loadList();
    } catch (err) {
      toast(err.message, "error");
    }
  }

  async function loadList() {
    const card = root.querySelector("#dataset-list-card");
    if (!card) return;
    card.innerHTML = loadingHtml();
    let list;
    try {
      list = await api.get("/datasets");
    } catch (err) {
      card.innerHTML = `<div class="alert error">${icon("alert")}<div>${escapeHtml(err.message)}</div></div>`;
      return;
    }
    root.querySelector("#dataset-count").textContent = `共 ${list.length} 个数据集`;
    if (!list.length) {
      card.innerHTML = emptyHtml("database", "还没有数据集", "上传一个 JSONL 文件，或载入示例数据快速体验。",
        `<button class="btn primary" id="empty-example-btn">${icon("spark")}<span>载入示例数据</span></button>`);
      card.querySelector("#empty-example-btn")?.addEventListener("click", importExamples);
      return;
    }
    card.innerHTML = `<div class="table-wrap"><table class="data">
      <thead><tr><th>数据集</th><th>来源</th><th>格式</th><th>样本数</th><th>通道分布</th><th>大小</th><th>创建时间</th><th></th></tr></thead>
      <tbody>${list.map((ds) => `
        <tr>
          <td>
            <div class="cell-main">${escapeHtml(ds.name)}</div>
            <div class="cell-sub mono" title="${escapeHtml(ds.source_uri || "")}">${escapeHtml((ds.source_uri || "—").slice(0, 60))}</div>
          </td>
          <td>${sourceBadge(ds.source_type)}</td>
          <td><span class="chip mono">${escapeHtml(ds.format || "—")}</span></td>
          <td><strong>${ds.sample_count}</strong></td>
          <td><div class="chips">${Object.entries(ds.channels || {}).map(([ch, n]) => `${channelBadge(ch)}<span class="faint">×${n}</span>`).join(" ") || '<span class="faint">—</span>'}</div></td>
          <td class="nowrap">${formatBytes(ds.size_bytes)}</td>
          <td class="nowrap muted">${formatDate(ds.created_at)}</td>
          <td><div class="row-actions">
            <button class="btn sm" data-preview="${ds.id}">${icon("eye")}<span>预览</span></button>
            <button class="btn sm danger" data-delete="${ds.id}" data-name="${escapeHtml(ds.name)}">${icon("trash")}<span>删除</span></button>
          </div></td>
        </tr>`).join("")}</tbody>
    </table></div>`;

    card.querySelectorAll("[data-preview]").forEach((btn) => btn.addEventListener("click", () => {
      const ds = list.find((d) => d.id === Number(btn.dataset.preview));
      showPreview(ds, loadList);
    }));
    card.querySelectorAll("[data-delete]").forEach((btn) => btn.addEventListener("click", async () => {
      const ok = await confirmDialog({
        title: "删除数据集",
        message: `确定删除数据集「${btn.dataset.name}」吗？其样本文件也会一并删除，且不可恢复。`,
        confirmText: "删除",
      });
      if (!ok) return;
      try {
        await api.del(`/datasets/${btn.dataset.delete}`);
        toast("数据集已删除", "success");
        await loadList();
      } catch (err) {
        toast(err.message, "error");
      }
    }));
  }

  await loadList();
  return () => {};
}
