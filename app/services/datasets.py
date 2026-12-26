"""数据集业务服务：把不同来源的文件解析并落盘为标准数据集。"""
from __future__ import annotations

import shutil
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from .. import database as db
from ..settings import settings
from .dataset_parser import (
    DatasetParseError,
    channel_counts,
    parse_dataset_file,
    write_samples,
)


class DatasetError(Exception):
    pass


def _dataset_dir(dataset_id: int) -> Path:
    return settings.datasets_dir / str(dataset_id)


def _public_dataset(row: Any) -> Dict[str, Any]:
    data = db.row_to_dict(row, ("channels", "meta"))
    return data


def create_dataset_from_path(
    temp_path: Path,
    original_filename: str,
    source_type: str,
    source_uri: str,
    name: Optional[str] = None,
    channel_override: str = "",
) -> Dict[str, Any]:
    """解析临时文件 → 写入 datasets 表与样本文件。失败时抛 DatasetError。"""
    try:
        samples, parse_meta = parse_dataset_file(temp_path, channel_override or "")
    except DatasetParseError as exc:
        temp_path.unlink(missing_ok=True)
        raise DatasetError(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        temp_path.unlink(missing_ok=True)
        raise DatasetError(f"解析失败: {exc}") from exc

    if len(samples) > settings.max_dataset_rows:
        temp_path.unlink(missing_ok=True)
        raise DatasetError(f"样本数 {len(samples)} 超过限制 {settings.max_dataset_rows}")

    channels = channel_counts(samples)
    dataset_name = (name or "").strip() or Path(original_filename).stem or "未命名数据集"
    size_bytes = temp_path.stat().st_size if temp_path.exists() else 0
    now = db.now_iso()
    with db.db_session() as conn:
        cur = conn.execute(
            """INSERT INTO datasets(name, source_type, source_uri, format, size_bytes, sample_count,
               channels, status, error, meta, created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (
                dataset_name, source_type, source_uri, parse_meta.get("format", "jsonl"),
                size_bytes, len(samples), db.jdumps(channels), "ready", "",
                db.jdumps({"filename": original_filename, "channel_override": channel_override}), now,
            ),
        )
        dataset_id = cur.lastrowid

    try:
        dest_dir = _dataset_dir(dataset_id)
        dest_dir.mkdir(parents=True, exist_ok=True)
        suffix = temp_path.suffix or ".jsonl"
        stored_source = dest_dir / f"source{suffix}"
        if temp_path.exists():
            shutil.move(str(temp_path), str(stored_source))
        write_samples(dest_dir / "samples.jsonl", samples)
    except Exception as exc:  # noqa: BLE001
        temp_path.unlink(missing_ok=True)
        with db.db_session() as conn:
            conn.execute("DELETE FROM datasets WHERE id=?", (dataset_id,))
        raise DatasetError(f"保存数据集失败: {exc}") from exc

    with db.db_read() as conn:
        row = conn.execute("SELECT * FROM datasets WHERE id=?", (dataset_id,)).fetchone()
    return _public_dataset(row)


def list_datasets(query: str = "") -> List[Dict[str, Any]]:
    with db.db_read() as conn:
        if query:
            like = f"%{query}%"
            rows = conn.execute(
                "SELECT * FROM datasets WHERE name LIKE ? OR source_uri LIKE ? ORDER BY id DESC",
                (like, like),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM datasets ORDER BY id DESC").fetchall()
        out = []
        for row in rows:
            item = _public_dataset(row)
            eval_count = conn.execute(
                "SELECT COUNT(*) FROM evaluations WHERE dataset_id=?", (row["id"],)
            ).fetchone()[0]
            item["evaluation_count"] = eval_count
            out.append(item)
        return out


def get_dataset(dataset_id: int) -> Optional[Dict[str, Any]]:
    with db.db_read() as conn:
        row = conn.execute("SELECT * FROM datasets WHERE id=?", (dataset_id,)).fetchone()
    return _public_dataset(row) if row else None


def preview_dataset(dataset_id: int, limit: int = 20, q: str = "", channel: str = "", page: int = 1) -> Dict[str, Any]:
    """分页/检索预览标准化样本；indices 为对应 samples.jsonl 中的文件行号（从 0 起）。"""
    path = _dataset_dir(dataset_id) / "samples.jsonl"
    limit = max(1, int(limit or 20))
    page = max(1, int(page or 1))
    ql = (q or "").strip().lower()
    ch = (channel or "").strip()
    start = (page - 1) * limit
    samples: List[Dict[str, Any]] = []
    indices: List[int] = []
    total_all = 0
    matched = 0
    if path.exists():
        with path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                file_idx = total_all
                total_all += 1
                if ql and ql not in line.lower():
                    continue
                try:
                    item = json_loads(line)
                except Exception:
                    continue
                if ch and str(item.get("channel") or "") != ch:
                    continue
                if start <= matched < start + limit:
                    samples.append(item)
                    indices.append(file_idx)
                matched += 1
    total_pages = max(1, (matched + limit - 1) // limit)
    return {
        "samples": samples, "indices": indices, "total": matched, "total_all": total_all,
        "page": page, "limit": limit, "total_pages": total_pages, "q": q or "", "channel": ch,
    }


def json_loads(text: str) -> Any:
    import json

    return json.loads(text)


def delete_dataset(dataset_id: int) -> None:
    with db.db_session() as conn:
        row = conn.execute("SELECT id FROM datasets WHERE id=?", (dataset_id,)).fetchone()
        if not row:
            raise DatasetError("数据集不存在")
        used = 0
        for ref in conn.execute("SELECT dataset_id, config FROM evaluations").fetchall():
            cfg = db.jloads(ref["config"], {}) or {}
            ids = cfg.get("dataset_ids") or [ref["dataset_id"]]
            if dataset_id in [int(x) for x in ids if x]:
                used += 1
        if used:
            raise DatasetError(f"该数据集已被 {used} 个评测任务引用，无法删除")
        conn.execute("DELETE FROM datasets WHERE id=?", (dataset_id,))
    shutil.rmtree(_dataset_dir(dataset_id), ignore_errors=True)


def import_bundled_examples(example: str = "") -> List[Dict[str, Any]]:
    """把 examples/ 下的示例数据集导入平台（已存在同名示例则跳过）。"""
    if not settings.examples_dir.exists():
        raise DatasetError("examples 目录不存在")
    files = sorted(settings.examples_dir.glob("sample_*.jsonl"))
    if example:
        files = [p for p in files if p.stem == example or p.name == example]
    if not files:
        raise DatasetError("未找到示例数据集文件")
    created: List[Dict[str, Any]] = []
    with db.db_read() as conn:
        existing_names = {
            r["name"] for r in conn.execute(
                "SELECT name FROM datasets WHERE source_type='example'"
            ).fetchall()
        }
    for path in files:
        name = path.stem.replace("sample_", "示例·")
        if name in existing_names:
            continue
        temp = settings.uploads_dir / f"{uuid.uuid4().hex}_{path.name}"
        shutil.copy2(path, temp)
        created.append(create_dataset_from_path(
            temp,
            original_filename=path.name,
            source_type="example",
            source_uri=path.name,
            name=name,
        ))
    return created
