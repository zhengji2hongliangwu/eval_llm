"""继续评测：跳过已成功样本，从断点继续（用于已取消/失败的评测任务）。"""
from __future__ import annotations

from typing import Any, Dict

from .. import database as db
from .evaluation_rerun import RerunError, _resolve_model_config


def resume_evaluation(run_id: int) -> Dict[str, Any]:
    with db.db_read() as conn:
        row = conn.execute("SELECT * FROM evaluations WHERE id=?", (run_id,)).fetchone()
    if not row:
        raise RerunError("评测任务不存在", 404)
    if row["status"] not in ("cancelled", "failed"):
        raise RerunError("只有已取消或失败的评测任务可以继续评测", 409)
    models_snapshot = db.jloads(row["models_snapshot"], []) or []
    if not models_snapshot:
        raise RerunError("原评测没有可用的模型配置", 400)
    models_cfg = [_resolve_model_config(snap) for snap in models_snapshot]
    judge = db.jloads(row["judge_snapshot"], None)
    judge_cfg = _resolve_model_config(judge) if judge else None
    with db.db_session() as conn:
        # 失败样本重新跑；成功样本保留，由执行器跳过
        conn.execute("DELETE FROM evaluation_samples WHERE evaluation_id=? AND error != ''", (run_id,))
        conn.execute(
            "UPDATE evaluations SET status='pending', models_snapshot=?, judge_snapshot=?, error='', finished_at=NULL WHERE id=?",
            (db.jdumps(models_cfg), db.jdumps(judge_cfg), run_id),
        )
    return {"id": run_id, "status": "pending", "resumed": True}
