# Model cho demo

Hai model đã huấn luyện, để chạy demo mà không phải huấn luyện lại. File lớn lưu qua Git LFS: cài `git lfs` trước khi clone, hoặc chạy `git lfs pull` sau khi clone.

| Thư mục | Việc | Cách làm | Kết quả |
|---|---|---|---|
| `skill-extractor/` | Trích kỹ năng từ tin tuyển dụng | PhoBERT gán nhãn chuỗi, học trên nhãn do LLM gán | F1 0,730 trên 1.000 câu kiểm tra (từ điển: 0,442) |
| `industry-l1-svm/` | Phân loại tin vào 15 nhóm ngành | TF-IDF + LinearSVC, đọc bằng joblib (scikit-learn) | macro-F1 0,876 trên 150 tin dev người gán |

Chạy dịch vụ với model trích kỹ năng (PowerShell):

```powershell
$env:JOBLENS_MINING_SKILL_MODEL = "demo-models/skill-extractor"
uv run --group ml uvicorn service.app:app --port 8091
```

Dịch vụ cần thêm chỉ mục gợi ý, dựng bằng `uv run python -m service.index` từ dữ liệu Tinix.

Model ngành học từ bộ Tinix (CC BY-NC 4.0; Le et al., CareerPathKG, EACL 2026 Industry Track), chỉ dùng cho mục đích phi thương mại.
