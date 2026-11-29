# Hướng dẫn gán nhãn đãi ngộ

Mục đích: tạo tập vàng (người gán) để đánh giá mô hình nhận diện **nhóm đãi ngộ** mà mỗi câu trong tin tuyển dụng IT nhắc tới. Gán ở **cấp câu, đa nhãn**: một câu có thể thuộc không, một hay nhiều nhóm.

Tập này chỉ dùng làm dev và test. Không trộn với nhãn gợi ý từ khóa. Câu test được gán **không có gợi ý sẵn**, để tập không thiên về baseline từ khóa.

## 1. Câu được gán

- Câu lấy từ mục quyền lợi và từ mô tả của tin. Người gán thấy câu và **tên mục** chứa nó (mô tả, yêu cầu, quyền lợi), nhưng không phải gán tên mục.
- Câu được tách sẵn. Không sửa nội dung câu.
- Tiếng Việt và tiếng Anh như nhau: "Annual performance review" và "Hybrid working" gán như câu tiếng Việt tương đương. Tin của một số trang chủ yếu bằng tiếng Anh.
- Mỗi câu chọn các nhóm áp dụng, hoặc chọn `khong_co` nếu không nhóm nào áp dụng. Không bỏ trống.
- **Câu mô tả công việc hoặc yêu cầu thì chọn `khong_co`.** Đó là câu bình thường, chỉ là không có đãi ngộ.
- Ô "câu cụt hoặc tiêu đề" chỉ dành cho đoạn không đủ nghĩa (tiêu đề mục như "Your Skills and Experience", câu bị cắt dở). Không dùng cho câu không có đãi ngộ, và không dùng cho câu quảng bá chung chung ("Sẵn sàng trao quyền, cơ hội đột phá cho người trẻ") vì đó là câu đủ nghĩa: chọn `khong_co`. Câu về đa dạng, hòa nhập ("chúng tôi chào đón mọi người, bất kể xuất thân") tính là `moi_truong_van_hoa`.

## 2. Các nhóm

| Nhóm | Gán khi câu nói rõ có | Ví dụ |
|---|---|---|
| `thuong` | Thưởng theo kết quả, tháng 13, thưởng lễ tết, thưởng dự án | "Thưởng tháng 13 và thưởng KPI hằng quý" |
| `bao_hiem` | Bảo hiểm (xã hội, y tế, sức khỏe, PVI...) và khám sức khỏe định kỳ | "Bảo hiểm sức khỏe cho nhân viên và người thân", "Khám sức khỏe định kỳ hằng năm" |
| `nghi_phep_team` | Nghỉ phép, nghỉ mát, du lịch công ty, team building, tiệc | "12 ngày phép, du lịch hằng năm" |
| `dao_tao` | Đào tạo, khóa học, hỗ trợ chứng chỉ, ngân sách học tập | "Hỗ trợ chi phí thi chứng chỉ AWS" |
| `phu_cap` | Phụ cấp ăn trưa, đi lại, điện thoại, gửi xe, các khoản cộng thêm cố định | "Phụ cấp ăn trưa 730.000đ/tháng" |
| `thiet_bi` | Cấp laptop, màn hình, thiết bị làm việc | "Được cấp MacBook Pro" |
| `can_bang_cuoc_song` | Làm từ xa, hybrid, giờ làm linh hoạt, không hoặc hạn chế OT, nghỉ T7 CN | "Làm việc hybrid 2 ngày/tuần", "Giờ làm linh hoạt 8:00 đến 9:00", "Không OT, nghỉ thứ Bảy và Chủ nhật" |
| `thang_tien` | Lộ trình thăng tiến, cơ hội lên cấp, lộ trình nghề nghiệp | "Lộ trình lên Senior trong 2 năm" |
| `moi_truong_van_hoa` | Môi trường, văn hóa làm việc được nêu như một lợi ích | "Môi trường trẻ, năng động, khuyến khích đổi mới" |
| `luong` | Mức lương, khoảng lương, cách thỏa thuận lương, xét hoặc tăng lương theo kỳ, lương thử việc | "Thu nhập thỏa thuận theo năng lực", "Lương 15 đến 25 triệu", "Review lương 2 lần/năm", "Hưởng 100% lương thử việc" |
| `phuc_loi_khac` | Văn phòng tiện nghi, đồ ăn thức uống tại công ty, ưu đãi sản phẩm hoặc dịch vụ của công ty, và đãi ngộ rõ ràng khác không thuộc nhóm nào ở trên | "Hoa quả và bánh kẹo hàng ngày", "Trà, cà phê miễn phí", "Ưu đãi cước dịch vụ của công ty", "Vay ưu đãi tại ngân hàng" |

`phuc_loi_khac` là chỗ chứa câu lạ. Ghi một dòng vào ô ghi chú cho biết đó là đãi ngộ gì. Quà tặng dịp lễ, sinh nhật gán `thuong`.

## 3. Không gán

