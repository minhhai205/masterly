# Thiết kế phần lõi

Cập nhật 27/12/2026. Vấn đề và mục tiêu ở tệp 01, tài liệu tham khảo ở tệp 02, nơi lưu dữ liệu ở `docs/design/co-so-du-lieu-v2.md`.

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

Đơn vị nhỏ nhất là khái niệm: một lượng kiến thức vừa một lần giảng, hỏi riêng được, bên trong có vài ý cần nắm. Lộ trình gồm các phần, mỗi phần gồm các khái niệm.

### Hồ sơ của một khái niệm

| Trường | Nghĩa | Giai đoạn ghi |
|---|---|---|
| Nguồn | Tài liệu, mục, trang, câu trích | Lập lộ trình |
| Cần biết trước | Các khái niệm phải biết trước | Lập lộ trình |
| Các ý cần nắm | Những ý phải trả lời đúng thì mới coi là nắm khái niệm, kèm câu trích | Lập lộ trình |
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

LLM tách khái niệm và các ý cần nắm, nêu quan hệ, chọn khái niệm hợp mục tiêu, chia phần, giảng, soạn câu hỏi, chấm từng câu tự luận. Hệ thống kiểm câu trích và quan hệ, thêm kiến thức nền, xếp thứ tự lộ trình, tính P, S, D, quyết định cho qua, chọn bước tiếp theo, hẹn ôn. LLM không tự kết luận người học đã nắm vững.

## 2. Lập lộ trình
```
 ý tưởng chính, cách làm là xử lí tài liệu tách khái niệm, lập đồ thị phụ thuộc, lập lộ trình đi theo tài liệu , ới khái niệm nào thì xem đồ thị khái niệm đó cần gì, thiếu cái nào thì đưa cái đó vào trước, topo sort 
```

Lộ trình đi theo thứ tự của tài liệu. Tới khái niệm nào, hệ thống xem đồ thị phụ thuộc: khái niệm đó cần gì mà lộ trình chưa có thì đưa vào trước.

![Lập lộ trình](images/lap-lo-trinh.png)

*Hình 2: ba giai đoạn lập lộ trình. Mũi tên trong đồ thị đi từ khái niệm học trước sang khái niệm học sau. B cần C mà tài liệu dạy C sau B, nên C được đưa lên trước B.*

| Giai đoạn | Vào | Ra | LLM | Hệ thống |
|---|---|---|---|---|
| 1. Tách khái niệm | Tài liệu | Tập khái niệm theo thứ tự tài liệu | Tách khái niệm, xác nhận trùng | Kiểm câu trích |
| 2. Lập đồ thị phụ thuộc | Tập khái niệm | Đồ thị `G = (V, E)` | Nêu quan hệ tiên quyết | Lọc quan hệ sai |
| 3. Lập lộ trình | Thứ tự tài liệu, đồ thị, mục tiêu | Các phần, mỗi phần gồm các khái niệm | Chọn theo mục tiêu, chia phần | Sắp xếp topo, kiểm |

### 2.1. Xử lý tài liệu và tách khái niệm

1. **Chia mục.** Chia tài liệu theo đề mục và đánh số mục. Không có tài liệu thì hệ thống tìm trang web dạy chủ đề đó và dùng như tài liệu.
2. **Tách khái niệm.** LLM đọc từng mục, trả về các khái niệm. Những gì phải giảng cùng nhau thì là các ý của một khái niệm, mỗi khái niệm 2–4 ý (tạm).

```json
[
  {
    "name": "Cây",
    "role": "definition | example",
    "quote": "câu chép nguyên văn",
    "ideas": [
      {
        "text": "ba kiểu duyệt cây",
        "quote": "câu chép nguyên văn"
      }
    ]
  }
]
```

`role` cho biết mục này dạy khái niệm đó (`definition`) hay chỉ minh họa (`example`). `ideas` là các ý cần nắm. Hệ thống tìm `quote` trong mục để lấy số trang; câu trích không có thật thì bỏ.

