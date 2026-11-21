"""Kiểm từng mục: file/đường dẫn bằng code; nội dung bằng LLM nhưng bằng chứng phải là câu trích có thật trong bài."""
from __future__ import annotations

import re

from .extract import Item
from .repo import Doc, file_exists
from .text import fold, keywords, quote_found

JUDGE = """Bạn là người rà soát bài nộp lab trước khi nộp. Cho MỘT yêu cầu và các đoạn trích từ bài làm của học viên.
Đánh giá bài làm có đáp ứng yêu cầu không:
- "met": có đủ, cụ thể
- "partial": có nhưng sơ sài, thiếu phần, còn để trống/placeholder (ví dụ dòng chỉ có nhãn mà không có nội dung)
- "missing": không thấy
"evidence": câu NGUYÊN VĂN từ đoạn trích chứng minh đánh giá (bắt buộc khi met/partial; chép đúng từng chữ, tối đa 200 ký tự)
"gap": 1 câu nói CÒN THIẾU GÌ (không viết hộ nội dung, không gợi ý câu trả lời)
KHÔNG dùng câu chép từ đề làm bằng chứng. Yêu cầu dạng "tối thiểu N ..." có thể chứng minh bằng một dòng trong
"Tóm tắt file dữ liệu trong repo" (chép nguyên dòng đó làm evidence).
Trả JSON {"status": "...", "evidence": "...", "gap": "..."}"""

CTX_CHARS = 6000


def _sections(doc: Doc) -> list[tuple[str, str]]:
    parts = re.split(r"(?m)^(?=#{1,4} )", doc.text)
    return [(doc.path, p) for p in parts if p.strip()]


def _context(item: Item, docs: list[Doc]) -> str:
    """Chọn các phần của bài làm liên quan nhất theo từ khoá (đơn giản, không cần embedding)."""
    kw = keywords(item.requirement + " " + item.quote)
    scored = []
    for d in docs:
        for path, sec in _sections(d):
            overlap = len(kw & keywords(sec[:3000]))
            if overlap:
                scored.append((overlap, path, sec))
    scored.sort(key=lambda x: -x[0])
    out, n = [], 0
    for _, path, sec in scored[:6]:
        piece = f"--- {path}\n{sec[:2500]}"
        if n + len(piece) > CTX_CHARS:
            break
        out.append(piece)
        n += len(piece)
    return "\n".join(out)


def check_item(item: Item, files: list[str], student: list[Doc], llm, data: str = "") -> dict:
    if item.type == "file" and item.target:
        hits = file_exists(item.target, files)
        return {"status": "met" if hits else "missing", "method": "code",
                "evidence": ", ".join(hits[:3]), "gap": "" if hits else f"Không thấy `{item.target}` trong repo."}
    ctx = _context(item, student)
    if data:
        ctx += "\n--- Tóm tắt file dữ liệu trong repo\n" + data[:2500]
    if not ctx.strip():
        return {"status": "missing", "method": "code", "evidence": "",
                "gap": "Không tìm thấy phần nào trong bài làm nói về yêu cầu này."}
    j = llm(JUDGE, f"Yêu cầu: {item.requirement}\nTrích đề: {item.quote}\n\nĐoạn trích bài làm:\n{ctx}")
    status = j.get("status") if j.get("status") in ("met", "partial", "missing") else "missing"
    ev = str(j.get("evidence") or "")
    res = {"status": status, "method": "llm", "evidence": ev, "gap": str(j.get("gap") or "")}
    if status in ("met", "partial"):
        full = "\n".join(d.text for d in student) + "\n" + data
        if not quote_found(ev, full):
            res["status"] = "unverified"  # LLM nói có nhưng không đưa được câu trích có thật
            res["gap"] = (res["gap"] + " (bằng chứng LLM đưa ra không có trong bài, cần tự kiểm)").strip()
    return res


def placeholders(student: list[Doc]) -> list[str]:
    """Bắt chỗ để trống phổ biến trong template: dòng chỉ có nhãn 'xxx:' , ô bảng rỗng, MSSV_HoTen chưa đổi."""
    out = []
    for d in student:
        for i, line in enumerate(d.text.splitlines(), 1):
            s = line.strip()
            if re.fullmatch(r"[-*]?\s*[^:|]{2,60}:\s*", s) and not s.startswith("#"):
                out.append(f"{d.path}:{i} còn trống sau nhãn \"{s[:50]}\"")
            elif "MSSV_HoTen" in s and not s.startswith(">"):
                out.append(f"{d.path}:{i} còn chữ mẫu MSSV_HoTen")
            elif re.fullmatch(r"\|(\s*\|)+", s):
                out.append(f"{d.path}:{i} dòng bảng trống")
    return out[:40]
