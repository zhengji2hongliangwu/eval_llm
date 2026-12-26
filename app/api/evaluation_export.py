"""评测结果导出：逐样本 CSV/JSONL 与汇总指标 CSV/JSONL。"""
from __future__ import annotations

import csv
import io
import json
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from fastapi.responses import Response

from .. import database as db
from ..services.evaluator import build_run_summary
from ..services.metrics import ALL_METRICS, METRIC_LABELS
from ..services.sample_labels import filter_rows_by_labels
from ..services.sample_metric_filters import apply_metric_filters

SAMPLE_JSON_FIELDS = (
    "gold", "meta", "input_messages", "tools", "reference", "prediction", "metrics", "extra",
)


def _download_headers(filename: str) -> Dict[str, str]:
    return {"Content-Disposition": f'attachment; filename="{filename}"'}


def _sample_item(row: Any) -> Dict[str, Any]:
    return db.row_to_dict(row, SAMPLE_JSON_FIELDS)


def export_evaluation(
    run_id: int,
    format: str = "csv",
    kind: str = "samples",
    filters: Optional[Dict[str, List[str]]] = None,
    metric_filters: Optional[List[Dict[str, Any]]] = None,
) -> Response:
    suffix = "_filtered" if (filters or metric_filters) else ""
    with db.db_read() as conn:
        eval_row = conn.execute("SELECT * FROM evaluations WHERE id=?", (run_id,)).fetchone()
        if not eval_row:
            raise HTTPException(404, "评测任务不存在")
        if kind == "summary":
            snapshots = db.jloads(eval_row["models_snapshot"], []) or []
            config = db.jloads(eval_row["config"], {}) or {}
            if filters or metric_filters:
                summary = build_run_summary(
                    run_id, snapshots, config, filters=filters, metric_filters=metric_filters,
                )
            else:
                summary = db.jloads(eval_row["summary"], {}) or build_run_summary(run_id, snapshots, config)
            return _export_summary(run_id, summary, format, suffix)
        rows = conn.execute(
            "SELECT * FROM evaluation_samples WHERE evaluation_id=? ORDER BY model_key, sample_index",
            (run_id,),
        ).fetchall()

    if filters:
        rows = filter_rows_by_labels(rows, filters)
    rows = apply_metric_filters(rows, metric_filters)
    if format == "jsonl":
        lines = [json.dumps(_sample_item(row), ensure_ascii=False) for row in rows]
        return Response(
            content="\n".join(lines) + ("\n" if lines else ""),
            media_type="application/x-ndjson; charset=utf-8",
            headers=_download_headers(f"evaluation_{run_id}_samples{suffix}.jsonl"),
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    header = [
        "evaluation_id", "model_key", "model_name", "sample_index", "sample_uid", "channel",
        "dataset_name",
        "reference_text", "prediction_text", "latency_ms", "prompt_tokens", "completion_tokens",
        "total_tokens", "error", *ALL_METRICS, "gold_json", "meta_json", "input_messages_json", "tools_json",
        "reference_json", "prediction_json", "extra_json",
    ]
    writer.writerow(header)
    for row in rows:
        item = _sample_item(row)
        metrics = item["metrics"] or {}
        writer.writerow([
            run_id, item["model_key"], item["model_name"], item["sample_index"],
            item["sample_uid"], item["channel"], item.get("dataset_name", ""),
            str((item["reference"] or {}).get("content") or ""),
            str((item["prediction"] or {}).get("content") or ""),
            item["latency_ms"], item["prompt_tokens"], item["completion_tokens"],
            item["total_tokens"], item["error"],
            *[metrics.get(name, "") for name in ALL_METRICS],
            json.dumps(item["gold"], ensure_ascii=False),
            json.dumps(item.get("meta") or {}, ensure_ascii=False),
            json.dumps(item["input_messages"], ensure_ascii=False),
            json.dumps(item["tools"], ensure_ascii=False),
            json.dumps(item["reference"], ensure_ascii=False),
            json.dumps(item["prediction"], ensure_ascii=False),
            json.dumps(item["extra"], ensure_ascii=False),
        ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers=_download_headers(f"evaluation_{run_id}_samples{suffix}.csv"),
    )


def _export_summary(
    run_id: int, summary: Dict[str, Any], fmt: str, suffix: str = ""
) -> Response:
    models = summary.get("models") or []
    if fmt == "jsonl":
        lines = []
        for model in models:
            for channel, ch_info in (model.get("channels") or {}).items():
                for metric, score in (ch_info.get("metrics") or {}).items():
                    lines.append(json.dumps({
                        "evaluation_id": run_id,
                        "model": model.get("name"),
                        "channel": channel,
                        "metric": metric,
                        "label": METRIC_LABELS.get(metric, metric),
                        "score": score,
                    }, ensure_ascii=False))
        return Response(
            content="\n".join(lines) + ("\n" if lines else ""),
            media_type="application/x-ndjson; charset=utf-8",
            headers=_download_headers(f"evaluation_{run_id}_summary{suffix}.jsonl"),
        )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["evaluation_id", "model", "channel", "metric", "metric_label", "score", "count"])
    for model in models:
        for channel, ch_info in (model.get("channels") or {}).items():
            counts = ch_info.get("metric_counts") or {}
            for metric, score in (ch_info.get("metrics") or {}).items():
                writer.writerow([
                    run_id, model.get("name"), channel, metric,
                    METRIC_LABELS.get(metric, metric), score, counts.get(metric, ""),
                ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers=_download_headers(f"evaluation_{run_id}_summary{suffix}.csv"),
    )
