# Tổng hợp tài liệu và hệ thống liên quan

Cập nhật 26/12/2026. Tài liệu này ghi những gì đã học được từ các bài báo và hệ thống liên quan tới phần lõi của Masterly. Vấn đề và mục tiêu (M1–M6) ở tài liệu `01-van-de-va-muc-tieu.md`.

## Cách đọc

Mỗi nguồn được ghi theo cùng một khuôn:

- **Bài toán:** nguồn đó giải vấn đề gì.
- **Cách làm:** làm cụ thể thế nào, ai quyết (code hay LLM), dựa trên dữ liệu gì.
- **Bằng chứng:** chứng minh bằng gì, mạnh hay yếu.
- **Giới hạn:** tác giả tự nhận và những điểm thấy thêm khi đọc.
- **Gợi ý cho Masterly:** ứng với mục tiêu nào và giai đoạn nào.

Mức đã đọc ghi ở đầu mỗi nguồn:

- **Toàn văn:** đã đọc cả bài, có khi cả mã nguồn.
- **Mục chính:** đã đọc phần phương pháp và kết quả.
- **Tóm tắt:** mới đọc tóm tắt hoặc bài viết về nghiên cứu đó; số liệu cần kiểm lại với bản gốc trước khi trích.
- **Kiến thức chung:** nội dung đã biết, chưa đọc lại bản gốc.

Các giai đoạn của vòng học dùng trong tài liệu: lập lộ trình, hỏi và chấm, học từng phần, nắm vững và ôn, đánh giá.

## 0. Các bài chính của thiết kế

Cách dùng trong Masterly ở tài liệu `04-khung-loi.md`. Mỗi bài góp một phần:

| Bài | Ý lấy | Masterly tự thêm hoặc làm khác |
|---|---|---|
| BKT (0.1) | Vòng học, công thức tính mức nắm, ngưỡng 0,95 | Đơn vị là khái niệm lấy từ tài liệu của người học, không phải quy tắc do chuyên gia soạn |
| InstructKG (0.2) | Lấy khái niệm và quan hệ từ tài liệu, mỗi kết quả kèm câu trích | Không gom cụm bằng UMAP, HDBSCAN; dùng embedding tìm đoạn gần nghĩa. Lộ trình theo trình tự tài liệu |
| CoLearn (0.3) | LLM chấm câu tự viết rồi đưa vào BKT; trả lời sai thì không cộng phần học được; đáp án nhiễu gắn hiểu sai; câu sau nhắm vào hiểu sai đã ghi | Thay mức LLM tự cho bằng số ý đúng trên tổng số ý. Muốn đạt phải trả lời đúng đủ các ý của khái niệm |
| FSRS (0.4) | Mô hình trí nhớ và cách hẹn ngày ôn, tham số mặc định của bản 6 | Mỗi khái niệm là một mục nhớ, mỗi lần ôn hỏi câu mới |
| OATutor (0.5) | Giá trị mặc định của bốn tham số BKT, chỉ tính lần trả lời đầu | Xác suất đoán trúng của câu trắc nghiệm bốn lựa chọn là 0,25 thay vì 0,10 |

### 0.1. Bayesian Knowledge Tracing (BKT)

Mức đã đọc: toàn văn (Corbett và Anderson, 1995).

**Bài toán.** Theo dõi người học đã nắm từng quy tắc trong hệ dạy lập trình Lisp tới đâu, để biết khi nào cho luyện thêm, khi nào cho đi tiếp.

**Cách làm.** Người học đọc phần chữ, rồi làm bài tới khi mọi quy tắc của mục đạt ngưỡng 0,95 (trang 261).

- Mỗi quy tắc ở một trong hai trạng thái: đã nắm hoặc chưa.
- Bốn tham số: khả năng đã nắm từ đầu (sau khi đọc phần chữ), khả năng học được sau mỗi lần làm, đoán trúng, lỡ tay. Tham số ước lượng từ dữ liệu cho từng quy tắc; bài không in giá trị cụ thể.
- Sau mỗi câu: `p(Ln) = p(Ln−1 | kết quả) + (1 − p(Ln−1 | kết quả)) · p(T)`. Phần học được cộng cả khi trả lời đúng lẫn khi trả lời sai.

**Bằng chứng.** Bốn thử nghiệm với người học thật, mỗi thử nghiệm về kiểm tra có 20–25 sinh viên.

- Dùng chung một bộ tham số cho mọi quy tắc thì dự đoán khớp kết quả thật ở r = 0,47. Cho mỗi quy tắc một bộ riêng thì r = 0,85, sai số giảm từ 0,16 xuống 0,07.
- 56% nhóm học theo BKT làm đúng từ 90% bài kiểm tra; nhóm chỉ làm bài bắt buộc là 24%. Nhóm BKT cũng làm nhiều hơn khoảng 76% số bài.
- Sau khi đạt ngưỡng, kết quả kiểm tra thật thường thấp hơn dự đoán 5–10%.

**Giới hạn.**

- Mô hình ghi rõ không có quên và không theo dõi hiểu sai. Kết quả chỉ là đúng hoặc sai. Danh sách quy tắc do chuyên gia soạn.
- Quy tắc đặt quá rộng thì người học được tính là đã nắm nhờ bài đơn giản, rồi sai khi gặp trường hợp phức tạp hơn (trang 265–266). Tác giả xử lý bằng cách tách quy tắc, từ 21 lên 55.
- Tham số chung cho mọi người thì đánh giá quá cao người học yếu, khiến họ được luyện ít hơn mức cần.

**Gợi ý cho Masterly (M5).**

- Lấy vòng học, công thức và ngưỡng 0,95 làm lõi.
- Lúc đầu dùng chung một bộ tham số mặc định vì chưa có dữ liệu. Đây là hạn chế đã biết; có dữ liệu thì ước lượng lại.
- Khái niệm lấy từ tài liệu cũng có thể quá rộng, nên muốn đạt phải trả lời đúng đủ các ý của khái niệm.

### 0.2. InstructKG

Mức đã đọc: toàn văn kèm phụ lục (AlRabah và cộng sự, 2026, bản v2).

**Bài toán.** Từ slide, bài giảng, chương sách của một môn, dựng đồ thị khái niệm gồm hai quan hệ: cần biết trước (`depends_on`) và là một phần của (`part_of`).

**Cách làm.**

- Xếp tài liệu theo thứ tự dạy, cắt đoạn. LLM lấy khái niệm (1–5 từ, không lấy công thức, mã, số) ở từng đoạn.
- LLM xếp vai trò của khái niệm trong đoạn: định nghĩa, ví dụ, coi như đã biết, hoặc không thuộc loại nào; kèm câu trích nguyên văn.
- Cặp cần xét lấy từ hai nguồn: cùng đoạn, hoặc cùng cụm đoạn gần nghĩa (embedding, UMAP, HDBSCAN). LLM xét từng cặp với đoạn căn cứ, vai trò, thứ tự xuất hiện.

**Bằng chứng.** Năm môn thật.

- Người chấm thấy 65–98% khái niệm và 58–85% quan hệ đúng, tùy môn.
- Trên bộ dữ liệu có nhãn sẵn: F1 0,35 và 0,29; phương pháp có huấn luyện đạt 0,59–0,73.
- Gom cụm cho khoảng nửa số cặp và gấp đôi số quan hệ đúng (466 so với 236, môn Finance). Vai trò và thứ tự gần như không làm từng quan hệ đúng hơn (chênh 0,004).
- Quan hệ sai: 49% nghe hợp lý nhưng đoạn căn cứ không nói, 28% ngược chiều, 22% nhầm loại. Chỉ giữ quan hệ có nhiều đoạn căn cứ thì cũng không đúng hơn.
- Một môn mất khoảng 55 phút, trong đó xét 3.373 cặp mất 48 phút.

**Giới hạn.** Không lập lộ trình, không đo người học. Ít người chấm, có môn chỉ một người.