| Không gán | Lý do |
|---|---|
| Công nghệ dùng trong dự án ("Modern tech stack: Golang, Kafka") | Mô tả công việc, không phải đãi ngộ; chọn `khong_co` |
| Yêu cầu với ứng viên ("có laptop riêng", "sẵn sàng làm OT") | Đây là yêu cầu, không phải đãi ngộ công ty cung cấp |
| Quảng bá chung ("môi trường năng động, thân thiện") | Không nêu một đãi ngộ cụ thể |
| Giới thiệu công ty, sản phẩm, quy mô | Không phải đãi ngộ |
| Câu phủ định ("không có thưởng") | Gán `khong_co`, vì công ty **không** cung cấp |

## 4. Quy tắc quyết định

1. **Mọi chuyện về lương là `luong`:** mức lương, "lương cạnh tranh", thỏa thuận, review hoặc tăng lương theo kỳ, lương thử việc. Lương thử việc (ví dụ "100% lương trong thời gian thử việc") là `luong`, không phải `phu_cap`. Thưởng là `thuong`, khoản cộng thêm cố định là `phu_cap`.
2. **Nói rõ mới gán.** Câu chỉ ngụ ý thì không gán. "Môi trường thoải mái" không phải `can_bang_cuoc_song`.
3. **Một câu nhiều đãi ngộ thì gán nhiều nhóm.** "Thưởng tháng 13, bảo hiểm sức khỏe, du lịch hằng năm" → `thuong`, `bao_hiem`, `nghi_phep_team`.
4. **Thưởng và phụ cấp:** khoản gắn với kết quả hoặc dịp (KPI, lễ, tết, dự án) là `thuong`; khoản cố định hằng tháng (ăn trưa, xăng xe) là `phu_cap`.
5. **Bảo hiểm bắt buộc theo luật** ("đóng BHXH, BHYT, BHTN đầy đủ") vẫn gán `bao_hiem`. Khám sức khỏe định kỳ cũng là `bao_hiem`, kể cả khi câu không nhắc bảo hiểm.
6. **`can_bang_cuoc_song`** gán khi câu nêu cụ thể một trong các ý: làm từ xa hoặc hybrid, giờ làm linh hoạt (chọn giờ bắt đầu, kết thúc), không hoặc hạn chế OT, nghỉ thứ Bảy và Chủ nhật. Không gán trong các trường hợp sau:
   - Câu chỉ nêu lịch làm việc bình thường ("Thứ Hai đến Thứ Sáu, 8h đến 17h") là `khong_co`, vì đó là thông tin.
   - Khẩu hiệu "chú trọng work-life balance" mà không nêu cụ thể là `khong_co`, hoặc `moi_truong_van_hoa` nếu nói về văn hóa.
   - "Môi trường làm việc linh hoạt" chung chung là `moi_truong_van_hoa`.
   - "Nghỉ phép linh hoạt" là `nghi_phep_team`.
   - "Phụ cấp tăng ca" hoặc "OT được trả lương" là `phu_cap`, không phải `can_bang_cuoc_song`.
7. **Thăng tiến, đào tạo và "cơ hội phát triển".** Chỉ gán khi câu nêu cụ thể:
   - `thang_tien`: lên cấp bậc hoặc vị trí ("lên Senior sau 2 năm"), lộ trình nghề nghiệp rõ ràng, cơ hội thăng chức, review lộ trình thăng tiến.
   - `dao_tao`: hoạt động học cụ thể (khóa học, hỗ trợ chứng chỉ, mentor, chương trình đào tạo, seminar).
   - "Cơ hội phát triển", "grow with us", "học hỏi từ chuyên gia" mà không nêu hình thức là lời quảng bá chung: gán `khong_co`.
   - Câu có cả hai ý ("đào tạo và có lộ trình thăng tiến rõ ràng") gán cả hai nhóm.
8. **Đào tạo nội bộ** ("được đào tạo trong quá trình làm việc", onboarding) gán `dao_tao` khi nêu rõ là quyền lợi; chỉ mô tả quy trình làm việc thì không gán.
9. **Câu danh sách** có nhiều đãi ngộ liền nhau: gán đủ các nhóm có mặt, không bỏ sót nhóm nào chỉ vì câu dài.
10. **Câu ghép nhiều ý** mà một ý là yêu cầu, một ý là đãi ngộ: chỉ gán cho ý đãi ngộ.

## 5. Câu khó

- Không chắc thì chọn theo quy tắc gần nhất, tick ô **"khó / cần bàn"** và ghi một dòng lý do.
- Câu "cần bàn" được bàn chung trước khi chốt, và quyết định được ghi lại thành ví dụ cho hướng dẫn.

## 6. Quy trình

- Mẫu lấy ngẫu nhiên với seed cố định, giới hạn số câu mỗi tin.
- Làm thử khoảng 50 câu để thống nhất cách hiểu trước khi gán tập chính.
- Người thứ hai gán độc lập khoảng 10% số câu. Đo Cohen's κ cho từng nhóm và nhóm nào κ thấp thì xem lại định nghĩa.
- Nhóm tần suất thấp (làm từ xa, không OT, thiết bị) có thể cần lấy mẫu có chủ đích để đủ ví dụ. Ghi rõ phần lấy mẫu có chủ đích để báo cáo không lẫn với phần ngẫu nhiên.
- Tập test đóng băng bằng mã băm, không sửa sau khi đã chấm.
