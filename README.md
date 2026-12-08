# LabCheck

[![tests](https://github.com/buiquyanh9-ai/LabCheck/actions/workflows/tests.yml/badge.svg)](https://github.com/buiquyanh9-ai/LabCheck/actions/workflows/tests.yml)

Rà bài lab **trước khi nộp**: đọc đề (README, RUBRIC, SUBMISSION, CHECKPOINTS), lập checklist các thứ phải nộp, rồi chỉ ra mục nào **đạt / sơ sài / thiếu / chưa kiểm được**. Mỗi mục kèm nguồn trong đề và bằng chứng trong bài.

Ý tưởng lấy từ Problem Card #1 ở Day 02: "rà soát bài còn thiếu mục trước khi nộp" (khoảng 30 phút/lần, 2 lần/tuần). Công cụ **chỉ đọc**, không sửa bài và không viết hộ.

## Chạy

```powershell
cd C:\VISUAL\LabCheck
.venv\Scripts\Activate.ps1
$env:PYTHONIOENCODING = "utf-8"
python -m labcheck "C:\VISUAL\AI LAB\K5-L3B-DAY06-..." --out runs\day06.md
python -m labcheck <repo> --author "Ten Git 1" --author "Ten Git 2"   # bài nhóm
python -m pytest -q                                                    # 10 test offline, dùng LLM giả
python -m evals.mutation <repo>                                        # xoá phần bắt buộc, xem có bắt được không
```

Lần cài đặt đầu tiên: `py -3.12 -m venv .venv`, rồi `pip install -r requirements.txt`. Chép `.env.example` thành `.env` và điền key OpenRouter.

## Cách chống bịa

| Bước | Ai làm | Kiểm bằng code |
|---|---|---|
| Tên repo, file nêu tên cụ thể, lộ secret | Code | So tên thư mục/remote với mẫu `K5-...-[HoVaTen]-[MSSV]-...`; tìm file theo tên; quét `.env` và chuỗi giống API key trong file git theo dõi |
| Việc ngoài repo (nộp LMS, đúng hạn, PR, public) | Code | Đánh dấu **tự kiểm**, không báo thiếu |
| Rút checklist từ đề | LLM | Mỗi mục phải trích **nguyên văn** một câu trong đề; câu trích không có trong đề thì mục đó bị bỏ. Đường dẫn LLM đưa ra không có trong đề thì không coi là yêu cầu về file |
| Mục về file, thư mục | Code | So với danh sách file thật trong repo. Hiểu được `MSSV_HoTen`, `<placeholder>`, và kiểu "A hoặc B" |
| Mục về nội dung | LLM chấm đạt / sơ sài / thiếu | Bằng chứng phải là câu có thật trong bài làm, hoặc một dòng trong tóm tắt file dữ liệu. Không có thì hạ xuống **chưa kiểm được** |
| Xác định đâu là bài làm | Code | Lấy file .md do tác giả là bạn đã sửa, theo `git log --author`, cộng phần "Bài làm/Bài nộp" trong README. Nhờ vậy câu chép từ đề không được tính là bằng chứng |
| Chỗ để trống | Code | Dòng chỉ có nhãn mà chưa điền, chữ mẫu `MSSV_HoTen`, dòng bảng trống |

## Kết quả thử trên các bài lab thật (22/11/2026)

| Repo | Đạt | Sơ sài | Thiếu | Chưa kiểm được | Thời gian |
|---|---|---|---|---|---|
| Day 06 Data Ingestion | 18 | 6 | 0 | 6 | ~50 s |
| Day 04 ReAct Loop Agent | 16 | 5 | 1 → 0 sau khi coi "repo public" là việc tự kiểm | 1 | ~55 s |

Kiểm bằng đột biến trên bản chép của Day 06: **2/2** lần xoá phần bắt buộc bị bắt (xoá `STUDENT.md`, xoá báo cáo cá nhân).

## Giới hạn

- Checklist do LLM rút nên mỗi lần chạy có thể khác nhau đôi chút. Hãy so mục **thiếu** và **chưa kiểm được** với đề gốc.
- "Sơ sài" là nhận định của LLM; nên đọc kỹ mục này thay vì coi là kết luận.
- Repo không có git thì công cụ đoán file bài làm theo thư mục. Cách này kém chính xác hơn.
- Nội dung bài làm được gửi lên OpenRouter để chấm.