**Gợi ý cho Masterly (M1).** Lấy khái niệm theo từng mục kèm câu trích; tìm cặp ở cả đoạn gần nghĩa; quan hệ chỉ coi là gợi ý.

### 0.3. CoLearn

Mức đã đọc: toàn văn kèm phụ lục (He và cộng sự, 2026, tiền ấn phẩm; bài trình diễn hệ thống).

**Bài toán.** Gia sư LLM nhớ được mức nắm và hiểu sai của từng người qua nhiều buổi.

**Cách làm.** Một vòng lặp: người học trả lời, LLM chấm, cập nhật hồ sơ, soạn câu tiếp theo nhắm vào chỗ yếu nhất.

- LLM chấm câu tự viết ra mức chứng tỏ `o` và độ tin `w`, đều từ 0 đến 1. BKT mềm: trộn kết quả của trường hợp đúng và sai theo `o`, kéo về giá trị cũ theo `w`, rồi cộng phần học được nhân với `o`. Nhờ vậy câu sai rõ ràng không làm mức nắm tăng.
- Hiểu sai được rút ra từ câu trả lời, kèm câu trích, lưu lại và gộp trùng.
- Trắc nghiệm: mỗi đáp án nhiễu gắn một hiểu sai, chấm bằng chương trình, không gọi LLM.

**Bằng chứng.**

- 18 người chọn giữa hai câu hỏi giấu nguồn: câu soạn theo hồ sơ được chọn 68–69%.
- Với 6 người học giả, mức nắm ước lượng lệch so với mức thật 0,12; chọn chủ đề ngẫu nhiên là 0,16.
- Điểm LLM chấm khớp với mức thật: r = 0,68 tính chung, nhưng trong nhóm yếu chỉ khoảng 0,15.

**Giới hạn.** Tác giả nói rõ không khẳng định người học tiến bộ. Tham số BKT là giá trị chung, không ước lượng, và bài không ghi con số hay ngưỡng đạt. Không so với BKT gốc. Chấm kém nhất ở đúng nhóm cần nhất.

**Gợi ý cho Masterly (M4, M5).**

- Lấy cách đưa câu tự viết vào BKT, đáp án nhiễu gắn hiểu sai, câu sau nhắm vào hiểu sai.
- Không để LLM tự cho điểm. LLM chỉ xét từng ý đúng hay sai; `o` là số ý đúng trên tổng số ý, nên giải thích được và kiểm lại được.
- Không dùng độ tin `w`: ý nào LLM chưa chắc thì hỏi lại rồi mới tính.

### 0.4. FSRS

Mức đã đọc: tài liệu thuật toán của dự án (bản 4 đến 7). Bài gốc KDD 2022 chưa đọc.

**Cách làm.** Mỗi mục nhớ có độ bền S (số ngày để khả năng nhớ còn 90%), độ khó D (1–10) và khả năng nhớ R giảm theo hàm lũy thừa. Mỗi lần ôn chấm một trong bốn mức: quên, khó, tốt, dễ; S và D cập nhật theo mức đó và R lúc ôn. Bản 6 có 21 tham số, bản 7 có 34 và tính được cả trong ngày.

**Giới hạn.** Làm cho thẻ nhớ giống nhau giữa các lần ôn. Đánh giá công khai đo việc đoán đúng khả năng nhớ, không đo học tốt hơn.

**Gợi ý cho Masterly (M5).** Dùng bản 6, tham số mặc định, mỗi khái niệm là một mục nhớ, mỗi lần hỏi câu mới.

### 0.5. OATutor

Mức đã đọc: các mục về BKT, chọn bài và dữ liệu trong bài báo (Pardos và cộng sự, CHI 2023); tệp tham số và phần tính mức nắm trong mã nguồn.

**Bài toán.** Hệ dạy học thích ứng mã nguồn mở cho người làm nghiên cứu, kèm nội dung ba sách đại số.

**Cách làm.** Mỗi kỹ năng có bốn tham số BKT; mỗi bài gắn với một hay nhiều kỹ năng. Hệ thống chọn bài có mức nắm trung bình thấp nhất, học tới khi mọi kỹ năng đạt ngưỡng. Câu trả lời là tự nhập hoặc trắc nghiệm, nhưng tham số không tách theo loại câu. BKT chỉ tính lần trả lời đầu của mỗi câu.

**Các con số.**

| | Trong mã nguồn | Trong bài báo |
|---|---|---|
| Bốn tham số BKT | Cả bốn đều là 0,10, ở mọi kỹ năng (1.258) | Không ghi giá trị mặc định |
| Ngưỡng đạt | 0,95 | 0,85 trong ví dụ cấu hình (Hình 8) |
| Tham số ước lượng từ dữ liệu | | Năm kỹ năng (Bảng 5): đã nắm từ đầu 0,12–0,70; học được 0,02–0,43; đoán trúng 0,08–0,78; lỡ tay 0,18–0,51 |

**Giới hạn.** 0,10 là giá trị đặt sẵn, không phải số đo. Bảng 5 cho thấy số ước lượng khác xa 0,10 và khác nhau nhiều giữa các kỹ năng. Bài mô tả hệ thống, không đo người học tiến bộ.

**Gợi ý cho Masterly (M5).**

- Lấy 0,10 làm giá trị ban đầu cho cả bốn tham số, riêng đoán trúng của câu trắc nghiệm bốn lựa chọn là 0,25. Không lấy số ở Bảng 5 vì chúng chỉ đúng cho từng kỹ năng đại số đó.
- Khi trích: các giá trị 0,10 dẫn mã nguồn, ngưỡng 0,95 dẫn bài BKT gốc. Chỉ nói là giá trị mặc định, không nói là đã được chứng minh.
- Ghi lại từng câu trả lời để sau này ước lượng tham số, như họ làm bằng thư viện pyBKT.

### 0.6. Các bài ảnh hưởng tới quyết định

| Bài | Mức đã đọc | Cho biết |
|---|---|---|
| AMMORE (Henkel và cộng sự, 2025) | Phần đưa kết quả chấm vào BKT | LLM chấm câu trả lời mở môn toán rồi đưa kết quả đúng, sai vào BKT, gần với cách của Masterly. Chấm bằng luật làm 6,9% trong 2.388 học sinh bị xét sai mức nắm; LLM có suy luận từng bước giảm còn 2,6%. Tham số của họ (0,40; 0,05; 0,299; 0,299, ngưỡng 0,9) lấy từ bài khác, Masterly không dùng |
| NUMI (Oreopoulos và cộng sự, 2026) | Mở đầu, thiết kế, kết luận | Hơn 6.000 học sinh, chia ngẫu nhiên. Bắt đúng ba câu liền làm tăng số người đạt chuỗi, nhưng tự nó không làm tăng điểm sau một tuần. Kết hợp AI giúp lúc sai thì có dấu hiệu tốt hơn. Tác giả gợi ý, chưa thử: kiểm nhớ lại sau một thời gian trước khi công nhận nắm vững |
| Chung và cộng sự (2026) | Cách làm, kết quả chính | 770 học sinh, 5 tháng, chia ngẫu nhiên. Thứ tự chương cố định, chỉ chọn độ khó bài luyện theo người học: điểm thi không có AI tăng 0,15 độ lệch chuẩn, người mới học được lợi nhất. Cần 40 bài mỗi chương có người duyệt và dữ liệu thử trước. Với lập trình, chấm đúng sai lần nộp đầu không dùng được cho BKT |
| Goh (2026) | Toàn văn | Từ tài liệu dựng đồ thị kỹ năng, câu hỏi, rồi xếp chỗ bắt đầu cho người học. Trong 50 quan hệ do LLM sinh, người duyệt giữ nguyên 23, sửa 11, bỏ 16; 35 trên 40 câu hỏi giữ nguyên. Cần giảng viên duyệt, chỉ mô phỏng |
| Kong và cộng sự (2026), khảo sát | Đọc qua bản tóm lược, đối chiếu vài ý với bản gốc | Hệ gia sư dùng LLM vẫn theo bốn khối: kiến thức môn học, người học, cách dạy, giao diện. Lập lộ trình chỉ được nhắc rất ít; không bàn ôn giãn cách hay tài liệu của người học |

