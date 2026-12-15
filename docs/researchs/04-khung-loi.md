# Khung phần lõi của Masterly

Bản nháp, chưa chốt. Vấn đề và mục tiêu ở tệp 01; tài liệu tham khảo ở tệp 02.

## 1. Tóm tắt

Hiện nay gia sư LLM quyết gần hết: tự dựng dàn ý, tự chọn dạy gì, tự ra câu hỏi và tự chấm. Tài liệu của người học ít được dùng khi học, và mức nắm vững không phân biệt tự làm hay nhờ gợi ý.

Thiết kế mới giữ vòng học hiện có và đổi ba điều:

- Dàn ý, lời giảng và câu hỏi đều lấy từ tài liệu, có trang nguồn để kiểm lại.
- Dạy, hỏi và theo dõi theo từng khái niệm. Gia sư lo cách giảng và câu hỏi; hệ thống giữ luật cho qua.
- Nắm vững tính từ câu người học tự làm đúng; chưa qua thì học đến khi qua.

Trong tài liệu này, "hệ thống" là phần chương trình làm theo các bước định sẵn, không dùng LLM.

## 2. Tổng quan

![Hình 1](images/khung-loi.png)

*Hình 1. Ba giai đoạn của lõi. Mũi tên nét đứt là các vòng quay lại.*

Nguồn là tài liệu người học chọn. Không có tài liệu thì gia sư tìm trên web, LLM chọn lọc rồi lưu các trang phù hợp làm tài liệu.

1. **Lập lộ trình:** dựng dàn ý từ tài liệu; hệ thống kiểm; người học duyệt.
2. **Học và kiểm tra nắm vững:** trong mỗi phần, gia sư giảng từng khái niệm rồi hỏi ngay; hệ thống đếm câu đúng để cho qua. Cuối phần có câu hỏi theo mục tiêu; mọi khái niệm đều đạt thì phần được tính là nắm vững và sang phần sau.
3. **Ôn:** buổi riêng, không bắt buộc, hỏi lại phần đã nắm vững theo lịch; sai khái niệm nào thì luyện lại khái niệm đó.

Chỗ dàn ý không vừa với người học được xử lý ngay trong lúc học: hổng kiến thức nền thì xem lại phần đã học có kiến thức đó hoặc được dạy bù, đã biết thì bỏ qua.

## 3. Lập lộ trình

### Vấn đề cần giải quyết

| Vấn đề | Câu hỏi | Giải ở |
|---|---|---|
| Đủ | Làm sao biết dàn ý không bỏ sót nội dung nào tài liệu có dạy? | Pha 2: lấy khái niệm theo từng mục. Pha 3: đối chiếu |
| Bám tài liệu | Làm sao để khái niệm là thứ tài liệu thật sự dạy, và mỗi phần chỉ ra được trang? | Pha 2: kiểm chứng trích dẫn. Pha 3: nguồn của từng phần |
| Đúng mục tiêu | Tài liệu có nội dung không liên quan tới điều người học muốn thì làm gì? | Pha 2: so từng mục với mục tiêu, lệch thì hỏi người học |
| Đúng thứ tự | Học cái gì trước, cái gì sau? | Pha 3: theo thứ tự tài liệu, rồi đối chiếu |
| Nhiều tài liệu | Các tài liệu trùng nhau hoặc không liên quan nhau thì ghép thế nào? | Pha 2: gộp khái niệm trùng. Pha 3: ghép chung hoặc tách thành phần riêng |
| Không có tài liệu | Lấy nguồn từ đâu để vẫn có căn cứ? | Pha 1: tìm web, chọn lọc và lưu nguyên văn |
| Hợp người học | Người học đã biết trước một số nội dung, hoặc không đồng ý với dàn ý thì sao? | Pha 1: người học nhập điều đã biết. Pha 3: duyệt, yêu cầu sửa, bỏ qua phần đã biết |

### Hướng làm

Lấy danh sách khái niệm từ tài liệu, rồi dùng danh sách đó để dựng và đối chiếu dàn ý. Nhờ vậy biết được dàn ý thiếu gì, và mỗi phần chỉ ra được trang tài liệu.

![Hình 2](images/lap-lo-trinh.png)

*Hình 2. Ba pha của bước lập lộ trình. Mũi tên nét đứt là các vòng quay lại.*

### Cách làm

**Pha 1: Chuẩn bị nguồn và xử lý tài liệu**

