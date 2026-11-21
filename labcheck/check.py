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


FILE_TOKEN = re.compile(r"[\w./-]+\.(?:py|json|jsonl|csv|md|ya?ml|ipynb|txt|html|sql|toml)\b")
PROCESS = re.compile(r"\b(lms|deadline|dung han|nop link|link repo|pull request|mo pr|\bpr\b|merge|commit|push|"
                     r"chay thu|tren lop|showdown|demo truoc|public|cong khai|che do mo)\b")
SECRET = re.compile(r"\b(\.env|api key|api_key|secret|khoa api|mat khau)\b")
KEY_PATTERNS = re.compile(r"sk-or-v1-[0-9a-f]{20,}|sk-[A-Za-z0-9]{32,}|tvly-[\w-]{16,}|AIza[\w-]{30,}|pri_[0-9a-f]{20,}")


def _secret_scan(root_files: list[str], read) -> list[str]:
    bad = [f for f in root_files if f.rsplit("/", 1)[-1] == ".env"]
    for f in root_files:
        if f.endswith((".py", ".md", ".json", ".yaml", ".yml", ".txt", ".ipynb", ".toml", ".cfg")):
            try:
                if KEY_PATTERNS.search(read(f)):
                    bad.append(f)
            except OSError:
                pass
    return bad


def name_templates(req_text: str) -> list[str]:
    """Mẫu tên repo trong đề, ví dụ K5-L3B-DAY04-[HoVaTen]-[MSSV]-ReactLoopAgent."""
    return sorted(set(re.findall(r"K5-[A-Za-z0-9]*[-\w]*(?:[\[<][^\]>\s`]+[\]>][-\w]*)+", req_text)))


def name_matches(name: str, template: str) -> bool:
    rx = re.escape(template)
    rx = re.sub(r"\\\[[^\]]*?\\\]|<[^>]*>", "[^-]+", rx)
    return re.fullmatch(rx, name, re.I) is not None


def check_item(item: Item, files: list[str], student: list[Doc], llm, data: str = "", read=None,
               tracked: list[str] | None = None, repo_names: list[str] | None = None,
               templates: list[str] | None = None) -> dict:
    blob = fold(item.requirement + " " + item.quote)
    # Tên repo: so tên thư mục / remote với mẫu trong đề
    if re.search(r"\bten repo\b|\brepo (rieng )?dung ten\b|repo name", blob) and repo_names and templates:
        ok = [(n, t) for n in repo_names for t in templates if name_matches(n, t)]
        return {"status": "met" if ok else "missing", "method": "code",
                "evidence": f"{ok[0][0]} khớp mẫu {ok[0][1]}" if ok else "",
                "gap": "" if ok else f"Tên {', '.join(repo_names)} không khớp mẫu {', '.join(templates[:2])}."}
    # Việc làm ngoài repo (nộp LMS, đúng hạn, PR, commit...) – không kiểm được từ file
    if item.type in ("process", "other") and PROCESS.search(blob) or item.type == "process":
        return {"status": "manual", "method": "code", "evidence": "", "gap": "Việc ngoài repo, bạn tự kiểm."}
    # Không lộ secret: quét file thật thay vì hỏi LLM
    if SECRET.search(blob) and re.search(r"khong (duoc )?(chua|commit|day|de lo)|no secret|khong co secret", blob) \
            and read is not None:
        bad = _secret_scan(tracked if tracked is not None else files, read)  # chỉ file sẽ được push
        return {"status": "missing" if bad else "met", "method": "code",
                "evidence": "" if bad else "Không thấy file .env hay chuỗi giống API key trong repo.",
                "gap": f"Có thể lộ secret: {', '.join(bad[:5])}" if bad else ""}
    # Yêu cầu nhắc tên file cụ thể -> kiểm bằng code
    tokens = {t for t in FILE_TOKEN.findall(item.requirement + " " + item.quote) if not t.startswith("http")}
    if item.type != "file" and tokens and not item.target:
        found = sorted({h for t in tokens for h in file_exists(t, files)})
        if found or item.type == "content" and re.search(r"\b(nop|co file|them file|tao file|file)\b", blob):
            return {"status": "met" if found else "missing", "method": "code", "evidence": ", ".join(found[:4]),
                    "gap": "" if found else f"Không thấy {', '.join(sorted(tokens))} trong repo."}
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