3. **Gộp khái niệm trùng** giữa các mục, các tài liệu: embedding tìm cặp gần nghĩa, LLM xác nhận. Giữ mọi nguồn.

### 2.2. Lập đồ thị phụ thuộc

`V` là các khái niệm, cạnh `(A, B)` nghĩa là A cần B, tức B là tiên quyết của A.

1. **Nêu quan hệ.** LLM nhận cả tập khái niệm trong một lượt, trả về các quan hệ trực tiếp:

```json
[
  {
    "concept": 2,
    "requires": 3,
    "reason": "thao tác trên cây viết bằng đệ quy"
  }
]
```

2. **Lọc quan hệ.** Hệ thống bỏ quan hệ không hợp lệ. Quan hệ ngược với thứ tự tài liệu thì kiểm lại bằng đoạn gốc, không có căn cứ thì bỏ. Các quan hệ tạo thành vòng thì bỏ quan hệ ngược với tài liệu trong vòng đó.

Đồ thị còn dùng để tìm kiến thức hổng khi người học bị kẹt (mục 3.5) và ưu tiên khi ôn (mục 4.2).

### 2.3. Lập lộ trình

1. **Chọn khái niệm.** LLM chọn khái niệm hợp mục tiêu, hệ thống theo đồ thị thêm các tiên quyết của chúng, trừ những gì người học đã biết. Khái niệm còn lại hỏi người học có muốn học không.
2. **Sắp xếp topo theo thứ tự tài liệu.** Đi lần lượt theo tài liệu. Tới mỗi khái niệm, tiên quyết nào chưa có trong lộ trình thì thêm trước (tiên quyết đó cũng được xét như vậy), rồi mới thêm khái niệm.

Ví dụ tài liệu dạy Danh sách liên kết (A), Cây (B), Đệ quy (C), Đồ thị (D); B cần A và C, D cần A:

| Đi tới | Tiên quyết còn thiếu | Lộ trình |
|---|---|---|
| A | | A |
| B | C | A, C, B |
| C | đã có | A, C, B |
| D | | A, C, B, D |

Tài liệu đã đúng thứ tự thì lộ trình giống tài liệu. Nhiều tài liệu thì tài liệu có nhiều khái niệm hợp mục tiêu nhất làm đường chính.

3. **Chia phần.** LLM cắt dãy đã xếp thành các phần, không đổi thứ tự. Hệ thống kiểm đủ khái niệm, đúng thứ tự, có nguồn.
4. **Duyệt.** Người học xem, sửa hoặc đồng ý. Khái niệm được đưa lên trước thì ghi lý do, ví dụ "Đệ quy học trước vì Cây cần". Phần đã biết thì trả lời mỗi khái niệm một câu, đúng hết thì bỏ qua.

### 2.4. Trường hợp đặc biệt

| Trường hợp | Xử lý |
|---|---|
| Tài liệu chưa xử lý xong hoặc bị lỗi | Báo rõ tài liệu nào, xong mới lập lộ trình hoặc hỏi làm tiếp với phần còn lại |
| Không có tài liệu, không tìm được web | Lập từ kiến thức của LLM, ghi rõ không có nguồn |
| Chưa cấu hình embedding | Không cho tải tài liệu lên, nhắc cấu hình trước |
| Tài liệu bị xóa sau khi có lộ trình | Cảnh báo trước; lộ trình và tiến độ giữ nguyên, chỉ mất nguồn đó |
| Thêm tài liệu vào lộ trình đang học | Chỉ thêm khái niệm mới, không lập lại phần đã học |

## 3. Học và kiểm tra

![Học và kiểm tra](images/hoc-va-kiem-tra.png)

*Hình 3: giảng, hỏi, chấm, cập nhật, chọn bước tiếp theo. Hình robot là phần LLM làm, hình chip là phần hệ thống làm; riêng câu trắc nghiệm và đáp án ngắn do hệ thống chấm.*

Học lần lượt từng khái niệm trong phần.

### 3.1. Giảng

Các ý cần nắm lập ở mục 2.1 giữ nguyên trong suốt lộ trình, dùng để giảng, soạn câu hỏi, chấm và xét đạt.

