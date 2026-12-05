# Hướng dẫn gán nhãn ngành nghề

Mục đích: tạo tập vàng (người gán) để đánh giá mô hình xếp một tin tuyển dụng vào **nhóm nghề**. Gán ở **cấp tin, một nhãn**: mỗi tin chọn đúng một nhóm.

Tập này chỉ dùng làm test. Người gán **không thấy** ngành mà trang nguồn ghi, cũng không thấy nhãn mà luật hay mô hình đoán, để tập không thiên về cách gán tự động.

## 1. Gán theo việc người đó làm, không theo ngành của công ty

Câu hỏi khi gán: **"Người được tuyển sẽ làm việc gì hằng ngày?"**

- Nhân viên kinh doanh ở công ty xây dựng → `kd`, không phải `xd`.
- Kế toán ở bệnh viện → `tc`, không phải `yt`.
- Kỹ sư phần mềm ở ngân hàng → `it`, không phải `tc`.
- Phụ bếp trong siêu thị → `dl`, không phải `kd`.

Ngành của công ty chỉ dùng để phân xử khi bản thân công việc không nói rõ (xem mục 4).

## 2. Các nhóm

Gõ mã ngắn vào cột `nganh`.

| Mã | Nhóm | Gán khi người đó chủ yếu… | Ví dụ |
|---|---|---|---|
| `kd` | Kinh doanh, bán hàng, chăm sóc khách hàng | bán hàng, tìm khách, tư vấn bán, chăm sóc khách hàng, quản lý cửa hàng, vận hành sàn thương mại điện tử | Nhân viên kinh doanh, telesale, cửa hàng trưởng, trình dược viên, tư vấn bảo hiểm, môi giới bất động sản |
| `sx` | Sản xuất, cơ khí, lao động phổ thông | làm trong xưởng, nhà máy: vận hành máy, cơ khí, QA/QC sản phẩm, kế hoạch sản xuất, bảo trì máy, may, lao động phổ thông | Công nhân, thợ hàn, kỹ sư cơ khí, nhân viên QC, quản đốc, thợ sửa ô tô, lập trình CNC |
| `tc` | Tài chính, kế toán, ngân hàng, bảo hiểm | ghi sổ, kế toán, kiểm toán, phân tích tài chính, nghiệp vụ ngân hàng (tín dụng, giao dịch, quan hệ khách hàng của ngân hàng) | Kế toán tổng hợp, chuyên viên tín dụng, giao dịch viên, kiểm soát nội bộ |
| `xd` | Xây dựng, kiến trúc, nội thất, bất động sản | thiết kế, thi công, giám sát công trình; kiến trúc, nội thất; kỹ thuật tòa nhà; dự toán, hồ sơ thầu xây dựng | Kỹ sư xây dựng, kiến trúc sư, giám sát thi công, kỹ thuật tòa nhà, kỹ sư M&E công trình |
| `ns` | Nhân sự, hành chính, pháp chế | tuyển dụng, C&B, hành chính văn phòng, thư ký, trợ lý, lễ tân văn phòng, pháp chế | Chuyên viên tuyển dụng, nhân viên hành chính, trợ lý giám đốc, pháp chế |
| `gd` | Giáo dục, đào tạo, nghiên cứu | dạy học, trợ giảng, đào tạo, nghiên cứu khoa học | Giáo viên, giảng viên, giáo viên tiếng Anh, chuyên viên đào tạo, nghiên cứu viên |
| `dl` | Nhà hàng, khách sạn, du lịch, dịch vụ | phục vụ, pha chế, bếp, buồng phòng, lễ tân khách sạn, hướng dẫn du lịch, bảo vệ, tạp vụ, vệ sinh, giúp việc | Phục vụ, barista, đầu bếp, lễ tân khách sạn, bảo vệ, quản lý nhà hàng |
| `lg` | Kho vận, vận tải, mua hàng | quản lý kho, giao nhận, lái xe, điều phối vận tải, xuất nhập khẩu, chứng từ, thu mua | Thủ kho, tài xế, nhân viên giao hàng, nhân viên xuất nhập khẩu, nhân viên mua hàng |
| `mkt` | Marketing, truyền thông | marketing, nội dung, quảng cáo, PR, thương hiệu, nghiên cứu thị trường, làm video truyền thông | Nhân viên marketing, content, digital marketing, trade marketing, PR |
| `dt` | Điện, điện tử, viễn thông | điện công nghiệp, điện dân dụng, điện lạnh, điện tử, tự động hóa, viễn thông, camera | Kỹ sư điện, thợ điện, kỹ thuật điện lạnh, kỹ sư tự động hóa, kỹ thuật viễn thông |
| `yt` | Y tế, dược, chăm sóc sức khỏe | khám chữa bệnh, điều dưỡng, dược sĩ, xét nghiệm, kỹ thuật viên y tế, spa, thẩm mỹ, dinh dưỡng | Bác sĩ, điều dưỡng, dược sĩ bán thuốc tại nhà thuốc, kỹ thuật viên xét nghiệm, kỹ thuật viên spa |
| `it` | Công nghệ thông tin | phần mềm, phần cứng máy tính, mạng, dữ liệu, kiểm thử, IT helpdesk | Lập trình viên, tester, kỹ sư dữ liệu, IT helpdesk, quản trị hệ thống |
| `tk` | Thiết kế, nghệ thuật, giải trí | thiết kế đồ họa, thời trang, rập; nhiếp ảnh, quay dựng phim; vẽ; diễn xuất | Graphic designer, thiết kế thời trang, nhân viên rập, nhiếp ảnh, dựng phim |
| `nong` | Nông nghiệp, môi trường, năng lượng | trồng trọt, chăn nuôi, thủy sản, thú y; xử lý nước thải, quan trắc, hồ sơ môi trường; năng lượng | Kỹ sư nông nghiệp, kỹ thuật nuôi tôm, kỹ sư môi trường, vận hành trạm xử lý nước thải |
| `nn` | Ngôn ngữ, dịch thuật | phiên dịch, biên dịch là việc chính | Phiên dịch tiếng Trung, biên dịch tài liệu |
| `khac` | Nhóm nghề khác | đọc đủ thông tin nhưng không nhóm nào ở trên hợp | Giám đốc điều hành chung, quản lý dự án không rõ lĩnh vực |
| `?` | Không xác định được | tin quá ngắn, lộn xộn hoặc mâu thuẫn, không đủ để chọn | |