1. **Người học nhập** một lần khi tạo lộ trình: mục tiêu học, đã biết gì, tài liệu nếu có. Mục tiêu dùng để chọn nội dung. Điều đã biết dùng để gợi ý phần bỏ qua được lúc duyệt, không dùng để cắt dàn ý.
2. **Lấy nguồn.** Dùng tài liệu người học đưa vào. Không có thì gia sư tìm web theo mục tiêu, LLM chọn lọc các trang đúng chủ đề và đáng tin, rồi lưu nguyên văn làm tài liệu.
3. **Xử lý tài liệu** ở nền: lấy chữ, cắt đoạn (chunking), embedding, lưu vào kho tài liệu để tìm đúng đoạn khi dựng dàn ý và khi dạy.

**Pha 2: Lấy và chọn khái niệm**

1. **Tách các khái niệm.** LLM đọc từng mục và ghi ra các khái niệm mục đó có dạy, kèm mục, trang và một trích dẫn nguyên văn. Khái niệm ở đây là một đơn vị kiến thức nhỏ, hỏi riêng được: một định nghĩa, một công thức, một quy tắc hoặc một cách làm. Mục là đề mục của tài liệu; tài liệu không có đề mục thì là cụm trang liền nhau. Hệ thống kiểm chứng trích dẫn với tài liệu, sai thì báo LLM sửa một lần, vẫn sai thì bỏ khái niệm.
2. **Chọn các khái niệm.** LLM so từng mục với mục tiêu. Mục hợp thì đưa vào hết, mục lệch thì hỏi người học. Các khái niệm trùng nhau giữa những tài liệu được gộp lại, giữ mọi nguồn.

**Pha 3: Dựng và kiểm dàn ý**

1. **Gia sư dựng dàn ý** từ các khái niệm đã chọn. Dàn ý gồm các phần học lần lượt. Mỗi phần có:
   - mục tiêu: học xong làm được gì;
   - khái niệm: các đơn vị kiến thức sẽ dạy, mỗi khái niệm kèm số câu cần làm đúng để qua;
   - nguồn: tài liệu và số trang.

   Thứ tự các phần theo tài liệu. Tài liệu trùng nội dung thì ghép vào cùng các phần, không liên quan nhau thì tách thành các phần riêng. Nguồn không có thứ tự dạy sẵn, như trang web, thì gia sư tự xếp.

   Số câu cần đúng do gia sư đặt theo từng khái niệm, ít nhất hai câu: định nghĩa thì ít, cách làm có nhiều dạng bài thì nhiều hơn. Số này đặt sẵn từ lúc dựng dàn ý, gia sư không tự hạ xuống lúc đang học.
2. **Đối chiếu.** Hệ thống kiểm dàn ý: đủ khái niệm đã chọn, đúng thứ tự trong tài liệu, phần nào cũng có nguồn. Có lỗi thì nêu đúng tên để gia sư sửa, rồi kiểm lại.
3. **Duyệt.** Người học xem nguồn từng phần, đồng ý hoặc yêu cầu sửa, bỏ qua phần đã biết. Gia sư sửa xong thì dàn ý qua lại bước đối chiếu; những gì người học cố ý bỏ hay đổi không tính là lỗi.

## 4. Học và kiểm tra nắm vững

### Vấn đề cần giải quyết

| Khâu | Vấn đề | Câu hỏi | Giải ở |
|---|---|---|---|
| Dạy | Đúng tài liệu | Làm sao để nội dung giảng lấy từ nguồn của phần, không phải gia sư tự nghĩ ra? | Pha 1: hệ thống đưa sẵn trang nguồn, lời giảng ghi số trang |
| Dạy | Đủ | Làm sao biết đã dạy hết các khái niệm của phần? | Pha 1: đi lần lượt từng khái niệm. Pha 3: khái niệm nào chưa qua thì phần chưa xong |
| Dạy | Dễ hiểu | Người học chưa hiểu thì làm gì? | Pha 1: giảng từng khái niệm, hỏi lại thì giảng cách khác |
| Hỏi | Câu hỏi đúng | Làm sao để câu hỏi và đáp án không sai so với tài liệu? | Pha 2: soạn từ trang nguồn, kiểm chứng trích dẫn, xem lại đáp án khi người học trả lời sai |
| Hỏi | Hỏi đủ | Làm sao để câu hỏi phủ hết các khái niệm, không hỏi mãi một ý? | Pha 2: mỗi câu ghi rõ kiểm khái niệm nào. Pha 3: đếm riêng từng khái niệm |
| Hỏi | Đúng mức | Làm sao để câu hỏi đo đúng điều mục tiêu đòi hỏi? | Pha 2: gia sư chọn kiểu câu theo khái niệm và mục tiêu. Pha 3: câu hỏi cuối phần |
| Chấm và kết luận | Chấm đúng | Làm sao để trả lời đúng thì được tính đúng, nhất là khi viết bằng lời của mình? | Pha 2: LLM chấm theo từng ý cần có |
| Chấm và kết luận | Nắm vững | Cần bằng chứng gì thì mới cho sang phần sau? | Pha 3: tự làm đúng đủ số câu cần của từng khái niệm, rồi đạt ở câu hỏi cuối phần |
| Khi sai | Sửa chỗ sai | Làm sao biết sai ở khái niệm nào, dạy lại và hỏi lại ra sao? | Pha 3: luyện lại đúng khái niệm bị sai, càng sai nhiều gia sư giúp càng nhiều |

