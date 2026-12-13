# JobLens · Bảo vệ các lựa chọn kiến trúc

## Câu hỏi trung tâm

Hệ thống phải tìm được kỹ năng ngoài từ điển, trả kết quả đủ nhanh và giải thích được thay đổi thứ hạng. Mỗi yêu cầu cần một phép thử riêng. Không dùng số lượng tin để kết luận mô hình chính xác, cũng không dùng điểm trích xuất để kết luận người dùng sẽ ứng tuyển.

| Quyết định | Giữ cố định và thay đổi gì? | Bằng chứng | Giới hạn |
|---|---|---|---|
| Dùng PhoBERT cho kỹ năng | Cùng tập 1.000 câu TopCV, cùng yêu cầu khớp đúng ranh giới và loại thực thể | F1 44,2% → 73,0%. Recall 31,5% → 73,4%, precision 74,2% → 72,5% | Trung bình 3 seed trong báo cáo. Chưa chấm lại tập vàng. |
| Chọn nhãn LLM cho VietJobs | Cùng backbone và ID test, thay nguồn nhãn | So với self-training, strict F1 0,6171 → 0,7297. Cả ba seed đều tăng. Khi bỏ 30 câu trùng, chênh lệch vẫn là 0,111 | Số span được gán cũng đổi. Chưa tách riêng hiệu ứng số lượng và chất lượng. |
| Giữ cả từ điển và cụm mới | Trên 512 tin giống nhau, chạy riêng từng pipeline và lấy hợp | 194 cả hai, 175 chỉ PhoBERT, 5 chỉ từ điển, 138 không có kết quả. Hợp 374, tăng 5 tin so với chỉ PhoBERT | Độ phủ cấp tin. Từ điển đọc nguyên trường, WM2 lọc câu và có giới hạn độ dài nên đây là so sánh pipeline. |
| Dùng chỉ mục đảo | Cùng 169.574 tập ID trong RAM, 30 cặp kỹ năng, thay cách lấy ứng viên | Cùng ID và số kỹ năng khớp trên 30/30 truy vấn. Trung vị 37,551 ms → 9,854 ms | Chỉ đo tra cứu. Chi phí tạo chỉ mục, bộ nhớ, inference, xếp hạng và mạng chưa tính. |
| FTS5 cho cụm mới | Một CV, giữ checkpoint và năm, bật/tắt tìm cụm chính xác | 526 → 2.749 tin. Cụm mới giúp truy xuất 476 tin không có ID từ điển | Một ví dụ. Có thể tìm trúng từ nhưng sai ngữ cảnh. |
| Cộng điểm nguyện vọng | 30 cặp kỹ năng × 5 quyền lợi. Cùng hồ sơ, tập ứng viên và quy tắc xử lý hòa điểm. So 0 với 0,30 | Top 10 có quyền lợi từ 24,6% lên 98,3%. Tỷ lệ khớp đủ hai kỹ năng trung bình giữ ở 97,0% | Kiểm tra hành vi của công thức. Không chứng minh 0,30 tối ưu hay có thêm người ứng tuyển. |

## Diễn giải luồng chạy trên slide 3

Trên đường dữ liệu, mã tin là khóa nối giữa văn bản, kỹ năng và bằng chứng đãi ngộ. Trước truy vấn, hệ thống loại tin trùng và quá ngắn, che thông tin liên hệ, lập chỉ mục. Lúc có CV, PhoBERT gán nhãn BIO rồi chuẩn hóa về ID kỹ năng. FastAPI gọi hàm truy xuất, lấy hợp các danh sách job ID và đếm số khóa khác nhau khớp mỗi tin. Tìm theo cụm dùng SQLite FTS5. Không dùng cosine similarity trong luồng này.

Chế độ mặc định có đủ 451.940 văn bản. Chế độ PhoBERT job index dùng riêng các posting list sinh từ checkpoint của nhóm và hiển thị kích thước đang có. Không trộn hai tập khi đo. Cơ sở SQLite thứ hai được cập nhật nguyên lô, mỗi lần đọc là một snapshot nhất quán.

