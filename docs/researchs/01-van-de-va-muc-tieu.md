# Phần lõi của Masterly: vấn đề và mục tiêu

Cập nhật 17/12/2026. Tài liệu này chỉ xác định vấn đề cần giải và mục tiêu cần đạt. Cách làm ở tài liệu `04-khung-loi.md`.

## 1. Phạm vi

Phần lõi là vòng học theo lộ trình:

**lập lộ trình → học từng phần → hỏi và chấm → xét nắm vững → ôn**

Trò chuyện, kho tài liệu, ghi chép, bộ nhớ và không gian học nằm ngoài tài liệu này. Chúng chỉ được nhắc tới khi phục vụ vòng học.

## 2. Bối cảnh

**Gia sư LLM thả tự do có thể làm hại việc học.** Bastani và cộng sự (PNAS, 2025) thử trên gần một nghìn học sinh trung học:

- Nhóm dùng GPT-4 không giới hạn làm bài luyện tốt hơn 48%, nhưng khi thi không có AI thì kém nhóm đối chứng 17%.
- Nhóm dùng bản có bảo vệ (gợi ý, không đưa đáp án) gần như không bị tụt.

Giảng hay chưa đủ. Phải có thứ giữ cho người học tự làm và tự nhớ.

**Các hệ thống làm tốt đều dựa trên nội dung soạn sẵn.**

- Khan Academy có bài học, câu hỏi, đáp án và gợi ý do chuyên gia soạn. Mức nắm vững tính bằng luật từ lịch sử làm bài. Gia sư AI (Khanmigo) chỉ hỗ trợ trong lúc làm bài.
- Bản Khanmigo đầu tiên là khung chat đứng riêng. Theo nghiên cứu độc lập của Oreopoulos và Low (NBER, 2026), học sinh ít dùng và kết quả gần như không đổi.
- Khan cải thiện được khi gắn gia sư vào bài tập, cho gia sư biết đáp án, lịch sử làm bài và các kỹ năng tiên quyết còn hổng (Udeshi và cộng sự, AIED 2026).
- ES-LLMs (Kadir, AIED 2026) tách việc quyết định hành động sư phạm (bằng luật và BKT) khỏi việc viết câu (bằng LLM). Nhưng hệ này cũng dựa trên ngân hàng bài có sẵn đáp án và gợi ý, chỉ làm trong một bài và một buổi, và chỉ thử bằng học sinh giả.

**Khoảng trống.** Người tự học và sinh viên thường có mục tiêu riêng và tài liệu riêng: giáo trình, slide môn học, tài liệu công việc, tài liệu tiếng Việt. Ở đó không có lộ trình soạn sẵn, không có ngân hàng câu hỏi, không có đáp án đã kiểm. Đây là chỗ Masterly đứng. Các hệ thống trên chưa giải chỗ này; một số sản phẩm và nghiên cứu khác đã lập kế hoạch học từ tài liệu riêng, nên đây không phải ý tưởng mới hoàn toàn.

## 3. Hiện trạng phần lõi

Những điểm dưới đây quan sát từ cách hệ thống đang chạy, trước khi có thiết kế mới.

### 3.1. Lộ trình

- LLM dựng toàn bộ dàn ý: chia các phần, gắn loại kiến thức, gắn tài liệu. Người học duyệt và sửa.
- Hệ thống chỉ kiểm cấu trúc: mã phần không trùng, phần tiên quyết có tồn tại, không có vòng, nguồn hợp lệ.
- Không kiểm phần tiên quyết có đứng trước phần cần nó hay không.
- Quan hệ tiên quyết được lưu nhưng không được dùng khi chọn việc tiếp theo. Hệ thống chỉ đi theo thứ tự dàn ý.
- Không có cách nào biết dàn ý có đúng, đủ, vừa sức hay không. Dàn ý sai thì không có gì phát hiện ra.

### 3.2. Tài liệu

- Tệp tải lên được lấy chữ ra; tệp dài có thêm mục lục. Kho tài liệu thì có chỉ mục để tìm.
- Mỗi phần chỉ gắn với tên tài liệu, không gắn với đoạn hay trang cụ thể.
- Khi học, gia sư chỉ thấy danh sách tên tài liệu. Đọc hay không là do gia sư tự quyết.
- Câu hỏi và việc chấm không gắn với tài liệu.
- Hệ thống không ghi lại lượt dạy nào đã dùng nguồn nào.