### Hướng làm

Dạy và kiểm tra theo từng khái niệm của phần: giảng một khái niệm rồi hỏi ngay, qua rồi mới sang khái niệm kế tiếp. Hệ thống theo dõi riêng từng khái niệm, nhờ vậy biết khái niệm nào chưa được hỏi, sai ở đâu và khi nào đủ để kết luận nắm vững. Gia sư lo cách giảng và câu hỏi; hệ thống giữ luật cho qua.

![Hình 3](images/hoc-va-kiem-tra.png)

*Hình 3. Ba pha của bước học và kiểm tra nắm vững một phần. Mũi tên nét đứt là các vòng quay lại.*

### Cách làm

**Pha 1: Dạy từng khái niệm**

1. **Lấy trang nguồn.** Hệ thống lấy khái niệm kế tiếp của phần theo thứ tự, tìm các trang nguồn của nó trong kho tài liệu, rồi đưa cho gia sư cùng mục tiêu của phần. Vài khái niệm nhỏ liền nhau có thể dạy chung một lượt.
2. **Gia sư giảng kiến thức** theo các trang nguồn và ghi số trang để người học mở xem. Cách giảng và ví dụ do gia sư chọn. Tài liệu quá sơ sài thì gia sư giải thích thêm và nói rõ nội dung nào không có trong tài liệu.
3. **Người học hỏi lại** lúc nào cũng được; chưa hiểu thì gia sư giảng cách khác.

**Pha 2: Hỏi và chấm**

1. **Gia sư soạn câu hỏi** từ trang nguồn, gồm câu hỏi, đáp án, các ý cần có và trích dẫn làm căn cứ. Mỗi câu ghi rõ kiểm khái niệm nào. Kiểu câu do gia sư chọn cho hợp với khái niệm và mục tiêu: giải thích, so sánh, nhớ lại, tính, hay làm một bài nhỏ. Trước khi đưa cho người học, hệ thống kiểm chứng trích dẫn có thật trong tài liệu, câu hỏi có đủ các thành phần trên, và đáp án của câu trắc nghiệm nằm trong các lựa chọn. Sai thì nêu chỗ sai để gia sư soạn lại.
2. **Chấm.** Câu trắc nghiệm và đáp số do hệ thống so với đáp án. Câu tự luận, gồm viết bằng lời hoặc làm bài có trình bày các bước, do một lượt LLM riêng chấm từng ý, có hay thiếu, kèm chỗ người học đã viết; hệ thống từ đó kết luận đúng, thiếu ý hay sai. Người học xem được ý nào bị tính thiếu và yêu cầu chấm lại.
3. **Câu hỏi có lỗi.** Khi người học trả lời sai, gia sư xem lại đáp án với trang nguồn trước khi nhận xét. Người học cũng báo được câu sai. Câu có lỗi thì hủy, coi như chưa hỏi.

**Pha 3: Cho qua và kết luận**

1. **Cho qua một khái niệm.** Làm đúng đủ số câu cần của khái niệm đó thì qua, chưa đủ thì hỏi câu mới. Các câu phải khác nhau, mỗi khái niệm đếm riêng:
   - Đúng và tự làm: được thêm một câu.
   - Đúng nhưng thiếu ý: giữ nguyên, nói rõ ý còn thiếu rồi hỏi câu khác.
   - Sai: phải làm đúng thêm một câu nữa; những câu đã đúng vẫn được tính.
   - Làm đúng nhờ gợi ý, hoặc bỏ qua câu hỏi: không tính, hỏi câu khác.