## 3. Cách đọc một tin

1. Đọc **tên công việc** trước. Tên rõ ("Kế toán kho", "Phụ bếp") thì đối chiếu nhanh với mô tả rồi gán.
2. Tên chung chung ("Nhân viên kỹ thuật", "Kỹ sư", "Nhân viên dự án") thì **đọc mô tả và yêu cầu** để biết người đó làm gì.
3. Chỉ dùng chữ trong file. Không tra công ty trên mạng.
4. Tin tiếng Anh gán giống tin tiếng Việt.

## 4. Quy tắc quyết định

1. **Việc kiêm nhiệm: chọn việc chính.** Việc chính là việc chiếm phần lớn mô tả, hoặc được nêu đầu tiên trong tên. "Kế toán kiêm hành chính" → `tc`. "Lễ tân kiêm kế toán" thì đọc mô tả xem việc nào nhiều hơn.
2. **Quản lý thì theo bộ phận được quản lý.** Trưởng phòng kinh doanh → `kd`. Quản đốc xưởng → `sx`. Quản lý nhà hàng → `dl`. Giám đốc điều hành chung, không gắn với bộ phận nào → `khac`.
3. **Kỹ thuật thì theo loại kỹ thuật.**
   - Thiết kế, giám sát, thi công công trình; kỹ thuật tòa nhà → `xd`.
   - Điện, điện lạnh, tự động hóa, viễn thông → `dt`, kể cả khi làm trong nhà máy.
   - Cơ khí, vận hành máy, bảo trì máy móc (không phải điện), sửa ô tô → `sx`.
   - Phần mềm, mạng, máy tính → `it`. Lập trình máy CNC là `sx`, không phải `it`.
   - "Thiết kế" theo đối tượng được thiết kế: thiết kế cơ khí → `sx`, thiết kế điện → `dt`, thiết kế kết cấu, nội thất → `xd`, thiết kế đồ họa, thời trang → `tk`.
4. **Kiểm tra chất lượng thì theo nơi kiểm.**
   - QA/QC sản phẩm, phòng thí nghiệm của nhà máy, hóa nghiệm → `sx`.
   - QA/QC công trình → `xd`.
   - Kiểm thử phần mềm → `it`.
   - Giám sát chất lượng cuộc gọi, dịch vụ khách hàng → `kd`.
   - Xét nghiệm y tế → `yt`.
5. **Nghiên cứu, R&D.** Nghiên cứu khoa học, phòng thí nghiệm của viện hay trường → `gd`. R&D sản phẩm trong doanh nghiệp thì theo nơi làm sản phẩm: công thức thực phẩm ở nhà máy → `sx`, món ăn ở chuỗi nhà hàng → `dl`, phần mềm → `it`.
6. **Bán hàng luôn là `kd`**, dù bán thứ gì: thiết bị y tế, phần mềm, bảo hiểm, bất động sản.
7. **Chỉ khi công việc không nói rõ** mới dùng ngành của công ty để chọn. Ví dụ "Nhân viên kỹ thuật" ở công ty điện lạnh, mô tả chỉ ghi "lắp đặt, bảo trì thiết bị" → `dt`.
8. **Thực tập sinh** gán theo việc được giao như nhân viên chính thức. Không rõ việc gì thì `?`.
9. **Còn phân vân giữa hai nhóm:** chọn nhóm hợp hơn và ghi nhóm còn lại vào cột `ghi_chu`, ví dụ "phân vân sx/dt". Những tin này sẽ được xem lại khi phân tích lỗi.

## 5. Gán đôi và Cohen's κ

- Người thứ hai gán độc lập khoảng 10% số tin, trong file riêng. Không xem nhãn của người thứ nhất.
- Đo Cohen's κ trên các tin gán đôi. Dưới 0,7 thì xem lại các cặp nhóm hay bị lệch và sửa mục 4.
- Sau khi đo κ, hai người thống nhất nhãn cuối cho các tin lệch. Ghi lại các trường hợp mới vào mục 4.
