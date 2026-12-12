# Khung phần lõi của Masterly

Bản nháp, chưa chốt. Vấn đề và mục tiêu ở tệp 01; tài liệu tham khảo ở tệp 02.

## 1. Tóm tắt

Hiện nay gia sư LLM quyết gần hết: tự dựng dàn ý, tự chọn dạy gì, tự ra câu hỏi và tự chấm. Tài liệu của người học ít được dùng khi học, và mức nắm vững không phân biệt tự làm hay nhờ gợi ý.

Thiết kế mới giữ vòng học hiện có và đổi ba điều:

- Dàn ý, câu hỏi và đáp án được chuẩn bị trước từ tài liệu, và được kiểm trước khi dùng.
- Hệ thống giữ các quyết định quan trọng: hỏi câu nào, chấm, mức nắm, khi nào sang điểm. Gia sư lo phần nói.
- Nắm vững tính từ câu tự làm và phải được hỏi lại ở buổi sau.

Trong tài liệu này, "hệ thống" là phần chương trình làm theo các bước định sẵn, không dùng LLM.

## 2. Tổng quan

![Hình 1](images/khung-loi.png)

*Hình 1. Bốn giai đoạn của lõi. Mũi tên nét đứt là các vòng quay lại.*

Nguồn là tài liệu người học chọn. Không có tài liệu thì gia sư tìm trên web, LLM chọn lọc rồi lưu các trang phù hợp làm tài liệu.

1. **Lập lộ trình:** dựng dàn ý từ tài liệu; hệ thống kiểm; người học duyệt.
2. **Học từng điểm:** câu hỏi và đáp án được soạn sẵn ở nền; mỗi lượt hệ thống chọn việc, gia sư nói theo, không cầm đáp án.
3. **Kiểm tra nắm vững:** hệ thống chấm câu đóng, một bộ chấm riêng chấm câu mở; mức nắm tính từ câu tự làm. Đạt thì sang điểm sau.
4. **Ôn:** lịch ôn theo trí nhớ; ôn sai thì học lại.

Chỗ dàn ý không vừa với người học được xử lý ngay trong lúc học: hổng nền thì quay về điểm nền hoặc dạy bù, đã biết thì bỏ qua.

## 3. Lập lộ trình

### Hướng làm

Lấy danh sách khái niệm từ tài liệu, rồi dùng danh sách đó để dựng và đối chiếu dàn ý. Nhờ vậy biết được dàn ý thiếu gì, và mỗi điểm chỉ ra được trang tài liệu.

![Hình 2](images/lap-lo-trinh.png)

*Hình 2. Ba pha của bước lập lộ trình. Mũi tên nét đứt là các vòng quay lại.*

### Cách làm

**Pha 1: Chuẩn bị nguồn và xử lý tài liệu**

1. **Hỏi người học** một lần: muốn đạt gì, đã biết gì, muốn học thế nào.
2. **Lấy nguồn.** Dùng tài liệu người học đưa vào. Không có thì gia sư tìm web theo mục tiêu, LLM chọn lọc các trang đúng chủ đề và đáng tin, rồi lưu nguyên văn làm tài liệu.
3. **Xử lý tài liệu** ở nền: lấy chữ, cắt đoạn (chunking), embedding, lưu vào kho tài liệu để tìm đúng đoạn khi dựng dàn ý và khi dạy.

**Pha 2: Lấy và chọn khái niệm**

1. **Khái niệm của tài liệu.** LLM đọc từng mục và ghi ra các khái niệm mục đó có dạy, kèm trang và một câu trích nguyên văn. Mục là đề mục của tài liệu; tài liệu không có đề mục thì là cụm trang liền nhau. Hệ thống kiểm chứng câu trích với tài liệu, sai thì báo LLM sửa một lần, vẫn sai thì bỏ khái niệm.
2. **Khái niệm của lộ trình.** LLM so từng mục với mục tiêu. Mục hợp thì đưa vào hết, mục lệch thì hỏi người học. Các khái niệm trùng nhau giữa những tài liệu được gộp lại, giữ mọi nguồn.

**Pha 3: Dựng và kiểm dàn ý**

1. **Gia sư dựng dàn ý** từ các khái niệm đã chọn. Dàn ý chia thành các phần, mỗi phần gồm các điểm học lần lượt. Mỗi điểm có:
   - mục tiêu: học xong làm được gì;
   - khái niệm: các khái niệm sẽ dạy;
   - nguồn: tài liệu và số trang;
   - điểm nền: các điểm đứng trước mà điểm này dựa vào, để biết quay lại đâu khi bị hổng.

   Thứ tự các điểm theo tài liệu. Tài liệu trùng nội dung thì ghép vào cùng các điểm, không liên quan nhau thì tách thành phần riêng. Nguồn không có thứ tự dạy sẵn, như trang web, thì gia sư tự xếp.
2. **Đối chiếu.** Hệ thống kiểm dàn ý: đủ khái niệm đã chọn, đúng thứ tự trong tài liệu, điểm nền đứng trước, điểm nào cũng có nguồn. Có lỗi thì nêu đúng tên để gia sư sửa, rồi kiểm lại.
3. **Duyệt.** Người học xem nguồn từng điểm, đồng ý hoặc yêu cầu sửa, bỏ qua phần đã biết. Gia sư sửa xong thì dàn ý qua lại bước đối chiếu; những gì người học cố ý bỏ hay đổi không tính là lỗi.

## Tài liệu liên quan

Lập lộ trình:

| Bài | Liên quan tới |
|---|---|
| AlRabah và cộng sự (2026). [Instructor-Aligned Knowledge Graphs for Personalized Learning](https://arxiv.org/abs/2602.17111) (InstructKG) | Lấy khái niệm từ tài liệu môn học |
| Yang và cộng sự (2024). [Graphusion: Leveraging Large Language Models for Scientific Knowledge Graph Fusion and Construction in NLP Education](https://arxiv.org/abs/2407.10794) | Gộp khái niệm trùng |
| Liu và cộng sự (2026). [PersonaPath: Towards Knowledge-Centric Personalized Learning Path Planning](https://arxiv.org/abs/2609.18861) | So từng mục với mục tiêu |
| Wang và cộng sự (2016). [Using Prerequisites to Extract Concept Maps from Textbooks](https://clgiles.ist.psu.edu/pubs/CIKM2016-textbooks.pdf) | Giữ thứ tự của tài liệu |
| Tamboli và cộng sự (2026). [Curriculum Brain: Constructing Curriculum Knowledge Graphs as a Substrate for Cognitive Diagnosis](https://arxiv.org/abs/2610.05860) | Đối chiếu, nêu tên cái thiếu để sửa |
| Shao và cộng sự (2024). [Assisting in Writing Wikipedia-like Articles From Scratch with Large Language Models](https://arxiv.org/abs/2402.14207) (STORM) | Tìm web khi không có tài liệu |
