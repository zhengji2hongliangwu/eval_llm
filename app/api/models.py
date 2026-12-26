"""模型配置接口：CRUD 与连接测试。"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from ..schemas import ModelIn, ModelUpdate
from ..services.models import (
    ModelConfigError,
    create_model,
    delete_model,
    get_model_row,
    list_models,
    test_model_by_id,
    test_model_config,
    update_model,
)

router = APIRouter(prefix="/api/models", tags=["models"])


@router.get("")
def api_list_models():
    return list_models()


@router.post("")
def api_create_model(payload: ModelIn):
    try:
        return create_model(payload.model_dump())
    except ModelConfigError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/test")
def api_test_model_config(payload: ModelIn, model_id: Optional[int] = Query(None)):
    """测试未保存的模型配置（不落库）；编辑时可用已保存的 API Key。"""
    data = payload.model_dump()
    if model_id and not data.get("api_key"):
        row = get_model_row(model_id)
        if row:
            data["api_key"] = row["api_key"]
    try:
        return test_model_config(data)
    except ModelConfigError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.put("/{model_id}")
def api_update_model(model_id: int, payload: ModelUpdate):
    try:
        return update_model(model_id, payload.model_dump(exclude_unset=True))
    except ModelConfigError as exc:
        code = 404 if "不存在" in str(exc) else 400
        raise HTTPException(code, str(exc)) from exc


@router.delete("/{model_id}")
def api_delete_model(model_id: int):
    try:
        delete_model(model_id)
    except ModelConfigError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"ok": True}


@router.post("/{model_id}/test")
def api_test_model(model_id: int):
    try:
        return test_model_by_id(model_id)
    except ModelConfigError as exc:
        code = 404 if "不存在" in str(exc) else 400
        raise HTTPException(code, str(exc)) from exc
