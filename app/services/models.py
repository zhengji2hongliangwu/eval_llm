"""模型配置 CRUD 与连接测试服务。"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .. import database as db
from .llm_client import test_connection


class ModelConfigError(Exception):
    pass


def mask_api_key(key: str) -> str:
    key = key or ""
    if not key:
        return ""
    if len(key) <= 8:
        return "*" * len(key)
    return f"{key[:4]}{'*' * 6}{key[-4:]}"


def model_to_public(row: Any) -> Dict[str, Any]:
    data = db.row_to_dict(row, ("headers", "extra_body", "params"))
    raw_key = data.pop("api_key", "") or ""
    data["has_api_key"] = bool(raw_key)
    data["api_key_masked"] = mask_api_key(raw_key)
    data["enabled"] = bool(data.get("enabled"))
    return data


def model_to_config(row: Any, include_secret: bool = True) -> Dict[str, Any]:
    data = db.row_to_dict(row, ("headers", "extra_body", "params"))
    if not include_secret:
        data.pop("api_key", None)
    return {
        "id": data.get("id"),
        "key": f"m{data.get('id')}",
        "name": data.get("name") or data.get("model") or f"model-{data.get('id')}",
        "provider": data.get("provider") or "openai_compatible",
        "base_url": data.get("base_url") or "",
        "api_key": data.get("api_key") or "",
        "model": data.get("model") or "",
        "temperature": data.get("temperature"),
        "max_tokens": data.get("max_tokens"),
        "params": data.get("params") or {},
        "thinking_mode": data.get("thinking_mode") or "",
        "prompt_prefix": data.get("prompt_prefix") or "",
        "prompt_suffix": data.get("prompt_suffix") or "",
        "headers": data.get("headers") or {},
        "extra_body": data.get("extra_body") or {},
    }


def _optional_float(value: Any) -> Optional[float]:
    if value is None or str(value).strip() == "":
        return None
    return float(value)


def _optional_int(value: Any) -> Optional[int]:
    if value is None or str(value).strip() == "":
        return None
    return int(value)


def list_models() -> List[Dict[str, Any]]:
    with db.db_read() as conn:
        rows = conn.execute("SELECT * FROM models ORDER BY id DESC").fetchall()
    return [model_to_public(r) for r in rows]


def get_model_row(model_id: int):
    with db.db_read() as conn:
        return conn.execute("SELECT * FROM models WHERE id=?", (model_id,)).fetchone()


def create_model(data: Dict[str, Any]) -> Dict[str, Any]:
    provider = (data.get("provider") or "openai_compatible").strip()
    if provider not in ("openai_compatible", "mock"):
        raise ModelConfigError("provider 只支持 openai_compatible 或 mock")
    name = (data.get("name") or "").strip()
    model = (data.get("model") or "").strip()
    base_url = (data.get("base_url") or "").strip()
    if provider == "mock" and not model:
        model = "mock-demo"
    if not name:
        name = model or "未命名模型"
    now = db.now_iso()
    with db.db_session() as conn:
        cur = conn.execute(
            """INSERT INTO models(name, provider, base_url, api_key, model, temperature, max_tokens,
               headers, extra_body, params, thinking_mode, prompt_prefix, prompt_suffix, enabled,
               created_at, updated_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                name, provider, base_url, str(data.get("api_key") or ""), model,
                _optional_float(data.get("temperature")),
                _optional_int(data.get("max_tokens")),
                db.jdumps(data.get("headers") or {}),
                db.jdumps(data.get("extra_body") or {}),
                db.jdumps(data.get("params") or {}),
                str(data.get("thinking_mode") or ""),
                str(data.get("prompt_prefix") or ""),
                str(data.get("prompt_suffix") or ""),
                1 if data.get("enabled", True) else 0, now, now,
            ),
        )
        model_id = cur.lastrowid
    row = get_model_row(model_id)
    return model_to_public(row)