Với m khóa khớp và n khóa của tin, điểm kỹ năng S = m + 0,10 × m/n. Phần cộng tối đa 0,10 chỉ phân biệt tin có cùng số khóa khớp. Trong tìm kiếm mặc định, n gồm ID đã lưu và cụm bổ sung khớp truy vấn. Với chỉ mục WM2, n là số khóa WM2 khác nhau của tin. Điểm cuối = S/max(S) + 0,30 × b. b là phần nguyện vọng có bằng chứng, bằng 0 nếu không chọn gì. Đây là hai trọng số kinh nghiệm. Việc chia max theo truy vấn khiến điểm không so sánh được giữa hai CV.

## Thầy hỏi vì sao có thể tin kết quả

1. **Đơn vị đo là gì?** Strict span F1 yêu cầu đúng cả hai biên của kỹ năng. Precision là tỷ lệ span dự đoán đúng. Recall là tỷ lệ span vàng được tìm thấy. F1 là trung bình điều hòa của hai đại lượng đó. Coverage là tỷ lệ tin có ít nhất một span, kể cả span sai.
2. **Tại sao tin ngoài IT cần kiểm tra riêng?** Trên phiếu Tinix chấm mù của nhóm, precision chặt của PhoBERT 76,7%, từ điển 91,3%. Kết quả #77349 tìm được “bóc tách khối lượng”. #333372 lại gán “Keo dán 502” trong danh mục hàng hóa. Đây là hai quan sát minh họa, không phải mẫu chấm điểm mới.
3. **Có phải do chọn truy vấn đẹp?** Benchmark tạo 30 cặp khác nhau từ các tin có ít nhất hai kỹ năng, seed 4868. Mỗi cặp chạy 6 lần xen kẽ sau warm-up. Lấy trung vị từng truy vấn rồi trung vị qua truy vấn. Kiểm tra toàn bộ ánh xạ ID → số lần khớp. Đo trên i5-7400 khi tiến trình nền hoạt động. Cặp sinh từ chính kho có xu hướng dễ khớp hơn CV mới.
4. **Sai số được tính thế nào?** Bootstrap 10.000 lần. Với pilot lấy lại mẫu theo tin, giữ cặp kết quả hai pipeline. Với latency và benefit lấy lại theo cặp kỹ năng, giữ cả năm nguyện vọng cùng nhau. Khoảng 95% theo percentile. Không coi từng slot trong top 10 là độc lập. Đây là độ nhạy trên mẫu, không bao gồm thiên lệch gán nhãn hay lựa chọn dữ liệu.
5. **nDCG@10 chứng minh điều gì?** Điểm ưu tiên các tin liên quan ở vị trí cao. Kết quả TF-IDF trên Tinix dùng nhãn đại diện từ tiêu đề. TopCV dùng đánh giá người. Không so trực tiếp hai điểm hoặc gán chúng cho reranker của demo. Cần đánh giá mù hai danh sách cùng pool bằng người dùng trước khi kết luận về ích lợi.

## Truy vết

- [Checkpoint PhoBERT của nhóm](../../demo-models/README.md), [báo cáo đánh giá gốc](../../docs/danh-gia-wm.md), [log theo seed](wm2-runs.csv).
- [Pilot](wm2-pilot.json), [kết quả từng truy vấn](architecture-ablation.json), [pipeline tính coverage](../../demo/census.py), [benchmark](../../demo/benchmark.py), [bootstrap](../../demo/intervals.py).
- Cơ sở thiết kế gồm [PhoBERT của Nguyen và Nguyen](https://aclanthology.org/2020.findings-emnlp.92/), [SQLite FTS5 và truy vấn cụm từ](https://www.sqlite.org/fts5.html), [các bước retrieval, scoring, reranking](https://developers.google.com/machine-learning/recommendation/overview/types). Đây là tài liệu về phương pháp. Các số liệu JobLens lấy từ dự án và phép thử cục bộ.
