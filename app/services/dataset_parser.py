"""数据集解析门面：兼容旧导入路径，实际实现拆分在 normalize/formats/split。"""
from __future__ import annotations

from .dataset_formats import (
    channel_counts,
    load_samples,
    parse_dataset_file,
    write_samples,
)
from .dataset_normalize import (
    DatasetParseError,
    extract_tool_calls_from_content,
    message_tool_calls,
    normalize_message,
    normalize_record,
    normalize_tool_calls,
    strip_tool_blocks,
)
from .dataset_split import prepare_eval_samples

__all__ = [
    "DatasetParseError",
    "normalize_tool_calls",
    "extract_tool_calls_from_content",
    "message_tool_calls",
    "strip_tool_blocks",
    "normalize_message",
    "normalize_record",
    "parse_dataset_file",
    "channel_counts",
    "write_samples",
    "load_samples",
    "prepare_eval_samples",
]
