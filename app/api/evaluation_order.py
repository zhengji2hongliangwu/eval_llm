"""评测任务列表排序与置顶接口。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from .. import database as db
from ..schemas import EvaluationPinIn, EvaluationReorderIn

router = APIRouter(prefix="/api/evaluations", tags=["evaluations"])


@router.post("/reorder")
def api_reorder_evaluations(payload: EvaluationReorderIn):
    """按前端拖拽后的顺序保存 sort_order；置顶任务仍由 pinned 字段排在前面。"""
    ordered_ids = []
    seen = set()
    for rid in payload.ordered_ids:
        rid = int(rid)
        if rid not in seen:
            seen.add(rid)
            ordered_ids.append(rid)
    with db.db_session() as conn:
        existing = {
            row["id"]
            for row in conn.execute(
                f"SELECT id FROM evaluations WHERE id IN ({','.join('?' * len(ordered_ids))})",
                ordered_ids,
            ).fetchall()
        }
        for index, rid in enumerate(ordered_ids):
            if rid in existing:
                conn.execute("UPDATE evaluations SET sort_order=? WHERE id=?", (index, rid))
    return {"ok": True, "updated": len(existing)}


@router.post("/{run_id}/pin")
def api_pin_evaluation(run_id: int, payload: EvaluationPinIn):
    """置顶 / 取消置顶评测任务；置顶任务始终展示在普通任务之上。"""
    with db.db_session() as conn:
        row = conn.execute("SELECT id FROM evaluations WHERE id=?", (run_id,)).fetchone()
        if not row:
            raise HTTPException(404, "评测任务不存在")
        if payload.pinned:
            conn.execute("UPDATE evaluations SET sort_order=sort_order+1 WHERE pinned=1")
            conn.execute(
                "UPDATE evaluations SET pinned=1, sort_order=0 WHERE id=?", (run_id,)
            )
        else:
            conn.execute(
                "UPDATE evaluations SET pinned=0, sort_order=0 WHERE id=?", (run_id,)
            )
    return {"ok": True, "id": run_id, "pinned": payload.pinned}