Vì vậy, lời hứa "học theo tài liệu của mình" chưa được bảo đảm. Tài liệu chắc chắn chỉ góp vào bước dựng dàn ý.

### 3.3. Trình tự sư phạm

- Bộ máy tính được việc tiếp theo: dạy phần mới, hỏi, ôn bài đến hạn. Nhưng kết quả này chỉ là gợi ý cho gia sư.
- Gia sư LLM mới là bên quyết định thực tế trong từng lượt. Hành vi được giữ bằng prompt và vài luật chặn câu chữ.
- Không có luật rõ cho những tình huống như: khi nào phải để người học thử trước, khi nào quay lại phần tiên quyết, khi nào đổi cách giảng.
- Không có nhật ký ghi vì sao mỗi lượt làm việc đó.

### 3.4. Câu hỏi

- Gia sư tự ra câu hỏi ngay lúc học. Không có lời giải tham chiếu được chuẩn bị trước, và không có bước kiểm độc lập xem câu hỏi có đúng, có trả lời được, có kiểm đúng nội dung của phần hay không.

### 3.5. Chấm và nắm vững

- Trắc nghiệm được so nhãn. Trả lời ngắn được so gần đúng chính tả. Trả lời mở được đếm từ khóa của đáp án mẫu.
- Phần thuộc loại khái niệm và thiết kế: chính gia sư đang dạy phán đậu hay trượt lời giải thích của người học, chỉ một lần.
- Mức nắm vững là tỉ lệ đúng có trọng số theo độ mới, có trần khi mới có một hai câu, qua cổng ở ngưỡng 0,9.
- Mức nắm vững không phân biệt đúng nhờ gợi ý hay tự làm. Cũng không có lượt kiểm lại sau một thời gian trước khi coi là nắm vững.

### 3.6. Ôn

- Lịch ôn theo loại kiến thức, với dãy khoảng cách cố định và đường suy giảm trí nhớ. Chưa có cách xử lý rõ khi ôn mà quên.

### 3.7. Đo lường

- Không có bộ đánh giá, chỉ số hay mốc so sánh nào. Mọi nhận định "dạy tốt", "nắm vững thật" hiện chưa có căn cứ.

## 4. Phát biểu vấn đề

> Khi người học tự đặt mục tiêu và tự mang tài liệu, không có nội dung chuyên gia soạn sẵn, làm thế nào để gia sư AI dẫn người học đi hết một lộ trình nhiều buổi tới mức nắm vững thật và nhớ lâu? Trình tự dạy phải đáng tin cậy, nội dung dạy và kiểm phải bám tài liệu, và cả hai phải chứng minh được.

Vấn đề tách thành năm câu hỏi nhỏ:

1. **Lộ trình:** làm sao để dàn ý do LLM dựng phủ đủ tài liệu, đúng thứ tự, và được kiểm trước khi người học dùng?
2. **Bám tài liệu:** làm sao bảo đảm việc dạy, câu hỏi và tiêu chí chấm lấy từ tài liệu người học chọn, chứ không chỉ từ trí nhớ của model?
3. **Trình tự:** bên nào giữ trình tự sư phạm, và giữ bằng luật gì, để gia sư không đưa đáp án sớm, không cho qua một phần khi chưa đủ bằng chứng, và biết quay lại khi người học hổng nền?
4. **Câu hỏi và chấm:** khi không có ngân hàng câu hỏi, làm sao có câu hỏi đúng và cách chấm đáng tin?
5. **Nắm vững và ghi nhớ:** bằng chứng nào đủ để nói người học đã nắm vững, và lịch ôn nào giữ được điều đó theo thời gian?

## 5. Mục tiêu

Mỗi mục tiêu đi kèm cách nhận biết đã đạt. Các con số cụ thể sẽ chốt ở tài liệu thiết kế.

