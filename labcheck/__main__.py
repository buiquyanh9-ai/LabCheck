"""python -m labcheck <đường_dẫn_repo_lab> [--out runs/report.md] [--max-items 30]

Chỉ ĐỌC repo, không sửa bài. Báo cáo: mục nào đạt / sơ sài / thiếu / chưa kiểm được, kèm nguồn trong đề và bằng chứng trong bài.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .check import check_item, name_templates, placeholders
from .extract import extract
from .llm import chat_json
from .repo import data_summary, list_files, repo_names, requirement_docs, student_docs, tracked_files

ICON = {"met": "✅ Đạt", "partial": "🟡 Sơ sài", "missing": "❌ Thiếu", "unverified": "❔ Chưa kiểm được",
        "manual": "📝 Tự kiểm (ngoài repo)"}


def run(root: Path, llm=chat_json, max_items: int = 30, authors: list[str] | None = None) -> dict:
    t0 = time.perf_counter()
    files = list_files(root)
    req = requirement_docs(root)
    stu = student_docs(root, files, authors)
    items, stats = extract(req, llm)
    items = items[:max_items]
    data = data_summary(root, files)
    with ThreadPoolExecutor(max_workers=6) as ex:
        read = lambda f: (root / f).read_text(encoding="utf-8", errors="replace")  # noqa: E731
        tracked = tracked_files(root)
        names = repo_names(root)
        templates = name_templates("\n".join(d.text for d in req))
        results = list(ex.map(lambda it: check_item(it, files, stu, llm, data, read, tracked, names, templates), items))
    return {"root": str(root), "n_files": len(files), "requirement_docs": [d.path for d in req],
            "student_docs": [d.path for d in stu], "extract_stats": stats,
            "items": [{**it.__dict__, **res} for it, res in zip(items, results)],
            "placeholders": placeholders(stu), "seconds": round(time.perf_counter() - t0, 1)}


def to_markdown(rep: dict) -> str:
    items = rep["items"]
    count = {k: sum(i["status"] == k for i in items) for k in ICON}
    lines = [f"# LabCheck – {Path(rep['root']).name}", "",
             f"Đề: {', '.join(rep['requirement_docs']) or '(không thấy)'} · Bài làm: {len(rep['student_docs'])} file .md · "
             f"{rep['seconds']}s", "",
             " · ".join(f"{ICON[k]}: {v}" for k, v in count.items()), "",
             f"Checklist rút từ đề: {rep['extract_stats']['proposed']} đề xuất, bỏ {rep['extract_stats']['dropped_unquoted']} "
             f"mục không trích được nguyên văn, bỏ {rep['extract_stats']['dropped_dup']} mục trùng.", ""]
    order = {"missing": 0, "unverified": 1, "partial": 2, "manual": 3, "met": 4}
    for it in sorted(items, key=lambda i: order[i["status"]]):
        src = f"{it['source']}:{it['line']}" if it.get("line") else it["source"]
        lines.append(f"- **{ICON[it['status']]}** – {it['requirement']}  ")
        lines.append(f"  Đề ({src}): “{it['quote'][:160]}”  ")
        if it.get("evidence"):
            lines.append(f"  Bằng chứng ({it['method']}): “{it['evidence'][:160]}”  ")
        if it.get("gap") and it["status"] != "met":
            lines.append(f"  Còn thiếu: {it['gap']}")
    if rep["placeholders"]:
        lines += ["", "## Chỗ có vẻ còn để trống", *[f"- {p}" for p in rep["placeholders"]]]
    lines += ["", "_Công cụ chỉ chỉ ra chỗ thiếu, không viết hộ. Mục do LLM chấm cần bạn tự đọc lại._"]
    return "\n".join(lines)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("--out", default="")
    ap.add_argument("--max-items", type=int, default=30)
    ap.add_argument("--author", action="append", help="tác giả git của bài làm (lặp lại cho bài nhóm)")
    a = ap.parse_args()
    rep = run(Path(a.repo), max_items=a.max_items, authors=a.author)
    md = to_markdown(rep)
    print(md)
    if a.out:
        Path(a.out).write_text(md, encoding="utf-8")
        Path(a.out).with_suffix(".json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