2. **Khi sai.** Người học luyện tiếp khái niệm đó đến khi qua. Càng sai nhiều ở cùng một khái niệm thì gia sư giúp càng nhiều, và sau mỗi lần giúp lại hỏi một câu mới:
   - Sai lần thứ nhất: chỉ chỗ sai và gợi ý, chưa hiện đáp án để người học tự sửa. Sửa xong mới hiện đáp án.
   - Sai lần thứ hai: giảng lại khái niệm theo cách khác, nhắc lại kiến thức đã học trước đó nếu cần.
   - Sai từ lần thứ ba: đưa lời giải từng bước.
3. **Câu hỏi cuối phần.** Mọi khái niệm đã qua thì làm một bài tổng hợp theo mục tiêu của phần, gồm nhiều câu. Gia sư quyết số câu và dạng câu (trắc nghiệm, đáp số, bài tính, tình huống, tự luận) sao cho phủ hết kiến thức của phần: khái niệm nhiều nội dung thì nhiều câu. Hệ thống kiểm khái niệm nào cũng có câu hỏi rồi mới đưa cho người học. Các câu được soạn và chấm như ở pha 2, mỗi câu ghi kết quả cho khái niệm mà nó kiểm.
   - Sai khái niệm nào thì luyện lại khái niệm đó như khi sai ở bước 2, bắt đầu từ gợi ý, không giảng lại từ đầu. Làm đúng thêm đủ số câu còn thiếu thì làm câu cuối phần mới cho khái niệm đó, không phải làm lại cả bài.
   - Đúng nhưng thiếu ý thì gia sư giảng thêm ý còn thiếu, rồi cho một câu cuối phần khác về khái niệm đó.
4. **Nắm vững.** Mọi khái niệm đều đạt ở câu hỏi cuối phần thì phần được tính là nắm vững và được hẹn lịch ôn (mục 5).
5. **Để sau.** Hệ thống không tự cho đi tiếp khi chưa đạt. Người học muốn học phần khác thì tự chọn để phần này lại sau; phần đó chưa tính là nắm vững và vẫn nằm trong lộ trình.

## 5. Ôn

### Vấn đề cần giải quyết

| Vấn đề | Câu hỏi | Giải ở |
|---|---|---|
| Ôn và học mới | Đang học thì có bị chen bài ôn vào không, và có bắt buộc ôn không? | Bước 2: buổi ôn riêng, mời ôn chứ không bắt buộc |
| Ôn khi nào | Lúc nào nên ôn lại một phần, không quá sớm và không quá muộn? | Bước 1: ngày 1, 3, 7, 14 sau khi nắm vững |
| Ôn bằng gì | Hỏi thế nào để biết còn nhớ không và quên khái niệm nào? | Bước 3: hỏi và chấm như mục 4, đủ các khái niệm |
| Ôn sai | Quên một vài khái niệm thì phải làm lại những gì? | Bước 4: chỉ luyện lại khái niệm bị sai, lịch lùi một mốc |

### Hướng làm

Ôn là hỏi và chấm lại một phần đã nắm vững, dùng lại cách hỏi, cách chấm, luật cho qua và cách xử lý khi sai của mục 4. Ôn chỉ khác lúc học ở hai chỗ: không giảng trước khi hỏi, và xong thì hẹn lần ôn sau.

![Hình 4](images/on.png)

*Hình 4. Lịch ôn theo đường cong lãng quên và các bước của một lần ôn. Đường cong chỉ để minh họa, không phải số đo.*

### Cách làm

1. **Lịch ôn.** Học xong thì quên nhanh lúc đầu rồi chậm dần; mỗi lần ôn giúp nhớ lại và lần sau quên chậm hơn. Vì vậy lịch ôn dày lúc đầu rồi thưa dần: ngày 1, 3, 7 và 14, tính từ lúc phần được nắm vững. Mỗi phần có lịch riêng. Ôn trễ thì các mốc sau dời theo; qua mốc 14 thì không hẹn nữa.
2. **Đến ngày ôn.** Hệ thống mời ôn khi người học bắt đầu học hoặc vừa xong một phần, không chen vào lúc đang học dở. Ôn là một buổi riêng gồm một hai phần, phần quá hạn lâu nhất trước. Người học bỏ qua hoặc tắt nhắc được; muốn ôn trước hạn, như khi sắp thi, thì bắt đầu lúc nào cũng được.
3. **Hỏi và chấm** như pha 2 của mục 4, nhưng không giảng trước, để biết người học còn nhớ không. Câu hỏi khác với các câu đã hỏi, kiểu câu do gia sư chọn, và mọi khái niệm của phần đều được hỏi. Mỗi khái niệm xét theo luật cho qua ở pha 3 của mục 4:
   - Tự làm đúng đủ số câu cần, chưa sai câu nào: còn nhớ.
   - Đúng nhưng thiếu ý: giữ nguyên, nói rõ ý còn thiếu rồi hỏi câu khác.
   - Sai, hoặc người học nói không nhớ: đã quên.
