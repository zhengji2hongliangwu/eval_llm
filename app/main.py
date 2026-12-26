"""FastAPI 入口：初始化数据库、注册 API、挂载静态前端。

本地启动：
    uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
Docker 启动见 docker-compose.yml。
"""
from __future__ import annotations

import logging
import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import database as db
from .api import datasets, evaluations, evaluation_order, evaluation_samples, meta, models, swanlab
from .services import storage
from .services.models import create_model, list_models
from .settings import BASE_DIR, settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("eval-platform")
STATIC_DIR = BASE_DIR / "app" / "static"


def seed_defaults() -> None:
    """首次启动时写入演示模型与（可选）环境变量指定的默认模型。"""
    if list_models():
        return
    if os.getenv("ENABLE_MOCK_MODEL", "1").strip() not in ("0", "false", "False"):
        try:
            create_model({
                "name": "演示模型（Mock）",
                "provider": "mock",
                "model": "mock-demo",
                "temperature": 0.0,
                "max_tokens": 1024,
                "enabled": True,
            })
        except Exception as exc:  # noqa: BLE001
            logger.warning("创建演示模型失败: %s", exc)
    base_url = os.getenv("DEFAULT_LLM_BASE_URL", "").strip()
    if base_url:
        try:
            create_model({
                "name": os.getenv("DEFAULT_LLM_NAME", "默认模型"),
                "provider": "openai_compatible",
                "base_url": base_url,
                "api_key": os.getenv("DEFAULT_LLM_API_KEY", ""),
                "model": os.getenv("DEFAULT_LLM_MODEL", ""),
                "temperature": float(os.getenv("DEFAULT_LLM_TEMPERATURE", "0") or 0),
                "max_tokens": int(os.getenv("DEFAULT_LLM_MAX_TOKENS", "1024") or 1024),
            })
        except Exception as exc:  # noqa: BLE001
            logger.warning("创建默认模型失败: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.ensure_dirs()
    db.init_db()
    recovered = db.recover_interrupted_evaluations()
    if recovered:
        logger.info("已将 %s 个中断任务标记为 failed", recovered)
    seed_defaults()
    # 异步尝试初始化 MinIO bucket，不阻塞服务启动
    threading.Thread(target=storage.ensure_default_minio_bucket, daemon=True).start()
    yield


app = FastAPI(
    title="Eval LLM Platform",
    description="模型评测平台：支持上传 / 本地路径 / MinIO / S3 / 阿里云 OSS 文件评测，提供数据集、模型与评测任务管理 API。",
    version=meta.VERSION,
    lifespan=lifespan,
)

for module in (datasets, models, evaluation_order, evaluations, evaluation_samples, meta, swanlab):
    app.include_router(module.router)


@app.get("/", include_in_schema=False)
def index():
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        return JSONResponse({"message": "前端静态文件缺失"}, status_code=500)
    return FileResponse(str(index_file), headers={"Cache-Control": "no-store, no-cache, must-revalidate"})


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    icon = STATIC_DIR / "favicon.svg"
    if icon.exists():
        return FileResponse(str(icon), media_type="image/svg+xml")
    return JSONResponse({}, status_code=404)


class NoCacheStaticFiles(StaticFiles):
    """静态资源禁止浏览器强缓存，避免前端更新后仍加载旧模块。"""

    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        return response


if STATIC_DIR.exists():
    # 版本化挂载：index.html 引用 /static/v20/...，前端更新后整张 ES Module 依赖图一起换 URL，避免旧缓存
    for ver in ("v20", "v19", "v18", "v17", "v16", "v15", "v14", "v13", "v12", "v11", "v10", "v9", "v8", "v7", "v6", "v5", "v4", "v3", "v2"):
        app.mount(f"/static/{ver}", NoCacheStaticFiles(directory=str(STATIC_DIR)), name=f"static_{ver}")
    app.mount("/static", NoCacheStaticFiles(directory=str(STATIC_DIR)), name="static")
