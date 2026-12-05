# Khung đánh giá – Mining Vietnamese Job Postings for Skill Demand and Company Reviews

*Cập nhật 06/12/2026. Nguồn cho chương "Thực nghiệm" và "Thảo luận" của báo cáo và cho buổi trình bày. Chỉ ghi các so sánh chính thức (phương pháp so với baseline trên tập kiểm tra); các phép thử đã bỏ không đưa vào đây. Số chưa đo để `<...>`.*

## 1. Dữ liệu và câu hỏi nghiên cứu

Dữ liệu chính là bộ **Tinix Vietnamese Job Descriptions** (Le et al., CareerPathKG, EACL 2026 Industry Track; giấy phép CC BY-NC 4.0): tin tuyển dụng tiếng Việt của mọi ngành, năm 2022 đến 2026. Bộ dữ liệu công khai, đủ lớn để so sánh giữa các ngành và theo năm, điều mà đợt tự thu thập ban đầu (888 tin IT trong khoảng hai tháng) không làm được.

| Mã | Câu hỏi | Bài | Chủ đề web mining |
|---|---|---|---|
| RQ1 | Phân loại tin vào ngành theo chức năng công việc được không, khi nhãn ngành có sẵn là ngành của công ty? | Phân loại ngành | Phân loại văn bản, nhãn yếu |
| RQ2 | Mô hình học máy trích kỹ năng tốt hơn từ điển ở đâu, và nguồn nhãn huấn luyện nào quyết định chất lượng? | Trích kỹ năng | Trích xuất thông tin |
| RQ3 | Mỗi ngành cần kỹ năng gì, và nhu cầu thay đổi thế nào từ 2022 đến 2025? | Nhu cầu kỹ năng | Web content mining |
| RQ4 | Các ngành hứa hẹn đãi ngộ gì, và có thay đổi theo năm không? | Đãi ngộ | Trích xuất thông tin |
| RQ5 | Chỉ từ danh sách kỹ năng, chưa có lịch sử người dùng, có gợi ý được tin phù hợp không, và biết ngành mong muốn có giúp không? | Gợi ý việc làm | Recommender systems, cold start |
| RQ6 | Review công ty nói gì về từng khía cạnh, và nhận ra lời chê khó đến đâu? | ABSA | Opinion mining |

## 2. Từng bài: vì sao dùng, đánh giá ra sao, rút ra được gì

### 2.1 Làm sạch dữ liệu

- **Làm gì:** chuẩn hóa Unicode và khoảng trắng; bỏ tin trùng y hệt (tiêu đề, công ty, mô tả) và tin dùng chung một mẫu mô tả (giữ bản mới nhất); bỏ tin quá ngắn; che email và số điện thoại.
- **Kết quả:** từ 606.878 tin còn **451.940 tin**: 90.229 tin năm 2022, 99.347 năm 2023, 110.883 năm 2024, 109.003 năm 2025 và 42.478 tin của phần đầu năm 2026. Có 12.979 tin chứa email hoặc số điện thoại đã bị che.
- **Rút ra:** văn bản gốc mất xuống dòng, gạch đầu dòng bị nối bằng " - ". Phải tách lại trước khi tách câu, và không tách khi sau dấu gạch là chữ số (khoảng lương "8 - 10 triệu").

### 2.2 Phân loại ngành (RQ1)