4. **Kết quả.**
   - Nhớ hết: phần vẫn nắm vững, lịch tiến một mốc.
   - Quên khái niệm nào: phần tạm chưa tính là nắm vững. Người học luyện lại khái niệm đó ngay trong buổi, như khi sai ở pha 3 của mục 4; nói không nhớ thì được giảng lại ngay. Làm đúng đủ số câu còn thiếu thì phần nắm vững trở lại và lịch lùi một mốc, để được ôn sớm hơn: quên ở mốc 14 thì hẹn lại mốc 7, quên ở mốc 1 thì ôn lại mốc 1.

Ôn không phải điều kiện để học xong: lộ trình hoàn thành khi mọi phần đã nắm vững.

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

Học và kiểm tra nắm vững:

| Bài | Liên quan tới |
|---|---|
| Corbett và Anderson (1995). [Knowledge Tracing: Modeling the Acquisition of Procedural Knowledge](http://act-r.psy.cmu.edu/wordpress/wp-content/uploads/2012/12/893CorbettAnderson1995.pdf) | Theo dõi riêng từng đơn vị kiến thức, yếu ở đâu luyện thêm ở đó |
| Koedinger, Corbett và Perfetti (2012). [The Knowledge-Learning-Instruction Framework](https://doi.org/10.1111/j.1551-6709.2012.01245.x) | Đơn vị kiến thức, cần nhiều câu hỏi mới biết đã nắm |
| VanLehn và cộng sự (2007). [When Are Tutorial Dialogues More Effective Than Reading?](https://itgs.ict.usc.edu/papers/06CS_KVL_AG.pdf) (AutoTutor) | Danh sách ý cần có, thiếu ý nào gợi ý đó |
| Math Academy. [How It Works](https://mathacademy.com/how-it-works) | Giảng từng bước nhỏ rồi hỏi ngay, đúng hai câu liên tiếp thì sang bước sau |
| Noorbakhsh và cộng sự (2025). [Savaal: Scalable Concept-Driven Question Generation to Enhance Human Learning](https://arxiv.org/abs/2502.12477) | Soạn câu hỏi theo từng khái niệm |
| Morris và cộng sự (2024). [Automatic Question Generation and Constructed Response Scoring in Intelligent Texts](https://ceur-ws.org/Vol-3840/L3MNGET24_paper2.pdf) | Soạn câu hỏi và đáp án từ đoạn tài liệu |
| Henkel và cộng sự (2024). [Can Large Language Models Make the Grade?](https://arxiv.org/abs/2405.02985) | LLM chấm câu trả lời ngắn |
| Asher, Cao và Carvalho (2026). [Turning Errors into Successes](https://arxiv.org/abs/2611.20061) | Gợi ý để người học tự sửa chỗ sai |

Ôn:

| Bài | Liên quan tới |
|---|---|
| Cepeda và cộng sự (2008). [Spacing Effects in Learning: A Temporal Ridgeline of Optimal Retention](https://doi.org/10.1111/j.1467-9280.2008.02209.x) | Nên ôn sau bao lâu, tùy cần nhớ đến bao giờ |
| Murre và Dros (2015). [Replication and Analysis of Ebbinghaus' Forgetting Curve](https://doi.org/10.1371/journal.pone.0120644) | Đường cong lãng quên |
| Latimier, Peyre và Ramus (2021). [A Meta-Analytic Review of the Benefit of Spacing out Retrieval Practice Episodes on Retention](https://doi.org/10.1007/s10648-020-09572-8) | Ôn giãn cách bằng cách tự trả lời |
| Xiong (2017). [Theory and Practice: Improving Retention Performance through Student Modeling and System Building](https://digital.wpi.edu/show/p5547r502) (ARRS) | Kiểm tra lại sau khi nắm vững, sai thì học lại |
| Khan Academy. [Mastery Challenges](https://support.khanacademy.org/hc/en-us/articles/360037127892) | Buổi ôn riêng, ngắn, có kết quả từng kỹ năng |
