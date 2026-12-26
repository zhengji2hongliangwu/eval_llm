import { api } from "../api.js";
import { toast } from "../ui.js";

/** 绑定评测列表的置顶按钮与拖拽排序（置顶任务与普通任务各自排序）。 */
export function bindEvaluationOrdering({ card, items, reload }) {
  card.querySelectorAll("[data-pin]").forEach((btn) => btn.addEventListener("click", async () => {
    const id = Number(btn.dataset.pin);
    const ev = items.find((x) => x.id === id);
    const pinned = !(ev && ev.pinned);
    btn.disabled = true;
    try {
      await api.post(`/evaluations/${id}/pin`, { pinned });
      toast(pinned ? "任务已置顶" : "已取消置顶", "success");
      await reload();
    } catch (err) {
      toast(err.message, "error");
      btn.disabled = false;
    }
  }));

  const tbody = card.querySelector("tbody");
  if (!tbody) return;
  let dragRow = null;
  const clearMarks = () => {
    tbody.querySelectorAll("tr").forEach((row) => row.classList.remove("dragging", "drop-before", "drop-after"));
  };

  tbody.querySelectorAll("tr[data-eval-row]").forEach((row) => {
    row.addEventListener("dragstart", (e) => {
      if (e.target.closest("a, button, input")) {
        e.preventDefault();
        return;
      }
      dragRow = row;
      row.classList.add("dragging");
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("text/plain", row.dataset.evalRow || "");
    });
    row.addEventListener("dragover", (e) => {
      if (!dragRow || dragRow === row || dragRow.dataset.pinned !== row.dataset.pinned) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = "move";
      const rect = row.getBoundingClientRect();
      const before = e.clientY < rect.top + rect.height / 2;
      row.classList.toggle("drop-before", before);
      row.classList.toggle("drop-after", !before);
    });
    row.addEventListener("dragleave", () => row.classList.remove("drop-before", "drop-after"));
    row.addEventListener("drop", async (e) => {
      e.preventDefault();
      if (!dragRow || dragRow === row || dragRow.dataset.pinned !== row.dataset.pinned) return;
      const before = row.classList.contains("drop-before");
      if (before) tbody.insertBefore(dragRow, row);
      else tbody.insertBefore(dragRow, row.nextSibling);
      const orderedIds = [...tbody.querySelectorAll("tr[data-eval-row]")].map((r) => Number(r.dataset.evalRow));
      row.classList.remove("drop-before", "drop-after");
      try {
        await api.post("/evaluations/reorder", { ordered_ids: orderedIds });
        toast("任务顺序已保存", "success");
        await reload();
      } catch (err) {
        toast(err.message, "error");
        await reload();
      }
    });
    row.addEventListener("dragend", () => {
      dragRow = null;
      clearMarks();
    });
  });
}
