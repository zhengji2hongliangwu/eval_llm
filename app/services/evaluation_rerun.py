"""重新评测：基于已有评测配置重新解析数据集与模型配置并创建新任务。"""
from __future__ import annotations

from typing import Any, Dict

from .. import database as db
from .datasets import get_dataset
from .models import get_model_row, model_to_config


class RerunError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def _resolve_model_config(snapshot: Any) -> Dict[str, Any]:
    """优先按 model_id 读取模型配置最新参数（如新改的 thinking_mode），模型已删除则回退原快照。"""
    cfg = dict(snapshot or {})
    model_id = cfg.get("model_id")
    if model_id:
        row = get_model_row(int(model_id))
        if row:
            resolved = model_to_config(row, include_secret=True)
            resolved["model_id"] = int(model_id)
            return resolved
    return cfg


def create_rerun(run_id: int) -> int:
    """复制已有评测的配置/数据集/模型生成新的 pending 任务，返回新任务 id。"""
    with db.db_read() as conn:
        row = conn.execute("SELECT * FROM evaluations WHERE id=?", (run_id,)).fetchone()
    if not row:
        raise RerunError("评测任务不存在", 404)
    if row["status"] in ("pending", "running"):
        raise RerunError("评测正在运行，请等待结束后再重新评测", 409)

    config = db.jloads(row["config"], {}) or {}
    dataset_ids = [int(x) for x in (config.get("dataset_ids") or [row["dataset_id"]]) if x]
    datasets = []
    for did in dataset_ids:
        dataset = get_dataset(did)
        if not dataset:
            raise RerunError(f"数据集不存在或已被删除: {did}")
        datasets.append(dataset)

    models_snapshot = db.jloads(row["models_snapshot"], []) or []
    models_cfg = [_resolve_model_config(snap) for snap in models_snapshot]
    if not models_cfg:
        raise RerunError("原评测没有可用的模型配置")
    judge_snapshot = db.jloads(row["judge_snapshot"], None)
    judge_cfg = _resolve_model_config(judge_snapshot) if judge_snapshot else None

    new_config = dict(config)
    if int(config.get("config_version") or 0) < 2:
        # 旧版本默认 judge_only_chat=True 会跳过所有工具样本的 LLM 打分，重评时改为新默认
        new_config["judge_only_chat"] = False
        new_config["config_version"] = 2
    new_config["dataset_ids"] = dataset_ids
    new_config["dataset_names"] = [ds["name"] for ds in datasets]
    now = db.now_iso()
    with db.db_session() as conn:
        cur = conn.execute(
            """INSERT INTO evaluations(name, dataset_id, dataset_name, models_snapshot, judge_snapshot,
               config, status, progress, summary, created_at)
               VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (
                row["name"], dataset_ids[0], "、".join(new_config["dataset_names"]),
                db.jdumps(models_cfg), db.jdumps(judge_cfg), db.jdumps(new_config),
                "pending", db.jdumps({"total": 0, "done": 0, "percent": 0, "failed": 0}),
                db.jdumps({}), now,
            ),
        )
        new_id = int(cur.lastrowid)
    return new_id
