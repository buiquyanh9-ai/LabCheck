"""Rút checklist yêu cầu từ file đề. Mỗi mục phải kèm câu trích NGUYÊN VĂN; code kiểm câu trích có thật (chống bịa)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .repo import Doc
from .text import fold, line_of, quote_found

SYSTEM = """Bạn đọc đề bài lab và liệt kê những gì học viên PHẢI NỘP hoặc PHẢI CÓ trong bài để không bị trừ điểm.
Chỉ lấy yêu cầu với bài nộp (file, mục báo cáo, nội dung, cách đặt tên, số lượng tối thiểu). Bỏ qua hướng dẫn chung,
lời giới thiệu, lịch học, quy định hành vi. Không tự nghĩ thêm yêu cầu.
Mỗi mục:
- "requirement": mô tả ngắn yêu cầu (tiếng Việt)
- "type": "file" (phải có file/thư mục cụ thể) | "content" (báo cáo phải có mục/nội dung) | "naming" (quy tắc tên)
  | "process" (việc làm ngoài repo: nộp link LMS, đúng hạn, mở PR, trình bày trên lớp) | "other"
- "target": đường dẫn file/thư mục nếu type=file (ví dụ report/individual/MSSV_HoTen.md), không thì null
- "quote": câu NGUYÊN VĂN trong đề chứng minh yêu cầu này (chép đúng từng chữ, 1 câu, tối đa 200 ký tự)
Trả JSON {"items": [...]} tối đa 25 mục."""

MAX_CHARS = 9000


@dataclass
class Item:
    id: str
    requirement: str
    type: str
    target: str | None
    quote: str
    source: str
    line: int | None = None
    extra: dict = field(default_factory=dict)


def _chunks(text: str) -> list[str]:
    """Cắt theo heading cấp 1-2, gộp lại sao cho mỗi phần <= MAX_CHARS."""
    parts = re.split(r"(?m)^(?=#{1,2} )", text)
    out, cur = [], ""
    for p in parts:
        if len(cur) + len(p) > MAX_CHARS and cur:
            out.append(cur)
            cur = ""
        cur += p
    if cur.strip():
        out.append(cur)
    return [c[:MAX_CHARS] for c in out]


def _path_core(target: str) -> str:
    """Phần đường dẫn đủ đặc trưng để tìm trong đề: bỏ placeholder, lấy đoạn dài nhất."""
    t = re.sub(r"<[^>]+>|\[[^\]]+\]|MSSV|HoTen|HoVaTen", " ", str(target))
    runs = re.findall(r"[A-Za-z0-9/._-]{3,}", t)  # đoạn đường dẫn liền mạch dài nhất, ví dụ report/individual/
    return fold(max(runs, key=len)) if runs else fold(t)


def extract(docs: list[Doc], llm) -> tuple[list[Item], dict]:
    items: list[Item] = []
    stats = {"proposed": 0, "dropped_unquoted": 0, "dropped_dup": 0}
    seen: set[str] = set()
    for doc in docs:
        for chunk in _chunks(doc.text):
            j = llm(SYSTEM, f"File: {doc.path}\n\n{chunk}")
            for raw in j.get("items", []) or []:
                stats["proposed"] += 1
                q = str(raw.get("quote") or "")
                if not quote_found(q, doc.text):
                    stats["dropped_unquoted"] += 1
                    continue
                key = fold(str(raw.get("requirement", "")))[:80]
                if key in seen:
                    stats["dropped_dup"] += 1
                    continue
                seen.add(key)
                typ, target = str(raw.get("type") or "other"), raw.get("target") or None
                # Đường dẫn LLM đưa ra phải xuất hiện trong đề; không thì coi là yêu cầu nội dung (chống bịa đường dẫn)
                if typ == "file" and (not target or _path_core(target) not in fold(doc.text)):
                    typ, target = "content", None
                    stats["file_to_content"] = stats.get("file_to_content", 0) + 1
                items.append(Item(id=f"R{len(items) + 1:02d}", requirement=str(raw.get("requirement", "")).strip(),
                                  type=typ, target=target,
                                  quote=q.strip(), source=doc.path, line=line_of(q, doc.text)))
    return items, stats
