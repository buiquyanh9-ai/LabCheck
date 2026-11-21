"""Đọc repo bài lab: file yêu cầu (đề) và file bài làm."""
from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass
from pathlib import Path

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", "private_artifacts"}
REQ_NAMES = ["README.md", "RUBRIC.md", "SUBMISSION.md", "CHECKPOINTS.md"]


@dataclass
class Doc:
    path: str      # tương đối so với gốc repo
    text: str


def list_files(root: Path) -> list[str]:
    out = []
    for p in root.rglob("*"):
        if p.is_file() and not (set(p.relative_to(root).parts) & SKIP_DIRS):
            out.append(p.relative_to(root).as_posix())
    return sorted(out)


def requirement_docs(root: Path) -> list[Doc]:
    docs = []
    for name in REQ_NAMES:
        p = root / name
        if p.exists():
            docs.append(Doc(name, p.read_text(encoding="utf-8", errors="replace")))
    return docs


STUDENT_HEAD = re.compile(r"(?mi)^(#{1,3}) .*(bài làm|bài nộp|bai lam|bai nop|my submission|kết quả của nhóm|thông tin nhóm).*$")


def readme_student_section(text: str) -> str:
    """README gốc hay có phần 'Bài làm/Bài nộp' do học viên viết đè lên đề: lấy phần đó tới heading cùng cấp kế tiếp."""
    m = STUDENT_HEAD.search(text)
    if not m:
        return ""
    level = len(m.group(1))
    nxt = re.compile(rf"(?m)^#{{1,{level}}} ").search(text, m.end())
    return text[m.start(): nxt.start() if nxt else len(text)]


def data_summary(root: Path, files: list[str], limit: int = 60) -> str:
    """Tóm tắt file dữ liệu (số phần tử JSON/JSONL, số dòng CSV) để chấm các yêu cầu 'tối thiểu N ...'."""
    import json
    lines = []
    for f in files:
        p = root / f
        if p.suffix not in (".json", ".jsonl", ".csv") or p.stat().st_size > 2_000_000:
            continue
        try:
            raw = p.read_text(encoding="utf-8", errors="replace")
            if p.suffix == ".json":
                j = json.loads(raw)
                if isinstance(j, list):
                    desc = f"list {len(j)} phần tử"
                elif isinstance(j, dict):
                    desc = "dict: " + ", ".join(f"{k}={len(v) if isinstance(v, (list, dict)) else type(v).__name__}"
                                                for k, v in list(j.items())[:6])
                else:
                    desc = type(j).__name__
            elif p.suffix == ".jsonl":
                desc = f"{sum(1 for x in raw.splitlines() if x.strip())} dòng JSON"
            else:
                desc = f"{max(0, len(raw.splitlines()) - 1)} dòng dữ liệu + header"
        except (ValueError, OSError):
            desc = "không đọc được"
        lines.append(f"{f}: {desc}")
        if len(lines) >= limit:
            break
    return "\n".join(lines)


ASSIGNMENT_NAMES = {"GUIDE.md", "BENCHMARK.md", "RULES.md", "REPORT_TEMPLATE.md", "TEAM.md", "ADVANCED.md",
                    "AGENT_SETUP.md", "PSEUDOCODE.md", "THIRD_PARTY_NOTICES.md", "CHANGELOG.md", "CREDITS.md"}


def git_student_files(root: Path, authors: list[str] | None = None) -> set[str] | None:
    """File mà học viên đã thêm/sửa theo lịch sử git (tác giả = git config user.name hoặc --author).
    None nếu không có git hoặc tác giả chưa có commit nào."""
    import subprocess
    if not (root / ".git").exists():
        return None
    try:
        if not authors:
            name = subprocess.run(["git", "-C", str(root), "config", "user.name"], capture_output=True,
                                  text=True, timeout=10).stdout.strip()
            authors = [name] if name else []
        files: set[str] = set()
        for a in authors:
            out = subprocess.run(["git", "-C", str(root), "log", f"--author={a}", "--name-only", "--format="],
                                 capture_output=True, text=True, encoding="utf-8", timeout=30).stdout
            files |= {x.strip() for x in out.splitlines() if x.strip()}
        return files or None
    except (OSError, subprocess.SubprocessError):
        return None


