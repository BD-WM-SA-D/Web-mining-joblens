# JobLens | Rà soát trước bảo vệ IT4868E

**Kết luận.** Phần trích kỹ năng có bằng chứng tốt nhất. Phần xếp hạng tạo ra demo dễ hiểu nhất nhưng khoảng cách giữa demo và thí nghiệm cũng lớn nhất. Nếu bị hỏi “cải thiện cho ai?”, hãy trả lời bằng đúng đối tượng đo của từng thí nghiệm. Không ghép ba tập đánh giá thành một kết quả.

**Câu hỏi xuyên suốt đề xuất.** Khi biến văn bản tuyển dụng thành kỹ năng và ưu tiên, thành phần nào giúp nhận diện kỹ năng tốt hơn, thành phần nào thay đổi thứ hạng và thay đổi nào đã được người đánh giá xác nhận?

Rà soát mã [main 38039e5](https://github.com/BD-WM-SA-D/Web-mining-joblens/tree/38039e5), [nhật ký c4abc50](https://github.com/BD-WM-SA-D/Web-mining-joblens/tree/c4abc50), slide 13 trang và bản 15 trang sửa kèm theo. Đã đọc mã và tính lại trung bình từ log. Chưa chạy lại huấn luyện, sinh hồ sơ LLM, đo trên Tinix hoặc thực nghiệm người thật. Không có rubric chính thức của lớp trong những nguồn đã xem. Tiêu chí dưới đây dùng để chuẩn bị phản biện, không dự báo điểm số.

## 1. So sánh các bài công khai

Chọn các bài có địa chỉ kho mã và mô tả kiểm chứng được, ưu tiên IT4868E. Đọc báo cáo, README, ghi chú thí nghiệm tùy tài liệu công khai. Không chạy mã của nhóm khác. Không so trực tiếp điểm F1, Spearman hoặc nDCG giữa các bộ dữ liệu. Không xem số lượng mô hình là thước đo chất lượng.

| Dự án và bằng chứng | Họ làm rõ hơn ở đâu | Thay đổi cụ thể cho JobLens |
|---|---|---|
| [HUST Group 20, xếp hạng điện thoại](https://github.com/phunggiahuy159/vn-comparative-opinion-ranking/blob/53d3ba5/report/final_report.tex) | Đo đóng góp của nguồn tin báo chí. Bỏ so sánh trực tiếp làm ρ từ 0,48 xuống 0,40. Khoảng tin cậy cho chênh lệch với xếp hạng theo cảm xúc là [−0,02, 0,23]. Họ nêu giới hạn của kết luận. | Giữ nguyên query, pool và trọng số. Bỏ từng nguồn kỹ năng, ngành và phúc lợi. Đo sự thay đổi trên cùng nhãn độc lập. Báo cả kết quả âm. |
| [HUST, điều hướng Wikipedia](https://github.com/kongwoang/wikipedia-navigation-mining/blob/ea3eeb2/reports/viwiki-2026/full-v1/RESULTS.md) | Cùng ngân sách 100.000 bài và cùng BFS, chỉ thay tập đích được phép xếp hạng, nDCG@10 tăng từ 0,3343 lên 0,4079. Họ phân biệt thiếu ứng viên và lỗi xếp hạng. | Đo bao nhiêu tin phù hợp bị loại trước khi tính điểm vì không trùng kỹ năng. Sau đó tính riêng thứ hạng trong tập còn lại. Hiện chỉ nhìn top 10 sẽ gộp hai lỗi. |
| [HUST Group 08, FactFinder](https://github.com/hungtranvg62/FactFinder---Web-Mining-project/blob/482939f/docs/report-notes.md) | Giải thích ai tạo nhãn SciFact, cách lấy negative và số nào chỉ là dev. Ví dụ MedCPT có Recall@100 cao trên dev nhưng nDCG@10 thấp hơn BGE. | Bổ sung Recall@100, tỷ lệ trả được 10 kết quả, tỷ lệ không có kết quả, ngoài nDCG@10. Không chép số Pyserini thành kết quả tự chạy. |
| [HUST IT4868E, MBTI](https://github.com/ducnt3/IT4868E/blob/b96a640/experiment_results_summary.md) | Chia theo tác giả, báo điểm trung bình thay đổi từ 0,7532 xuống 0,6851 và thừa nhận đổi cả đơn vị dự đoán. | Kiểm tra chia theo công ty hoặc cụm mẫu tin đăng lại. Phân biệt phép kiểm loại câu trùng sau dự đoán với thử nghiệm huấn luyện lại sau chia nhóm. |
| [IT4868E Group 19, gợi ý học liệu](https://github.com/DangNH225478/Webmining-IT4868E/tree/c822628) | Tách đường chạy TF-IDF trên CPU khỏi các notebook Transformer và LightGBM. README giúp người chấm khởi động suy luận mà không phải huấn luyện lại. | Đóng gói mẫu dữ liệu được phép chia sẻ, 2 query, 1 job index, kết quả mong đợi và lệnh kiểm tra. Nguồn này chưa đủ để kết luận họ có mô hình tốt hơn. |
| [HUST, tìm kiếm từ điển Nhật](https://github.com/bunbohue19/IT4868E_Web-Mining/tree/6a5b5b1) | Nối mô hình ONNX, Chroma và giao diện truy vấn có metadata. | Khi trình diễn, cho thấy câu bằng chứng, kỹ năng thiếu và lý do đổi hạng trên cùng một truy vấn. Không cần đổi sang vector DB chỉ để làm kiến trúc phức tạp hơn. |
| [ENSA Tétouan, AI & Data Job Market](https://github.com/ranyaadraou/ai-data-job-market-intelligence/tree/0bf7290) | Dữ liệu nghề nghiệp 751.801 tin, kiểm tra độ phủ, mạng đồng xuất hiện kỹ năng, Louvain và dashboard. | Có thể bổ sung biểu đồ cộng đồng kỹ năng nếu trả lời câu hỏi học kỹ năng nào cùng nhau. Chỉ sau khi giải quyết sai lệch lấy mẫu, không ưu tiên tăng số tin hoặc forecast. |

**Hai tài liệu tham khảo về chuẩn đồ án.** [Mannheim IE684, slide 10](https://www.uni-mannheim.de/media/Einrichtungen/dws/Files_Teaching/Web_Mining/FSS2025/WM05-StudentProjects-FSS2025.pdf#page=10) yêu cầu nối câu hỏi, phương pháp, thống kê dữ liệu, đánh giá và kết luận. [UCSD CSE258, slide 11](https://cseweb.ucsd.edu/classes/fa24/cse258-b/slides/assignment2_fa24.pdf#page=11) nhấn mạnh đối chứng, so sánh biểu diễn và cách chọn tham số. Hai nguồn này không quy định điểm ở HUST.

**Bài nghiên cứu cần đối thoại.** [SkillSpan](https://aclanthology.org/2022.naacl-main.366/) giúp đặt bài toán nhận diện cụm và thích nghi miền. Dữ liệu tiếng Anh nên không xếp hạng ngang với TopCV. [CareerPathKG](https://aclanthology.org/2026.eacl-industry.60/) là hướng đối chiếu về cấu trúc tri thức nghề nghiệp. [Ji và cộng sự](https://arxiv.org/abs/2010.11060) giải thích nguy cơ lẫn thời gian trong đánh giá offline. [Dacrema và cộng sự](https://arxiv.org/abs/1907.06902) giải thích vì sao cần tinh chỉnh đối chứng đơn giản công bằng trước khi thêm kiến trúc lớn.

## 2. Kiểm toán kiến trúc và thay đổi mã

![Các đường đánh giá](architecture.png)

| Thành phần | Input, kết quả và ranh giới |
|---|---|
| Huấn luyện | VietJobs và TopCV. Phiên bản chính dùng nhãn LLM cho phần VietJobs và giữ self-training cho TopCV. PhoBERT học BIO, suy luận không gọi LLM. F1 strict đo trên 125 tin TopCV, 1.000 câu. |
| Phân tích thị trường | Tinix 606.878 tin thô, giữ 451.940 tin. TF-IDF và LinearSVC phân 15 nhóm, từ điển chạy toàn bộ, PhoBERT áp dụng cho mẫu phân tầng 48.226 tin phục vụ thống kê. Năm 2026 chưa đủ năm. Thống kê nhắc tới không đo số người được tuyển. |
| Đánh giá truy hồi | Hồ sơ tạo từ kỹ năng trong tin 2025, loại span ở tiêu đề. Chỉ nhận truy vấn có ít nhất 2 kỹ năng và tên chuẩn xuất hiện ít nhất 3 lần ở kho 2026. Chia dev/test theo tên. Dev 874, test 1.566, kho 42.478. Đây là truy hồi theo tên nghề tương đương trên một tập đã lọc. |
| Dịch vụ | Chỉ mục kỹ năng từ điển, tùy chọn bổ sung span PhoBERT khi có. API lọc tin không trùng kỹ năng, sau đó xếp theo mức trùng và nguyện vọng. Không có cơ sở gán mức tăng 36% cho API. |
| Review | ABSA xử lý một nguồn khác, 348 câu test. Macro-F1 cảm xúc 0,590 so với luật bố cục 0,583. Không có đường từ sentiment sang điểm gợi ý trong service hiện tại. |

**Các thay đổi đã kiểm tra bằng Git.** Bản 667fc98 đến 38039e5 thay 14 tệp, thêm 2.758 dòng, xóa 3. [ec29a6e](https://github.com/BD-WM-SA-D/Web-mining-joblens/commit/ec29a6e) bổ sung tỉnh và lương vào đánh giá offline. [08cdff6](https://github.com/BD-WM-SA-D/Web-mining-joblens/commit/08cdff6) thêm mô phỏng và test. Không có thay đổi tương ứng trong service/app.py ở diff này. Nhánh nhật ký lưu kết quả thời kỳ trước Tinix, không thể suy ra hiệu quả của hai thay đổi mới từ nhật ký đó.

### Những câu dễ bị bắt lỗi

1. **“Các em nói chỉ chấm test một lần?”** [Tài liệu](https://github.com/BD-WM-SA-D/Web-mining-joblens/blob/38039e5/docs/danh-gia-wm.md#L31) ghi một lần. [ablation.py](https://github.com/BD-WM-SA-D/Web-mining-joblens/blob/38039e5/tinix/industry/ablation.py#L7) ghi lần thứ ba, hậu nghiệm. [predict.py](https://github.com/BD-WM-SA-D/Web-mining-joblens/blob/38039e5/tinix/industry/predict.py#L1-L14) ghi xác nhận trên dev người gán. Nêu 0,876 là kết quả thăm dò trên tập đã xem. Muốn khẳng định tổng quát hóa cần tập mới khóa trước. κ nhãn ngành còn trống, không lấy κ ở bài đánh giá khác thế vào.
2. **“Vì sao +36% mà điểm chỉ 0,064?”** 0,047 lên 0,064 là +0,017 tuyệt đối, CI95 ghép cặp theo query [0,014, 0,020]. P@10 = 0,059 tương đương khoảng 0,59 tin trùng tên trong 10 kết quả bình quân. Khác tên có thể vẫn phù hợp. Không suy ra tỷ lệ apply. MRR trong [metrics](https://github.com/BD-WM-SA-D/Web-mining-joblens/blob/38039e5/tinix/reco.py#L232-L268) chỉ xét 10 vị trí, nên ghi MRR@10.
3. **“Biết ngành mong muốn từ đâu?”** Code lấy ngành dự đoán của tin truy vấn làm đại diện. Các truy vấn không phải hồ sơ người tìm việc thật. Tên không xuất hiện đủ 3 lần bị loại nên không đại diện nghề hiếm. Đo lại theo tần suất tên và nhiễu ngành.
4. **“Vì sao nhãn LLM tốt hơn?”** F1 tăng đi cùng số span train từ 16.282 lên 21.891. Không tách được độ đúng, số nhãn và mức bao phủ. Để cô lập, giữ cùng ID câu, seed và ngân sách. Làm thêm nhánh khớp số lượng span theo nhóm thay vì xóa ngẫu nhiên nhãn trong câu rồi biến chúng thành token O.
5. **“Tỷ lệ kỹ năng tăng do nhu cầu hay cách lọc?”** [clean.py](https://github.com/BD-WM-SA-D/Web-mining-joblens/blob/38039e5/tinix/clean.py) giữ năm mới nhất khi trùng mẫu đủ dài. [predict.py](https://github.com/BD-WM-SA-D/Web-mining-joblens/blob/38039e5/tinix/industry/predict.py) dự đoán cả tin từng tham gia train 2022–2024. Cần so khử trùng trong năm với toàn kỳ, dùng nhãn dự đoán ngoài fold cho năm train và kiểm tra trên doanh nghiệp xuất hiện ở hai đầu kỳ.
6. **“Có tái lập được bằng một lệnh?”** [run_all.sh](https://github.com/BD-WM-SA-D/Web-mining-joblens/blob/38039e5/experiments/run_all.sh#L34-L54) có tag và selftrain, thiếu bước đánh giá riêng cho cấu hình nhãn LLM đạt 0,730. Không có thư mục data tại clone. Một số run ghi commit dirty. Trước bảo vệ cần manifest model, dữ liệu, ID, dự đoán và môi trường. Tên file results.md ở lệnh cũ không thay thế bản ghi Tinix còn thiếu.


## 3. Những phép thử đã có bằng chứng

### 3.1. Trích kỹ năng

Tệp wm2-runs.csv do recompute.py tính từ JSON tại [nhánh nhật ký](https://github.com/BD-WM-SA-D/Web-mining-joblens/tree/c4abc50/runs). Có 16 nhóm theo ngày và phương pháp. Mọi nhóm được chọn có cùng mã băm ID bắt đầu f9e7f2f và cùng 1.000 câu. Mã băm ID không đảm bảo guideline, nhãn hay mã nguồn giống hệt. Dùng số chưa làm tròn để tính chênh lệch.

| Biến thể | Strict F1 | Chênh lệch | Đối chứng |
|---|---:|---:|---|
| Từ điển | 0,4423 | — | Không học |
| PhoBERT nhãn tag, log 18/11 | 0,5619 | +0,1196 | Từ điển, đổi cả mô hình |
| Self-training | 0,6171 | +0,0552 | Tag ngày 18/11 |
| Self-training và DAPT | 0,6073 | −0,0098 | Self-training |
| Giảm trọng số O còn 0,5 | 0,6154 | −0,0017 | Self-training |
| Nhãn LLM cho phần VietJobs | 0,7297 | +0,1126 | Self-training |
| Ghép từ điển khi suy luận | 0,7263 | −0,0034 | Nhãn LLM |
| Thêm self-training sau LLM | 0,7345 | +0,0048 | Nhãn LLM |

So từ điển với PhoBERT là so hệ thống, chưa cô lập một thành phần. Hàng ghép từ điển sát nghĩa ablation nhất vì có thể bật hoặc tắt khi suy luận. Các biến thể huấn luyện là so sánh có điều kiện, cần xác minh cấu hình và dữ liệu trước khi kết luận nhân quả.

- [Nhật ký gốc, dòng 447–472](https://github.com/BD-WM-SA-D/Web-mining-joblens/blob/c4abc50/results.md#L447-L472) ghi CI95 ghép cặp theo tin cho ba seed lần lượt [0,084, 0,144], [0,080, 0,138], [0,089, 0,147]. CI lấy từ nhật ký, không thể tính lại từ trung bình. Bản thêm self-training sau LLM không vượt tiêu chí ở [hai trong ba seed](https://github.com/BD-WM-SA-D/Web-mining-joblens/blob/c4abc50/results.md#L524-L532). Vì vậy giữ bản 0,730.
- [Kiểm tra trùng](https://github.com/BD-WM-SA-D/Web-mining-joblens/blob/c4abc50/results.md#L236-L247) có 30 câu test trùng câu train. Loại 30 câu khỏi đánh giá, điểm 0,731 và 0,620, chênh +0,111. Đây là kiểm tra độ nhạy sau huấn luyện. Không chứng minh không còn lẫn mẫu.
- [Phân tích lỗi](https://github.com/BD-WM-SA-D/Web-mining-joblens/blob/c4abc50/results.md#L2485-L2498). Seed 1 có 97 lỗi ranh giới, 200 bỏ sót và 241 báo thừa. Từ điển bỏ sót 719 và báo thừa 58. F1 một phần 0,811 so với strict 0,729 cho seed 1. Không lấy 0,811 làm điểm chính.
- [Đánh giá chuyển miền](https://github.com/BD-WM-SA-D/Web-mining-joblens/blob/38039e5/docs/danh-gia-wm.md). Trên mẫu Tinix có một người chấm mù 300 span mô hình và 150 span từ điển. Chính xác strict theo mẫu lần lượt 0,767 và 0,913. Đây là precision trên đoạn trích, chưa phải recall hay F1 trên Tinix. Kiểm tra câu âm và span bỏ sót bằng cách gán toàn câu từ mẫu tin mới.

### 3.2. Ba thí nghiệm xếp hạng trả lời ba câu khác nhau

| Phép đo | Dữ liệu và nhãn | Điều được phép nói |
|---|---|---|
| [Chấm tay TopCV cũ](https://github.com/BD-WM-SA-D/Web-mining-joblens/blob/c4abc50/results.md#L2625-L2668) | Chọn 20 trong 30 hồ sơ nháp. Gộp top-10 của bốn hệ, 503 cặp chấm mù mức 0/1/2. Người thứ hai chấm 50 cặp, khớp 42/50, κ không trọng số 0,732. | TF-IDF 0,837, hybrid 0,812, content-skill 0,775, popularity 0,061. Hybrid trừ TF-IDF [−0,065, +0,017]. Không khẳng định TF-IDF vượt hybrid. Lọc hồ sơ ít ứng viên và dùng pool các hệ đã biết có thể làm kết quả lạc quan. |
| [Tinix offline](https://github.com/BD-WM-SA-D/Web-mining-joblens/blob/38039e5/tinix/reco.py#L272-L345) | Test 1.566 truy vấn, nhãn nhị phân trùng tên. Random 0,004, skill-IDF 0,013, BM25 0,042, TF-IDF 0,047, thêm ngành 0,064. | Lợi ích trên proxy ngành nghề, không so độ lớn với bảng TopCV vì khác tập ứng viên, hồ sơ, gain và cách tạo mẫu. |
| [Service](https://github.com/BD-WM-SA-D/Web-mining-joblens/blob/38039e5/service/app.py#L159-L195) và [preference.py](https://github.com/BD-WM-SA-D/Web-mining-joblens/blob/38039e5/service/preference.py) | Điểm cơ sở bằng số kỹ năng chung cộng 0,1 nhân tỷ lệ kỹ năng tin được đáp ứng. Khi có ưu tiên, chuẩn hóa theo điểm lớn nhất rồi cộng 0,3 nhân tỷ lệ ưu tiên đáp ứng. | Trả bằng chứng quyền lợi và kỹ năng thiếu. Chưa có phép đo độc lập chứng minh hệ số 0,3 tối ưu cho người thật. |

**Đã chạy trong lần rà soát.** 27 cấu hình trên đúng hai tin minh họa. Tỷ số điểm của B so với A bằng 62/63. B vượt A khi thưởng lớn hơn 1/63 ≈ 0,01587 với điều kiện chỉ B có bằng chứng đào tạo. Ở 0,015 A thắng, ở 0,016 B thắng. Nếu bỏ hoặc đảo bằng chứng, A vẫn thắng ở mức mặc định. Xem demo-sensitivity.csv. Đây là kiểm tra hành vi của hàm, không phải 27 người dùng.

## 4. Phản biện hai thay đổi mới

**Tỉnh và lương.** [reco.py](https://github.com/BD-WM-SA-D/Web-mining-joblens/blob/38039e5/tinix/reco.py#L181-L228) dùng lương tối đa VND trong khoảng 1–300 triệu, loại lương thỏa thuận khỏi giá trị biết trước. Tỉnh lấy phần tử đầu tiên của truy vấn. Remote hoặc không ghi tỉnh đều qua điều kiện tỉnh. Lương không rõ nhận 0,5 khi tính điểm nhưng lại qua nhãn L3. Test nhỏ với mục tiêu 20 triệu, mức sàn 70% là 14. Tin cùng tỉnh 13 triệu trượt, 14 triệu qua và tin khuyết cả hai cũng qua. Đây là quyết định mã hóa, chưa chắc là ưu tiên của người dùng.

- L1 trùng tên. L2 thêm điều kiện tỉnh. L3 thêm điều kiện lương. Dùng cùng tín hiệu cho điểm và nhãn tạo lợi thế theo định nghĩa. Chỉ kết luận hệ đáp ứng ràng buộc do nhóm đặt. Bổ sung nhãn chấm mù độc lập với quy tắc này.
- So riêng bốn cấu hình ngành, ngành+tỉnh, ngành+lương, ngành+tỉnh+lương. Mã hiện tại đánh giá theo nấc, thiếu nhánh chỉ thêm lương để tách tương tác. Trên dev chọn tham số. Báo số truy vấn L1/L2/L3 có ít nhất một đáp án, tỷ lệ mất mẫu, kết quả trên giao truy vấn và từng tập riêng. Không dùng 0 thay cho truy vấn không xác định.
- Đưa cả kết quả có lương công khai và độ nhạy khi thay sàn 0,7 sang 0,8/1,0. Giữ 0,7 là phép đo chính, các mức khác là phân tích phụ. Nếu chỉ có lợi khi coi khuyết lương là đạt, nêu rõ.

**Mô phỏng.** [interact.py](https://github.com/BD-WM-SA-D/Web-mining-joblens/blob/38039e5/sim/interact.py#L1-L23) dùng chung số ngẫu nhiên giữa các hệ và hiệu chỉnh theo hệ tham chiếu. [sensitivity.py](https://github.com/BD-WM-SA-D/Web-mining-joblens/blob/38039e5/sim/sensitivity.py) có thiết kế 16 biến thể. Ưu điểm là giảm nhiễu khi so cặp. Rủi ro là cơ chế sinh nhấp/nộp cũng thưởng đúng tỉnh, lương và ngành. Cần chạy thêm mô phỏng bỏ hẳn tác động từng biến, kiểm tra thứ hạng đảo khi nào, báo số kịch bản hợp lệ. Không gọi số người được nhận giả lập là tỷ lệ tuyển dụng thực.

## 5. Thí nghiệm nào đáng làm tiếp?

| Ưu tiên | Can thiệp và đối chứng | Thước đo và điều kiện diễn giải |
|---|---|---|
| P0. Đánh giá đúng hệ demo | Cùng hồ sơ, ứng viên và index. So w=0, w=0,3 với ưu tiên thật và w=0,3 sau hoán vị ưu tiên giữa hồ sơ. Thêm TF-IDF làm mốc. | Gộp và khử trùng top 10, giấu hệ, chấm 0–2. Tách độ hợp kỹ năng với lợi ích cá nhân. Báo chênh nDCG@10 theo hồ sơ, CI95 và tỷ lệ trả đủ 10 tin. Nếu ưu tiên hoán vị cũng tăng tương đương, chưa thể quy công cho cá nhân hóa. |
| P0. Kết nối extractor với ranking | Cố định cùng query ID trước khi trích, không lọc theo thành công của một phương pháp. So dictionary/PhoBERT ở phía query, giữ nguyên TF-IDF và pool. Chạy thêm 2×2 cho index API nếu đủ span cùng pool. | So coverage, zero-result, Recall@100 và nDCG@10. Báo lỗi cả trên tập chung và toàn bộ hồ sơ dự kiến. F1 tăng chưa đảm bảo top 10 tốt hơn. |
| P0. Khóa tập đánh giá | Thu thập nhãn mới trên tin chưa dùng chọn mô hình. Chia theo cụm mẫu và thời gian, kiểm tra giao ID, hash và văn bản gần trùng trước khi mở điểm. | Báo macro-F1, F1 từng ngành, support, khoảng tin cậy. Hai người chấm độc lập một phần, ghi rõ κ và cách giải bất đồng. |
| P1. Chất lượng nhãn | PhoBERT cùng cấu hình, seed, tập câu. So self-training và nhãn LLM, thêm nhánh giữ ngân sách câu dương tương đương. | Strict F1 theo tin, riêng thuật ngữ hiếm và kỹ năng ngoài từ điển. Không dùng test hiện tại để chọn ngưỡng rồi gọi đó là xác nhận. |
| P1. Độ bền retrieval | Ngành thật theo proxy, không ngành, ngành xáo trộn, ngành tự khai khi có. Thêm phân lát tên hiếm/phổ biến và tách công ty. | Tính bootstrap theo cụm tên nghề bên cạnh bootstrap query hiện tại. Báo macro trung bình theo tên để tránh một nghề lớn chi phối. |
| P1. Xu hướng | Giữ cùng doanh nghiệp qua năm, đổi phạm vi khử trùng, kiểm tra dự đoán ngoài fold. | Báo số tin và mẫu số từng năm, hiệu điểm phần trăm và CI. Khi quét nhiều kỹ năng nên kiểm soát FDR hoặc phân biệt khám phá với giả thuyết định trước. |

**Thiết kế pilot.** 30 sinh viên là đề xuất thăm dò, chưa có phân tích công suất. Mỗi người xem hai danh sách cùng kho, thứ tự cân bằng. Giấu phương pháp, thu lựa chọn muốn ứng tuyển và thời gian. Nếu gộp danh sách để chấm relevance thì làm ở vòng riêng, không dùng thời gian vòng đó làm thời gian duyệt từng hệ. Lấy người dùng làm đơn vị so cặp. Chỉ tính đãi ngộ khi có câu bằng chứng. Tinix được dự án mô tả theo CC BY-NC 4.0, phương án thu phí nên dùng nguồn tin có quyền phù hợp.

## 6. Kịch bản thuyết trình và tái lập

- Slide 1–4, khoảng 2 phút. Nêu lựa chọn của Linh và trình diễn một biến làm đổi hạng. Không giải thích con số mô phỏng là lift người dùng.
- Slide 5–8, khoảng 3 phút. Chỉ ba đường riêng trên sơ đồ, mẫu số và đơn vị đo. Nêu hạn chế tập ngành.
- Slide 9–10, khoảng 2 phút. Bảng ablation, ba seed, kết quả âm, câu trùng, khác biệt số span. Đây là phần bằng chứng mạnh nhất.
- Slide 11–13, khoảng 2 phút. Quay lại công cụ CapCut, so sánh proxy Tinix với chấm mù lịch sử. Giải thích vì sao hai bảng khác thang ý nghĩa.
- Slide 14–15, khoảng 1 phút. Phân biệt code mới với số đã đo. Đề nghị một đối tác kiểm định đúng dịch vụ.

Chạy `python deliverables/defense/recompute.py` ở gốc repo với Python 3.12, NumPy, Git, commit c4abc50 trong kho local và mã service ở 38039e5. Script đọc JSON từ Git, tính lại CSV, gọi hàm rerank và trích các hàm thuần của reco.py để kiểm tra trường hợp biên. Không cần tải mô hình. Hai CSV sẽ được ghi lại. Để chấm lại toàn bộ phải có dữ liệu, nhãn, trọng số và các artifact tương ứng.

**Tệp đính kèm.** wm2-runs.csv chứa trung bình và độ lệch chuẩn mẫu giữa seed, không phải CI. demo-sensitivity.csv là thử nghiệm tổng hợp. architecture.svg dùng để phóng to sơ đồ, architecture.dot dùng sửa quan hệ, icon Lucide nằm trong SVG. Bộ slide 15 trang dùng kết quả báo cáo có sẵn và trung bình tính lại, không thay thế nghiên cứu độc lập.