| Mã | Mục tiêu | Nhận biết đã đạt |
|---|---|---|
| M1 | Lộ trình phủ đúng mục tiêu và tài liệu, thứ tự tôn trọng tiên quyết, vừa trình độ của người học. Phạm vi theo mục tiêu: không bỏ kiến thức mục tiêu cần chỉ vì người học có ít thời gian. Dàn ý được kiểm trước khi người học duyệt; chỗ không vừa với người học được xử lý khi học. | Độ phủ và số phần thừa so với đề cương tham chiếu; số cặp sai thứ tự học trước; độ ổn định khi dựng lại |
| M2 | Dạy trên tài liệu người học chọn: dạy đúng như tài liệu viết, không bịa thêm, không nói trái; dạy đủ phần tài liệu liên quan tới mục tiêu; dùng thuật ngữ, ký hiệu, ví dụ của tài liệu; câu hỏi kiểm tra và đáp án lấy từ tài liệu; người học thấy đoạn, trang để tự đọc lại. Không có tài liệu thì nói rõ đang dạy từ nguồn web hay từ kiến thức của model. | Tỉ lệ nhận định trong lời dạy được tài liệu hỗ trợ; tỉ lệ mục tài liệu liên quan đã được dạy; tỉ lệ câu hỏi kiểm tra có đáp án nằm trong tài liệu; tỉ lệ lượt dạy dẫn đoạn, trang. Phần chấm bằng LLM được đối chiếu với người chấm trên một mẫu |
| M3 | Trình tự sư phạm do hệ thống giữ, theo luật nêu được. Mỗi quyết định có lý do ghi lại. | Tỉ lệ tuân thủ luật (không đưa đáp án trước khi người học trả lời, không cho qua khi thiếu bằng chứng); mọi lượt có bản ghi quyết định |
| M4 | Câu hỏi đúng, trả lời được, kiểm đúng nội dung của phần. Chấm độc lập với gia sư đang dạy. | Tỉ lệ câu hỏi lỗi khi kiểm; độ khớp của bộ chấm với người chấm |
| M5 | Nắm vững tính theo từng khái niệm, dựa trên bằng chứng tự làm qua nhiều lần, và chỉ công nhận sau khi kiểm lại ở một lần ôn sau. Ôn đúng lúc để giữ được. | Tỉ lệ làm đúng câu kế tiếp khi tự làm; kết quả bài kiểm tra trễ không có trợ giúp |
| M6 | Chứng minh được: có bộ đánh giá chạy lại được, có mốc so sánh, có thí nghiệm bỏ từng thành phần. | Kết quả so với cách đơn giản (đếm đủ câu đúng, ôn theo mốc cố định) và với gia sư LLM thuần; kết quả khi bỏ từng thành phần |

## 6. Giả định tạm, cần chốt

- Người học mục tiêu: sinh viên và người tự học, học từ giáo trình hoặc tài liệu riêng, chủ yếu tiếng Việt.
- Không cạnh tranh ở những môn đã có nội dung chuẩn soạn sẵn.
- Đánh giá chính bằng học sinh giả có trạng thái kiến thức ẩn, cộng một nhóm nhỏ người chấm. Có thử với người học thật hay không: chưa quyết.
- Lĩnh vực và tài liệu dùng để đánh giá: chưa chọn.

## 7. Tài liệu tham khảo

- Bastani, H. và cộng sự (2025). Generative AI without guardrails can harm learning: Evidence from high school mathematics. *PNAS*.
- Kadir, N. (2026). From Untamed Black Box to Interpretable Pedagogical Orchestration: The Ensemble of Specialized LLMs Architecture for Adaptive Tutoring. *AIED 2026*. arXiv:2603.23990.
- Udeshi, T. và cộng sự (2026). Methodologies for Improving the Quality of AI Tutoring in K-12 Education. *AIED 2026*. arXiv:2608.11259.
- Oreopoulos và Low (2026). One Click Away: AI Tutoring with Khanmigo in a Two-Year School Experiment. NBER Working Paper w35620.
- Corbett, A. T., Anderson, J. R. (1995). Knowledge tracing: Modeling the acquisition of procedural knowledge. *User Modeling and User-Adapted Interaction*.
- Wiggins, G., McTighe, J. (2005). *Understanding by Design*.
