"""Chuẩn hoá chữ để so khớp trích dẫn: bỏ dấu, chữ thường, gộp khoảng trắng, bỏ ký tự markdown."""
from __future__ import annotations

import re
import unicodedata


def fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower()).replace("đ", "d")
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"-{3,}|:-+:?|[`*_>#|\[\]()\"“”'‘’]", " ", s)  # cả dòng phân cách bảng |---|
    return re.sub(r"\s+", " ", s).strip()


def quote_found(quote: str, text: str, min_len: int = 12) -> bool:
    """Câu trích có thật trong văn bản không (so sau khi chuẩn hoá). Câu quá ngắn coi như không chứng minh được."""
    q = fold(quote)
    if len(q) < min_len:
        return False
    if q in fold(text):
        return True
    # cho phép LLM rút gọn bằng "..." : mọi đoạn đủ dài đều phải có thật
    parts = [p for p in re.split(r"\s*(?:\.\.\.|…)\s*", q) if len(p) >= min_len]
    return bool(parts) and all(p in fold(text) for p in parts)


def line_of(quote: str, raw: str) -> int | None:
    """Số dòng (1-based) chứa đầu câu trích, để báo nguồn file:dòng."""
    head = fold(quote)[:40]
    for i, line in enumerate(raw.splitlines(), 1):
        if head[:25] and head[:25] in fold(line):
            return i
    return None


def keywords(s: str) -> set[str]:
    stop = {"cac", "cua", "va", "la", "co", "cho", "trong", "mot", "nhung", "duoc", "khong", "the", "and", "of", "to",
            "in", "a", "for", "voi", "nay", "do", "de", "khi", "neu", "phai", "moi", "tung", "it", "nhat"}
    return {w for w in re.findall(r"[a-z0-9]{3,}", fold(s)) if w not in stop}
