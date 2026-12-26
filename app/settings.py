"""平台运行配置：集中管理数据目录、上传限制与云存储默认参数。

所有配置均可通过环境变量覆盖，便于 Docker Compose / 本地开发 / 测试使用。
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import List


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "").strip() or default)
    except (TypeError, ValueError):
        return default


def _split_paths(raw: str) -> List[Path]:
    items = []
    for part in raw.replace(";", ":").split(":"):
        part = part.strip()
        if part:
            items.append(Path(part).expanduser().resolve())
    return items


BASE_DIR = Path(__file__).resolve().parent.parent


@dataclass
class Settings:
    base_dir: Path = BASE_DIR
    data_dir: Path = field(default_factory=lambda: Path(os.getenv("PLATFORM_DATA_DIR", str(BASE_DIR / "data"))).resolve())
    examples_dir: Path = field(default_factory=lambda: Path(os.getenv("PLATFORM_EXAMPLES_DIR", str(BASE_DIR / "examples"))).resolve())
    max_upload_mb: int = field(default_factory=lambda: _env_int("MAX_UPLOAD_MB", 50))
    max_dataset_rows: int = field(default_factory=lambda: _env_int("MAX_DATASET_ROWS", 100000))
    run_workers: int = field(default_factory=lambda: max(1, min(8, _env_int("RUN_WORKERS", 2))))
    default_timeout: float = field(default_factory=lambda: float(_env_int("MODEL_TIMEOUT_SECONDS", 60)))
    local_file_roots: List[Path] = field(default_factory=lambda: _split_paths(os.getenv(
        "LOCAL_FILE_ROOTS",
        f"{BASE_DIR / 'data' / 'local'}:{BASE_DIR / 'examples'}",
    )))

    # MinIO / S3（S3 兼容协议）
    minio_endpoint: str = field(default_factory=lambda: os.getenv("MINIO_ENDPOINT", "").strip())
    minio_access_key: str = field(default_factory=lambda: os.getenv("MINIO_ACCESS_KEY", "").strip())
    minio_secret_key: str = field(default_factory=lambda: os.getenv("MINIO_SECRET_KEY", "").strip())
    minio_bucket: str = field(default_factory=lambda: os.getenv("MINIO_BUCKET", "eval-datasets").strip())
    minio_region: str = field(default_factory=lambda: os.getenv("MINIO_REGION", "us-east-1").strip())
    minio_secure: bool = field(default_factory=lambda: _env_bool("MINIO_SECURE", False))

    # 阿里云 OSS
    oss_endpoint: str = field(default_factory=lambda: os.getenv("OSS_ENDPOINT", "").strip())
    oss_bucket: str = field(default_factory=lambda: os.getenv("OSS_BUCKET", "").strip())
    oss_access_key_id: str = field(default_factory=lambda: os.getenv("OSS_ACCESS_KEY_ID", "").strip())
    oss_access_key_secret: str = field(default_factory=lambda: os.getenv("OSS_ACCESS_KEY_SECRET", "").strip())

    # SwanLab 结果上报（可通过环境变量覆盖，Token 默认值按项目约定）
    swanlab_token: str = field(default_factory=lambda: (
        os.getenv("SWANLAB_TOKEN") or os.getenv("SWANLAB_API_KEY") or "Zu2D1H0CeWLxCwlGZjg7H"
    ).strip())
    swanlab_project: str = field(default_factory=lambda: os.getenv("SWANLAB_PROJECT", "eval-studio").strip())
    swanlab_workspace: str = field(default_factory=lambda: os.getenv("SWANLAB_WORKSPACE", "").strip())
    swanlab_mode: str = field(default_factory=lambda: os.getenv("SWANLAB_MODE", "online").strip())
    swanlab_auto_push: bool = field(default_factory=lambda: _env_bool("SWANLAB_AUTO_PUSH", False))

    def __post_init__(self) -> None:
        # 始终允许读取当前数据目录下的 local 子目录与示例目录
        for extra in (self.data_dir / "local", self.examples_dir):
            if extra not in self.local_file_roots:
                self.local_file_roots.append(extra)

    @property
    def db_path(self) -> Path:
        return self.data_dir / "platform.db"

    @property
    def datasets_dir(self) -> Path:
        return self.data_dir / "datasets"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def max_upload_bytes(self) -> int:
        return max(1, self.max_upload_mb) * 1024 * 1024

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.datasets_dir.mkdir(parents=True, exist_ok=True)
        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        local_root = self.data_dir / "local"
        local_root.mkdir(parents=True, exist_ok=True)
        os.makedirs(local_root, exist_ok=True)


settings = Settings()
settings.ensure_dirs()