## 1. Hệ thống gia sư dùng LLM

### 1.1. Khan Academy và Khanmigo

Mức đã đọc: toàn văn bài AIED 2026 (Udeshi và cộng sự); các trang hỗ trợ về mức nắm vững; ba bài blog của Khan Academy.

**Bài toán.** Gia sư AI cho học sinh phổ thông, chạy trên một kho bài học và bài tập có sẵn.

**Cách làm.**

- **Nội dung do người soạn:** bài học, câu hỏi, đáp án, gợi ý từng bước và ví dụ giải mẫu đều có sẵn. Mỗi kỹ năng có một bài luyện gồm 4 hoặc 7 câu, chấm tự động ngay khi nộp.
- **Mức nắm vững tính bằng luật từ lịch sử làm bài:**
  - Đã thử: đúng dưới 70% trong bài luyện, hoặc sai trong bài kiểm tra.
  - Quen: đúng từ 70% trong bài luyện, hoặc đúng trong bài kiểm tra.
  - Thành thạo: đúng hết trong bài luyện, hoặc kỹ năng đang ở mức Quen làm đúng trong bài kiểm tra.
  - Nắm vững: kỹ năng đang ở mức Thành thạo làm đúng trong bài kiểm tra cuối chương.
  - Làm kém thì bị hạ mức.
- **Gia sư AI nằm trong bài luyện.** Gia sư biết câu đang làm và đáp án đúng. Gia sư chỉ được bàn về đáp án sau khi học sinh đã nộp bài.
- **Mỗi tin nhắn đi qua một chuỗi bước cố định:**
  1. Lọc nội dung học sinh gửi.
  2. Một tác tử toán chạy phần toán học sinh viết trong môi trường Python (NumPy, SymPy) để tìm lỗi. Bước này chỉ chạy với khóa toán, xác định bằng luật theo lĩnh vực khóa học.
  3. Kết quả kiểm toán được đưa vào ngữ cảnh.
  4. LLM chính viết câu trả lời.
- **Bài học sinh tự mang vào (Tutor Me):**
  - Một mô hình nhỏ phân loại yêu cầu vào bốn loại.
  - Nếu là bài toán, một mô hình suy luận giải trước, viết lời giải và gợi ý từng bước. Gia sư dạy dựa trên lời giải đó.
- **Hạ tầng thử nghiệm:**
  - Mỗi lượt gọi LLM là một "thành phần AI" có ghi log và truy vết chuẩn. Model, prompt và các bước đều thay được bằng khai báo.
  - Đánh giá ngoại tuyến bằng bộ ca thử có điều kiện chấm, tính precision, recall, F1 theo từng phiên bản.
  - Thử trực tiếp bằng cách chia luồng theo cuộc trò chuyện trong 1–2 tuần.

**Bằng chứng.**

- **Chỉ số chính** là tỉ lệ làm đúng câu kế tiếp cùng kỹ năng khi học sinh **tự làm, không hỏi lại gia sư**. Chỉ số này đo khả năng chuyển sang câu mới.
- **Chỉ số phụ:**
  - mức tham gia nhận thức theo khung ICAP;
  - số lần lỡ đưa đáp án trước khi học sinh nộp;
  - lỗi toán;
  - độ trễ;
  - số lượt trao đổi.
- **Mọi chỉ số chấm bằng LLM đều được hiệu chỉnh theo người chấm, và có công bố độ khớp:**
  - Bộ chấm mức tham gia nhận thức: F1 0,83.
  - Bộ chấm lỡ đưa đáp án: F1 0,77.
  - Bộ chấm lỗi toán: F1 0,61, bỏ sót 41% số lỗi.
  - Khi kết luận, kết quả được hiệu chỉnh theo tỉ lệ chấm sai đã biết.
- **Một số kết quả thử nghiệm:**
  - Cho gia sư biết mức nắm vững của học sinh: số lần lỡ đưa đáp án giảm 55%.
  - Cho biết mức của các kỹ năng tiên quyết, kèm lệnh cho ôn bằng ví dụ giải mẫu: tỉ lệ đúng câu kế tiếp tăng 2,7%.
  - Cho tóm tắt lịch sử làm bài trong giờ gần nhất: tăng 3,4%. Khoảng tin cậy của kết quả này rộng.
- **Tổng cộng** hơn 40 thử nghiệm trong 5 tháng. Tỉ lệ đúng câu kế tiếp tăng khoảng 10%, mức tham gia nhận thức tăng khoảng 14%.

**Giới hạn.**

- Số liệu do chính Khan công bố, chỉ đo ngay trong buổi, chưa đo khả năng nhớ sau một thời gian.
- Bộ dữ liệu ngoại tuyến (khoảng 100 mẫu) bão hòa nhanh. Đánh giá ngoại tuyến chỉ xét một lượt trả lời. Mô phỏng học sinh mới thử trong phạm vi hẹp.
- Học sinh liên tục tìm cách mới để ép gia sư đưa đáp án, nên một phần cải thiện mất dần sau khi đưa vào dùng.
- Khan không tự dựng lộ trình: khóa học có thứ tự soạn sẵn. Bài báo không nói ai chọn bài tiếp theo.

**Gợi ý cho Masterly.**

| Lấy | Mục tiêu | Giai đoạn |
|---|---|---|
| Có đáp án và lời giải trước khi dạy và chấm; với bài không có nội dung sẵn thì giải trước bằng mô hình suy luận | M2, M4 | Hỏi và chấm |
| Chỗ kiểm được bằng code thì kiểm bằng code (toán, đáp số) | M4 | Hỏi và chấm |
| Mức nắm vững theo luật, có hạ mức; chỉ coi là nắm vững sau khi kiểm lại ở một lần sau. Khan dùng bài kiểm tra tổng hợp; Masterly hỏi lại một câu mới ở buổi học sau | M5 | Nắm vững và ôn |
| Đưa mức nắm vững, mức của phần tiên quyết và lịch sử làm bài vào ngữ cảnh của gia sư | M3 | Học từng phần |
| Chỉ số "đúng câu kế tiếp khi tự làm"; đếm số lần lỡ đưa đáp án | M6 | Đánh giá |
| Mỗi lượt gọi LLM là một thành phần có bộ ca thử riêng; mỗi bộ chấm LLM công bố độ khớp với người chấm | M4, M6 | Đánh giá |

Không lấy được: thử trực tiếp trên hàng triệu cuộc trò chuyện, vì Masterly không có người dùng ở quy mô đó.

### 1.2. Thử nghiệm độc lập về Khanmigo

Mức đã đọc: tóm tắt (Oreopoulos và Low, NBER 2026) và các bài viết về nghiên cứu này.

**Bài toán.** Gia sư AI có cải thiện kết quả học khi đưa vào trường học thật không.

**Cách làm.** Thử nghiệm ngẫu nhiên hai năm ở 18 trường cấp hai bang Tennessee, trong các buổi phụ đạo toán.

**Bằng chứng.**

- Học sinh ít dùng gia sư, hiếm khi trao đổi thật sự về bài toán.
- Gia sư giúp làm đúng câu kế tiếp, nhưng hiệu quả trên bài kiểm tra một tuần sau thì nhỏ và không chắc chắn.

Chính Khan thừa nhận bản Khanmigo đầu tiên, là khung chat đứng riêng và chờ học sinh tự hỏi, không thay đổi việc học như kỳ vọng.

**Giới hạn.** Mới đọc tóm tắt; các số liệu khác nhau giữa các bài viết về nghiên cứu này.

**Gợi ý cho Masterly.**

- Phải đo cả **bài kiểm tra trễ, không có trợ giúp**, không chỉ đo ngay trong buổi (M5, M6).
- Gia sư chờ người học tự hỏi thì ít tác dụng: hệ thống phải chủ động dẫn (M3).

### 1.3. ES-LLMs

Mức đã đọc: toàn văn bài (Kadir, AIED 2026) và mã nguồn công bố trên GitHub.

