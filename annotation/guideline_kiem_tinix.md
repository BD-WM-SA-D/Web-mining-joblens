# Hướng dẫn chấm phiếu kiểm trên Tinix (kỹ năng, đãi ngộ)

Hai phiếu này đo **độ chính xác** của bộ trích kỹ năng và luật đãi ngộ khi chạy trên tin của mọi ngành, không chỉ IT. Mỗi dòng chỉ cần một ô. Phiếu mù: không biết dòng nào do hệ nào sinh ra, đừng đoán.

Quy tắc gốc vẫn là [guideline_skill.md](guideline_skill.md) và [guideline_dai_ngo.md](guideline_dai_ngo.md). Tài liệu này chỉ thêm cách chấm và cách áp quy tắc cho ngành ngoài IT.

## 1. Phiếu kỹ năng (`tinix_skill_check.csv`)

Mỗi dòng có một câu và một đoạn (`doan_duoc_bat`) mà hệ cho là kỹ năng. Điền cột `dung` theo bảng:

| Điền | Khi nào | Ví dụ |
|---|---|---|
| **1** | Đoạn là kỹ năng cứng **và** ranh giới đúng như mình sẽ bôi | "Thành thạo phần mềm MISA" → `MISA` |
| **2** | Là kỹ năng nhưng ranh giới lệch: thiếu hoặc thừa chữ | "đọc hiểu bản vẽ kỹ thuật" → `bản vẽ`; "sử dụng Excel" → `sử dụng Excel` |
| **0** | Không phải kỹ năng theo guideline, hoặc chỉ là mảnh chữ vô nghĩa | `giao tiếp`, `tiếng Anh`, `bằng lái B2`, `hóa`, `etc` |

Nếu đoạn xuất hiện nhiều lần trong câu thì chấm lần đầu tiên.

### Kỹ năng ngoài IT

Phép thử vẫn là: **ứng viên có phải biết dùng hoặc biết làm cái này mới làm được việc không, và có kiểm tra được không?**

| Gán là kỹ năng (1 hoặc 2) | Không gán (0) |
|---|---|
| Phần mềm nghề: MISA, FAST, SAP, AutoCAD, Revit, SolidWorks, WMS, POS | Ngoại ngữ đứng riêng: tiếng Trung, tiếng Hàn, IELTS, N2 |
| Nghiệp vụ cụ thể: kế toán tổng hợp, kế toán thuế, bóc tách khối lượng, xử lý nước thải, quản lý kho, pha chế, phiên dịch tiếng Trung, chăm sóc da, lập trình PLC | Kỹ năng mềm, tính cách: giao tiếp, thuyết phục, chịu áp lực, nhanh nhẹn, trung thực |
| Thao tác máy, kỹ thuật: vận hành máy CNC, tiện CNC, hàn TIG, đọc hiểu bản vẽ kỹ thuật | Bằng cấp, giấy phép, chứng chỉ hành nghề: bằng lái B2, chứng chỉ hành nghề dược, tốt nghiệp cao đẳng |
| Hệ thống quy trình, tiêu chuẩn làm việc: 5S, ISO 9001, HACCP, GMP, Kaizen | Từ quá chung: kỹ thuật, văn phòng, máy tính, phần mềm, bán hàng, kinh doanh |
| Kênh, công cụ marketing cụ thể: SEO, Facebook Ads, Google Ads, CapCut | Tên sản phẩm, thuốc, nhãn hàng mà công ty bán (ví dụ tên một dòng thuốc) |
| `tin học văn phòng`, `vi tính văn phòng` khi đứng riêng | Nơi chốn, đối tượng khách hàng, chức danh: nhà hàng, khách hàng doanh nghiệp, nhân viên kho |

**Ranh giới:** dùng quy tắc mục 3 của guideline kỹ năng. Câu "Phiên dịch tiếng Trung" thì cả cụm là nghiệp vụ, chấm 1. Còn `tiếng Trung` đứng riêng là ngoại ngữ, chấm 0.

Không chắc thì chọn theo dòng gần nhất trong bảng và ghi một dòng vào `ghi_chu`.

## 2. Phiếu đãi ngộ (`tinix_benefit_check.csv`)

Có hai loại dòng. Câu đã được che email và số điện thoại.

**Dòng có `nhom_luat_doan`** (luật bảo câu có nhóm này): điền cột `dung`.

- **1**: câu thật sự nói về nhóm đó, theo bảng nhóm và quy tắc quyết định của guideline đãi ngộ.
- **0**: không nói về nhóm đó. Ví dụ: luật đoán `can_bang_cuoc_song` cho câu "làm từ thứ 2 đến chủ nhật"; luật đoán `phu_cap` cho câu "hỗ trợ chi phí thi chứng chỉ" (đó là `dao_tao`).
- Chỉ xét **đúng nhóm được hỏi**. Câu dài nhiều ý thì vẫn chấm 1 nếu một ý trong câu thuộc nhóm đó.
- Câu là yêu cầu với ứng viên, không phải đãi ngộ ("sẵn sàng tăng ca") thì chấm 0.

**Dòng `nhom_luat_doan` trống** (luật không thấy nhóm nào): điền cột `nhom_bi_bo_sot`.

- Ghi mã các nhóm mà câu thật sự có, cách nhau bằng dấu phẩy. Ví dụ: `bao_hiem,nghi_phep_team`.
- Câu không có đãi ngộ nào, chỉ có câu chung chung ("hưởng đầy đủ chế độ theo quy định"), hoặc là câu cụt thì ghi **0**.
- "Chế độ theo luật lao động" không nói cụ thể là bảo hiểm thì ghi 0. Có chữ BHXH, BHYT thì ghi `bao_hiem`.

Mã nhóm: `luong`, `thuong`, `bao_hiem`, `nghi_phep_team`, `dao_tao`, `phu_cap`, `thiet_bi`, `can_bang_cuoc_song`, `thang_tien`, `moi_truong_van_hoa`, `phuc_loi_khac`.

## 3. Sau khi chấm

- Lưu file CSV giữ nguyên tên, không đổi thứ tự dòng hay xóa cột.
- Chỉ một người chấm. Số này chỉ dùng để báo cáo độ chính xác, không dùng để sửa luật hay chọn mô hình.
