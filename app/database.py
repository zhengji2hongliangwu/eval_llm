"""SQLite 数据访问层：建表、连接与 JSON 序列化辅助。"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, Iterator

from .settings import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS datasets (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  source_type TEXT NOT NULL,
  source_uri TEXT DEFAULT '',
  format TEXT DEFAULT 'jsonl',
  size_bytes INTEGER DEFAULT 0,
  sample_count INTEGER DEFAULT 0,
  channels TEXT DEFAULT '{}',
  status TEXT DEFAULT 'ready',
  error TEXT DEFAULT '',
  meta TEXT DEFAULT '{}',
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS models (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  provider TEXT DEFAULT 'openai_compatible',
  base_url TEXT DEFAULT '',
  api_key TEXT DEFAULT '',
  model TEXT DEFAULT '',
  temperature REAL DEFAULT 0.0,
  max_tokens INTEGER DEFAULT 1024,
  headers TEXT DEFAULT '{}',
  extra_body TEXT DEFAULT '{}',
  params TEXT DEFAULT '{}',
  thinking_mode TEXT DEFAULT '',
  prompt_prefix TEXT DEFAULT '',
  prompt_suffix TEXT DEFAULT '',
  enabled INTEGER DEFAULT 1,
  test_status TEXT DEFAULT '',
  test_message TEXT DEFAULT '',
  tested_at TEXT DEFAULT '',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evaluations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  dataset_id INTEGER NOT NULL,
  dataset_name TEXT DEFAULT '',
  models_snapshot TEXT DEFAULT '[]',
  judge_snapshot TEXT DEFAULT 'null',
  config TEXT DEFAULT '{}',
  status TEXT DEFAULT 'pending',
  progress TEXT DEFAULT '{}',
  summary TEXT DEFAULT '{}',
  swanlab TEXT DEFAULT '{}',
  error TEXT DEFAULT '',
  pinned INTEGER DEFAULT 0,
  sort_order INTEGER DEFAULT 0,
  created_at TEXT NOT NULL,
  started_at TEXT,
  finished_at TEXT,
  FOREIGN KEY(dataset_id) REFERENCES datasets(id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS evaluation_samples (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  evaluation_id INTEGER NOT NULL,
  model_key TEXT NOT NULL,
  model_name TEXT NOT NULL,
  sample_index INTEGER NOT NULL,
  sample_uid TEXT DEFAULT '',
  dataset_id INTEGER DEFAULT 0,
  dataset_name TEXT DEFAULT '',
  source_index INTEGER DEFAULT 0,
  channel TEXT DEFAULT 'chat',
  gold TEXT DEFAULT '{}',
  meta TEXT DEFAULT '{}',
  input_messages TEXT DEFAULT '[]',
  tools TEXT DEFAULT '[]',
  reference TEXT DEFAULT '{}',
  prediction TEXT DEFAULT '{}',
  metrics TEXT DEFAULT '{}',
  extra TEXT DEFAULT '{}',
  latency_ms REAL DEFAULT 0,
  prompt_tokens INTEGER DEFAULT 0,
  completion_tokens INTEGER DEFAULT 0,
  total_tokens INTEGER DEFAULT 0,
  error TEXT DEFAULT '',
  created_at TEXT NOT NULL,
  FOREIGN KEY(evaluation_id) REFERENCES evaluations(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_eval_samples_eval ON evaluation_samples(evaluation_id);
CREATE INDEX IF NOT EXISTS idx_eval_samples_model ON evaluation_samples(evaluation_id, model_key);
CREATE INDEX IF NOT EXISTS idx_evaluations_dataset ON evaluations(dataset_id);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def get_conn() -> sqlite3.Connection:
    settings.ensure_dirs()
    conn = sqlite3.connect(str(settings.db_path), timeout=60.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    # 平台允许两个评测任务并行执行；适度提高写等待时间，避免并发写 evaluation_samples 时 busy 报错
    conn.execute("PRAGMA busy_timeout = 60000")
    return conn


@contextmanager
def db_session() -> Iterator[sqlite3.Connection]:
    conn = get_conn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def db_read() -> Iterator[sqlite3.Connection]:
    conn = get_conn()
    try:
        yield conn
    finally:
        conn.close()


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, ddl: str) -> None:
    cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if cols and column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def _migrate_columns(conn: sqlite3.Connection) -> None:
    """兼容已有 SQLite 数据库：增量补齐新增字段。"""
    _ensure_column(conn, "evaluation_samples", "gold", "TEXT DEFAULT '{}'")
    _ensure_column(conn, "evaluation_samples", "meta", "TEXT DEFAULT '{}'")
    _ensure_column(conn, "evaluation_samples", "dataset_id", "INTEGER DEFAULT 0")
    _ensure_column(conn, "evaluation_samples", "dataset_name", "TEXT DEFAULT ''")
    _ensure_column(conn, "models", "params", "TEXT DEFAULT '{}'")
    _ensure_column(conn, "models", "thinking_mode", "TEXT DEFAULT ''")
    _ensure_column(conn, "models", "prompt_prefix", "TEXT DEFAULT ''")
    _ensure_column(conn, "models", "prompt_suffix", "TEXT DEFAULT ''")
    _ensure_column(conn, "evaluations", "swanlab", "TEXT DEFAULT '{}'")
    _ensure_column(conn, "evaluations", "pinned", "INTEGER DEFAULT 0")
    _ensure_column(conn, "evaluations", "sort_order", "INTEGER DEFAULT 0")


def init_db() -> None:
    conn = get_conn()
    try:
        conn.executescript(SCHEMA)
        _migrate_columns(conn)
        conn.commit()
    finally:
        conn.close()


def jdumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def jloads(value: Any, default: Any = None) -> Any:
    if value is None or value == "":
        return default
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except Exception:
        return default


def row_to_dict(row: sqlite3.Row, json_fields: tuple = ()) -> Dict[str, Any]:
    data = dict(row)
    for field in json_fields:
        if field in data:
            default: Any = [] if field in ("tools", "input_messages", "models_snapshot") else {}
            if field == "judge_snapshot":
                default = None
            data[field] = jloads(data[field], default)
    return data


def recover_interrupted_evaluations() -> int:
    """服务重启时把未完成的任务标记为失败，避免长期 pending/running。"""
    with db_session() as conn:
        cur = conn.execute(
            "UPDATE evaluations SET status='failed', error=?, finished_at=? "
            "WHERE status IN ('pending','running')",
            ("服务重启导致评测中断，请重新发起评测", now_iso()),
        )
        return cur.rowcount
