"""Test các bước kiểm bằng code (không LLM): trích dẫn rút gọn, đường dẫn nhiều lựa chọn, phần bài làm, dữ liệu, git."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from labcheck.repo import (data_summary, file_exists, git_student_files, list_files,  # noqa: E402
                           readme_student_section, student_docs)
from labcheck.text import line_of, quote_found  # noqa: E402

DOC = "Báo cáo phải có mục Reflection tối thiểu 200 từ.\nNhóm nộp **bảng so sánh** giữa hai phương pháp chunking."


def test_quote_with_ellipsis_requires_every_part():
    assert quote_found("Báo cáo phải có mục Reflection … giữa hai phương pháp chunking", DOC)
    assert not quote_found("Báo cáo phải có mục Reflection … ba phương pháp khác nhau hoàn toàn", DOC)
    assert quote_found("nhom nop bang so sanh giua hai phuong phap", DOC)  # không dấu, bỏ markdown
    assert line_of("Nhóm nộp bảng so sánh giữa hai phương pháp", DOC) == 2


def test_file_exists_alternatives_and_folders():
    files = ["report/team.md", "data/eval.jsonl", "src/agent.py"]
    assert file_exists("report/team.md hoặc report/team.pdf", files) == ["report/team.md"]
    assert file_exists("`data/`", files) == ["data/eval.jsonl"]
    assert file_exists("agent.py", files) == ["src/agent.py"]
    assert file_exists("<ten_file>.pdf, slides/", files) == []


def test_readme_student_section_stops_at_same_level():
    text = "# Đề\nLàm X.\n## Bài làm\nEm đã làm X.\n### Chi tiết\nY.\n## Câu hỏi thêm\nZ."
    sec = readme_student_section(text)
    assert sec.startswith("## Bài làm") and "Chi tiết" in sec and "Câu hỏi thêm" not in sec
    assert readme_student_section("# Đề\nKhông có phần nộp") == ""


def test_data_summary_counts(tmp_path):
    (tmp_path / "golden.json").write_text(json.dumps([{"q": i} for i in range(25)]), encoding="utf-8")
    (tmp_path / "runs.jsonl").write_text('{"a":1}\n{"a":2}\n\n', encoding="utf-8")
    (tmp_path / "bad.json").write_text("{không phải json", encoding="utf-8")
    (tmp_path / "rows.csv").write_text("a,b\n1,2\n3,4\n", encoding="utf-8")
    s = data_summary(tmp_path, list_files(tmp_path))
    assert "golden.json: list 25 phần tử" in s and "runs.jsonl: 2 dòng JSON" in s
    assert "rows.csv: 2 dòng dữ liệu + header" in s and "bad.json: không đọc được" in s


@pytest.mark.skipif(shutil.which("git") is None, reason="cần git")
def test_student_files_come_from_git_author(tmp_path):
    def git(*a, author="GV"):
        subprocess.run(["git", "-C", str(tmp_path), "-c", f"user.name={author}", "-c", "user.email=x@y.z", *a],
                       check=True, capture_output=True)
    git("init", "-q")
    (tmp_path / "README.md").write_text("# Đề\nViết báo cáo.\n", encoding="utf-8")
    (tmp_path / "GUIDE.md").write_text("Hướng dẫn của giảng viên.", encoding="utf-8")
    git("add", "."); git("commit", "-qm", "đề")
    (tmp_path / "report.md").write_text("Báo cáo của em.", encoding="utf-8")
    git("add", "."); git("commit", "-qm", "bài làm", author="HocVien")
    assert git_student_files(tmp_path, ["HocVien"]) == {"report.md"}
    docs = student_docs(tmp_path, list_files(tmp_path), ["HocVien"])
    assert [d.path for d in docs] == ["report.md"]  # file đề của giảng viên không bị tính là bằng chứng