Hệ thống lấy các đoạn nguồn của khái niệm (ưu tiên mục có vai trò `definition`) đưa cho LLM, kèm mục tiêu của phần và những hiểu sai đã ghi. LLM giảng ngắn, ghi số trang. Tài liệu sơ sài thì giải thích thêm và nói rõ phần nào không có trong tài liệu. Người học hỏi lại lúc nào cũng được.

### 3.2. Soạn và kiểm câu hỏi

Hệ thống quyết định hỏi khái niệm nào, nhắm vào hiểu sai hay ý nào (mục 3.5). LLM soạn câu hỏi và chọn loại câu.

**Chọn loại câu** theo nội dung của ý cần hỏi, không theo thứ tự cố định:

| Loại | Dùng khi | Ví dụ |
|---|---|---|
| Đáp án ngắn | Có một đáp án rõ: thuật ngữ, công thức, kết quả tính | "Truy cập phần tử thứ i của mảng tốn bao nhiêu?" |
| Tự luận | Cần giải thích, so sánh, vận dụng, hoặc hỏi nhiều ý cùng lúc | "Vì sao chèn vào đầu mảng chậm hơn chèn vào đầu danh sách liên kết?" |
| Trắc nghiệm | Có những cách hiểu sai dễ nhầm, cần biết người học đang nhầm cái nào | "Cấu trúc nào lấy ra phần tử được thêm vào sau cùng?" |

Hai giới hạn:

- Vừa sai một câu trắc nghiệm thì câu sau là câu tự viết (đáp án ngắn hoặc tự luận), để không trả lời đúng nhờ loại trừ.
- Lúc ôn không dùng trắc nghiệm (mục 4.3).

Ví dụ, khái niệm có 3 ý: một câu tự luận hỏi 2 ý, một câu đáp án ngắn hỏi ý còn lại, một câu trắc nghiệm vào chỗ hay nhầm.

**Soạn câu hỏi.** Kết quả:

```json
{
  "concept": "…",
  "type": "choice | short | open",
  "ideas": [1, 3],
  "quote": "…",
  "page": 15,
  "prompt": "…",
  "explanation": "lời giải dựa trên đoạn nguồn",
  "answer": "…",
  "options": [
    {
      "text": "…",
      "misconception": "hiểu sai mà lựa chọn này thể hiện"
    }
  ]
}
```

- `ideas` là số thứ tự các ý được hỏi, trong danh sách ý cần nắm của khái niệm. Trắc nghiệm và đáp án ngắn hỏi một ý, tự luận hỏi được nhiều ý.
- LLM viết lời giải từ đoạn nguồn trước, rồi mới ghi đáp án, để giảm đáp án sai. Vẫn là một lượt gọi.
- Trắc nghiệm: mỗi lựa chọn sai gắn với một hiểu sai. Người học chọn nó thì biết ngay sai gì mà không cần LLM.
- Câu mới khác các câu đã hỏi, nhắm vào hiểu sai đã ghi nếu có, rồi tới ý chưa được trả lời đúng.

**Kiểm câu hỏi:**

- Trước khi hỏi, hệ thống kiểm đủ trường, câu trích có thật, đáp án nằm trong các lựa chọn, không trùng câu cũ; không đạt thì soạn lại.
- Cách kiểm này không biết đáp án có đúng không. Vì vậy khi người học trả lời sai thì LLM đối chiếu lại đáp án với nguồn trước khi nhận xét, và người học báo được câu sai.
- Câu có lỗi thì hủy, không tính.

### 3.3. Chấm

- Trắc nghiệm, đáp án ngắn: hệ thống so với đáp án.
- Tự luận: một lượt LLM riêng chấm từng ý, trả về `có`, `thiếu`, `sai` hoặc `chưa chắc`, kèm đoạn người học đã viết, và hiểu sai rút ra.

