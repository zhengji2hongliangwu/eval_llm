"""SwanLab 集成接口：将评测结果上报到 SwanLab。"""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..services.swanlab_export import SwanlabError, push_evaluation_to_swanlab

router = APIRouter(prefix="/api/evaluations", tags=["swanlab"])


class SwanlabPushIn(BaseModel):
    token: Optional[str] = None
    project: Optional[str] = None
    workspace: Optional[str] = None
    mode: Optional[str] = None
    experiment_name: Optional[str] = None


@router.post("/{run_id}/swanlab")
def api_push_evaluation_swanlab(run_id: int, payload: Optional[SwanlabPushIn] = None):
    data = payload or SwanlabPushIn()
    try:
        return push_evaluation_to_swanlab(
            run_id,
            token=data.token or "",
            project=data.project or "",
            workspace=data.workspace if data.workspace is not None else "",
            mode=data.mode or "",
            experiment_name=data.experiment_name or "",
        )
    except SwanlabError as exc:
        code = 404 if "不存在" in str(exc) else 400
        raise HTTPException(code, str(exc)) from exc