- **Dùng để:** gán mỗi tin vào một trong 15 nhóm ngành, làm trục cho mọi bảng phía sau.
- **Vì sao chọn:** ngành có sẵn trong dữ liệu là ngành của công ty, không phải chức năng của vị trí: nhân viên kinh doanh ở công ty thực phẩm vẫn mang ngành "thực phẩm". Khoảng 49 nghìn tin thuộc các ngành mơ hồ như "Kỹ thuật" hay "Quản lý dự án".
- **Phương pháp:** TF-IDF trên mô tả và yêu cầu, phân loại bằng SVM tuyến tính. Nhãn huấn luyện là ngành công ty, ghi đè bằng luật theo tên công việc khi luật chắc chắn. Lúc dự đoán chỉ dùng mô tả và yêu cầu, không dùng tên công việc.
- **Đánh giá:** macro-F1 trên 150 tin năm 2025–2026 do người gán theo guideline, rút theo tầng, chấm một lần; bootstrap ghép cặp. Độ đồng thuận giữa hai người gán: κ = `<...>`.
- **Kết quả:**

  | Hệ | Macro-F1 [CI95] | Accuracy |
  |---|---|---|
  | Baseline: SVM học trên ngành công ty | 0,704 [0,632; 0,757] | 0,767 |
  | SVM học trên ngành công ty, cộng luật theo tên công việc lúc dự đoán | 0,827 [0,705; 0,874] | 0,840 |
  | **SVM học trên nhãn đã sửa bằng luật tên công việc** | **0,876 [0,774; 0,936]** | **0,913** |

- **Rút ra:** nguồn nhiễu chính là định nghĩa nhãn, không phải mô hình. Sửa nhãn huấn luyện tăng macro-F1 thêm 0,171 (CI95 [0,090; 0,226]) so với baseline, và mô hình không cần luật lúc dự đoán vẫn hơn hệ có luật. Sau khi gán lại, nhóm kinh doanh tăng 42%, giáo dục giảm 65%, y tế giảm 39%; hướng thay đổi khớp với nhãn người gán. Tin 2022–2024 nằm trong tập huấn luyện nên nhãn ở đó lạc quan hơn số đo trên.

### 2.3 Mô hình trích kỹ năng (RQ2)

- **Dùng để:** tìm đoạn nói về kỹ năng trong mô tả và yêu cầu của tin, chuẩn hóa về một tên chuẩn qua từ điển alias.
- **Vì sao chọn:**
  - Từ điển là baseline minh bạch, rẻ, giải thích được.
  - PhoBERT-base-v2 là mô hình ngôn ngữ tiếng Việt huấn luyện sẵn, phù hợp gán nhãn chuỗi.
  - Nhãn yếu thay cho hàng chục nghìn câu gán tay. Nguồn nhãn được thử theo thứ tự tăng dần mức giám sát: tag của nhà tuyển dụng, thêm luật và self-training, rồi nhãn do LLM gán theo đúng guideline của tập kiểm tra.
  - LLM chỉ đóng vai người gán nhãn cho dữ liệu huấn luyện công khai, không chạy khi dùng mô hình.
- **Dữ liệu:** mô hình được huấn luyện trước khi có Tinix, trên câu VietJobs và tin TopCV do nhóm tự thu thập ở quy mô nhỏ. Tập kiểm tra 1.000 câu lấy từ 125 tin TopCV.
- **Đánh giá:** F1 thực thể khớp chặt (seqeval strict) trên 1.000 câu kiểm tra; báo cả precision và recall; bootstrap ghép cặp theo tin, 3 seed; mỗi thí nghiệm đăng ký trước và chấm tập kiểm tra một lần.
- **Kết quả:**

  | Hệ | Precision | Recall | F1 |
  |---|---|---|---|
  | Baseline: từ điển alias | 0,742 | 0,315 | 0,442 |
  | PhoBERT, nhãn yếu từ tag và từ điển | 0,705 | 0,469 | 0,562 |
  | PhoBERT, nhãn yếu thêm luật và self-training | 0,715 | 0,543 | 0,617 |
  | **PhoBERT, nhãn do LLM gán theo guideline** | **0,725** | **0,734** | **0,730** |

- **Rút ra:** từ điển gán đúng nhưng bỏ sót hơn hai phần ba kỹ năng, gồm cụm tiếng Việt và tên công cụ hiếm. Nút thắt là chất lượng nhãn huấn luyện chứ không phải mô hình: nhãn LLM tăng F1 thêm 0,109 đến 0,117 so với nhãn self-training, khoảng tin cậy trên 0 ở cả ba seed, tăng cả precision lẫn recall. Lỗi còn lại chủ yếu ở ranh giới đoạn (F1 khớp một phần 0,811 so với 0,729 khớp chặt).