Hệ thống kết luận: đủ ý là đúng; có ý đúng, không có ý sai nhưng còn thiếu là thiếu ý; còn lại là sai. Ba kết luận này dùng để báo cho người học, chọn bước tiếp theo và đánh giá mức nhớ khi ôn. Mức nắm thì tính theo số ý đúng (mục 3.4). Ý chưa chắc thì hỏi lại cho rõ, chưa cập nhật gì. Người học xem được từng ý và yêu cầu chấm lại.

Môn lập trình chấm theo từng ý, không chấm đúng sai cả bài: người học hiếm khi đúng ngay lần nộp đầu, chấm đúng sai thì P sẽ luôn thấp.

### 3.4. Cập nhật mức nắm

`P` là xác suất người học đã nắm khái niệm, bắt đầu từ 0,10 và được tính lại sau mỗi câu trả lời.

**Công thức gốc (BKT)**

```
Q = P·a / (P·a + (1 − P)·b)
P = Q + (1 − Q)·T              T = 0,10
```

- **Dòng 1:** đoán lại mức nắm sau khi xem câu trả lời. `a`, `b` là khả năng người đã nắm và người chưa nắm trả lời như vậy.
- **Dòng 2:** cộng thêm phần học được nhờ làm câu đó.

| a / b | Đúng | Sai |
|---|---|---|
| Trắc nghiệm 4 lựa chọn | 0,90 / 0,25 | 0,10 / 0,75 |
| Đáp án ngắn, tự luận | 0,90 / 0,10 | 0,10 / 0,90 |

**Công thức dùng ở đây**, thêm `g` để tính được câu đúng một phần:

```
Q = g·Q(đúng) + (1 − g)·Q(sai)
P = Q + g·(1 − Q)·T
```

- Trắc nghiệm, đáp án ngắn: `g = 1` nếu đúng, `g = 0` nếu sai.
- Tự luận: `g = số ý đúng / số ý được hỏi`.

Nguồn của các con số:

| Số | Giá trị | Nguồn |
|---|---|---|
| Công thức, ngưỡng đạt | 0,95 | BKT, Corbett và Anderson 1995 |
| P ban đầu, T, lỡ tay, đoán trúng | 0,10 | Giá trị mặc định trong mã nguồn OATutor |
| Đoán trúng của trắc nghiệm | 0,25 | Một phần bốn lựa chọn |
| Trộn theo `g`, nhân T với `g` | | CoLearn; ở đây `g` đếm từ số ý đúng, không để LLM tự cho điểm |

Đây là giá trị ban đầu, chưa ước lượng từ người học. Hệ thống lưu từng câu trả lời để sau này ước lượng lại.

Mỗi câu chỉ tính lần trả lời đầu. Câu làm đúng nhờ gợi ý thì không cập nhật; làm sai dù đã có gợi ý thì tính là sai. Gợi ý là mọi trợ giúp trước khi trả lời mà chưa đưa đáp án.

Tạm đạt khi `Q ≥ 0,95` và mọi ý cần nắm của khái niệm đều đã được trả lời đúng trong những câu có tính. Xét bằng Q, không bằng P, vì phần cộng thêm trong P chỉ là giả định người học tiến bộ.

Ví dụ:

| Các câu trả lời | Q sau từng câu |
|---|---|
| Đáp án ngắn hoặc tự luận, đúng liên tiếp | 0,50 → 0,92 → 0,99, đủ ngưỡng ở câu 3 |
| Trắc nghiệm, đúng liên tiếp | 0,29 → 0,67 → 0,89 → 0,97, đủ ngưỡng ở câu 4 |
| Tự luận đúng 2/3 ý, rồi đúng đủ hai câu | 0,34 → 0,85 → 0,98, đủ ngưỡng ở câu 3 |
| Tự luận lần nào cũng chỉ đúng 2/3 ý | Dừng quanh 0,72, không đạt |

### 3.5. Chọn bước tiếp theo

Chấm xong một câu, hệ thống quyết định làm gì tiếp theo luật dưới đây. LLM không tự chọn bước, chỉ giảng và soạn câu hỏi theo quyết định đó.

Xét lần lượt từ trên xuống, gặp tình huống nào đúng trước thì làm theo:

