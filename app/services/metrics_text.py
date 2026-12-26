"""文本类指标：BLEU、ROUGE、ExactMatch（纯 Python，可选 jieba 中文分词）。"""
from __future__ import annotations

import math
import re
from typing import Dict, List, Optional

try:  # 中文分词可选依赖
    import logging
    import jieba  # type: ignore

    jieba.setLogLevel(logging.WARNING)
    _HAS_JIEBA = True
except Exception:  # noqa: BLE001
    _HAS_JIEBA = False

_WORD_RE = re.compile(r"[a-zA-Z0-9_]+|[\u4e00-\u9fff]", re.UNICODE)
_TOKEN_CACHE: Dict[str, List[str]] = {}


def tokenize(text: str) -> List[str]:
    text = str(text or "").strip()
    if not text:
        return []
    if text in _TOKEN_CACHE:
        return _TOKEN_CACHE[text]
    has_cjk = any("\u4e00" <= ch <= "\u9fff" for ch in text)
    if has_cjk and _HAS_JIEBA:
        tokens = [t.strip() for t in jieba.cut(text) if t.strip()]
    else:
        tokens = _WORD_RE.findall(text.lower())
    if len(_TOKEN_CACHE) < 50000:
        _TOKEN_CACHE[text] = tokens
    return tokens


def _safe_div(a: float, b: float) -> float:
    return a / b if b else 0.0


def _ngrams(tokens: List[str], n: int) -> Dict[tuple, int]:
    counts: Dict[tuple, int] = {}
    for i in range(len(tokens) - n + 1):
        gram = tuple(tokens[i : i + n])
        counts[gram] = counts.get(gram, 0) + 1
    return counts


def bleu_ngram(hyp: List[str], ref: List[str], n: int) -> float:
    if not hyp or not ref or len(hyp) < n or len(ref) < n:
        return 0.0
    hyp_grams = _ngrams(hyp, n)
    ref_grams = _ngrams(ref, n)
    total = sum(hyp_grams.values())
    if total == 0:
        return 0.0
    matches = sum(min(c, ref_grams.get(g, 0)) for g, c in hyp_grams.items())
    precision = _safe_div(matches, total)
    # brevity penalty
    bp = 1.0 if len(hyp) >= len(ref) else math.exp(1 - len(ref) / max(1, len(hyp)))
    return round(precision * bp, 4)


def _rouge_prf(matches: float, hyp_total: float, ref_total: float) -> Dict[str, float]:
    p = round(_safe_div(matches, hyp_total), 4)
    r = round(_safe_div(matches, ref_total), 4)
    f = round(_safe_div(2 * p * r, p + r), 4) if p + r else 0.0
    return {"P": p, "R": r, "F": f}


def _lcs_length(a: List[str], b: List[str]) -> int:
    if not a or not b:
        return 0
    # 控制 O(n*m) 规模
    if len(a) * len(b) > 4_000_000:
        a = a[:1500]
        b = b[:1500]
    prev = [0] * (len(b) + 1)
    for x in a:
        cur = [0] * (len(b) + 1)
        for j, y in enumerate(b, 1):
            if x == y:
                cur[j] = prev[j - 1] + 1
            else:
                cur[j] = prev[j] if prev[j] >= cur[j - 1] else cur[j - 1]
        prev = cur
    return prev[-1]


def compute_text_metrics(hypothesis: str, reference: str) -> Dict[str, Optional[float]]:
    hyp_text = str(hypothesis or "").strip()
    ref_text = str(reference or "").strip()
    metrics: Dict[str, Optional[float]] = {}
    names = [
        "BLEU-1", "BLEU-2", "BLEU-3", "BLEU-4",
        "Rouge-1-P", "Rouge-1-R", "Rouge-1-F",
        "Rouge-2-P", "Rouge-2-R", "Rouge-2-F",
        "Rouge-L-P", "Rouge-L-R", "Rouge-L-F",
        "ExactMatch",
    ]
    if not hyp_text and not ref_text:
        return {name: None for name in names}
    hyp_tokens = tokenize(hyp_text)
    ref_tokens = tokenize(ref_text)
    for n in range(1, 5):
        metrics[f"BLEU-{n}"] = bleu_ngram(hyp_tokens, ref_tokens, n)

    hyp1, ref1 = _ngrams(hyp_tokens, 1), _ngrams(ref_tokens, 1)
    matches1 = sum(min(c, ref1.get(g, 0)) for g, c in hyp1.items())
    for k, v in _rouge_prf(matches1, sum(hyp1.values()), sum(ref1.values())).items():
        metrics[f"Rouge-1-{k}"] = v

    hyp2, ref2 = _ngrams(hyp_tokens, 2), _ngrams(ref_tokens, 2)
    matches2 = sum(min(c, ref2.get(g, 0)) for g, c in hyp2.items())
    for k, v in _rouge_prf(matches2, sum(hyp2.values()), sum(ref2.values())).items():
        metrics[f"Rouge-2-{k}"] = v

    lcs = _lcs_length(hyp_tokens, ref_tokens)
    for k, v in _rouge_prf(lcs, len(hyp_tokens), len(ref_tokens)).items():
        metrics[f"Rouge-L-{k}"] = v

    metrics["ExactMatch"] = 1.0 if hyp_text.strip().lower() == ref_text.strip().lower() else 0.0
    return metrics
