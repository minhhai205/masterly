# Thiết kế phần lõi

Cập nhật 17/12/2026. Vấn đề và mục tiêu ở tệp 01, tài liệu tham khảo ở tệp 02, nơi lưu dữ liệu ở `docs/design/co-so-du-lieu-v2.md`.

Trong tài liệu này, "hệ thống" là phần chương trình làm theo luật, không dùng LLM. Giá trị ghi "tạm" là tự đặt, phải chỉnh sau khi thử.

## 1. Tổng quan

Phần lõi theo vòng học của Bayesian Knowledge Tracing (BKT, Corbett và Anderson 1995): đọc nội dung, làm bài, cập nhật xác suất đã nắm từng đơn vị kiến thức, đạt ngưỡng mới đi tiếp. Vòng học gốc thiếu ba thứ mà bài toán này cần:

| Vòng học gốc | Bài toán ở đây | Bổ sung theo |
|---|---|---|
| Danh sách đơn vị kiến thức do chuyên gia soạn | Chỉ có tài liệu của người học | InstructKG |
| Chỉ nhận câu trả lời đúng hoặc sai | Có câu người học tự viết | CoLearn |
| Không tính việc quên | Cần nhớ lâu | FSRS-6 |

Ba giai đoạn:

| Giai đoạn | Vào | Ra |
|---|---|---|
| Lập lộ trình | Tài liệu, mục tiêu, điều đã biết | Đồ thị khái niệm, lộ trình đã duyệt |
| Học và kiểm tra | Một phần của lộ trình | Các khái niệm tạm đạt |
| Ôn | Các khái niệm đến hạn | Khái niệm nắm vững, ngày ôn sau |

![Ba giai đoạn của phần lõi](images/tong-quan.png)

*Hình 1: ba giai đoạn của phần lõi.*

Đơn vị nhỏ nhất là khái niệm: một định nghĩa, công thức, quy tắc hoặc cách làm, hỏi riêng được. Lộ trình gồm các phần, mỗi phần gồm các khái niệm.

### Hồ sơ của một khái niệm

| Trường | Nghĩa | Giai đoạn ghi |
|---|---|---|
| Nguồn | Tài liệu, mục, trang, câu trích | Lập lộ trình |
| Cần biết trước | Các khái niệm phải biết trước | Lập lộ trình |
| P | Xác suất đã nắm, 0–1 | Học, ôn |
| S, D | Độ bền (ngày) và độ khó (1–10) của trí nhớ | Ôn |
| Các câu đã trả lời | Kết quả, có gợi ý hay không, hiểu sai rút ra | Học, ôn |
| Trạng thái | Bảng dưới | Học, ôn |

| Trạng thái | Khi nào |
|---|---|
| Chưa học | Chưa có câu trả lời nào |
| Đang học | Đã học, chưa đạt |
| Tạm đạt | Đạt luật ở mục 3.4 |
| Nắm vững | Nhớ được ở một lần ôn cách ít nhất một ngày |
| Cần học lại | Quên khi ôn |
| Để sau | Đã giúp nhiều lần chưa đạt, hoặc người học chọn |

### Ai làm gì

LLM tách khái niệm, nêu quan hệ, giảng, soạn câu hỏi, chấm từng câu tự luận. Hệ thống kiểm câu trích và cấu trúc, tính P, S, D, quyết định cho qua, chọn bước tiếp theo, hẹn ôn. LLM không tự kết luận người học đã nắm vững.

## 2. Lập lộ trình

![Lập lộ trình](images/lap-lo-trinh.png)

*Hình 2: tách khái niệm, ghép cặp, dựng đồ thị, dựng lộ trình. Mũi tên trong đồ thị đi từ khái niệm học trước sang khái niệm học sau.*

### 2.1. Nguồn

Người học nhập một lần: mục tiêu, điều đã biết, tài liệu nếu có. Mọi tài liệu đều vào kho tài liệu.

Không có tài liệu thì hệ thống tìm web: LLM nháp các mục cần tìm từ mục tiêu; tìm đề cương của môn, rồi tìm trang dạy cho từng mục; bỏ trang lỗi, quá ngắn, trùng; LLM giữ trang đúng chủ đề, có dạy thật, đáng tin. Trang được lưu nguyên văn kèm địa chỉ, LLM không viết lại.

### 2.2. Tách khái niệm

Chạy nền một lần cho mỗi tài liệu, không phụ thuộc mục tiêu, nên lộ trình khác dùng lại được.