| Tình huống | Làm gì tiếp |
|---|---|
| 1. Đã đạt luật ở mục 3.4 | Sang khái niệm kế tiếp |
| 2. Đã giúp 3 lần (tạm) mà chưa đạt | Nói lời giải, để khái niệm này lại sau, không tính là đạt. Nhờ vậy không hỏi mãi một chỗ |
| 3. Sai hai lần liên tiếp, và khái niệm này có khái niệm cần biết trước | Hỏi thử khái niệm nền một câu. Sai thì học bù khái niệm nền rồi quay lại; đúng thì xử lý như tình huống 4 |
| 4. Sai hoặc thiếu ý | Giải thích đúng hiểu sai hoặc ý còn thiếu, rồi hỏi câu mới nhắm vào chỗ đó |
| 5. Nói không biết | Giảng lại khái niệm, rồi hỏi câu mới |
| 6. Đúng nhưng chưa đạt | Hỏi câu mới, ưu tiên hiểu sai đã ghi mà chưa hỏi lại, rồi tới ý chưa được trả lời đúng |

Một lần giúp là một lần giải thích, giảng lại hoặc học bù sau khi người học sai, thiếu ý hay nói không biết.

Học bù là giảng lại khái niệm nền, hỏi một câu, rồi quay lại khái niệm đang học. Việc này diễn ra trong cuộc trò chuyện, không thêm phần mới vào lộ trình.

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
3. Hỏi theo thứ tự trong lộ trình.

Buổi ôn là buổi riêng, hệ thống mời lúc người học bắt đầu học hoặc vừa xong một phần; bỏ qua hoặc tắt nhắc được. Người học chọn "Ôn lại từ đầu" để ôn cả phần hoặc cả lộ trình theo thứ tự bất cứ lúc nào; kết quả vẫn cập nhật lịch.

### 4.3. Hỏi và cập nhật

Hỏi câu mới, không giảng trước, soạn và chấm như mục 3. Chỉ dùng đáp án ngắn hoặc tự luận, không dùng trắc nghiệm, vì người đã quên vẫn dễ đoán trúng.

| Kết quả | Mức FSRS | Trạng thái |
|---|---|---|
| Tự làm đúng câu đầu | Good | Nắm vững |
| Thiếu ý ở câu đầu, tự làm đúng câu thứ hai hỏi vào ý còn thiếu | Hard | Nắm vững |
| Sai câu đầu, vẫn chưa đúng ở câu thứ hai, nói không nhớ, hoặc cần gợi ý | Again | Cần học lại |

Giữa hai câu, hệ thống không giảng và không nói ý còn thiếu là gì. Đã được giảng lại rồi mới trả lời đúng thì không tính là còn nhớ.

FSRS tính S, D mới; lần ôn sau cách S ngày. Không hẹn nữa khi S từ 60 ngày (tạm). Lúc ôn, trạng thái chỉ theo bảng trên, không xét ngưỡng ở mục 3.4. Các câu lúc ôn cũng cập nhật P.

Cần học lại thì mức nắm tính lại từ đầu (P = 0,10, không tính các câu cũ) và luyện ngay khái niệm đó như mục 3. Lịch ôn vẫn giữ S, D sau khi quên.

Lộ trình hoàn thành khi mọi phần đã qua bài cuối phần; ôn không phải điều kiện.

## 5. Căn cứ và giới hạn

