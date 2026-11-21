"""Test offline với LLM giả: chống bịa trích dẫn, kiểm file bằng code, hạ mức khi bằng chứng không có thật."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from labcheck.__main__ import run, to_markdown  # noqa: E402
from labcheck.repo import file_exists  # noqa: E402
from labcheck.text import quote_found  # noqa: E402

README = """# Lab X
## Nộp bài
Mỗi học viên nộp file `report/individual/MSSV_HoTen.md`.
Báo cáo phải có mục Reflection tối thiểu 200 từ.
Báo cáo phải có bảng so sánh hai phương pháp.
"""
REPORT = """# Báo cáo
## Reflection
Tôi học được cách đo Hit@1 và đọc trace để tìm lỗi chunking.
## So sánh
Tên:
"""


def make_repo(tmp: Path) -> Path:
    (tmp / "report" / "individual").mkdir(parents=True)
    (tmp / "README.md").write_text(README, encoding="utf-8")
    (tmp / "report" / "individual" / "2A2026_NguyenVanA.md").write_text(REPORT, encoding="utf-8")
    return tmp


def fake_llm(system: str, user: str) -> dict:
    if "liệt kê" in system:  # bước rút checklist
        return {"items": [
            {"requirement": "Nộp báo cáo cá nhân", "type": "file", "target": "report/individual/MSSV_HoTen.md",
             "quote": "Mỗi học viên nộp file `report/individual/MSSV_HoTen.md`."},
            {"requirement": "Có Reflection >= 200 từ", "type": "content", "target": None,
             "quote": "Báo cáo phải có mục Reflection tối thiểu 200 từ."},
            {"requirement": "Có bảng so sánh", "type": "content", "target": None,
             "quote": "Báo cáo phải có bảng so sánh hai phương pháp."},
            {"requirement": "Yêu cầu bịa", "type": "content", "target": None,
             "quote": "Phải đính kèm video demo dài 5 phút."},          # không có trong đề -> phải bị bỏ
        ]}
    if "Reflection" in user:
        return {"status": "partial", "evidence": "Tôi học được cách đo Hit@1 và đọc trace", "gap": "Chưa đủ 200 từ."}
    return {"status": "met", "evidence": "Bảng so sánh chi tiết giữa A và B", "gap": ""}  # bằng chứng bịa


def test_quote_found_handles_markdown_and_diacritics():
    assert quote_found("Mỗi học viên nộp file report/individual/MSSV_HoTen.md", README)
    assert not quote_found("Phải đính kèm video demo", README)
    assert not quote_found("nộp", README)  # quá ngắn không chứng minh được


def test_file_exists_with_placeholder():
    files = ["report/individual/2A2026_NguyenVanA.md", "README.md"]
    assert file_exists("report/individual/MSSV_HoTen.md", files)
    assert not file_exists("report/team/group_report.md", files)


def test_pipeline_end_to_end(tmp_path):
    rep = run(make_repo(tmp_path), llm=fake_llm)
    by = {i["requirement"]: i for i in rep["items"]}
    assert rep["extract_stats"]["dropped_unquoted"] == 1 and "Yêu cầu bịa" not in by
    assert by["Nộp báo cáo cá nhân"]["status"] == "met" and by["Nộp báo cáo cá nhân"]["method"] == "code"
    assert by["Có Reflection >= 200 từ"]["status"] == "partial"
    assert by["Có bảng so sánh"]["status"] == "unverified"  # LLM nói đạt nhưng trích dẫn không có thật
    assert any("còn trống" in p for p in rep["placeholders"])
    md = to_markdown(rep)
    assert "❔ Chưa kiểm được" in md and "README.md:" in md


def test_process_and_secret_and_filename_checks():
    from labcheck.check import check_item
    from labcheck.extract import Item
    files = ["agent.py", "README.md", ".env.example"]
    def it(req, typ="content"):
        return Item("R1", req, typ, None, req, "README.md")
    def never(*a):
        raise AssertionError("không được gọi LLM")
    read = lambda f: "OPENROUTER_API_KEY=" if f == ".env.example" else "print(1)"
    assert check_item(it("Nộp link repo lên LMS đúng hạn", "other"), files, [], never)["status"] == "manual"
    assert check_item(it("Nộp file agent.py đã hoàn thiện"), files, [], never)["status"] == "met"
    assert check_item(it("Nộp file eval_after.json"), files, [], never)["status"] == "missing"
    r = check_item(it("Repo không chứa file .env hay API key"), files, [], never, read=read)
    assert r["status"] == "met" and r["method"] == "code"
    r = check_item(it("Repo không chứa file .env hay API key"), files + [".env"], [], never, read=read)
    assert r["status"] == "missing"


def test_repo_name_templates():
    from labcheck.check import name_matches, name_templates
    t = name_templates("Tên repo nộp: `K5-L3A-DAY04-[HoVaTen]-[MSSV]-ReactLoopAgent` hoặc `K5-L3B-DAY04-[HoVaTen]-[MSSV]-ReactLoopAgent`")
    assert len(t) == 2
    assert any(name_matches("K5-L3B-DAY04-BuiDinhQuyAnh-2A202603969-ReactLoopAgent", x) for x in t)
    assert not any(name_matches("K5-L3B-DAY04-ReactLoopAgent", x) for x in t)