- **Áp dụng trên Tinix:** chạy trên mẫu phân tầng 48.226 tin (tối đa 600 tin mỗi ô ngành × năm), giữ cả đoạn không có trong từ điển. Phiếu kiểm mù trộn 300 đoạn của mô hình và 150 đoạn của từ điển, 30 dòng mỗi ngành, một người chấm:

  | Bộ trích | Precision khớp chặt [CI95] | Precision tính cả lệch ranh giới [CI95] |
  |---|---|---|
  | Từ điển alias | 0,913 [0,857; 0,949] | 0,953 [0,907; 0,977] |
  | PhoBERT | 0,767 [0,716; 0,811] | 0,917 [0,880; 0,943] |

  Tính cả lệch ranh giới thì hai bộ trích chưa phân biệt được (chênh −0,037, CI95 [−0,081; +0,017]), trong khi PhoBERT tìm thấy kỹ năng ở nhiều tin hơn hẳn: gấp khoảng 1,5 lần ở xây dựng và kế toán, gấp 3 lần trở lên ở sản xuất, y tế và du lịch. Lỗi của PhoBERT chủ yếu là ranh giới, còn lại là chữ tiếng Anh chung chung, tên sản phẩm và ngoại ngữ đứng riêng. Yếu nhất ở giáo dục và ngôn ngữ (20 dòng mỗi ngành, chỉ để tham khảo).

### 2.4 Nhu cầu kỹ năng theo ngành và theo năm (RQ3)

- **Phương pháp:** tỉ lệ tin có từng kỹ năng trong mỗi ngành; kỹ năng đặc trưng của ngành bằng log-odds có tiên nghiệm Dirichlet (Monroe et al., 2008); số toàn thị trường cân theo số tin thật của từng ô ngành × năm.
- **Quy tắc xu hướng (cố định trước khi chạy):** so 2022 với 2025, khoảng tin cậy Newcombe cho hiệu hai tỉ lệ. Chỉ gọi là tăng hay giảm khi khoảng tin cậy không chứa 0 và chênh ít nhất 1 điểm phần trăm. Năm 2026 chưa đủ năm nên không dùng để kết luận.
- **Kết quả:**

  | Ngành | % tin có kỹ năng: từ điển | PhoBERT | Kỹ năng hay gặp nhất (PhoBERT, % tin) |
  |---|---|---|---|
  | Kinh doanh | 26% | 51% | Excel 9, tin học văn phòng 9 |
  | Tài chính, kế toán | 52% | 84% | Excel 32, MISA 20, kế toán tổng hợp 13 |
  | Sản xuất | 27% | 81% | Excel 9, AutoCAD 7, 5S 5 |
  | Xây dựng | 63% | 92% | AutoCAD 42, bóc tách khối lượng 15 |
  | Marketing | 50% | 91% | SEO 23, digital marketing 14, Photoshop 13 |
  | Du lịch, nhà hàng | 11% | 41% | Excel 4 |
  | CNTT | 81% | 95% | JavaScript 13, Python 12, MySQL 12 |
  | Thiết kế | 77% | 99% | Photoshop 54, Illustrator 35 |