**Bài toán.** Gia sư LLM một khối quyết định ngầm, khó kiểm soát và hay đưa đáp án sớm.

**Cách làm.** Tách việc quyết định khỏi việc viết câu:

- **Mô hình người học:** BKT cho từng kỹ năng (102 kỹ năng), cập nhật sau mỗi lần trả lời. Kèm các đặc trưng như tỉ lệ đúng gần đây, số gợi ý đã dùng, số lần sai liên tiếp.
- **Luật chọn thứ tự xét:** khoảng 30 dòng điều kiện theo đúng sai, mức nắm, cảm xúc ước đoán và số lần sai liên tiếp.
- **Các "bot" đề xuất hành động.** Phần lớn là luật, không phải LLM:
  - Bot đạo đức: phải thử trước mới được gợi ý; tối đa 3 gợi ý; sai 2 lần liên tiếp mà chưa xin gợi ý thì chủ động hỏi.
  - Bot gợi ý: ba bậc (nhỏ, vừa, đầy đủ). Nội dung lấy từ ngân hàng bài; có tùy chọn cho LLM sinh kế hoạch gợi ý nhiều bậc ở lần sai đầu tiên.
  - Bot phản hồi: xác nhận, nhắc nhẹ hoặc dạy lại.
  - Bot chuyển bài: chuyển khi mức nắm vượt ngưỡng (bài ghi 0,95, mã nguồn mặc định 0,9).
- **Gộp theo thứ tự ưu tiên:** an toàn > đánh giá > phản hồi > gợi ý > động viên.
- **Một lượt LLM viết câu,** prompt dặn "chỉ diễn đạt các quyết định, không được đổi".
- **Ghi vết** từng quyết định của mỗi lượt.

**Bằng chứng.**

- 24 tình huống dựng từ dữ liệu ASSISTments 2017.
- 6 chuyên gia chấm mù theo 7 tiêu chí: chọn ES-LLMs ở 91,7% trường hợp. Hội đồng 6 LLM chấm: 79,2%.
- Mô phỏng 2.400 lượt bằng học sinh giả theo tham số BKT: tuân thủ ràng buộc 100%, hiệu quả gợi ý gấp 3,3 lần.
- Chi phí giảm 54%, độ trễ giảm 22%.

**Giới hạn.**

- Tác giả tự nhận:
  - chỉ có học sinh giả;
  - chỉ một bài toán trong một buổi, toán cấp hai;
  - mốc so sánh là một prompt đơn giản;
  - trên bài dễ, bản một khối làm tốt hơn.
- Khi đọc mã nguồn thấy thêm:
  - Nhiều phần được gọi tới không có trong repo: mô hình BKT, ba bot, phần tìm bài, phần LLM chuyên môn. Không chạy lại được toàn bộ hệ thống.
  - Bộ viết câu trong repo trả câu viết sẵn.
  - Vòng mô phỏng không gọi bộ điều phối thật.
  - Học sinh giả cứ nhận gợi ý là mức nắm tăng theo một hệ số cố định, nên kết luận về tác hại của trợ giúp quá mức phụ thuộc nhiều vào chính giả định đó.
- Hệ thống dựa trên ngân hàng bài có sẵn đáp án và gợi ý.

**Gợi ý cho Masterly.**

| Lấy | Mục tiêu | Giai đoạn |
|---|---|---|
| Bộ máy theo luật quyết hành động, LLM chỉ thực hiện; ghi vết mỗi lượt kèm lý do | M3 | Học từng phần |
| Thang gợi ý ba bậc có giới hạn số lần; phải thử trước mới được gợi ý | M3 | Học từng phần |
| BKT cho từng phần, không suy giảm theo thời gian; việc quên tính riêng bằng mô hình trí nhớ của lịch ôn | M5 | Nắm vững và ôn |
| Chỉ số "hiệu quả gợi ý" (mức nắm tăng chia số gợi ý); tỉ lệ tuân thủ luật | M6 | Đánh giá |

Không lấy: cách dựng học sinh giả quá đơn giản; giả định có sẵn ngân hàng bài.

### 1.4. GenMentor

Mức đã đọc: mục chính (Wang và cộng sự, WWW Companion 2025).

**Bài toán.** Học theo mục tiêu nghề nghiệp: từ mục tiêu suy ra kỹ năng cần có, so với trình độ hiện tại để thấy khoảng thiếu, rồi lập lộ trình và nội dung.

**Cách làm.**

- **Suy kỹ năng từ mục tiêu:** tinh chỉnh LLM trên bộ dữ liệu "mô tả công việc → kỹ năng" dựng từ tin tuyển dụng, có chuỗi suy luận.
- **Lộ trình:** LLM lập lộ trình, một "người học giả" bằng LLM góp ý, LLM sửa lại theo góp ý. Hồ sơ người học được cập nhật trong lúc học.
- **Nội dung:** tìm trên web, viết dàn ý, viết từng phần, rồi ghép lại.

**Bằng chứng.**

- Suy kỹ năng: recall 0,67, precision 0,63 so với dữ liệu tham chiếu.
- Lộ trình: LLM chấm thang 1–5, tính hợp lý của trình tự 4,56, mức hấp dẫn 4,71.
- Người thật chọn giữa hai bản, 30 lượt: phần tìm kỹ năng còn thiếu được chọn 22 lần, phần lộ trình chỉ 17 lần, gần như ngẫu nhiên.
- Một nghiên cứu với 20 người đi làm, đánh giá bằng bảng hỏi.

**Giới hạn.**

- Điểm LLM chấm lộ trình cao, nhưng người thật không chọn nó rõ rệt hơn bản so sánh. Vậy bước "người học giả góp ý rồi sửa" chưa được xác nhận.
- Không đo kết quả học. Nghiên cứu với người thật chỉ đo cảm nhận.

**Gợi ý cho Masterly.**

- Cách đo phần suy kỹ năng bằng recall và precision so với tham chiếu: dùng được để đo độ phủ của dàn ý so với đề cương thật (M1, đánh giá).
- Dẫn chứng rằng cách đánh giá lộ trình hiện có còn yếu: đây là khoảng trống Masterly có thể lấp (M1).

## 2. Bằng chứng về tác dụng và giới hạn của LLM trong dạy học

### 2.1. LLM thả tự do làm hại việc học

Mức đã đọc: tóm tắt và bài viết về nghiên cứu (Bastani và cộng sự, PNAS 2025).

**Bài toán.** Cho học sinh dùng GPT-4 khi luyện tập có giúp học tốt hơn không.

**Cách làm.** Gần 1.000 học sinh trung học ở Thổ Nhĩ Kỳ, chia ba nhóm:
- GPT-4 dùng tự do.
- GPT-4 có bảo vệ (gợi ý, không đưa đáp án).
- Không dùng AI.

**Bằng chứng.**

- Khi luyện tập: nhóm dùng tự do tốt hơn 48%, nhóm có bảo vệ tốt hơn 127%.
- Khi thi không có AI: nhóm dùng tự do **kém hơn nhóm đối chứng 17%**; nhóm có bảo vệ ngang nhóm đối chứng.
- Đa số học sinh dùng tự do chỉ hỏi thẳng đáp án.

**Giới hạn.** Một môn, một lứa tuổi. Bản có bảo vệ cũng chỉ ngang nhóm đối chứng, chưa vượt lên.

**Gợi ý cho Masterly.**

- Lý do chính để hệ thống phải giữ trình tự và không đưa đáp án sớm (M3).
- Điểm luyện tập cao không có nghĩa là đã học được: phải đo bằng bài tự làm không có trợ giúp (M5, M6).

### 2.2. LLM làm mô hình người học kém

Mức đã đọc: tóm tắt (Hooshyar và cộng sự, IEEE Access 2026; bản tiền ấn phẩm arXiv 2512.23036).

**Bài toán.** Có thể dùng LLM thay cho mô hình theo dõi kiến thức không.

**Cách làm.** So LLM (không tinh chỉnh và có tinh chỉnh) với DKT trong việc dự đoán câu kế tiếp đúng hay sai.

