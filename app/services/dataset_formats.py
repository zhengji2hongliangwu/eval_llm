"""数据集文件读取：JSONL / JSON / CSV / TXT-Markdown 解析与落盘。"""
from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

from .dataset_normalize import DatasetParseError, normalize_record

def _parse_jsonl_text(text: str, channel_override: str = "") -> List[Dict[str, Any]]:
    samples: List[Dict[str, Any]] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except Exception as exc:
            raise DatasetParseError(f"JSONL 第 {lineno} 行解析失败: {exc}") from exc
        samples.append(normalize_record(record, len(samples), channel_override))
    return samples


def _parse_json_payload(data: Any, channel_override: str = "") -> List[Dict[str, Any]]:
    if isinstance(data, dict):
        for key in ("data", "items", "samples", "records", "rows"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
        else:
            data = [data]
    if not isinstance(data, list):
        raise DatasetParseError("JSON 根节点必须是数组或包含 data/items/samples 的对象")
    return [normalize_record(item, idx, channel_override) for idx, item in enumerate(data)]


def _parse_csv_text(text: str, channel_override: str = "") -> List[Dict[str, Any]]:
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise DatasetParseError("CSV 缺少表头")
    samples = []
    for idx, row in enumerate(reader):
        clean = {str(k).strip(): v for k, v in row.items() if k is not None}
        if not any(str(v or "").strip() for v in clean.values()):
            continue
        samples.append(normalize_record(clean, len(samples), channel_override))
    return samples


def _parse_text_blocks(text: str, channel_override: str = "") -> List[Dict[str, Any]]:
    """把纯文本/Markdown 解析为 prompt + reference 样本。

    支持：
    - 空行分隔的块，块内 `Q: ... / A: ...` 或 `问题：... / 答案：...`
    - 每行 `prompt || reference`
    - 其余每块视为无参考答案的 prompt
    """
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text or "") if b.strip()]
    records: List[Dict[str, Any]] = []
    for block in blocks:
        if "||" in block and "\n" not in block.strip():
            left, right = block.split("||", 1)
            records.append({"prompt": left.strip(), "reference": right.strip()})
            continue
        prompt_lines: List[str] = []
        ref_lines: List[str] = []
        mode = None
        for raw_line in block.splitlines():
            line = raw_line.strip()
            if re.match(r"^(Q|question|问题|问)\s*[:：]\s*", line, re.I):
                mode = "q"
                prompt_lines.append(re.sub(r"^(Q|question|问题|问)\s*[:：]\s*", "", line, flags=re.I).strip())
            elif re.match(r"^(A|answer|答案|答)\s*[:：]\s*", line, re.I):
                mode = "a"
                ref_lines.append(re.sub(r"^(A|answer|答案|答)\s*[:：]\s*", "", line, flags=re.I).strip())
            elif mode == "q":
                prompt_lines.append(line)
            elif mode == "a":
                ref_lines.append(line)
            elif line and not line.startswith("#"):
                prompt_lines.append(line)
        prompt = "\n".join(p for p in prompt_lines if p).strip()
        reference = "\n".join(p for p in ref_lines if p).strip()
        if prompt or reference:
            records.append({"prompt": prompt, "reference": reference})
    return [normalize_record(rec, idx, channel_override) for idx, rec in enumerate(records)]


def parse_dataset_file(path: Path, channel_override: str = "") -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """解析数据集文件，返回 (samples, meta)。"""
    if not path.exists():
        raise DatasetParseError(f"文件不存在: {path}")
    raw = path.read_bytes()
    if not raw:
        raise DatasetParseError("数据集文件为空")
    text = _decode_text(raw)
    suffix = path.suffix.lower()
    fmt = suffix.lstrip(".") or "text"
    stripped = text.lstrip()

    try:
        if suffix in (".jsonl", ".ndjson"):
            samples = _parse_jsonl_text(text, channel_override)
        elif suffix == ".json":
            samples = _parse_json_payload(json.loads(text), channel_override)
        elif suffix == ".csv":
            samples = _parse_csv_text(text, channel_override)
        elif suffix in (".txt", ".md", ".markdown"):
            samples = _parse_text_blocks(text, channel_override)
        else:
            # 未知扩展名按 JSONL / JSON / 文本顺序尝试
            try:
                samples = _parse_jsonl_text(text, channel_override)
                fmt = "jsonl"
            except Exception:
                try:
                    samples = _parse_json_payload(json.loads(text), channel_override)
                    fmt = "json"
                except Exception:
                    samples = _parse_text_blocks(text, channel_override)
                    fmt = "text"
    except DatasetParseError:
        raise
    except Exception as exc:
        # 单个 JSON 数组文件有时被保存为 .jsonl，做一次兜底
        if stripped.startswith("["):
            try:
                samples = _parse_json_payload(json.loads(text), channel_override)
                fmt = "json"
            except Exception:
                raise DatasetParseError(f"数据集解析失败: {exc}") from exc
        else:
            raise DatasetParseError(f"数据集解析失败: {exc}") from exc

    if not samples:
        raise DatasetParseError("数据集中没有可用样本")
    return samples, {"format": fmt, "row_count": len(samples)}


def _decode_text(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def channel_counts(samples: List[Dict[str, Any]]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for sample in samples:
        channel = str(sample.get("channel") or "chat")
        counts[channel] = counts.get(channel, 0) + 1
    return counts


def write_samples(path: Path, samples: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for sample in samples:
            f.write(json.dumps(sample, ensure_ascii=False) + "\n")


def load_samples(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        raise DatasetParseError(f"数据集文件不存在: {path}")
    out = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out