- **Kỹ năng đặc trưng:** sản xuất có 5S, ISO, SolidWorks, HACCP; điện tử có PLC, HMI; kế toán có MISA, FAST; logistics có quản lý kho, SAP; giáo dục có Zoom, Google Meet, LMS.
- **Xu hướng 2022 → 2025:** CNTT có Python từ 3,5% lên 18,7% và SQL từ 6,7% lên 19,2%; marketing có CapCut từ 0,7% lên 15,2% và Canva từ 1,3% lên 13,2%, còn Google AdWords giảm; thiết kế có Illustrator từ 27,5% lên 48,2% và Figma từ 2,3% lên 10,0%; kế toán có MISA từ 16,3% lên 26,7%; ngôn ngữ có tiếng Trung tăng, tiếng Nhật và tiếng Hàn giảm.
- **Rút ra:** từ điển 200 kỹ năng gần như chỉ phủ IT; ngoài IT phần lớn kỹ năng là nghiệp vụ và phần mềm nghề (MISA, PLC, bóc tách khối lượng), chỉ mô hình mở từ vựng mới thấy được. Xu hướng phản ánh thành phần tin đăng trên một nguồn, chưa chắc là toàn thị trường.

### 2.5 Đãi ngộ theo ngành và theo năm (RQ4)

- **Phương pháp:** luật từ khóa cho 11 nhóm đãi ngộ ở mức câu, viết theo guideline gán nhãn và chốt trên tập dev. Trên 230 câu kiểm tra tự gán, luật đạt macro-F1 0,861; PhoBERT phân loại đa nhãn cho điểm ngang luật (khoảng tin cậy của chênh lệch chứa 0 ở cả 3 seed) nên dùng luật. Trên Tinix, luật chạy nguyên trạng, không sửa.
- **Đánh giá trên Tinix:** phiếu kiểm mù 20 cặp (câu, nhóm) mỗi nhóm và 60 câu luật không bắt nhóm nào, một người chấm. Precision chung 0,895 (CI95 [0,848; 0,929]); mười nhóm đạt 0,85 đến 1,00, riêng nhóm phúc lợi khác 0,45 nên không dùng nhóm này. Trong các câu luật bỏ qua, 55% thật ra có đãi ngộ (thường là phụ cấp, đào tạo, lương); các câu này chỉ chiếm 11,3% số câu, nên luật bắt được tối đa khoảng 96% lượt nhắc đãi ngộ.
- **Kết quả:** trên 447.749 tin có mục quyền lợi: lương 84%, bảo hiểm 76%, thưởng 75%, đào tạo 40%, thăng tiến 30%, thiết bị 11%, cân bằng cuộc sống 6%. CNTT dẫn đầu về cân bằng cuộc sống (12%) và thiết bị (18%); y tế (56%), giáo dục (52%) và kinh doanh (50%) hay hứa đào tạo; sản xuất, điện tử và logistics hay có phụ cấp.
- **Xu hướng 2022 → 2025** (chỉ nêu thay đổi từ 4 điểm trở lên vì cỡ mẫu lớn): CNTT có nghỉ phép và hoạt động nhóm từ 62% lên 75%; y tế có thăng tiến từ 28% lên 42% và đào tạo từ 51% lên 64%. Trên toàn bộ tin không nhóm nào đổi quá 4 điểm.

### 2.6 Gợi ý việc làm theo kỹ năng (RQ5)

- **Thiết lập:** kho ứng viên là 42.478 tin năm 2026, biểu diễn bằng mô tả và yêu cầu. Truy vấn là tin năm 2025: hồ sơ gồm các kỹ năng PhoBERT trích được (ít nhất 2). Tin liên quan là tin trong kho có cùng tên công việc đã chuẩn hóa. Dev và test không chung tên công việc; tham số chọn trên 874 truy vấn dev, test chấm một lần trên 1.566 truy vấn.
- **Kết quả:**

  | Hệ | nDCG@10 | P@10 | MRR |
  |---|---|---|---|
  | Ngẫu nhiên | 0,004 | 0,003 | 0,012 |
  | Trùng kỹ năng, trọng số IDF | 0,013 | 0,012 | 0,034 |
  | BM25 | 0,042 | 0,038 | 0,099 |
  | TF-IDF | 0,047 | 0,042 | 0,106 |
  | **TF-IDF cộng điểm cho tin cùng ngành mong muốn** | **0,064** | **0,059** | **0,141** |