| Phần thiết kế | Căn cứ | Giới hạn |
|---|---|---|
| Tách khái niệm theo từng mục, kèm câu trích | InstructKG, 5 môn: người chấm thấy 65–98% khái niệm đúng | Không đo việc học, không đo khái niệm bị sót. Khái niệm của họ dài 1–5 từ; khái niệm to hơn, có ý bên trong là của thiết kế này, chưa thử |
| Hỏi quan hệ trên cả danh sách khái niệm | [Ferreira và Leal (2026)](https://doi.org/10.4230/OASIcs.ICPEC.2026.2): người chấm đồng ý trung bình 78% quan hệ | 6 người chấm, một môn lập trình; hệ thống của họ có giáo viên sửa đồ thị. InstructKG xét từng cặp đúng 58–85%; trong các lỗi, 49% thiếu căn cứ, 28% ngược chiều, 22% nhầm loại |
| Kiểm lại quan hệ ngược với tài liệu | InstructKG thử sửa chiều theo thứ tự bài giảng: một môn đúng hơn (0,62 lên 0,66), môn kia kém hơn (0,63 xuống 0,62), nên không bên nào luôn đúng | Cách kiểm bằng đoạn gốc là của thiết kế này, chưa thử |
| Đi ngược từ mục tiêu để thêm kiến thức nền | [RPKT (2025)](https://arxiv.org/abs/2508.11892) | Mới minh họa một ví dụ, không dùng tài liệu |
| Xếp theo tài liệu, sửa bằng đồ thị | Sắp xếp topo là thuật toán có sẵn; lấy thứ tự tài liệu làm thứ tự duyệt là của thiết kế này | Chưa thấy nghiên cứu nào so lộ trình theo đồ thị với lộ trình theo tài liệu |
| BKT, ngưỡng 0,95 | Corbett và Anderson 1995: 56% nhóm học theo BKT làm đúng từ 90% bài kiểm tra, nhóm chỉ làm bài bắt buộc là 24% | Nhóm BKT làm nhiều bài hơn. Tham số của họ ước lượng riêng cho từng quy tắc; dùng chung một bộ thì đoán kém hơn (r = 0,47 so với 0,85) |
| Giá trị ban đầu 0,10 | Mã nguồn OATutor | Giá trị đặt sẵn, chưa được kiểm chứng; số họ ước lượng từ dữ liệu khác xa 0,10 |
| Phải đúng đủ các ý mới đạt | Corbett và Anderson 1995 thấy quy tắc quá rộng thì người học được tính là nắm nhờ bài đơn giản | Cách đếm ý là của thiết kế này, chưa thử; danh sách ý do LLM lập |
| LLM chấm rồi cập nhật BKT, đáp án nhiễu gắn hiểu sai | CoLearn | Người học giả; tác giả không khẳng định học tốt hơn; chấm kém nhất ở người yếu |
| Nhớ ở lần ôn sau mới là nắm vững | NUMI, hơn 6.000 học sinh: bắt đúng ba câu liền tự nó không làm tăng điểm sau một tuần | Cách kiểm lại sau một thời gian là gợi ý của tác giả, chưa được thử |
| FSRS | Thuật toán mã nguồn mở, đoán khả năng nhớ | Chưa thấy bằng chứng nhớ tốt hơn lịch cố định khi ôn ít lần; làm cho thẻ giống nhau, ở đây hỏi câu mới |

Chưa bài nào chứng minh cả tổ hợp này giúp học tốt hơn.

Nếu thử trên tài liệu thật mà quan hệ đúng dưới khoảng 70% (tạm) thì bỏ phần quan hệ và chỉ xếp theo tài liệu; phần còn lại không đổi.

## 6. Đánh giá

| Câu hỏi | Cách đo |
|---|---|
| Khái niệm, quan hệ, thứ tự có đúng không | So với danh sách do người có chuyên môn lập độc lập trên cùng tài liệu, 2–3 môn khác loại |
| Đồ thị có làm lộ trình tốt hơn không | Cùng tài liệu và mục tiêu, so lộ trình chỉ theo tài liệu với lộ trình có đồ thị: đếm chỗ kiến thức nền bị thiếu hoặc đứng sau |
| Câu hỏi dùng được không | Người có chuyên môn kiểm một mẫu |
| Chấm có đúng không | 100–200 câu trả lời tiếng Việt, hai người chấm; kết quả cho biết tỉ lệ LLM chấm nhầm từng ý |
| Lời giảng có đúng tài liệu không | Tách thành từng nhận định, đếm số nhận định có trong nguồn |
| Tạm đạt, nắm vững có thật không | Bài tự làm không có AI sau 1 và 7 ngày |
| Có hơn cách đơn giản không | So với đếm đủ câu đúng và ôn cố định ngày 1, 3, 7, 14 |
