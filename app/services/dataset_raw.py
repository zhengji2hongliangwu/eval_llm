"""数据集原始数据：查看、编辑保存（自动重解析）、逐样本修改与下载导出。"""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from .. import database as db
from .dataset_parser import (
    DatasetParseError,
    channel_counts,
    load_samples,
    normalize_record,
    parse_dataset_file,
    write_samples,
)
from .datasets import DatasetError, _dataset_dir, get_dataset


def _decode(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _source_file(dataset_id: int) -> Optional[Path]:
    folder = _dataset_dir(dataset_id)
    if not folder.exists():
        return None
    for path in sorted(folder.glob("source.*")):
        if path.is_file():
            return path
    return None


def _samples_file(dataset_id: int) -> Path:
    return _dataset_dir(dataset_id) / "samples.jsonl"


def _update_dataset_meta(dataset_id: int, samples: list, fmt: str, size_bytes: int) -> None:
    with db.db_session() as conn:
        conn.execute(
            "UPDATE datasets SET sample_count=?, channels=?, format=?, size_bytes=?, status='ready', error='' WHERE id=?",
            (
                len(samples), db.jdumps(channel_counts(samples)), fmt or "jsonl",
                max(0, int(size_bytes)), dataset_id,
            ),
        )


def read_dataset_raw(dataset_id: int, max_chars: int = 400000) -> Dict[str, Any]:
    dataset = get_dataset(dataset_id)
    if not dataset:
        raise DatasetError("数据集不存在")
    path = _source_file(dataset_id) or _samples_file(dataset_id)
    if not path.exists():
        raise DatasetError("数据集文件不存在")
    text = _decode(path.read_bytes())
    return {
        "dataset_id": dataset_id,
        "filename": path.name,
        "format": dataset.get("format") or path.suffix.lstrip(".") or "jsonl",
        "content": text[:max_chars],
        "truncated": len(text) > max_chars,
        "size_bytes": path.stat().st_size,
    }


def save_dataset_raw(dataset_id: int, content: str) -> Dict[str, Any]:
    """保存用户编辑后的原始数据：重新解析校验，成功后覆盖样本文件并更新统计。"""
    dataset = get_dataset(dataset_id)
    if not dataset:
        raise DatasetError("数据集不存在")
    if not (content or "").strip():
        raise DatasetError("原始数据不能为空")
    existing = _source_file(dataset_id)
    suffix = existing.suffix if existing else f".{(dataset.get('format') or 'jsonl').lstrip('.')}"
    folder = _dataset_dir(dataset_id)
    folder.mkdir(parents=True, exist_ok=True)
    temp = folder / f"raw_edit_{uuid.uuid4().hex[:8]}{suffix}"
    temp.write_text(content, encoding="utf-8")
    channel_override = str((dataset.get("meta") or {}).get("channel_override") or "")
    try:
        samples, parse_meta = parse_dataset_file(temp, channel_override)
    except DatasetParseError as exc:
        temp.unlink(missing_ok=True)
        raise DatasetError(f"原始数据解析失败：{exc}") from exc
    target = folder / f"source{suffix}"
    if existing and existing != target:
        existing.unlink(missing_ok=True)
    temp.replace(target)
    write_samples(_samples_file(dataset_id), samples)
    _update_dataset_meta(
        dataset_id, samples, str(parse_meta.get("format") or dataset.get("format") or "jsonl"),
        len(content.encode("utf-8")),
    )
    return get_dataset(dataset_id) or dataset


def update_dataset_sample(dataset_id: int, index: int, sample: Dict[str, Any]) -> Dict[str, Any]:
    """修改标准化样本（samples.jsonl 中第 index 条，从 0 开始）。"""
    dataset = get_dataset(dataset_id)
    if not dataset:
        raise DatasetError("数据集不存在")
    path = _samples_file(dataset_id)
    if not path.exists():
        raise DatasetError("数据集样本文件不存在")
    samples = load_samples(path)
    if index < 0 or index >= len(samples):
        raise DatasetError("样本序号不存在")
    if not isinstance(sample, dict):
        raise DatasetError("样本必须是 JSON 对象")
    explicit_channel = str(sample.get("channel") or "").strip()
    try:
        normalized = normalize_record(sample, index, explicit_channel)
    except DatasetParseError as exc:
        raise DatasetError(f"样本格式错误：{exc}") from exc
    samples[index] = normalized
    write_samples(path, samples)
    _update_dataset_meta(dataset_id, samples, str(dataset.get("format") or "jsonl"), int(dataset.get("size_bytes") or 0))
    return normalized


def dataset_export_path(dataset_id: int, kind: str = "raw") -> Tuple[Path, str]:
    dataset = get_dataset(dataset_id)
    if not dataset:
        raise DatasetError("数据集不存在")
    name = str(dataset.get("name") or f"dataset-{dataset_id}")
    if kind == "samples":
        path = _samples_file(dataset_id)
        filename = f"{name}.jsonl"
    else:
        path = _source_file(dataset_id) or _samples_file(dataset_id)
        filename = f"{name}{path.suffix or '.jsonl'}"
    if not path.exists():
        raise DatasetError("数据集文件不存在")
    return path, filename