def repo_names(root: Path) -> list[str]:
    """Tên thư mục + tên repo trên remote origin (nếu có)."""
    import subprocess
    names = [root.resolve().name]
    if (root / ".git").exists():
        try:
            url = subprocess.run(["git", "-C", str(root), "remote", "get-url", "origin"], capture_output=True,
                                 text=True, timeout=10).stdout.strip()
            if url:
                names.append(re.sub(r"\.git$", "", url.rstrip("/").rsplit("/", 1)[-1]))
        except (OSError, subprocess.SubprocessError):
            pass
    return list(dict.fromkeys(names))


def tracked_files(root: Path) -> list[str] | None:
    """File git đang theo dõi (sẽ được push). None nếu không phải repo git."""
    import subprocess
    if not (root / ".git").exists():
        return None
    try:
        out = subprocess.run(["git", "-C", str(root), "ls-files"], capture_output=True, text=True,
                             encoding="utf-8", timeout=30).stdout
        return [x for x in out.splitlines() if x]
    except (OSError, subprocess.SubprocessError):
        return None


def student_docs(root: Path, files: list[str], authors: list[str] | None = None) -> list[Doc]:
    """Bài làm = file .md học viên đã sửa (theo git) + phần 'Bài làm' trong README gốc.
    Không có git: markdown trong report/, submission/, docs/ và gốc repo, trừ file đề phổ biến."""
    out = []
    mine = git_student_files(root, authors)
    readme = root / "README.md"
    if readme.exists() and (mine is None or "README.md" in mine):
        sec = readme_student_section(readme.read_text(encoding="utf-8", errors="replace"))
        if sec:
            out.append(Doc("README.md#bai-lam", sec))
    if mine is not None:
        for f in sorted(mine):
            if f.endswith(".md") and f not in REQ_NAMES and (root / f).exists():
                out.append(Doc(f, (root / f).read_text(encoding="utf-8", errors="replace")))
        return out
    for f in files:
        if not f.endswith(".md") or f in REQ_NAMES:
            continue
        name = f.rsplit("/", 1)[-1]
        if (name == "README.md" and "/" in f) or name in ASSIGNMENT_NAMES or "TEMPLATE" in name.upper() \
                or name.startswith("MSSV_"):
            continue  # README hướng dẫn trong thư mục con, file đề, file mẫu
        if f.startswith(("report/", "docs/", "submission/")) or "/" not in f:
            out.append(Doc(f, (root / f).read_text(encoding="utf-8", errors="replace")))
    return out


def file_exists(pattern: str, files: list[str]) -> list[str]:
    """Kiểm đường dẫn/glob có trong repo. Hỗ trợ <placeholder>, MSSV_HoTen và nhiều lựa chọn ('A hoặc B', 'A, B', 'A | B')."""
    alts = [a for a in re.split(r"\s+(?:hoặc|hoac|or)\s+|\s*[,|]\s*", pattern.strip()) if a.strip()]
    if len(alts) > 1:
        return sorted({h for a in alts for h in file_exists(a, files)})
    pat = pattern.strip().strip("`").lstrip("./")
    pat = re.sub(r"<[^>]+>|\[[^\]]+\]|MSSV_HoTen|MSSV|HoTen|HoVaTen", "*", pat)
    if pat.endswith("/"):
        return [f for f in files if f.startswith(pat) or fnmatch.fnmatch(f, pat + "*")]
    return [f for f in files if fnmatch.fnmatch(f, pat) or fnmatch.fnmatch(f, "*/" + pat)]