**Bằng chứng.**

- DKT tốt nhất (AUC 0,83).
- Tinh chỉnh giúp LLM tăng khoảng 8% so với không tinh chỉnh, nhưng vẫn kém DKT khoảng 6%.
- LLM cập nhật trạng thái người học sai chiều; tinh chỉnh tốn gần 198 giờ tính toán.

**Giới hạn.** Một bộ dữ liệu phổ thông. Mới đọc tóm tắt.

**Gợi ý cho Masterly.** Mô hình người học phải là thành phần riêng, tính bằng code (BKT hoặc tương đương), không để LLM tự ước lượng mức nắm (M5). Tác giả cũng đề xuất dùng LLM làm giao diện và sinh nội dung, ghép với mô hình người học riêng, đúng hướng của Masterly.

### 2.3. Mô phỏng người học bằng LLM còn yếu

Mức đã đọc: tóm tắt (Scarlatos và cộng sự, ACL 2026).

**Bài toán.** Học sinh giả do LLM đóng có giống học sinh thật không.

**Cách làm.** Đề xuất các chỉ số đo độ giống về ngôn ngữ, hành vi và nhận thức. So nhiều cách mô phỏng trên dữ liệu hội thoại dạy toán thật.

**Bằng chứng.**

- Mô phỏng chỉ bằng prompt cho kết quả kém.
- Tinh chỉnh có giám sát và tối ưu theo ưu tiên tốt hơn nhiều, nhưng vẫn còn hạn chế.
- Mã nguồn và dữ liệu có công bố.

**Giới hạn.** Một lĩnh vực (toán). Mới đọc tóm tắt.

**Gợi ý cho Masterly (M6, đánh giá).**

- Kết quả trên học sinh giả chỉ là bằng chứng mức đầu.
- Nên kiểm bộ máy bằng học sinh giả theo luật, có trạng thái kiến thức ẩn. Học sinh giả bằng LLM chỉ dùng để thử vòng hội thoại, và phải nói rõ giới hạn này.

## 3. Nền tảng sư phạm và mô hình người học

Mức đã đọc của cả mục: kiến thức chung, chưa đọc lại bản gốc.

| Nguồn | Ý chính | Masterly dùng ở đâu |
|---|---|---|
| Học đến nắm vững (Bloom, 1968, 1984) | Chia nội dung thành đơn vị nhỏ; chỉ sang đơn vị sau khi đã nắm vững đơn vị trước; có kiểm tra để phát hiện chỗ hổng và dạy bổ sung. Giữ mức nắm vững cố định, để thời gian học thay đổi theo từng người | Cổng nắm vững cho từng phần (M5); phạm vi lộ trình theo mục tiêu, không cắt kiến thức cho vừa thời gian người học có (M1) |
| Theo dõi kiến thức bằng học sâu, DKT (Piech và cộng sự, 2015) | Mạng nơ-ron học trạng thái người học từ chuỗi câu trả lời; cần nhiều dữ liệu | Không dùng được vì Masterly không có dữ liệu để huấn luyện; chỉ để so sánh |
| Dựng ngược từ cách kiểm (Wiggins và McTighe, 2005) | Xác định kết quả mong muốn trước, rồi cách kiểm, cuối cùng mới tới cách dạy | Mỗi phần phải có câu kiểm ngay khi dựng dàn ý (M1, M4) |
| Khung ICAP (Chi và Wylie, 2014) | Bốn mức tham gia: bị động, chủ động, xây dựng, tương tác. Mức càng sâu thì học càng tốt | Bảo người học tự giải thích; đo mức tham gia (M3, M6) |

## 4. Kỹ thuật

### 4.1. Chấm trả lời ngắn và trả lời mở bằng LLM

Mức đã đọc: tóm tắt của nhiều nghiên cứu 2025–2026.

**Những gì các nghiên cứu cho thấy.**

- **Độ khớp với người chấm thường ở mức vừa và dao động mạnh:**
  - Một tổng quan trên 49 nghiên cứu ghi nhận QWK từ 0,45 tới 0,99.
  - Trên 232 câu trả lời môn phát triển bền vững: LLM khớp người chấm ở QWK 0,59–0,64, trong khi người chấm khớp nhau ở ICC 0,67–0,80.
- **Câu càng đòi tư duy bậc cao, độ khớp càng giảm.**
- **Khác biệt lớn giữa các model:** trong một nghiên cứu nha khoa, κ của các model nằm từ −0,18 tới 0,28. Ở giáo dục y khoa, model tốt nhất gần ngang người chấm nhưng không vượt.
- **Có đáp án mẫu do người viết giúp tăng độ khớp nhiều hơn là đổi sang model mạnh hơn.**
- **Chính người chấm cũng lệch nhau:** bốn người chấm cùng một kết quả chỉ ở 2,2% số bài.

**Gợi ý cho Masterly (M4, hỏi và chấm).**

- Chấm luôn kèm đáp án mẫu và tiêu chí chấm.
- Chấm theo từng ý.
- Báo độ khớp với người chấm trên một mẫu.
- Câu khó, câu mở thì không dựa vào một lần chấm duy nhất để quyết định qua cổng.

### 4.2. Sinh câu hỏi trắc nghiệm bằng LLM

Mức đã đọc: tóm tắt.

**Những gì các nghiên cứu cho thấy.**

- **Phương án nhiễu là phần yếu nhất:** trong một nghiên cứu, chỉ khoảng 53% phương án nhiễu được giáo viên đánh giá tốt.
- **Có bước kiểm của chuyên gia thì câu do LLM sinh có thể ngang câu do người viết:** một nghiên cứu môn hệ điều hành không thấy khác biệt về các chỉ số đo lường giáo dục (psychometric).
- Một phân tích tổng hợp trong giáo dục y khoa: GPT-4 sinh câu chất lượng gần với người viết; các model yếu hơn thì kém hơn.
- **Rất ít nghiên cứu kiểm câu hỏi sinh tự động bằng dữ liệu trả lời của người học thật.**

**Gợi ý cho Masterly (M4, hỏi và chấm).**

- Câu hỏi sinh tự động phải qua một bước kiểm.
- Phương án nhiễu cần tiêu chí riêng.
- Nên theo dõi dữ liệu trả lời để phát hiện câu hỏi lỗi, ví dụ câu mà ai cũng sai hoặc ai cũng đúng.

### 4.3. Đo độ trung thành của nội dung với nguồn

Mức đã đọc: tóm tắt.

**Những gì các nghiên cứu cho thấy.**

- **Cách đo thường dùng** (như RAGAS): tách câu trả lời thành từng nhận định, kiểm từng nhận định có được đoạn nguồn hỗ trợ không, rồi tính tỉ lệ.
- **Trung thành với nguồn không có nghĩa là đúng:** nguồn sai thì câu trả lời trung thành cũng sai.
- Các công cụ khác nhau cho kết quả khác nhau vì prompt chấm khác nhau.
- Chưa tìm thấy nghiên cứu đo độ trung thành riêng cho gia sư dạy từ tài liệu môn học.

**Gợi ý cho Masterly (M2, đánh giá).**

- Dùng cách đo theo từng nhận định cho lời giảng và đáp án.
- Ghi rõ đây là đo độ bám nguồn, không phải đo độ đúng.

### 4.4. Đánh giá quan hệ tiên quyết và dàn ý do LLM sinh

Mức đã đọc: tóm tắt; riêng Capture-Calibrate-Coach đã đọc phần đo việc trích khái niệm.

**Những gì các nghiên cứu cho thấy.**

- **Có bộ dữ liệu tham chiếu để so quan hệ tiên quyết do LLM sinh với quan hệ do chuyên gia xác định:**
  - ESCO-PrereqSkill: 3.196 kỹ năng, thử 13 LLM.
  - LectureBankCD: khái niệm thuộc xử lý ngôn ngữ tự nhiên, thị giác máy tính, sinh học.
