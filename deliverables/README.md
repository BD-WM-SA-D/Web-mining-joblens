# JobLens · IT4868E Web Mining

## Tài liệu trình bày

- [Slide HUST bằng tiếng Anh](slides/JobLens-HUST.pptx) · [PDF](slides/JobLens-HUST.pdf) · [Chạy demo trên slide 4](../demo/README.md)
- Bản trước · [PowerPoint tiếng Anh, 15 slide](slides/JobLens-Defense-15.pptx) có ghi chú thuyết trình.
- [PDF bản trước](slides/JobLens-Defense-15.pdf) để xem nhanh.
- [Báo cáo tiếng Việt, 9 trang](report/main.pdf) và [mã LaTeX](report/main.tex). Thư mục [architecture](report/architecture/) chứa hình minh họa, mã Graphviz và công cụ dựng lại hình.

## Chuẩn bị phản biện

- [Rà soát kiến trúc, thí nghiệm và giới hạn](defense/JobLens-Review.md) bổ sung cho báo cáo chính.
- [Sơ đồ luồng huấn luyện, đánh giá và dịch vụ](defense/architecture.svg).
- [Kết quả trích kỹ năng theo seed](defense/wm2-runs.csv) và [kiểm tra độ nhạy trên hai tin giả lập](defense/demo-sensitivity.csv).

Mốc mã nguồn là [38039e5](https://github.com/BD-WM-SA-D/Web-mining-joblens/tree/38039e5). Kết quả chấm tay TopCV trong [nhật ký](https://github.com/BD-WM-SA-D/Web-mining-joblens/tree/c4abc50) và kết quả truy hồi Tinix dùng hai cách định nghĩa độ phù hợp khác nhau. Mức tăng nDCG@10 trong thí nghiệm Tinix chưa chứng minh hiệu quả của tính năng ưu tiên đãi ngộ trong dịch vụ.

## Dựng lại tài liệu

Từ thư mục gốc của repo, dùng Tectonic với phông Times New Roman và Arial để biên dịch báo cáo. Các ảnh PNG đã có sẵn.

```sh
cd deliverables/report
tectonic main.tex
```

Để tính lại hai tệp CSV từ thư mục gốc, dùng Python 3.12 có NumPy và Git. Nếu bản clone chưa có commit c4abc50, chạy `git fetch origin nhat-ky` trước.

```sh
python deliverables/defense/recompute.py
```

Script tổng hợp log đã lưu và chạy ví dụ tính điểm. Không huấn luyện lại mô hình. Sơ đồ sử dụng [Lucide](defense/LUCIDE-LICENSE.txt).
