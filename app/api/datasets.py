"""数据集接口：上传、本地路径、MinIO/S3、阿里云 OSS、URL 与示例导入。"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse

from ..schemas import DatasetCloudIn, DatasetExampleIn, DatasetLocalIn, DatasetRawIn, DatasetSampleIn
from ..services import storage
from ..services.dataset_raw import (
    dataset_export_path,
    read_dataset_raw,
    save_dataset_raw,
    update_dataset_sample,
)
from ..services.datasets import (
    DatasetError,
    create_dataset_from_path,
    delete_dataset,
    get_dataset,
    import_bundled_examples,
    list_datasets,
    preview_dataset,
)

router = APIRouter(prefix="/api/datasets", tags=["datasets"])


def _create_or_400(temp_path, filename: str, source_type: str, source_uri: str, name, channel) -> dict:
    try:
        return create_dataset_from_path(
            temp_path, original_filename=filename, source_type=source_type,
            source_uri=source_uri, name=name, channel_override=channel or "",
        )
    except DatasetError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("")
def api_list_datasets(q: str = Query("")):
    return list_datasets(q.strip())


@router.post("/upload")
async def api_upload_dataset(
    file: UploadFile = File(...),
    name: Optional[str] = Form(None),
    channel: Optional[str] = Form(None),
):
    content = await file.read()
    try:
        temp_path, _ = storage.save_upload_bytes(file.filename or "upload.jsonl", content)
    except storage.StorageError as exc:
        raise HTTPException(400, str(exc)) from exc
    dataset = _create_or_400(
        temp_path, file.filename or "upload.jsonl", "upload", file.filename or "upload.jsonl",
        name, channel,
    )
    return dataset


@router.post("/local")
def api_local_dataset(payload: DatasetLocalIn):
    try:
        temp_path, _ = storage.resolve_local_source(payload.path)
    except storage.StorageError as exc:
        raise HTTPException(400, str(exc)) from exc
    dataset = _create_or_400(
        temp_path, temp_path.name, "local", payload.path.strip(), payload.name, payload.channel,
    )
    return dataset


@router.post("/cloud")
def api_cloud_dataset(payload: DatasetCloudIn):
    data = payload.model_dump()
    try:
        temp_path, _, source_uri = storage.fetch_cloud_source(data)
    except storage.StorageError as exc:
        raise HTTPException(400, str(exc)) from exc
    hint = data.get("object_key") or data.get("key") or data.get("filename") or temp_path.name
    dataset = _create_or_400(
        temp_path, hint, payload.provider, source_uri, payload.name, payload.channel,
    )
    return dataset


@router.post("/example")
def api_import_example(payload: Optional[DatasetExampleIn] = None):
    try:
        created = import_bundled_examples((payload.example if payload else "") or "")
    except DatasetError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "created": created, "count": len(created)}


@router.get("/{dataset_id}")
def api_get_dataset(dataset_id: int):
    dataset = get_dataset(dataset_id)
    if not dataset:
        raise HTTPException(404, "数据集不存在")
    return dataset


@router.get("/{dataset_id}/preview")
def api_preview_dataset(
    dataset_id: int,
    limit: int = Query(20, ge=1, le=100),
    page: int = Query(1, ge=1),
    q: str = Query(""),
    channel: str = Query(""),
):
    dataset = get_dataset(dataset_id)
    if not dataset:
        raise HTTPException(404, "数据集不存在")
    try:
        res = preview_dataset(dataset_id, limit=limit, q=q, channel=channel, page=page)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"读取预览失败: {exc}") from exc
    return {"dataset": dataset, **res}


def _dataset_error_code(exc: DatasetError) -> int:
    return 404 if "不存在" in str(exc) else 400


@router.get("/{dataset_id}/raw")
def api_dataset_raw(dataset_id: int):
    try:
        return read_dataset_raw(dataset_id)
    except DatasetError as exc:
        raise HTTPException(_dataset_error_code(exc), str(exc)) from exc


@router.put("/{dataset_id}/raw")
def api_save_dataset_raw(dataset_id: int, payload: DatasetRawIn):
    try:
        return save_dataset_raw(dataset_id, payload.content)
    except DatasetError as exc:
        raise HTTPException(_dataset_error_code(exc), str(exc)) from exc


@router.put("/{dataset_id}/samples/{index}")
def api_update_dataset_sample(dataset_id: int, index: int, payload: DatasetSampleIn):
    try:
        return {"ok": True, "sample": update_dataset_sample(dataset_id, index, payload.sample)}
    except DatasetError as exc:
        raise HTTPException(_dataset_error_code(exc), str(exc)) from exc


@router.get("/{dataset_id}/download")
def api_download_dataset(dataset_id: int, kind: str = Query("raw", pattern="^(raw|samples)$")):
    try:
        path, filename = dataset_export_path(dataset_id, kind)
    except DatasetError as exc:
        raise HTTPException(_dataset_error_code(exc), str(exc)) from exc
    return FileResponse(str(path), filename=filename, media_type="application/octet-stream")


@router.delete("/{dataset_id}")
def api_delete_dataset(dataset_id: int):
    try:
        delete_dataset(dataset_id)
    except DatasetError as exc:
        code = 404 if "不存在" in str(exc) else 409
        raise HTTPException(code, str(exc)) from exc
    return {"ok": True}