- So với chuyên gia, trích từ tài liệu môn học bằng LLM đạt F1 khoảng 75 với khái niệm và 70–76 với quan hệ tiên quyết (Capture-Calibrate-Coach).
- LLM chấm khái niệm, quan hệ và dàn ý đều lệch người chấm đáng kể (InstructKG, mục 0.2).

**Gợi ý cho Masterly (M1, lập lộ trình, đánh giá).**

- Đo dàn ý bằng cách so với đề cương hoặc bộ dữ liệu tham chiếu (độ phủ, độ khớp quan hệ tiên quyết).
- Không dùng LLM chấm làm thước đo chính cho dàn ý.

### 4.5. Lấy khái niệm và lập lộ trình từ tài liệu

Chưa bài nào dưới đây chứng minh rằng lộ trình lập từ tài liệu riêng giúp người học học tốt hơn. Các bài đo khái niệm, quan hệ, độ phủ hoặc cảm nhận.

#### PersonaPath

Mức đã đọc: toàn văn (Liu và cộng sự, AACL 2026).

**Bài toán.** LLM có lập được đường học theo mục tiêu của từng người không.

**Cách làm.** Bộ đánh giá gồm 2.000 hồ sơ người học giả và cây kiến thức từ 347 sách giáo khoa. Đường học đạt khi đủ ba điều: hợp lệ (đúng tiên quyết, không bịa), vừa người học, tới đích.

**Bằng chứng.**
- Model tốt nhất chỉ đạt cả ba ở 29,5% trường hợp, dù riêng hợp lệ đạt 90,9%.
- Đưa thêm nội dung sách liên quan: hợp lệ tăng từ 39,7% lên 73,8%, nhưng tỉ lệ đạt cả ba không tăng. Chỉ thử trên một model nhỏ.
- Trộn tên sách không liên quan: hợp lệ giảm 27–55 điểm.
- Lập cả đường một lần: hợp lệ hơn lập từng bước, nhưng kém vừa với người học hơn.

**Giới hạn.** Người học là giả. Bài chọn đường trên cây kiến thức có sẵn, không dựng từ tài liệu riêng.

**Gợi ý cho Masterly (M1, lập lộ trình, đánh giá).** Không để phần không liên quan mục tiêu lẫn vào. Ba tiêu chí dùng được để đánh giá lộ trình.

#### Graphusion

Mức đã đọc: thân bài, chưa đọc phụ lục (Yang và cộng sự, 2024).

**Bài toán.** Dựng bản đồ kiến thức từ nhiều văn bản mà không bị rời rạc, trùng lặp.

**Cách làm.** LLM trích khái niệm và quan hệ theo từng chủ đề, rồi một bước gộp chung các kết quả.

**Bằng chứng.** Chuyên gia chấm quan hệ, thang 3: trích rồi gộp 2,37; trích không gộp 1,80; xét từng cặp 2,07–2,12.

**Giới hạn.** Một lĩnh vực, nguồn là tóm tắt bài báo khoa học chứ không phải giáo trình.

**Gợi ý cho Masterly (M1, lập lộ trình).** Lấy khái niệm từng phần thì phải có bước gộp.

#### Curriculum Brain

Mức đã đọc: gần toàn văn (Tamboli và cộng sự, 2026).

**Bài toán.** Dựng bản đồ khái niệm cho chương trình phổ thông ở quy mô lớn mà ít cần người duyệt.

**Cách làm.** LLM dựng danh sách khái niệm từ văn bản chương trình, rồi so với sách giáo khoa. Thiếu gì thì nêu đúng tên để sửa; quá số lần thì đưa người xem.

**Bằng chứng.** 168 chương thật:
- Lần dựng đầu đạt cả hai phép kiểm chỉ 1 trên 236 lượt.
- 81,7% khái niệm bị nêu tên là thiếu có mặt trong bản cuối.
- 31,4% lần sửa chỗ thiếu làm hỏng chỗ đang đúng.

**Giới hạn.** Đo tính nhất quán bên trong, không phải độ đúng; không có chuyên gia ngoài. Danh sách dùng để so có khái niệm vụn thì kết quả cũng bị ép chứa khái niệm vụn.

**Gợi ý cho Masterly (M1, lập lộ trình).** Đối chiếu dàn ý với danh sách khái niệm, nêu đúng tên cái thiếu, sửa xong kiểm lại từ đầu.

#### Các bài khác, chỉ lấy một ý

| Bài | Mức đã đọc | Ý liên quan |
|---|---|---|
| Wang và cộng sự (CIKM 2016) | Phương pháp và kết quả chính | Cách sách giáo khoa sắp xếp giúp đoán khái niệm nào cần học trước |
| STORM (Shao và cộng sự, NAACL 2024) | Phần dựng dàn ý | Dựng dàn ý bài bách khoa từ web: nháp, hỏi và tìm thêm rồi sửa thì phủ mục lục tốt nhất. Đưa thẳng kết quả tìm vào làm model yếu dựng kém đi |

### 4.6. Học thích ứng (đọc thêm)

Hai bài cùng hướng với phần lõi: theo dõi mức nắm từng khái niệm rồi chọn bước tiếp theo. Thiết kế hiện tại chưa dùng hai bài này.

#### AI-PAL

Mức đã đọc: mục chính (Ayasrah và Alasem, 2026).

**Bài toán.** Gia sư LLM thường không nhớ người học đã nắm gì, và dễ đưa luôn đáp án. Bài nhắm tới môn Tin học ở trường trung học.

**Cách làm.**

- Mức nắm tính bằng BKT, đạt khi từ 0,95. Kiến thức nền chỉ cần từ 0,80 là được giao bài mới, để người học chậm không bị đứng lại.
- Chọn bài bằng công thức có trọng số: chỗ còn yếu, độ khó vừa sức (khả năng làm đúng khoảng 70%), hiểu sai đang có, mục tiêu hiện tại; trừ điểm nếu lặp lại. Khái niệm đã học được đưa lại để ôn.
- Gợi ý năm mức: câu hỏi gợi mở, nhắc khái niệm, chỉ đúng chỗ, ví dụ tương tự, lời giải. Mức nắm càng thấp thì bắt đầu ở mức càng cụ thể. Phải làm lại bài mới được gợi ý tiếp; muốn xem lời giải phải thử ít nhất hai lần và tự viết giải thích.
- Gợi ý do LLM viết phải qua bốn phép kiểm: lộ lời giải, an toàn, có căn cứ trong tài liệu, dễ đọc.

**Bằng chứng.** Sáu thí nghiệm mô phỏng, một thí nghiệm với 170 gợi ý thật do LLM viết.

- Người học giả theo BKT: nắm 92% khái niệm, thứ tự cố định được 79%. Với hai kiểu người học giả khác, lợi thế nhỏ, mất hoặc đảo ngược. Tiếp tục ôn sau khi đạt thì tránh được phần lớn chỗ thua này.
- Tham số BKT mặc định tốt ngang tham số ước lượng, nhưng chỉ khi người học giả theo BKT.
- Đưa tài liệu vào lời nhắc làm gợi ý lộ lời giải nhiều hơn: 33% so với 9%. Bốn phép kiểm chỉ bắt được 40% gợi ý không đạt.

**Giới hạn.** Chưa thử với người học thật. Gợi ý do chính model đã viết ra chúng chấm. Không mô phỏng hiểu sai. Không nói tới tài liệu người học tự tải lên.

**Gợi ý cho Masterly (học từng phần, xem xét sau).** Gợi ý tăng dần và phải thử lại; kiểm gợi ý có lộ đáp án không, vì gia sư cũng dựa vào tài liệu; luật để coi một hiểu sai là đã hết.

#### TEKS

Mức đã đọc: mục chính, chưa đọc phụ lục (Li và cộng sự, 2026). TEKS là viết tắt của Triadic Educational Knowledge Space.

**Bài toán.** Chọn khái niệm học tiếp theo sao cho hướng tới mục tiêu, khi không biết chắc người học đã nắm gì.

**Cách làm.**

