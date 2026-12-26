"""存储门面：统一导出本地上传、本地路径与云存储拉取接口。"""
from __future__ import annotations

from .storage_base import (
    StorageError,
    resolve_local_source,
    save_upload_bytes,
)
from .storage_cloud import (
    download_url,
    ensure_default_minio_bucket,
    fetch_cloud_source,
)

__all__ = [
    "StorageError",
    "save_upload_bytes",
    "resolve_local_source",
    "download_url",
    "fetch_cloud_source",
    "ensure_default_minio_bucket",
]