1. Chia tài liệu thành mục theo đề mục; không có đề mục thì theo cụm trang liền nhau. Trong mỗi mục, chữ được cắt thành đoạn và tính embedding để tìm kiếm.
2. Mỗi mục một lượt LLM (mục quá dài thì đọc nhiều khúc), rồi một lượt hỏi "còn sót gì". Kết quả:

```json
[{"name": "…", "role": "definition | example | assumption", "quote": "câu chép nguyên văn"}]
```

| role | Nghĩa |
|---|---|
| definition | Mục này giải thích, dạy khái niệm đó |
| example | Mục này minh họa khái niệm đó |
| assumption | Mục này dùng khái niệm đó như điều đã biết |

3. Hệ thống tìm `quote` trong chữ của mục, bỏ qua khác biệt khoảng trắng, xuống dòng, gạch nối. Thấy thì lấy số trang từ vị trí tìm được. Không thấy thì gửi lại LLM một lần, vẫn không thấy thì bỏ và ghi nhật ký.
4. Mục gọi LLM bị lỗi thì đánh dấu chưa xong để thử lại, không coi là mục không có khái niệm.

### 2.3. Chọn và gộp cho lộ trình

1. Chọn mục: LLM so từng mục với mục tiêu. Mục hợp thì lấy mọi khái niệm có vai trò `definition`. Mục lệch thì gom vào một câu hỏi, người học quyết. Không chắc thì coi là hợp.
2. Gộp trùng: embedding tìm các cặp tên gần nghĩa, LLM xác nhận nhóm cùng nghĩa. Giữ mọi nguồn. Hệ thống kiểm mọi khái niệm đầu vào nằm trong đúng một nhóm.

Một khái niệm chỉ được biến mất khi có lý do ghi lại: câu trích không có thật, mục bị loại, người học bỏ.

### 2.4. Tìm quan hệ cần biết trước

Đồ thị `G = (V, E)`: `V` là các khái niệm đã gộp, cạnh `(A, B)` nghĩa là muốn học A phải biết B trước. Hình 2 vẽ cạnh này thành mũi tên từ B sang A, theo chiều học.

1. Cặp cần xét lấy từ hai nguồn: hai khái niệm cùng xuất hiện trong một mục; hai khái niệm ở hai mục khác nhau có đoạn gần nghĩa theo embedding. Cặp không thuộc nguồn nào thì không xét.
2. LLM xét các cặp theo lô, được xem đoạn chứa hai khái niệm, vai trò và thứ tự xuất hiện, trả về:

```json
[{"concept": "A", "requires": "B", "quote": "câu chép nguyên văn"}]
```

Không có căn cứ trong đoạn thì không trả về. Mỗi khái niệm giữ tối đa 3 quan hệ (tạm).

3. Hệ thống kiểm câu trích, bỏ cạnh tạo thành vòng lặp, đánh dấu cạnh trái thứ tự tài liệu là nghi vấn và không dùng.

Khác InstructKG: họ gom cụm đoạn bằng UMAP và HDBSCAN rồi gọi LLM cho từng cặp (3.373 cặp, 48 phút với một môn). Ở đây dùng embedding đã có để tìm đoạn gần nghĩa và xét theo lô; họ có thêm quan hệ "là một phần của", ở đây không dùng.

Quan hệ chỉ dùng ở hai chỗ: tìm kiến thức hổng khi người học bị kẹt (mục 3.5) và ưu tiên khái niệm cần cho phần sắp học khi ôn (mục 4.2). Quan hệ không quyết định thứ tự lộ trình.

### 2.5. Xếp lộ trình

| Nguồn | Thứ tự |
|---|---|
| Một tài liệu có trình tự | Giữ thứ tự tài liệu |
| Nhiều tài liệu trùng nội dung | Tài liệu đầy đủ nhất làm trục, phần mới chèn vào chỗ tương ứng |
| Nhiều tài liệu nối tiếp | Nối theo nội dung |
| Tài liệu không liên quan nhau | Mỗi tài liệu thành các phần riêng |
| Không có trình tự (trang web, ghi chép rời) | LLM đề xuất thứ tự các mục kèm lý do; hiện rõ là thứ tự do AI đề xuất |

LLM gom khái niệm thành các phần. Mỗi phần có tên, mục tiêu viết theo việc làm được, và danh sách khái niệm ghi bằng mã. Nguồn và trang do hệ thống suy ra từ khái niệm.

### 2.6. Kiểm

Hệ thống kiểm mỗi khi lộ trình được dựng hoặc sửa, đạt mới đưa người học xem:

- mọi khái niệm đã chọn đều nằm trong đúng một phần;
- thứ tự theo tài liệu, trừ chỗ người học đổi và phần không có trình tự sẵn;
- khái niệm nào cũng có nguồn.

Lỗi báo bằng tên cụ thể để LLM sửa, sửa xong kiểm lại từ đầu. Hết số lần sửa mà còn lỗi thì vẫn đưa ra và ghi rõ còn thiếu gì.

### 2.7. Duyệt

Người học xem từng phần kèm nguồn, đồng ý hoặc yêu cầu sửa. Phần họ cố ý bỏ, gộp, tách, đổi thứ tự thì lần kiểm sau không tính là lỗi.

Phần người học nói đã biết: hỏi mỗi khái niệm một câu. Đúng hết thì bỏ qua được phần đó; sai câu nào thì dừng và học phần đó.

### 2.8. Trường hợp đặc biệt

| Trường hợp | Xử lý |
|---|---|
| Tài liệu chưa xử lý xong | Báo tiến độ, xong mới dựng lộ trình |
| Một tài liệu xử lý lỗi | Nói rõ tài liệu nào, hỏi làm tiếp với phần còn lại hay chờ |
| Không có tài liệu, không tìm được web | Dựng từ kiến thức của LLM, ghi rõ không có nguồn; bỏ phép kiểm nguồn |
| Chưa cấu hình embedding | Vẫn tách được khái niệm; gộp trùng bằng LLM, quan hệ chỉ xét cặp cùng mục |
| Tài liệu bị xóa sau khi có lộ trình | Cảnh báo trước; lộ trình và tiến độ giữ nguyên, chỉ mất nguồn đó |
| Thêm tài liệu vào lộ trình đang học | Chỉ thêm khái niệm mới, không dựng lại phần đã học |

## 3. Học và kiểm tra

![Học và kiểm tra](images/hoc-va-kiem-tra.png)

*Hình 3: giảng, hỏi, chấm, cập nhật, chọn bước tiếp theo. Hình robot là phần LLM làm, hình chip là phần hệ thống làm; riêng câu trắc nghiệm và đáp án ngắn do hệ thống chấm.*

Học lần lượt từng khái niệm trong phần.

### 3.1. Giảng

Hệ thống lấy các đoạn nguồn của khái niệm (ưu tiên mục có vai trò `definition`) đưa cho LLM, kèm mục tiêu của phần và những hiểu sai đã ghi. LLM giảng ngắn, ghi số trang. Tài liệu sơ sài thì giải thích thêm và nói rõ phần nào không có trong tài liệu. Người học hỏi lại lúc nào cũng được.

### 3.2. Soạn và kiểm câu hỏi

```json
{"concept": "…", "type": "choice | short | open",
 "prompt": "…", "answer": "…",
 "options": [{"text": "…", "misconception": "hiểu sai mà lựa chọn này thể hiện"}],
 "ideas": ["ý cần có 1", "ý cần có 2"], "quote": "…", "page": 15}
```

- Trắc nghiệm: mỗi lựa chọn sai gắn với một hiểu sai. Người học chọn nó thì biết ngay sai gì mà không cần LLM.
- Câu mới khác các câu đã hỏi, và nhắm vào hiểu sai đã ghi nếu có.

Kiểm trước khi hỏi: hệ thống kiểm đủ trường, câu trích có thật, đáp án nằm trong các lựa chọn, không trùng câu cũ; không đạt thì soạn lại. Cách này không biết đáp án có đúng không, nên khi người học trả lời sai thì LLM đối chiếu lại đáp án với nguồn trước khi nhận xét, và người học báo được câu sai. Câu có lỗi thì hủy, không tính.

### 3.3. Chấm

- Trắc nghiệm, đáp án ngắn: hệ thống so với đáp án.
- Tự luận: một lượt LLM riêng chấm từng ý, trả về `có`, `thiếu`, `sai` hoặc `chưa chắc`, kèm đoạn người học đã viết, và hiểu sai rút ra.

Hệ thống kết luận: đủ ý là đúng; có ý đúng nhưng còn thiếu là thiếu ý; còn lại là sai. Ý chưa chắc thì hỏi lại cho rõ, chưa cập nhật gì. Người học xem được từng ý và yêu cầu chấm lại.

Môn lập trình chấm theo từng ý, không chấm đúng sai cả bài: người học hiếm khi đúng ngay lần nộp đầu, chấm đúng sai thì P sẽ luôn thấp.

### 3.4. Cập nhật mức nắm

Bắt đầu `P = 0,25` (tạm). Sau mỗi câu có kết quả `o`:

```
Q = P·a / (P·a + (1 − P)·b)      a = Pr(o | đã nắm),  b = Pr(o | chưa nắm)
P = Q + g·(1 − Q)·T              T = 0,10
g = 1 nếu đúng;  0,5 nếu thiếu ý (tạm);  0 nếu sai
```

Nhân với `g` lấy theo CoLearn, để câu sai không làm P tăng.

| a / b | Đúng | Thiếu ý | Sai |
|---|---|---|---|
| Trắc nghiệm 4 lựa chọn | 0,90 / 0,25 | | 0,10 / 0,75 |
| Đáp án ngắn | 0,90 / 0,10 | | 0,10 / 0,90 |
| Tự luận (tạm) | 0,705 / 0,185 | 0,187 / 0,296 | 0,109 / 0,519 |

Các số của tự luận phải đo lại bằng câu trả lời thật có người chấm. Câu làm đúng nhờ gợi ý thì không cập nhật; làm sai dù đã có gợi ý thì tính là sai. Gợi ý là mọi trợ giúp trước khi trả lời mà chưa đưa đáp án.

Tạm đạt khi `Q ≥ 0,95` và có ít nhất 2 câu tự làm đúng. Xét bằng Q, không bằng P, vì phần cộng thêm trong P chỉ là giả định người học tiến bộ.

Ví dụ, làm đúng hai câu đáp án ngắn: Q lần lượt là 0,75 và 0,97. Làm đúng hai câu trắc nghiệm thì 0,55 và 0,84, chưa đạt.

### 3.5. Chọn bước tiếp theo

Xét từ trên xuống:

| Điều kiện | Bước tiếp theo |
|---|---|
| Đạt luật ở mục 3.4 | Khái niệm kế tiếp |
| Đã giúp 3 lần (tạm) chưa đạt | Nói lời giải, để sau, không tính là đạt |
| Sai hai lần liên tiếp, có khái niệm cần biết trước | Hỏi thử khái niệm đó một câu; sai thì học bù khái niệm đó rồi quay lại |
| Sai hoặc thiếu ý | Giải thích đúng hiểu sai hoặc ý còn thiếu, hỏi câu mới nhắm vào chỗ đó |
| Nói không biết | Giảng lại khái niệm, hỏi câu mới |
| Đúng, chưa đạt | Câu mới, ưu tiên hiểu sai đã ghi mà chưa hỏi lại |

Một lần giúp là một lần giải thích, giảng lại hoặc học bù sau khi người học sai, thiếu ý hay nói không biết.

Học bù diễn ra trong cuộc trò chuyện, không thêm phần mới vào lộ trình. Học bù là giảng lại khái niệm nền, hỏi một câu, rồi quay lại khái niệm đang học.

### 3.6. Bài cuối phần

Mọi khái niệm của phần đều tạm đạt hoặc để sau thì làm bài cuối phần: nhiều câu, khái niệm tạm đạt nào cũng có ít nhất một câu. Kết quả cập nhật P như trên. Khái niệm nào trả lời chưa đúng thì luyện lại rồi làm câu cuối phần mới cho riêng nó. Mọi khái niệm trong bài đều đúng thì sang phần sau. Người học muốn học phần khác trước thì tự chọn để phần này lại sau.

Khái niệm để sau không chặn phần, hiện là còn nợ và người học mở lại được bất cứ lúc nào.

## 4. Ôn

![Ôn](images/on.png)

*Hình 4: chọn khái niệm, hỏi lại, đánh giá mức nhớ, hẹn lần sau. Ký hiệu như hình 3.*

### 4.1. Mô hình trí nhớ

Dùng FSRS-6 với 21 tham số mặc định, qua thư viện py-fsrs. Khả năng còn nhớ sau `t` ngày:

```
R(t, S) = (1 + F·t/S)^(−w20)     w20 = 0,1542,  F = 0,9^(−1/w20) − 1
```

Khi `t = S` thì `R = 0,9`. Khái niệm vừa tạm đạt được khởi tạo ở mức Good (S = 2,31 ngày); học chật vật, tức phải giảng lại hoặc cần trên 7 câu (tạm), thì ở mức Hard (S = 1,29 ngày).

Đã có FSRS-7 với 34 tham số, tính được cả khoảng cách trong ngày. Chọn bản 6 vì đơn giản hơn và ở đây chỉ ôn theo ngày.

### 4.2. Lập buổi ôn

