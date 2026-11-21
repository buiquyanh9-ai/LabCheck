"""Kiểm LabCheck bằng đột biến: chép repo lab, xoá/làm rỗng một phần bắt buộc, xem công cụ có bắt được không.

python -m evals.mutation "<repo lab>"
Đạt khi sau đột biến có ít nhất 1 mục KHÔNG đạt nhắc tới phần bị xoá (theo từ khoá).
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from labcheck.__main__ import run  # noqa: E402
from labcheck.text import fold  # noqa: E402

IGNORE = shutil.ignore_patterns(".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", "*.pdf")


def mutate_delete(root: Path, rel: str) -> None:
    (root / rel).unlink()


def mutate_strip_section(root: Path, rel: str, heading_kw: str) -> None:
    """Xoá nội dung một mục (giữ heading) trong file bài làm."""
    p = root / rel
    lines = p.read_text(encoding="utf-8").splitlines()
    out, skipping, level = [], False, 0
    for ln in lines:
        if ln.startswith("#"):
            lv = len(ln) - len(ln.lstrip("#"))
            if skipping and lv <= level:
                skipping = False
            if heading_kw.lower() in fold(ln):
                out.append(ln)
                skipping, level = True, lv
                continue
        if not skipping:
            out.append(ln)
    p.write_text("\n".join(out) + "\n", encoding="utf-8")


def not_met_mentions(rep: dict, keywords: list[str]) -> list[str]:
    hits = []
    for it in rep["items"]:
        if it["status"] == "met":
            continue
        blob = fold(" ".join([it["requirement"], it.get("target") or "", it.get("gap") or "", it["quote"]]))
        if any(fold(k) in blob for k in keywords):
            hits.append(f"[{it['status']}] {it['requirement']}")
    return hits


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    src = Path(sys.argv[1])
    report = next((src / "report" / "individual").glob("2A*.md"), None)
    cases = [("xoá STUDENT.md", lambda r: mutate_delete(r, "STUDENT.md"), ["student"]),
             ("xoá báo cáo cá nhân", lambda r: mutate_delete(r, report.relative_to(src).as_posix()),
              ["bao cao ca nhan", "report/individual", "mssv"])]
    results = []
    for name, fn, kws in cases:
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / src.name
            shutil.copytree(src, dst, ignore=IGNORE)
            fn(dst)
            rep = run(dst)
            hits = not_met_mentions(rep, kws)
            results.append({"case": name, "caught": bool(hits), "hits": hits[:3]})
            print(f"- {name}: {'BẮT ĐƯỢC' if hits else 'BỎ SÓT'}  {hits[:2]}")
    out = ROOT / "runs" / f"mutation_{src.name[:30]}.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Tổng: {sum(r['caught'] for r in results)}/{len(results)} đột biến bị bắt. Ghi: {out}")


if __name__ == "__main__":
    main()