- Có sẵn đồ thị cần biết trước và khái niệm mục tiêu. Chỉ xét mục tiêu và các khái niệm nền của nó.
- Giữ xác suất cho từng tổ hợp khái niệm người học có thể đã nắm, chỉ tính các tổ hợp hợp với đồ thị; cập nhật sau mỗi câu trả lời, có tính làm sai do sơ suất và đúng do đoán.
- Mỗi bước chọn khái niệm có khả năng học được ngay cao nhất, nhân thêm hệ số theo độ gần mục tiêu. Nền chưa vững thì điểm của mục tiêu tự giảm, hệ thống quay về dạy nền.

**Bằng chứng.** Chỉ mô phỏng: 200 người học giả, 90 bước, lặp 30 lần, đồ thị 6–8 khái niệm. Tỉ lệ nắm được khái niệm mục tiêu (lịch cố định là lịch chia sẵn, không xét mức nắm):

| Đồ thị | TEKS | Chọn theo chỗ yếu | Lịch cố định |
|---|---|---|---|
| Nhiều nhánh, đối xứng | 0,63 | 0,55 | 0,28 |
| Nhiều nhánh, không đối xứng | 0,49 | 0,42 | 0,16 |
| Một đường thẳng | 0,41 | 0,40 | 0,13 |

**Giới hạn.** Người học giả dùng đúng mô hình của hệ thống nên kết quả thuận lợi sẵn. Không tính việc quên. Số tổ hợp có thể tăng theo hàm mũ khi có nhiều khái niệm. Đồ thị cho sẵn, không dựng từ tài liệu.

**Gợi ý cho Masterly (lập lộ trình, xem xét sau).** Từ mục tiêu lần ngược ra phần nền còn thiếu để nhắc người học; xem kiến thức nền trước khi vào khái niệm mới. Cả hai cần quan hệ đủ đúng.

## 5. Bảng chéo: giai đoạn và nguồn

| Giai đoạn | Nguồn có cơ sở | Mức cơ sở |
|---|---|---|
| Lập lộ trình | InstructKG (0.2); Curriculum Brain, Graphusion, PersonaPath (4.5); GenMentor; bộ dữ liệu tiên quyết (4.4) | **Vừa cho từng bước** (lấy khái niệm, gộp, đối chiếu). **Yếu cho cả quá trình:** chưa có hệ thống nào dựng lộ trình từ tài liệu riêng và chứng minh bằng kết quả học |
| Hỏi và chấm | CoLearn (0.3); AMMORE (0.6); Khan (đáp án có trước, tác tử toán, giải trước bằng mô hình suy luận); chấm bằng LLM (4.1); sinh câu hỏi (4.2) | **Vừa.** Có nhiều nghiên cứu, kết quả dao động; chưa có cách làm chung cho câu sinh từ tài liệu riêng |
| Học từng phần | ES-LLMs; Khan (ngữ cảnh người học); Bastani; ICAP | **Khá.** Mẫu kiến trúc rõ, nhưng mới thử trong một bài, một buổi |
| Nắm vững và ôn | BKT (0.1); CoLearn (0.3); FSRS (0.4); OATutor (0.5); Khan (mức nắm vững theo luật); Hooshyar; học đến nắm vững | **Khá.** Nền tảng lâu đời; thiếu tham số cho người học mới; chưa có bằng chứng FSRS hơn lịch cố định khi ôn ít lần |
| Đánh giá | Khan (chỉ số, bộ chấm có hiệu chỉnh); ES-LLMs (mô phỏng); Scarlatos; nghiên cứu Khanmigo độc lập | **Vừa.** Biết cần đo gì; mô phỏng còn yếu |

## 6. Rút ra chung

1. **Các hệ thống làm tốt đều có nội dung và đáp án trước khi dạy, dùng luật để quyết, LLM chỉ hỗ trợ hoặc diễn đạt** (Khan, ES-LLMs). Masterly không có nội dung soạn sẵn, nên phải tạo "nội dung chuẩn" từ tài liệu của người học và kiểm nó.
2. **LLM thả tự do làm điểm luyện tập tăng nhưng làm kết quả tự làm giảm** (Bastani). Gia sư chờ người học tự hỏi thì ít tác dụng (Khanmigo bản đầu). Hệ thống phải giữ trình tự và chủ động dẫn.
3. **Mức nắm vững phải tính bằng một mô hình riêng, không để LLM ước lượng** (Hooshyar, BKT).
4. **Mọi bộ chấm bằng LLM phải được đo độ khớp với người chấm và công bố** (Khan, mục 4.1, 4.5). Độ khớp dao động mạnh giữa các model. Có đáp án mẫu giúp nhiều hơn là đổi model mạnh hơn.
5. **Chỉ số đáng tin là kết quả tự làm, không có trợ giúp, tốt nhất là đo sau một thời gian** (Khan, Bastani, nghiên cứu Khanmigo độc lập).
6. **Cách đánh giá lộ trình hiện có còn yếu** (GenMentor dùng LLM chấm và bảng hỏi). Lập lộ trình từ tài liệu riêng của người học là chỗ ít cơ sở nhất, và cũng là chỗ Masterly có thể đóng góp.
7. **Học sinh giả do LLM đóng chỉ bằng prompt thì kém** (Scarlatos). Kết quả mô phỏng chỉ là bằng chứng mức đầu, phải nói rõ giới hạn (ES-LLMs cũng tự nhận như vậy).

## 7. Còn thiếu, cần tra tiếp

- Sinh câu hỏi **từ tài liệu** và kiểm câu hỏi có trả lời được từ đoạn nguồn không: chưa tìm được nghiên cứu sát.
- Gia sư AI **nhiều buổi**, có lộ trình dài, đo khả năng giữ kiến thức: chưa tìm được hệ thống nào có kết quả.
- Đo độ trung thành của gia sư dạy từ tài liệu môn học: chưa tìm thấy.
- Các bài ở mục 2 và mục 4.1–4.4 phần lớn mới đọc tóm tắt; cần đọc toàn văn trước khi trích số liệu vào báo cáo.
- Bản gốc các nguồn ở mục 3 (Bloom, Wiggins và McTighe, ICAP): cần đọc lại để trích đúng.
- Kiểm xem đã có ai làm đúng hướng "tài liệu của người học thay cho nội dung chuẩn, bộ máy quyết, đo bằng khả năng giữ kiến thức" chưa, trước khi coi đó là đóng góp.
- Lấy khái niệm từ tài liệu **tiếng Việt**: chưa tìm được nghiên cứu nào.

## Tài liệu tham khảo

**Các bài chính (mục 0)**

- Corbett, A. T., Anderson, J. R. (1995). Knowledge tracing: Modeling the acquisition of procedural knowledge. *User Modeling and User-Adapted Interaction* 4, 253–278. https://doi.org/10.1007/BF01099821
- AlRabah, A. và cộng sự (2026). Instructor-Aligned Knowledge Graphs for Personalized Learning (InstructKG). https://arxiv.org/abs/2602.17111
- He, K. và cộng sự (2026). CoLearn: An Agentic Tutor that Learns its Learner in a Human–AI Co-Learning Loop. https://arxiv.org/abs/2609.21154
- Open Spaced Repetition. The Algorithm (FSRS). https://github.com/open-spaced-repetition/awesome-fsrs/wiki/The-Algorithm
- Pardos, Z. A., Tang, M., Anastasopoulos, I., Sheel, S. K., Zhang, E. (2023). OATutor: An Open-source Adaptive Tutoring System and Curated Content Library for Learning Sciences Research. *CHI 2023*. https://doi.org/10.1145/3544548.3581574 ; mã nguồn: https://github.com/CAHLR/OATutor ; tệp tham số: https://github.com/CAHLR/OATutor-Content
- Henkel, O. và cộng sự (2025). Learning to Love LLMs for Answer Interpretation: Chain-of-Thought Prompting and the AMMORE Dataset. *Journal of Learning Analytics* 12(1), 50–64. https://doi.org/10.18608/jla.2025.8621
- Oreopoulos, P. và cộng sự (2026). Making AI Tutoring Productive: Evidence from a Mastery-Based Math Practice Experiment. EdWorkingPaper 26-1552. https://doi.org/10.26300/01qv-6c22
- Chung, A. T.-H. và cộng sự (2026). Effective Personalized AI Tutors via LLM-Guided Reinforcement Learning. https://arxiv.org/abs/2608.16907
- Goh, C. A. D. (2026). Finding Your Mastery Frontier: Prerequisite Graphs for Shorter Cold-Start Placement on Generated Course Ontologies. https://arxiv.org/abs/2612.15994
- Kong, L. và cộng sự (2026). LLM-Based Intelligent Tutoring Systems: A Survey. *IJCAI 2026*. https://www.ijcai.org/proceedings/2026/875

