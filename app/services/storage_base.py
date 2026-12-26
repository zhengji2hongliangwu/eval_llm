"""本地文件存储基础：路径校验、大小限制与临时文件管理。"""
from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import Tuple

from ..settings import settings

class StorageError(Exception):
    """文件拉取/校验失败。"""


def _safe_name(name: str, default: str = "dataset") -> str:
    base = Path(name or default).name.strip() or default
    base = re.sub(r"[^\w.\-\u4e00-\u9fff]+", "_", base)
    return base[:120] or default


def _suffix_for(name: str) -> str:
    suffix = Path(name or "").suffix.lower()
    return suffix if re.fullmatch(r"\.[a-z0-9]{1,8}", suffix or "") else ".jsonl"


def _target_path(filename_hint: str) -> Path:
    settings.ensure_dirs()
    return settings.uploads_dir / f"{uuid.uuid4().hex}_{_safe_name(filename_hint)}"


def _check_size(size: int) -> None:
    if size > settings.max_upload_bytes:
        limit_mb = settings.max_upload_mb
        raise StorageError(f"文件大小 {size / 1024 / 1024:.1f}MB 超过限制 {limit_mb}MB")


def save_upload_bytes(filename: str, content: bytes) -> Tuple[Path, int]:
    if not content:
        raise StorageError("上传文件为空")
    _check_size(len(content))
    dest = _target_path(filename)
    dest.write_bytes(content)
    return dest, len(content)


def resolve_local_source(raw_path: str) -> Tuple[Path, int]:
    """校验并复制用户指定的本地文件路径（限制在 LOCAL_FILE_ROOTS 内）。"""
    if not raw_path or not raw_path.strip():
        raise StorageError("本地文件路径不能为空")
    src = Path(raw_path.strip()).expanduser()
    if not src.is_absolute():
        # 相对路径按允许根目录依次尝试
        candidates = [root / src for root in settings.local_file_roots]
        src = next((c for c in candidates if c.exists()), src)
    try:
        src = src.resolve()
    except Exception as exc:  # noqa: BLE001
        raise StorageError(f"无法解析本地路径: {exc}") from exc
    allowed = any(src == root or src.is_relative_to(root) for root in settings.local_file_roots)
    if not allowed:
        roots = ", ".join(str(r) for r in settings.local_file_roots)
        raise StorageError(f"路径不在允许访问的根目录内: {src}；允许目录：{roots}")
    if not src.exists() or not src.is_file():
        raise StorageError(f"本地文件不存在: {src}")
    size = src.stat().st_size
    _check_size(size)
    if size <= 0:
        raise StorageError("本地文件为空")
    dest = _target_path(src.name)
    dest.write_bytes(src.read_bytes())
    return dest, size