- **Rút ra:** biết ngành mong muốn giúp có ý nghĩa (+0,017 nDCG@10, CI95 [+0,014; +0,020], tức +36% tương đối). TF-IDF hơn trùng kỹ năng vì từ điển phủ kém ngoài IT. BM25 tốt hơn trên dev nhưng kém hơn trên test (−0,005, CI95 [−0,009; −0,001]), nên không kết luận BM25 tốt hơn. Số tuyệt đối thấp vì nhãn rất chặt: trung bình chỉ khoảng 140 tin liên quan trong 42 nghìn tin.

### 2.7 Khai phá quan điểm theo khía cạnh trên review (RQ6)

- **Dùng để:** gán khía cạnh (lương và phúc lợi, đào tạo, quản lý, cân bằng công việc, văn hóa, văn phòng) và cực tính cho từng câu review.
- **Vì sao chọn:** mức câu cho thông tin cụ thể hơn điểm sao tổng ("lương tốt nhưng OT nhiều"). Từ điển cảm xúc là baseline; luật dùng phần của review (điều thích, góp ý) là baseline mạnh thứ hai để biết mô hình học được gì ngoài bố cục trang.
- **Đánh giá:** F1 khía cạnh, macro-F1 giữa tích cực và tiêu cực, recall của lời chê, trên 348 câu kiểm tra chia theo review; tương quan Spearman giữa kết quả và điểm sao theo khía cạnh, là tín hiệu mà người gán không tạo ra.
- **Kết quả:**

  | Hệ | F1 khía cạnh | Macro-F1 cực tính | Recall lời chê |
  |---|---|---|---|
  | Baseline: từ điển cảm xúc | 0,753 | 0,518 | 0,424 |
  | Luật: cực tính theo phần của review | 0,753 | 0,583 | n/a |
  | **Lai: từ điển cho khía cạnh, hồi quy logistic cho cực tính** | **0,753** | **0,590** | **0,533** |

- **Rút ra:** review công khai gần như toàn tích cực nên nhãn suy từ điểm sao gần như không có lời chê. Mô hình lai hơn từ điển (+0,072, CI95 [+0,027; +0,120]) nhưng chưa hơn luật theo phần review, cho thấy bố cục trang tiết lộ nhiều. Đối chiếu với điểm sao: tương quan mức review 0,329 cho mô hình lai và 0,239 cho luật (chênh +0,090, CI95 [+0,022; +0,161]), tức mô hình lai bắt được nội dung quan điểm mà bố cục không có.

### 2.8 Dịch vụ HTTP

- **Dùng để:** đưa trích kỹ năng và gợi ý thành hai điểm vào của một dịch vụ; chỉ mục gợi ý dựng từ tin Tinix năm 2026, kèm một câu bằng chứng cho mỗi nhóm đãi ngộ của tin.
- **Đánh giá:** độ trễ p95 ≤ 3 giây trên CPU; không lưu văn bản đầu vào.
- **Kết quả:** với mô hình PhoBERT trên CPU 2 luồng, trên 100 tin Tinix ngẫu nhiên (trung bình 796 ký tự): p50 0,03 giây, p95 0,08 giây, tối đa 0,40 giây mỗi yêu cầu.

## 3. Phương pháp đánh giá chung

| Nguyên tắc | Làm thế nào | Tránh được gì |
|---|---|---|
| Tách dev và test trước khi làm mô hình | Tinh chỉnh chỉ trên dev; test chấm một lần khi đã chốt | Học thuộc tập test |
| Chia theo nhóm | Theo tin, theo tên công việc, theo năm | Cùng một tin ở cả train và test |
| Nhãn yếu và nhãn LLM không làm test | Chỉ dùng để huấn luyện | Chấm mô hình bằng chính lỗi của nhãn |
| Luôn có baseline | Từ điển, ngẫu nhiên, ngành công ty | Không biết mô hình hơn bao nhiêu |
| Khoảng tin cậy cho mọi chênh lệch | Bootstrap ghép cặp, Wilson, Newcombe | Gọi "tốt hơn" khi chỉ là may |
| Đăng ký trước | Ghi cấu hình và quy tắc kết luận trước khi chạy | Chỉnh theo số test rồi chọn kết quả đẹp |
| Phiếu kiểm mù | Trộn đầu ra của các hệ, người chấm không biết dòng nào của hệ nào | Ưu ái phương pháp mới |
| Tái lập | Bản chụp dữ liệu, seed, lệnh và commit cho mọi số | Số không kiểm được |