**Hệ thống gia sư**

- Udeshi, T. và cộng sự (2026). Methodologies for Improving the Quality of AI Tutoring in K-12 Education. *AIED 2026*. https://arxiv.org/abs/2608.11259 ; tài liệu bổ sung: https://sites.google.com/khanacademy.org/aied2026supplementalmaterial/home
- Khan Academy. How do Khan Academy's Mastery levels work? https://support.khanacademy.org/hc/en-us/articles/5548760867853
- Khan Academy (2024). How We Built AI Tutoring Tools. https://blog.khanacademy.org/how-we-built-ai-tutoring-tools
- Khan Academy (2026). How Khan Academy Is Building a Better AI Tutor: Our Most Recent Learnings. https://blog.khanacademy.org/how-khan-academy-is-building-a-better-ai-tutor-our-most-recent-learnings/
- Khan, S. (2026). Khanmigo's First Chapter Changed How I Think About AI. https://blog.khanacademy.org/khanmigos-first-chapter-changed-how-i-think-about-ai-a-note-from-sal-khan/
- Oreopoulos, P. và Low (2026). One Click Away: AI Tutoring with Khanmigo in a Two-Year School Experiment. NBER w35620. https://www.nber.org/papers/w35620
- Kadir, N. (2026). From Untamed Black Box to Interpretable Pedagogical Orchestration: The Ensemble of Specialized LLMs Architecture for Adaptive Tutoring. *AIED 2026*. https://arxiv.org/abs/2603.23990 ; mã nguồn: https://github.com/nizamkadirteach/aied2026-es-llms
- Wang, T. và cộng sự (2025). LLM-powered Multi-agent Framework for Goal-oriented Learning in Intelligent Tutoring System. *WWW Companion 2025*. https://arxiv.org/abs/2501.15749

**Tác dụng và giới hạn của LLM**

- Bastani, H. và cộng sự (2025). Generative AI without guardrails can harm learning: Evidence from high school mathematics. *PNAS* 122(26). https://papers.ssrn.com/abstract=4895486
- Hooshyar, D. và cộng sự (2026). Why Large Language Models Alone Fall Short for Responsible Learner Modelling in K–12 Tutoring: A Case Study. *IEEE Access*. https://arxiv.org/abs/2512.23036
- Scarlatos, A., Lee, J., Woodhead, S., Lan, A. (2026). Simulated Students in Tutoring Dialogues: Substance or Illusion? *ACL 2026*. https://arxiv.org/abs/2601.04025

**Nền tảng**

- Bloom, B. S. (1968). Learning for Mastery. *Evaluation Comment* 1(2).
- Bloom, B. S. (1984). The 2 Sigma Problem. *Educational Researcher* 13(6).
- Piech, C. và cộng sự (2015). Deep Knowledge Tracing. *NeurIPS 2015*.
- Ye, J. và cộng sự (2022). A Stochastic Shortest Path Algorithm for Optimizing Spaced Repetition Scheduling. *KDD 2022*. Chưa kiểm lại tên bài.
- Open Spaced Repetition. Benchmark of Spaced Repetition Algorithms. https://expertium.github.io/Benchmark.html
- Wiggins, G., McTighe, J. (2005). *Understanding by Design*.
- Chi, M. T. H., Wylie, R. (2014). The ICAP framework: Linking cognitive engagement to active learning outcomes. *Educational Psychologist* 49(4).

**Kỹ thuật (mới đọc tóm tắt)**

- Emirtekin và cộng sự (2026). Automatic Short-Answer Grading in Sustainability Education: AI–Human Agreement. *Journal of Computer Assisted Learning*. https://onlinelibrary.wiley.com/doi/10.1002/jcal.70160
- Use of Large Language Models for Automated Short-Answer Question Grading in Second-Cycle Medical Education (2026). *JMIR Medical Education*. https://mededu.jmir.org/2026/1/e89445
- Calibration of AI large language models with human subject matter experts for grading of clinical short-answer responses in dental education (2026). *BMC Oral Health*. https://link.springer.com/article/10.1186/s12903-026-07665-4
- Rubric-Conditioned LLM Grading: Alignment, Uncertainty, and Robustness (2025). https://www.researchgate.net/publication/399776339
- ConsensusGrade: A Human-Variability-Aware Framework for Evaluating LLM-Based Automated Grading (2025). https://doi.org/10.3390/asi9090174
- Evaluating the instrumental quality of LLM-generated assessment items (2026). *Frontiers in Education*. https://www.frontiersin.org/journals/education/articles/10.3389/feduc.2026.1837523/full
- The use of large language models in generating multiple choice questions for health professions education: A systematic review and network meta-analysis. https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12758716/
- Distractor Generation in Multiple-Choice Tasks: A Survey of Methods, Datasets, and Evaluation. https://arxiv.org/abs/2402.01512
- GroUSE: A Benchmark to Evaluate Evaluators in Grounded Question Answering. https://arxiv.org/abs/2409.06595
- How Well Do LLMs Predict Prerequisite Skills? Zero-Shot Comparison to Expert-Defined Concepts (ESCO-PrereqSkill). https://www.researchgate.net/publication/393983430
- Leveraging Large Language Models for Concept Graph Recovery and Question Answering in NLP Education (LectureBankCD, TutorQA). https://arxiv.org/abs/2402.14293

**Lấy khái niệm và lập lộ trình (mục 4.4, 4.5)**

- Liu, Y. và cộng sự (2026). PersonaPath: Towards Knowledge-Centric Personalized Learning Path Planning. *AACL 2026*. https://arxiv.org/abs/2609.18861
- Yang, R. và cộng sự (2024). Graphusion: Leveraging Large Language Models for Scientific Knowledge Graph Fusion and Construction in NLP Education. https://arxiv.org/abs/2407.10794
- Tamboli, S. và cộng sự (2026). Curriculum Brain: Constructing Curriculum Knowledge Graphs as a Substrate for Cognitive Diagnosis. https://arxiv.org/abs/2610.05860
- Li, G. và cộng sự (2026). Capture-Calibrate-Coach: A Graph-Based Framework for Knowledge Monitoring Estimation and Adaptive Feedback. *AIED 2026*. https://arxiv.org/abs/2605.25419
- Wang, S. và cộng sự (2016). Using Prerequisites to Extract Concept Maps from Textbooks. *CIKM 2016*. https://clgiles.ist.psu.edu/pubs/CIKM2016-textbooks.pdf
- Shao, Y. và cộng sự (2024). Assisting in Writing Wikipedia-like Articles From Scratch with Large Language Models (STORM). *NAACL 2024*. https://arxiv.org/abs/2402.14207

**Học thích ứng (mục 4.6)**

- Ayasrah, K., Alasem, R. (2026). AI-PAL: A Knowledge-Tracing-Driven Adaptive Learning Framework with Guardrailed Generative Feedback—Design and Simulation-Based Evaluation. *Applied Sciences* 16(23), 11954. https://doi.org/10.3390/app162311954
- Li, B., Guo, H., Hao, J., Jiang, X., Niu, H. (2026). A Knowledge–Scenario–Learner Framework for Target-Oriented Adaptive Sequencing: A Simulation-Based Proof-of-Concept Study. *Education Sciences* 16(8), 1344. https://doi.org/10.3390/educsci16081344
