"""健康检查、平台元信息与总览数据接口。"""
from __future__ import annotations

from fastapi import APIRouter

from .. import database as db
from ..settings import settings
from ..services.metrics import METRIC_LABELS

router = APIRouter(prefix="/api", tags=["meta"])
VERSION = "1.0.0"


@router.get("/health")
def health():
    try:
        with db.db_read() as conn:
            conn.execute("SELECT 1").fetchone()
        db_ok = True
    except Exception:  # noqa: BLE001
        db_ok = False
    return {"status": "ok" if db_ok else "degraded", "version": VERSION, "db": db_ok}


@router.get("/meta")
def meta():
    examples = []
    if settings.examples_dir.exists():
        for path in sorted(settings.examples_dir.glob("sample_*.jsonl")):
            examples.append({
                "id": path.stem,
                "name": path.stem.replace("sample_", "示例·"),
                "filename": path.name,
            })
    return {
        "version": VERSION,
        "max_upload_mb": settings.max_upload_mb,
        "local_file_roots": [str(p) for p in settings.local_file_roots],
        "cloud_defaults": {
            "minio_endpoint": settings.minio_endpoint,
            "minio_bucket": settings.minio_bucket,
            "minio_configured": bool(settings.minio_endpoint and settings.minio_access_key),
            "oss_endpoint": settings.oss_endpoint,
            "oss_bucket": settings.oss_bucket,
            "oss_configured": bool(settings.oss_endpoint and settings.oss_access_key_id),
        },
        "examples": examples,
        "metric_labels": METRIC_LABELS,
        "providers": ["openai_compatible", "mock"],
        "supported_sources": ["upload", "local", "minio", "s3", "aliyun_oss", "url"],
        "supported_formats": ["jsonl", "json", "csv", "txt", "md"],
        "run_workers": settings.run_workers,
        "swanlab_defaults": {
            "project": settings.swanlab_project,
            "workspace": settings.swanlab_workspace,
            "mode": settings.swanlab_mode,
            "token_configured": bool(settings.swanlab_token),
        },
    }


@router.get("/dashboard")
def dashboard():
    with db.db_read() as conn:
        dataset_count = conn.execute("SELECT COUNT(*) FROM datasets").fetchone()[0]
        model_count = conn.execute("SELECT COUNT(*) FROM models").fetchone()[0]
        passed_models = conn.execute("SELECT COUNT(*) FROM models WHERE test_status='passed'").fetchone()[0]
        eval_rows = conn.execute("SELECT * FROM evaluations ORDER BY id DESC LIMIT 8").fetchall()
        total_evals = conn.execute("SELECT COUNT(*) FROM evaluations").fetchone()[0]
        running_evals = conn.execute(
            "SELECT COUNT(*) FROM evaluations WHERE status IN ('pending','running')"
        ).fetchone()[0]
        datasets = conn.execute("SELECT * FROM datasets ORDER BY id DESC LIMIT 5").fetchall()

    recent = []
    for row in eval_rows:
        snapshots = db.jloads(row["models_snapshot"], []) or []
        summary = db.jloads(row["summary"], {}) or {}
        recent.append({
            "id": row["id"],
            "name": row["name"],
            "dataset_name": row["dataset_name"],
            "status": row["status"],
            "progress": db.jloads(row["progress"], {}) or {},
            "model_names": [m.get("name") or m.get("model") for m in snapshots],
            "leaderboard": summary.get("leaderboard") or [],
            "created_at": row["created_at"],
            "finished_at": row["finished_at"],
        })
    recent_datasets = [
        {
            "id": r["id"], "name": r["name"], "source_type": r["source_type"],
            "sample_count": r["sample_count"], "channels": db.jloads(r["channels"], {}) or {},
            "created_at": r["created_at"],
        }
        for r in datasets
    ]
    return {
        "stats": {
            "datasets": dataset_count,
            "models": model_count,
            "models_tested": passed_models,
            "evaluations": total_evals,
            "running": running_evals,
        },
        "recent_evaluations": recent,
        "recent_datasets": recent_datasets,
        "metric_labels": METRIC_LABELS,
    }