def update_model(model_id: int, data: Dict[str, Any]) -> Dict[str, Any]:
    row = get_model_row(model_id)
    if not row:
        raise ModelConfigError("模型配置不存在")
    old = model_to_config(row, include_secret=True)
    updates: Dict[str, Any] = {}
    for field in ("name", "provider", "base_url", "model"):
        if field in data and data[field] is not None:
            updates[field] = str(data[field]).strip()
    for field in ("prompt_prefix", "prompt_suffix"):
        if field in data and data[field] is not None:
            updates[field] = str(data[field])
    if "api_key" in data and data["api_key"] is not None:
        updates["api_key"] = str(data["api_key"])
    if "temperature" in data:
        updates["temperature"] = _optional_float(data["temperature"])
    if "max_tokens" in data:
        updates["max_tokens"] = _optional_int(data["max_tokens"])
    if "params" in data and data["params"] is not None:
        updates["params"] = db.jdumps(data["params"])
    if "thinking_mode" in data and data["thinking_mode"] is not None:
        mode = str(data["thinking_mode"])
        if mode not in ("", "on", "off"):
            raise ModelConfigError("thinking_mode 只支持 ''、on 或 off")
        updates["thinking_mode"] = mode
    if "headers" in data and data["headers"] is not None:
        updates["headers"] = db.jdumps(data["headers"])
    if "extra_body" in data and data["extra_body"] is not None:
        updates["extra_body"] = db.jdumps(data["extra_body"])
    if "enabled" in data and data["enabled"] is not None:
        updates["enabled"] = 1 if data["enabled"] else 0

    provider = updates.get("provider", old.get("provider"))
    if provider not in ("openai_compatible", "mock"):
        raise ModelConfigError("provider 只支持 openai_compatible 或 mock")
    model_name = updates.get("model", old.get("model") or "")
    if provider == "mock" and not model_name:
        updates["model"] = "mock-demo"

    # 连接参数变化时重置测试状态
    reset_test = any(k in updates for k in ("provider", "base_url", "api_key", "model", "params", "thinking_mode", "prompt_prefix", "prompt_suffix"))
    if reset_test:
        updates["test_status"] = ""
        updates["test_message"] = ""
        updates["tested_at"] = ""
    if updates:
        fields = [f"{k}=?" for k in updates]
        vals = list(updates.values()) + [db.now_iso(), model_id]
        with db.db_session() as conn:
            conn.execute(
                f"UPDATE models SET {', '.join(fields)}, updated_at=? WHERE id=?", vals
            )
    return model_to_public(get_model_row(model_id))


def delete_model(model_id: int) -> None:
    row = get_model_row(model_id)
    if not row:
        raise ModelConfigError("模型配置不存在")
    with db.db_session() as conn:
        conn.execute("DELETE FROM models WHERE id=?", (model_id,))


def test_model_by_id(model_id: int) -> Dict[str, Any]:
    row = get_model_row(model_id)
    if not row:
        raise ModelConfigError("模型配置不存在")
    cfg = model_to_config(row)
    ok, message, latency = test_connection(cfg)
    now = db.now_iso()
    with db.db_session() as conn:
        conn.execute(
            "UPDATE models SET test_status=?, test_message=?, tested_at=? WHERE id=?",
            ("passed" if ok else "failed", message[:300], now, model_id),
        )
    return {
        "ok": ok,
        "message": message,
        "latency_ms": latency,
        "test_status": "passed" if ok else "failed",
        "tested_at": now,
    }


def test_model_config(data: Dict[str, Any]) -> Dict[str, Any]:
    """测试尚未保存的模型配置，不写入数据库。"""
    provider = (data.get("provider") or "openai_compatible").strip()
    cfg = {
        "provider": provider,
        "base_url": (data.get("base_url") or "").strip(),
        "api_key": str(data.get("api_key") or ""),
        "model": (data.get("model") or "").strip(),
        "temperature": _optional_float(data.get("temperature")),
        "max_tokens": _optional_int(data.get("max_tokens")),
        "params": data.get("params") or {},
        "thinking_mode": str(data.get("thinking_mode") or ""),
        "prompt_prefix": str(data.get("prompt_prefix") or ""),
        "prompt_suffix": str(data.get("prompt_suffix") or ""),
        "headers": data.get("headers") or {},
        "extra_body": data.get("extra_body") or {},
    }
    ok, message, latency = test_connection(cfg)
    return {"ok": ok, "message": message, "latency_ms": latency}