## 4. Bài học xuyên suốt

1. **Định nghĩa nhãn quan trọng hơn mô hình.** Ở phân loại ngành, sửa nhãn huấn luyện tăng macro-F1 thêm 0,17; ở trích kỹ năng, nhãn LLM theo guideline tăng F1 từ 0,617 lên 0,730.
2. **Từ điển viết cho một ngành không dùng được cho ngành khác.** Từ điển 200 kỹ năng IT đúng nhưng gần như không thấy gì ở du lịch hay y tế; mô hình mở từ vựng thấy nhiều hơn với precision ngang.
3. **Dữ liệu công khai có giấy phép rõ thay được crawl quy mô nhỏ.** Đợt tự thu thập bị giới hạn bởi điều khoản và chống bot; Tinix cho 450 nghìn tin của mọi ngành trong 5 năm.
4. **Cỡ mẫu lớn làm mọi chênh lệch đều "có ý nghĩa".** Cần thêm ngưỡng độ lớn (1 điểm cho kỹ năng, 4 điểm khi viết về đãi ngộ) để chỉ nêu thay đổi đáng kể.
5. **Nhãn đại diện cho phép đánh giá gợi ý ở quy mô lớn** nhưng chỉ dùng để so các hệ với nhau, không cho biết người dùng thật có hài lòng không.

## 5. Hạn chế

- Phiếu kiểm trên Tinix do một người chấm; κ của tập ngành `<...>`. Trên Tinix chỉ đo precision của trích kỹ năng, chưa đo recall.
- Mô hình trích kỹ năng huấn luyện và chấm trên tin IT; trên Tinix chỉ có phiếu kiểm precision cho mọi ngành.
- Xu hướng theo năm phản ánh thành phần tin trên một nguồn dữ liệu; một phần thay đổi ở y tế có thể do cách gán ngành, chưa kiểm.
- Đoạn kỹ năng mở từ vựng chưa gộp biến thể ("vi tính văn phòng" và "tin học văn phòng" là hai mục).
- Gợi ý việc làm chỉ đánh giá bằng nhãn đại diện "cùng tên công việc", thiên về hệ dựa trên văn bản.
- Nhãn huấn luyện trích kỹ năng phụ thuộc một dịch vụ LLM bên ngoài: một mô hình, gán một lần. Chỉ câu từ bộ dữ liệu công khai được gửi đi; câu kiểm tra không rời máy.
- Tinix có giấy phép phi thương mại (CC BY-NC 4.0): chỉ dùng cho học tập và nghiên cứu.

## 6. Gợi ý trình tự trình bày (10 đến 15 phút)

1. Bài toán, dữ liệu Tinix và các câu hỏi nghiên cứu: 1 đến 2 slide.
2. Phân loại ngành: vì sao nhãn ngành có sẵn sai và sửa thế nào: 1 slide.
3. Trích kỹ năng: nguồn nhãn huấn luyện, kết quả trên tập kiểm tra và trên Tinix: 1 đến 2 slide.
4. Nhu cầu kỹ năng và đãi ngộ theo ngành, theo năm: 2 slide.
5. Gợi ý việc làm và demo: nhập kỹ năng, nhận 10 tin kèm kỹ năng khớp, kỹ năng còn thiếu và đãi ngộ: 1 slide.
6. Phương pháp đánh giá, bài học và hạn chế: 1 slide.
