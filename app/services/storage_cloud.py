"""云端/远程文件拉取：MinIO/S3、阿里云 OSS 与 HTTP URL。"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlparse

import httpx

from ..settings import settings
from .storage_base import StorageError, _check_size, _target_path

def _parse_cloud_uri(uri: str) -> Tuple[Optional[str], Optional[str]]:
    if not uri:
        return None, None
    parsed = urlparse(uri)
    if parsed.scheme in ("s3", "minio", "oss", "oss-cn"):
        bucket = parsed.netloc
        key = parsed.path.lstrip("/")
        return bucket or None, key or None
    return None, None


def download_url(url: str, filename_hint: str = "") -> Tuple[Path, int]:
    if not url or not re.match(r"^https?://", url.strip()):
        raise StorageError("URL 必须以 http:// 或 https:// 开头")
    url = url.strip()
    hint = filename_hint or Path(urlparse(url).path).name or "remote.jsonl"
    dest = _target_path(hint)
    total = 0
    try:
        with httpx.Client(timeout=60.0, follow_redirects=True) as client:
            with client.stream("GET", url) as resp:
                if resp.status_code >= 400:
                    raise StorageError(f"下载失败 HTTP {resp.status_code}")
                with dest.open("wb") as f:
                    for chunk in resp.iter_bytes():
                        if not chunk:
                            continue
                        total += len(chunk)
                        _check_size(total)
                        f.write(chunk)
    except StorageError:
        dest.unlink(missing_ok=True)
        raise
    except Exception as exc:  # noqa: BLE001
        dest.unlink(missing_ok=True)
        raise StorageError(f"URL 下载失败: {exc}") from exc
    if total == 0:
        dest.unlink(missing_ok=True)
        raise StorageError("下载内容为空")
    return dest, total


def _download_s3_like(payload: Dict[str, Any]) -> Tuple[Path, int]:
    try:
        import boto3  # type: ignore
        from botocore.exceptions import BotoCoreError, ClientError  # type: ignore
    except Exception as exc:  # noqa: BLE001
        raise StorageError("缺少 boto3 依赖，无法访问 MinIO/S3（请安装 requirements-platform.txt）") from exc

    provider = str(payload.get("provider") or "minio").lower()
    uri = str(payload.get("url") or payload.get("uri") or "").strip()
    uri_bucket, uri_key = _parse_cloud_uri(uri)
    bucket = str(payload.get("bucket") or uri_bucket or settings.minio_bucket or "").strip()
    object_key = str(payload.get("object_key") or payload.get("key") or uri_key or "").strip()
    if not bucket or not object_key:
        raise StorageError("缺少 bucket 或 object_key（可使用 s3://bucket/key 形式）")

    endpoint = str(payload.get("endpoint") or settings.minio_endpoint or "").strip()
    access_key = str(payload.get("access_key") or settings.minio_access_key or "").strip()
    secret_key = str(payload.get("secret_key") or settings.minio_secret_key or "").strip()
    region = str(payload.get("region") or settings.minio_region or "us-east-1").strip()
    if provider == "minio" and not endpoint:
        raise StorageError("MinIO 缺少 endpoint（可在请求中传入或配置 MINIO_ENDPOINT）")
    if not access_key or not secret_key:
        raise StorageError("缺少云存储访问凭证 access_key / secret_key")

    kwargs: Dict[str, Any] = {
        "aws_access_key_id": access_key,
        "aws_secret_access_key": secret_key,
        "region_name": region,
    }
    if endpoint:
        kwargs["endpoint_url"] = endpoint
    if provider == "minio" or payload.get("force_path_style"):
        from botocore.config import Config  # type: ignore

        kwargs["config"] = Config(s3={"addressing_style": "path"}, signature_version="s3v4")

    dest = _target_path(object_key)
    try:
        client = boto3.client("s3", **kwargs)
        client.download_file(bucket, object_key, str(dest))
    except (ClientError, BotoCoreError) as exc:  # type: ignore
        dest.unlink(missing_ok=True)
        raise StorageError(f"拉取 {provider.upper()} 对象失败: {exc}") from exc
    except Exception as exc:  # noqa: BLE001
        dest.unlink(missing_ok=True)
        raise StorageError(f"拉取 {provider.upper()} 对象失败: {exc}") from exc
    size = dest.stat().st_size
    _check_size(size)
    return dest, size


def _download_oss(payload: Dict[str, Any]) -> Tuple[Path, int]:
    try:
        import oss2  # type: ignore
    except Exception as exc:  # noqa: BLE001
        raise StorageError("缺少 oss2 依赖，无法访问阿里云 OSS（请安装 requirements-platform.txt）") from exc

    uri = str(payload.get("url") or payload.get("uri") or "").strip()
    uri_bucket, uri_key = _parse_cloud_uri(uri)
    endpoint = str(payload.get("endpoint") or settings.oss_endpoint or "").strip()
    bucket_name = str(payload.get("bucket") or uri_bucket or settings.oss_bucket or "").strip()
    object_key = str(payload.get("object_key") or payload.get("key") or uri_key or "").strip()
    access_key_id = str(payload.get("access_key") or settings.oss_access_key_id or "").strip()
    access_key_secret = str(payload.get("secret_key") or settings.oss_access_key_secret or "").strip()
    if not endpoint or not bucket_name or not object_key:
        raise StorageError("阿里云 OSS 缺少 endpoint / bucket / object_key")
    if not access_key_id or not access_key_secret:
        raise StorageError("缺少 OSS 访问凭证 access_key / secret_key")
    if not endpoint.startswith(("http://", "https://")):
        endpoint = f"https://{endpoint}"

    dest = _target_path(object_key)
    try:
        auth = oss2.Auth(access_key_id, access_key_secret)
        bucket = oss2.Bucket(auth, endpoint, bucket_name)
        bucket.get_object_to_file(object_key, str(dest))
    except Exception as exc:  # noqa: BLE001
        dest.unlink(missing_ok=True)
        raise StorageError(f"拉取阿里云 OSS 对象失败: {exc}") from exc
    size = dest.stat().st_size
    _check_size(size)
    return dest, size


def fetch_cloud_source(payload: Dict[str, Any]) -> Tuple[Path, int, str]:
    """按 provider 拉取云端/远程文件，返回 (本地文件, 大小, 脱敏后的来源 URI)。"""
    provider = str(payload.get("provider") or "url").lower().strip()
    if provider in ("minio", "s3", "s3_compatible"):
        dest, size = _download_s3_like(payload)
        bucket = str(payload.get("bucket") or _parse_cloud_uri(str(payload.get("url") or ""))[0] or settings.minio_bucket)
        key = str(payload.get("object_key") or payload.get("key") or _parse_cloud_uri(str(payload.get("url") or ""))[1] or dest.name)
        endpoint = str(payload.get("endpoint") or settings.minio_endpoint or "").rstrip("/")
        uri = f"{provider}://{bucket}/{key}"
        if endpoint:
            uri = f"{endpoint}/{bucket}/{key}"
        return dest, size, uri
    if provider in ("aliyun_oss", "oss", "aliyun"):
        dest, size = _download_oss(payload)
        uri = str(payload.get("url") or "").strip()
        if not uri:
            bucket = str(payload.get("bucket") or settings.oss_bucket or "")
            key = str(payload.get("object_key") or payload.get("key") or dest.name)
            uri = f"oss://{bucket}/{key}"
        return dest, size, uri
    if provider in ("url", "http", "https"):
        url = str(payload.get("url") or "").strip()
        dest, size = download_url(url, str(payload.get("filename") or ""))
        return dest, size, url
    raise StorageError(f"不支持的云存储来源: {provider}（支持 minio / s3 / aliyun_oss / url）")


def ensure_default_minio_bucket() -> bool:
    """容器启动时尝试创建默认 MinIO bucket；失败不阻塞应用启动。"""
    if not settings.minio_endpoint or not settings.minio_access_key or not settings.minio_secret_key:
        return False
    try:
        import boto3  # type: ignore
        from botocore.config import Config  # type: ignore

        client = boto3.client(
            "s3",
            endpoint_url=settings.minio_endpoint,
            aws_access_key_id=settings.minio_access_key,
            aws_secret_access_key=settings.minio_secret_key,
            region_name=settings.minio_region,
            config=Config(s3={"addressing_style": "path"}, signature_version="s3v4", connect_timeout=2, retries={"max_attempts": 1}),
        )
        bucket = settings.minio_bucket
        if bucket:
            try:
                client.head_bucket(Bucket=bucket)
            except Exception:  # noqa: BLE001
                client.create_bucket(Bucket=bucket)
        return True
    except Exception:  # noqa: BLE001
        return False