1. Đến hạn theo ngày hẹn: lần ôn trước cộng S ngày, khi R còn khoảng 0,9.
2. Lấy tối đa 10 khái niệm (tạm): R thấp trước, ưu tiên cái mà phần sắp học cần biết trước.
3. Hỏi theo trình tự tài liệu.

Buổi ôn là buổi riêng, hệ thống mời lúc người học bắt đầu học hoặc vừa xong một phần; bỏ qua hoặc tắt nhắc được. Người học chọn "Ôn lại từ đầu" để ôn cả phần hoặc cả lộ trình theo thứ tự bất cứ lúc nào; kết quả vẫn cập nhật lịch.

### 4.3. Hỏi và cập nhật

Hỏi câu mới, không giảng trước, soạn và chấm như mục 3.

| Kết quả | Mức FSRS | Trạng thái |
|---|---|---|
| Tự làm đúng câu đầu | Good | Nắm vững |
| Thiếu ý hoặc sai câu đầu, tự làm đúng câu thứ hai | Hard | Nắm vững |
| Sai cả hai, nói không nhớ, hoặc cần gợi ý | Again | Cần học lại |

FSRS tính S, D mới; lần ôn sau cách S ngày. Không hẹn nữa khi S từ 60 ngày (tạm). Lúc ôn, trạng thái chỉ theo bảng trên, không xét ngưỡng ở mục 3.4. Các câu lúc ôn cũng cập nhật P.

Cần học lại thì mức nắm tính lại từ đầu (P = 0,25, không tính các câu cũ) và luyện ngay khái niệm đó như mục 3. Lịch ôn vẫn giữ S, D sau khi quên.

Lộ trình hoàn thành khi mọi phần đã qua bài cuối phần; ôn không phải điều kiện.

## 5. Căn cứ và giới hạn

| Phần thiết kế | Căn cứ | Giới hạn |
|---|---|---|
| Tách khái niệm, tìm quan hệ | InstructKG, 5 môn: người chấm thấy 65–98% khái niệm và 58–85% quan hệ đúng | Không đo việc học. Lỗi quan hệ: 49% thiếu căn cứ, 28% ngược chiều, 22% nhầm loại |
| Cặp xét gồm cả đoạn gần nghĩa | InstructKG: gom cụm cho khoảng nửa số cặp | Ở đây thay gom cụm bằng embedding, chưa thử |
| Lộ trình theo trình tự tài liệu | Chung và cộng sự 2026 giữ thứ tự chương, chỉ đổi độ khó bài luyện, điểm thi tăng 0,15 độ lệch chuẩn (770 học sinh) | Không so với lộ trình theo đồ thị |
| BKT, ngưỡng 0,95 | Corbett và Anderson 1995 | Tham số ở đây là mặc định, chưa ước lượng |
| LLM chấm rồi cập nhật BKT, đáp án nhiễu gắn hiểu sai | CoLearn | Người học giả; tác giả không khẳng định học tốt hơn; chấm kém nhất ở người yếu |
| Nhớ ở lần ôn sau mới là nắm vững | NUMI, hơn 6.000 học sinh: bắt đúng ba câu liền tự nó không làm tăng điểm sau một tuần | Cách kiểm lại sau một thời gian là gợi ý của tác giả, chưa được thử |
| FSRS | Thuật toán mã nguồn mở, đoán khả năng nhớ | Chưa thấy bằng chứng nhớ tốt hơn lịch cố định khi ôn ít lần; làm cho thẻ giống nhau, ở đây hỏi câu mới |

Chưa bài nào chứng minh cả tổ hợp này giúp học tốt hơn.

Nếu thử trên tài liệu thật mà quan hệ đúng dưới khoảng 70% (tạm) thì bỏ phần quan hệ; phần còn lại không đổi.

## 6. Đánh giá

| Câu hỏi | Cách đo |
|---|---|
| Khái niệm, quan hệ, thứ tự có đúng không | So với danh sách do người có chuyên môn lập độc lập trên cùng tài liệu, 2–3 môn khác loại |
| Câu hỏi dùng được không | Người có chuyên môn kiểm một mẫu |
| Chấm có đúng không | 100–200 câu trả lời tiếng Việt, hai người chấm; kết quả dùng để đặt lại bảng a, b của tự luận |
| Lời giảng có đúng tài liệu không | Tách thành từng nhận định, đếm số nhận định có trong nguồn |
| Tạm đạt, nắm vững có thật không | Bài tự làm không có AI sau 1 và 7 ngày |
| Có hơn cách đơn giản không | So với đếm đủ câu đúng và ôn cố định ngày 1, 3, 7, 14 |
