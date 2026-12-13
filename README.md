# Web-mining-joblens

**Mining Vietnamese Job Postings for Skill Demand and Company Reviews**

Dự án khai phá tin tuyển dụng tiếng Việt để trả lời: mỗi ngành cần kỹ năng gì và nhu cầu đổi ra sao theo năm, các ngành hứa hẹn đãi ngộ gì, và tin nào hợp với bộ kỹ năng của một người. Dữ liệu chính là bộ Tinix Vietnamese Job Descriptions: khoảng 450 nghìn tin của mọi ngành, năm 2022 đến 2026, sau khi làm sạch.

## Chạy thử JobLens

[Slide HUST (PowerPoint)](deliverables/slides/JobLens-HUST.pptx) · [Xem PDF](deliverables/slides/JobLens-HUST.pdf) · [Kịch bản demo](demo/README.md)

Trên Windows với Python 3.13 và Python Launcher (`py`), nhấp đúp vào `demo/start.cmd` hoặc chạy lệnh sau từ thư mục gốc của repo trong PowerShell.

```powershell
git lfs pull
.\demo\start.cmd
```

Lần đầu, chương trình tải [Tinix](https://huggingface.co/datasets/tinixai/vietnamese-job-descriptions) (293 MB), kiểm tra SHA-256, làm sạch và dựng chỉ mục. Git LFS cung cấp trọng số PhoBERT của nhóm (~538 MB). Dành khoảng 7 GB dung lượng trống và chạy trước buổi bảo vệ. Lần sau có thể chạy offline. Khi máy chủ khởi động, mở [localhost:8765](http://localhost:8765/) hoặc bấm **Open live demo** trên slide 4. Nhấn **Ctrl+C** để dừng.

1. Chọn mẫu Canva và CapCut. Có 5.389 tin nhắc đến ít nhất một trong hai công cụ.
2. Bật **Equipment** và mở **Compare rankings**. Tin #10433 của PPP Laser Clinic tăng từ hạng 8 lên hạng 1 vì mục quyền lợi nhắc đến laptop.
3. Mở **Why this match?** để xem điểm, năm, ID và văn bản nguồn. Tắt Equipment để kiểm tra lại thứ tự ban đầu.

Trong 606.878 tin gốc có 451.940 tin qua bước làm sạch. Từ điển nhận diện được kỹ năng trong 169.574 tin (37,5%). Chỉ mục toàn văn FTS5 bao phủ cả 451.940 tin. PhoBERT nhận diện cụm kỹ năng trong hồ sơ và khi đọc từng tin theo yêu cầu. Tỷ lệ 37,5% chỉ đo độ phủ từ điển.

**Thử PhoBERT** bằng mẫu “Tôi biết kiểm thử phần mềm và thiết kế hệ thống.” Chọn **Inspect skill sources**, chuyển giữa **Skill IDs only** và **PhoBERT + dictionary**. Bản demo tìm được 526 và 2.749 tin tương ứng. Số lượng kết quả không đo độ chính xác.

**Mô hình mặc định** là [PhoBERT WM2 của nhóm](demo-models/README.md) ở `demo-models/skill-extractor/`. Demo dùng một checkpoint. Điểm F1 trên TopCV trong báo cáo là trung bình ba seed. Chạy `.\.venv-pho\Scripts\python.exe -m demo.check` để kiểm tra SHA-256 trong slide 5 và hai ví dụ trực tiếp.

 [Kiểm tra số liệu](http://localhost:8765/health) · [Sơ đồ kỹ thuật](demo/README.md#architecture). Đây là dữ liệu lịch sử từ 2022 đến 2026, chưa xác minh tin còn tuyển. Chỉ dùng cho mục đích phi thương mại theo CC BY-NC 4.0.

Nếu cổng 8765 đang bận, sau khi cài thư viện hãy chạy `.\.venv-pho\Scripts\python.exe -m demo --port 8766` và mở [localhost:8766](http://localhost:8766/).

[Tiến độ lập chỉ mục PhoBERT](http://localhost:8765/coverage) · [Cách chạy tiếp và tái lập thí nghiệm](demo/README.md#full-archive-wm2-job-index) · [Giải thích kiến trúc và kết quả](deliverables/defense/architecture-vi.md)

## Các bài toán

| Bài | Nội dung | Kỹ thuật chính |
|---|---|---|
| Phân loại ngành | Gán tin vào 15 nhóm ngành theo chức năng công việc | TF-IDF, SVM tuyến tính, sửa nhãn yếu bằng luật tên công việc |
| Trích kỹ năng | Tìm đoạn kỹ năng trong mô tả, chuẩn hóa về tên chuẩn | PhoBERT, từ điển alias |
| Nhu cầu kỹ năng | Kỹ năng theo ngành, kỹ năng đặc trưng, xu hướng 2022 → 2025 | Log-odds Dirichlet, khoảng tin cậy Newcombe |
| Đãi ngộ | 11 nhóm đãi ngộ ở mức câu, theo ngành và theo năm | Luật từ khóa theo guideline |
| Gợi ý việc làm | Gợi ý tin theo danh sách kỹ năng và ngành mong muốn | TF-IDF, BM25, trùng kỹ năng |
| ABSA | Khía cạnh và cực tính của câu review công ty | Từ điển, hồi quy logistic |

## Phương pháp

**Nguyên tắc chung.** Mỗi bài bắt đầu từ một baseline đơn giản. Mọi so sánh dùng tập kiểm tra hoặc phiếu kiểm mù do nhóm tự gán nhãn; nhãn yếu và nhãn do LLM chỉ dùng để huấn luyện, không bao giờ dùng để chấm. Cấu hình và quy tắc kết luận được ghi trước khi chạy; tham số chọn trên dev, test chấm một lần. Một phương pháp chỉ được coi là tốt hơn khi khoảng tin cậy 95% của chênh lệch nằm hoàn toàn trên 0.

- **Phân loại ngành:** ngành có sẵn trong dữ liệu là ngành của công ty. Nhãn huấn luyện được sửa bằng luật theo tên công việc; mô hình chỉ đọc mô tả và yêu cầu. Chấm bằng macro-F1 trên tin do người gán.
- **Trích kỹ năng:** PhoBERT-base-v2 gán nhãn chuỗi, huấn luyện trên nhãn yếu và nhãn LLM theo guideline (chỉ văn bản từ bộ dữ liệu công khai được gửi đi). Chấm F1 thực thể khớp chặt trên tập kiểm tra tự gán; trên Tinix đo precision bằng phiếu kiểm mù.
- **Nhu cầu kỹ năng và đãi ngộ:** tỉ lệ tin theo ngành và năm. Chỉ gọi là xu hướng khi khoảng tin cậy của chênh lệch không chứa 0 và độ lớn vượt ngưỡng định trước.
- **Gợi ý việc làm:** đánh giá offline. Tin năm 2025 làm truy vấn, tin năm 2026 làm kho; tin liên quan là tin cùng tên công việc. Chỉ số nDCG@10, P@10, MRR.

Chi tiết và kết quả: [docs/danh-gia-wm.md](docs/danh-gia-wm.md), [docs/luong-xu-ly-wm2.md](docs/luong-xu-ly-wm2.md).

## Chạy nhanh

Cần Python 3.12 và [uv](https://docs.astral.sh/uv/). Mọi bước chạy từ file cục bộ, không cần dịch vụ ngoài.

```bash
uv sync                  # cài thư viện (thêm --group ml để chạy PhoBERT)
cp .env.example .env     # cấu hình, không commit .env
uv run pytest            # kiểm thử
uv run ruff check .      # kiểm tra mã
```

Dữ liệu, tập nhãn và mô hình nằm trong `data/` (đã gitignore), không có trong repo. Tải bộ Tinix (`tinixai/vietnamese-job-descriptions` trên Hugging Face) vào `data/tinix/data.parquet`, rồi chạy theo thứ tự:

```bash
uv run python -m tinix.clean                     # làm sạch → data/tinix/clean.parquet
uv run python -m tinix.industry.weak_labels      # nhãn ngành yếu
uv run python -m tinix.industry.predict          # ngành chính thức cho mọi tin
uv run python -m tinix.reco queries              # chọn truy vấn cho bài gợi ý
uv run python -m tinix.skills dict               # kỹ năng bằng từ điển, mọi tin
uv run --group ml python -m tinix.skills phobert # kỹ năng bằng PhoBERT, mẫu phân tầng
uv run python -m tinix.skills tables             # bảng nhu cầu kỹ năng
uv run python -m tinix.benefits run              # đãi ngộ theo ngành và năm
uv run python -m tinix.reco dev                  # chọn tham số gợi ý trên dev
uv run python -m tinix.reco geo-dev              # chọn trọng số tỉnh và lương trên dev
```

Mô phỏng người tìm việc ảo là phần kiểm chứng thêm cho bài gợi ý, không thay đánh giá offline. Bước sinh hồ sơ ảo gọi LLM nên cần `OPENAI_API_KEY` trong `.env`; chạy lại cùng thư mục thì dùng lại kết quả đã lưu.

```bash
uv run python -m sim.market                             # bảng thị trường từ Tinix
uv run python -m sim.run --n 500 --out data/sim/run1    # sinh hồ sơ ảo và kiểm tra phân phối
uv run python -m sim.interact --run data/sim/run1       # mô phỏng xem, nộp, được nhận với từng hệ gợi ý
uv run python -m sim.sensitivity run                    # độ nhạy: đổi từng giả định một
uv run python -m sim.sensitivity summary                # gộp bảng độ nhạy
```

`experiments/run_all.sh` chạy lại toàn bộ số liệu chính thức, gồm cả các bước chấm test.

## Dịch vụ HTTP

Hai điểm vào: trích kỹ năng từ văn bản, và gợi ý tin theo danh sách kỹ năng (tùy chọn kèm đãi ngộ mong muốn). Mặc định trích bằng từ điển alias; đặt `JOBLENS_MINING_SKILL_MODEL` trỏ tới thư mục mô hình để dùng PhoBERT trên CPU.

```bash
uv run python -m service.index          # dựng chỉ mục từ tin Tinix năm 2026
uv run uvicorn service.app:app --port 8091

curl -s -X POST localhost:8091/v1/skills:extract -H 'Content-Type: application/json' \
  -d '{"text": "Yêu cầu thành thạo MISA, Excel; biết lập báo cáo thuế là lợi thế."}'
curl -s -X POST localhost:8091/v1/recommend -H 'Content-Type: application/json' \
  -d '{"skill_ids": ["joblens:python", "joblens:sql"], "k": 3}'
```

Dịch vụ không lưu và không ghi log văn bản đầu vào. Image Docker dựng từ `images/mining-service/`.

## Cấu trúc thư mục

| Thư mục | Nội dung |
|---|---|
| `tinix/` | Làm sạch, kỹ năng, đãi ngộ, gợi ý việc làm trên Tinix; `tinix/industry/` cho phân loại ngành |
| `ie/` | Mô hình trích kỹ năng (từ điển, nhãn huấn luyện, PhoBERT) và luật đãi ngộ |
| `absa/` | Khía cạnh và cực tính của review |
| `service/` | Dịch vụ HTTP |
| `annotation/` | Guideline gán nhãn, công cụ lấy mẫu và tính κ (không chứa nhãn) |
| `experiments/` | Ghi kết quả từng lần chạy, kiểm định thống kê, `run_all.sh` |
| `common/` | Hàm dùng chung |
| `images/` | Dockerfile |
| `docs/` | Phương pháp, đánh giá và quyết định thiết kế |
| `models.yaml` | Danh mục mô hình: phương pháp, chỉ số, tập đánh giá |

Mã thu thập dữ liệu và các thí nghiệm trên dữ liệu tự thu thập trước đây được giữ ở tag `archive/truoc-tinix`.

## Quy tắc dữ liệu

- Repo không chứa dữ liệu, tập nhãn, mô hình hay khóa truy cập.
- Tinix (Le et al., CareerPathKG, EACL 2026 Industry Track) có giấy phép CC BY-NC 4.0: chỉ dùng cho học tập và nghiên cứu, cần trích dẫn khi sử dụng.
- VietJobs (Pham Dinh et al., LREC 2026, CC BY 4.0) dùng cho huấn luyện, từ điển và baseline của mô hình trích kỹ năng; cần trích dẫn khi sử dụng.
- Email và số điện thoại trong tin được che trước khi phân tích. Câu thuộc tập kiểm tra không được gửi tới dịch vụ bên ngoài; chỉ văn bản từ bộ dữ liệu công khai mới dùng để gán nhãn tự động.
- Mô hình trích kỹ năng được huấn luyện và kiểm tra cả trên một tập nhỏ tin TopCV tự thu thập trước đây (tôn trọng robots.txt, tối đa 1 request mỗi giây, không đăng nhập). Nội dung tin thuộc về trang nguồn, không đăng lại.

## Thành viên

| Họ tên | MSSV |
|---|---|
| Nguyễn Hải Đăng | 20235484 |
| Lê Trung Dũng | 20235489 |
| Lê Nhật Hoàng | 20235498 |
| Lê Hoàng Tùng | 20235572 |
