# F09 – Học một điểm kiến thức: ghi chú thiết kế

Ghi chú này viết trong lúc làm F09, làm nguyên liệu cho chương 3 (thiết kế). F09 học
từng điểm kiến thức trong dàn ý F08 dựng: gia sư dạy, hỏi, chấm, và chỉ chuyển điểm khi
người học đã nắm vững. Thiết kế các bảng nằm ở `docs/design/co-so-du-lieu.md`; lộ trình
và dàn ý ở `docs/design/F08-lap-lo-trinh.md`.

Liên quan đặc tả: UC1.2 – Học một điểm kiến thức.

## 1. Vị trí trong kiến trúc

```text
Web (Next.js)
   │  Nhãn chế độ ở đầu cuộc trò chuyện; nút học tiếp ở trang lộ trình
   │  Thẻ câu hỏi trong cuộc trò chuyện của lộ trình
   │  WebSocket /ws: start_turn kèm câu trả lời hoặc lời bỏ qua của thẻ
   ▼
Backend (FastAPI)
   ├─ Bộ chạy lượt: chấm câu trả lời từ thẻ (hoặc bỏ thẻ) trước khi gia sư chạy;
   │     lượt kết thúc bằng thẻ được lưu là hoàn thành
   ├─ Router lộ trình: đổi chế độ của một cuộc trò chuyện (nút "Bắt đầu học")
   ├─ Gia sư: công cụ đổi chế độ, đặt câu, chấm, bỏ câu, chấm phần tự giải thích,
   │     sửa câu hỏi, hoãn điểm; đặt câu thì kết thúc lượt;
   │     gửi lại câu trả lời hứa câu hỏi mà không đặt
   ├─ Kho lộ trình: khóa dòng learning_paths, nạp các dòng assessments của lộ trình,
   │     chạy thay đổi, ghi cả hai trong một giao dịch
   └─ Phần lõi lộ trình (không gọi mô hình, không lưu trữ)
         ├─ Câu hỏi: đặt câu, ghi câu trả lời, chấm, sửa câu hỏi, hoãn điểm,
         │     chấm phần tự giải thích
         ├─ Chấm theo luật: trắc nghiệm, trả lời ngắn, tự luận theo từ khóa
         ├─ Nắm vững: độ chính xác có trọng số theo độ gần
         ├─ Lịch ôn: độ bền trí nhớ của từng điểm, hàng đợi ôn
         └─ Bước tiếp theo: câu đang chờ → ôn đến hạn → điểm chưa nắm vững
   ▼
PostgreSQL: learning_paths (state), assessments
```

## 2. Thành phần

| Thành phần | Việc |
|---|---|
| Chấm | So câu trả lời với đáp án lưu sẵn; phân loại lỗi thô (bỏ trống hay làm sai) |
| Nắm vững | Mức nắm vững 0..1 từ các câu đã chấm của một điểm |
| Lịch ôn | Cập nhật độ bền trí nhớ sau mỗi câu, tính hạn ôn, dựng hàng đợi ôn |
| Lựa chọn | Đọc người học chọn phương án nào; bản câu hỏi được phép hiện (không có đáp án) |
| Sổ chấm | Các câu đã chấm của một lộ trình, trong bộ nhớ, theo thứ tự ghi |
| Câu hỏi | Đặt, ghi câu trả lời, chấm, sửa, hoãn, chấm phần tự giải thích |
| Bước tiếp theo | Thêm câu đang chờ, ôn đến hạn, điểm hoãn |
| Kho lộ trình | Chạy thay đổi có sổ chấm; đọc các câu đã chấm của một lộ trình |
| Công cụ đặt câu | Kiểm đề và phương án, xáo phương án, đặt câu, trả về thẻ |
| Công cụ chấm | Chấm câu đang chờ, trả về đúng/sai, mức nắm vững, đáp án và giải thích cho thẻ |
| Công cụ bỏ câu | Bỏ câu đang chờ, không tính |
| Công cụ chấm tự giải thích | Ghi đạt hay chưa cho điểm khái niệm, thiết kế, kèm nhận xét của gia sư |
| Công cụ sửa câu hỏi | Hủy câu hỏi sai đề, hoặc sửa đáp án rồi chấm lại |
| Công cụ hoãn điểm | Để một điểm lại sau, không tính là nắm vững |
| Chế độ | Lập dàn ý và Học; luật vào chế độ (Học cần có dàn ý); công cụ nào thuộc chế độ nào |
| Công cụ đổi chế độ | Gia sư đổi chế độ của cuộc trò chuyện giữa lượt, kèm lời dẫn của chế độ mới |
| Nút chế độ | Ba nút ở đầu cuộc trò chuyện, nút đang dùng được đánh dấu |
| Thẻ câu hỏi | Hiện đề, phương án, ô tự viết; gửi câu trả lời hoặc bỏ qua; sau khi chấm hiện đúng/sai, đáp án, giải thích |

## 3. Dữ liệu

Trong `learning_paths.state` thêm:

| Trường | Ý nghĩa |
|---|---|
| `active_question` | Câu đang chờ trả lời: đề, loại, lựa chọn, đáp án, giải thích, độ khó; trạng thái (đã đặt, đang hiện cho người học, đã trả lời); câu trả lời đã giữ; cuộc trò chuyện và lượt đặt câu |
| `repetition_states` | Theo từng điểm: độ bền, độ khó, khả năng nhớ, số lần ôn, số lần quên, hạn ôn kế tiếp |
| `review_queue` | Mọi điểm đã có lịch, nguy cơ quên cao nhất trước |
| `deferred_objectives` | Điểm người học xin để sau, kèm ghi chú |
| `desired_retention` | Mức nhớ lịch ôn nhắm tới, 0,9 |

Mỗi câu đã chấm là một dòng `assessments`:

- `kind`: `quiz` (điểm chưa có lịch ôn), `review` (điểm đã có lịch ôn), `qualitative` (chấm phần tự giải thích).
- `result`: `correct`, `incorrect`; phần tự giải thích chưa đạt là `partial`.
- `question`: mã câu, học phần, đề, loại, các lựa chọn, đáp án, giải thích, độ khó, câu trả lời được chấm (trắc nghiệm là nhãn phương án).
- `detail`: lượt, chất lượng (0..1, dùng cho lịch ôn), số câu đã làm ở điểm đó, loại lỗi, đã hủy và lý do, đã sửa đáp án.

Lỗi đang mở không lưu riêng: một câu hỏi có lỗi mở khi lần trả lời cuối của nó (không tính lần đã hủy) là sai.

## 4. Luồng chính

**Vào học.** Trang lộ trình chưa có dàn ý thì nút chính là "Lập dàn ý cùng gia sư"; có
rồi thì nút chính là bước học tiếp theo: "Trả lời ở cuộc trò chuyện có câu hỏi" (khi có câu
đang chờ: mở đúng cuộc đó), "Bắt đầu ôn" (có bài ôn đến hạn, xem ghi chú F10), "Học điểm
kiến thức này", "Tiếp tục học" hay "Bắt đầu điểm kiến thức đầu tiên". Mọi nút học và ôn đưa
về cuộc trò chuyện gần nhất của lộ trình, chuyển cuộc đó sang Học nếu cần và gửi luôn yêu cầu
của nút; lộ trình chưa có cuộc nào thì mở cuộc mới ở chế độ Học với yêu cầu đó. Cuộc mới chỉ
mở khi người học bấm "+" hay "Bắt đầu từ một góc nhìn mới"; cuộc mới ở chế độ Học hiện tên
điểm đang học, một câu giới thiệu và ba gợi ý mở đầu, bấm gợi ý là gửi câu đó. Trong một cuộc
ở chế độ Lập dàn ý, khi dàn ý đã có, một ô "Dàn ý đã sẵn sàng" ở đầu cuộc trò chuyện kèm nút "Bắt đầu học" chuyển
chính cuộc đó sang Học và gửi "Bắt đầu học thôi."

**Đổi chế độ.** Đầu màn chỉ có nhãn chế độ hiện tại (Lập dàn ý hoặc Học), không bấm được.
Người học sang Học bằng nút "Bắt đầu học" ở ô "Dàn ý đã sẵn sàng" hay một nút học ở trang lộ
trình: máy chủ kiểm luật rồi lưu vào cuộc trò chuyện; bị từ chối thì câu lý do hiện dưới đầu
màn. Gia sư đổi bằng công cụ khi người học
nói muốn làm việc của chế độ khác (đang học mà muốn sửa dàn ý, hay ngược lại), hoặc khi một
công cụ bị từ chối vì sai chế độ: phần còn lại của lượt chạy ở chế độ mới, lời dẫn của chế độ
mới trả về trong kết quả công cụ, và nhãn trên màn đổi theo ngay.

**Đặt câu.** Gia sư viết lời dẫn rồi gọi công cụ đặt câu. Đề và phương án được kiểm (nhãn
A, B, C… đủ và không trùng, mỗi phương án có nội dung, đáp án khớp đúng một phương án),
danh sách phương án lặp lại trong đề bị cắt, thứ tự phương án được xáo. Câu vào
`active_question`, đáp án và giải thích ở lại máy chủ; thẻ hiện dưới lời dẫn và lượt kết
thúc ở đó. Câu đang chờ mà gia sư đặt câu khác thì thẻ cũ được hiện lại, không thay đáp án.

**Trả lời trên thẻ.** Người học chọn phương án hoặc tự viết, bấm Gửi: một lượt mới bắt
đầu, mang câu trả lời và mã câu hỏi. Trước khi gia sư chạy, bộ chạy lượt chấm ngay: so theo
luật, thêm một dòng `assessments`, tính lại nắm vững, cập nhật lịch ôn, xóa câu đang chờ,
tất cả trong một giao dịch dưới khóa của lộ trình. Thẻ hiện ngay đúng/sai, đáp án, giải
thích; gia sư được báo kết quả và chỉ nhận xét, dạy tiếp. Câu tự viết cho câu trắc nghiệm
mà không đọc ra đúng một phương án thì không chấm; gia sư hỏi lại. Bấm "Bỏ qua câu này" thì
câu đang chờ bị bỏ, không tính. Người học cũng có thể trả lời bằng ô nhập thường; khi đó gia
sư tự gọi công cụ chấm.

**Nắm vững.** Lấy tối đa 5 câu gần nhất của điểm, trọng số 0,5 · 0,7 · 0,85 · 0,95 · 1,0
(câu mới nặng hơn). Một câu tối đa 0,5, hai câu tối đa 0,8. Điểm ghi nhớ và quy trình cần
0,9. Điểm khái niệm và thiết kế chấm bằng phần tự giải thích: đạt hay chưa.

**Lịch ôn.** Mỗi điểm có độ bền trí nhớ (số ngày tới khi khả năng nhớ còn `e^-1`). Trả
lời đúng làm độ bền tăng, càng tăng khi ôn đúng hạn và khi đã sắp quên; trả lời sai làm
độ bền giảm và hạn ôn gần lại. Hạn ôn là lúc khả năng nhớ dự kiến rơi xuống mức nhắm tới.
Làm lại trong vòng 6 giờ không tính là một lần nhớ lại mới. Câu đúng sau khi đã sai câu
đó tính là bằng chứng yếu hơn (chất lượng 0,6 thay vì 1).

**Bước tiếp theo.** Câu đang chờ trả lời trước hết; rồi điểm đến hạn ôn có nguy cơ quên
cao nhất; rồi điểm đầu tiên theo thứ tự dàn ý chưa nắm vững. Điểm hoãn chỉ quay lại khi
không còn gì khác.

**Điểm khái niệm và thiết kế.** Gia sư nhờ người học giải thích bằng lời của mình, rồi ghi
đạt hay chưa kèm một nhận xét ngắn. Đạt là mở cổng của điểm; chưa đạt thì dạy tiếp và hỏi
lại. Một điểm chỉ được chấm một lần trong một lượt.

**Hoãn điểm.** Người học nói muốn để điểm này sau thì gia sư hoãn: câu đang chờ của điểm đó
bị bỏ, bước tiếp theo chuyển sang điểm khác. Điểm hoãn không tính là nắm vững và quay lại khi
không còn điểm nào khác; trả lời một câu hỏi về điểm đó thì nó hết hoãn.

**Sửa câu hỏi.** Người học báo câu hỏi sai thì gia sư sửa. Câu hỏi sai đề thì hủy: các dòng
của nó không tính nữa, nắm vững và lịch ôn của điểm tính lại từ các dòng còn lại. Đáp án
sai thì sửa: chấm lại các câu trả lời đã có theo đáp án mới rồi tính lại.

**Dàn ý đổi.** Điểm bị bỏ khỏi dàn ý thì các dòng `assessments`, lịch ôn, hoãn của nó bị
xóa; câu đang chờ của nó bị bỏ. Điểm chuyển sang học phần khác thì câu đang chờ đi theo.

## 5. Quyết định thiết kế

**Mỗi câu đã chấm là một dòng `assessments`, không nằm trong `state`.** Thiết kế dữ liệu
đã chốt gom kết quả chấm vào một bảng để tra theo điểm và theo thời gian. Câu đang chờ
vẫn ở `state` vì nó đổi cùng lúc với bước tiếp theo.

**Lỗi sai suy ra từ các dòng, không lưu thành bản ghi riêng.** Một câu trả lời sai đã là
một dòng; lưu thêm bản ghi lỗi thì hai nơi phải luôn khớp nhau.

**Nạp cả sổ chấm của lộ trình dưới khóa, ghi lại trong cùng giao dịch.** Phần lõi viết
thuần trên dữ liệu trong bộ nhớ nên kiểm thử không cần database, và nắm vững, lịch ôn
không bao giờ lệch với các dòng đã ghi. Một lộ trình có vài trăm câu, nạp cả là đủ nhanh.

**Chấm bằng luật, câu trả lời không qua mô hình.** Đáp án lưu ở máy chủ khi đặt câu, nên
mô hình không phải nhớ lại và không thể tự cho đúng. Chấm trả lời ngắn và tự luận bằng
luật còn thô; cải tiến ở giai đoạn 3.

**Câu trắc nghiệm không đọc ra đúng một phương án thì không chấm.** Người học gõ "tại sao
B sai?" là đang hỏi, không phải chọn B; chấm câu đó là sai sẽ làm giảm nắm vững oan.
Câu gõ tay được đọc bằng tiếng Anh và tiếng Việt ("chọn C", "đáp án là A").

**Chấm lại cùng một câu trả về kết quả cũ.** Lượt có thể chạy lại; chấm hai lần sẽ đếm
một câu trả lời thành hai.

**Đặt câu thì kết thúc lượt.** Lượt không phải chờ người học: họ có thể trả lời, hỏi
điều khác hay quay lại hôm sau, mỗi việc là một lượt mới. Một lộ trình chỉ có một lượt
chạy tại một thời điểm, nên lượt treo chờ trả lời sẽ chặn mọi cuộc trò chuyện khác của lộ
trình.

**Chấm câu trả lời từ thẻ trước khi gia sư chạy.** Mọi thứ cần để chấm đã có sẵn; chờ gia
sư gọi công cụ chấm thì người học phải đợi cả một vòng mô hình mới thấy kết quả.

**Xáo thứ tự phương án.** Mô hình hầu như luôn đặt đáp án đúng ở đầu; không xáo thì người
học nhận ra đáp án thường là A. Vì vậy lời dẫn dặn gia sư không nhắc phương án bằng chữ cái.

**Gửi lại câu trả lời hứa câu hỏi mà không đặt.** Câu kết bằng dấu hai chấm, "thử câu sau
nhé", "câu hỏi ở ngay bên dưới" mà không có thẻ thì người học nhìn vào khoảng trống; viết
câu hỏi và phương án thành chữ thường thì không chấm được. Các mẫu câu nhận ra bằng tiếng
Anh và tiếng Việt, theo ngôn ngữ gia sư trả lời.

**Lượt kết thúc bằng thẻ mà không có chữ vẫn là lượt hoàn thành.** Thẻ chính là câu trả
lời của lượt đó. Các lượt khác không có chữ vẫn báo lỗi trả lời trống.

**Chế độ thuộc về cuộc trò chuyện, không thuộc lộ trình, và đổi được bất cứ lúc nào.** Đang
học mà thấy một điểm sai thì nói với gia sư: gia sư chuyển sang Lập dàn ý ngay trong cuộc đó,
sửa, rồi quay lại; không phải mở cuộc mới. Công cụ nào cũng có mặt ở mọi lượt và tự từ chối khi không đúng chế
độ, vì danh sách công cụ của một lượt cố định từ vòng đầu, còn chế độ có thể đổi giữa lượt.

**Hai chế độ, đầu màn chỉ là nhãn.** Dàn ý chốt rồi thì việc còn lại là học; muốn sửa dàn ý
thì người học nói với gia sư, gia sư tự chuyển. Nút đổi chế độ ở đầu màn chỉ đổi mà không nói
gì với gia sư, bấm xong màn lặng, bấm nhầm thì không quay lại được; lối sang Học đã có ở nút
"Bắt đầu học", vừa đổi vừa nhờ gia sư bắt đầu dạy.

**Học cần có dàn ý.** Chưa thống nhất dàn ý thì không có gì để học; luật này dùng chung cho
nút của người học và công cụ của gia sư, nên lời từ chối giống nhau.

**Dàn ý không khóa khi đã bắt đầu học.** Người học thường thấy cần đổi khi đang học (một
điểm quá dễ, thiếu một điểm, ít thời gian hơn dự tính). Sửa chỉ ở chế độ Lập dàn ý, điểm đã
nắm vững không viết lại được, và điểm viết lại thì tính lại từ đầu, nên sửa không làm mất
công đã học.

**Bài ôn đến hạn được hỏi ngay trong chế độ Học, trước điểm mới.** Người học hay chỉ bấm học
tiếp; để bài ôn chờ tới khi họ tự đi ôn thì điểm đó bị quên dần. Ôn và kế hoạch ôn nằm ở
`docs/design/F10-on-tap-theo-lich.md`.

**Mọi nút học và ôn đưa về cuộc trò chuyện gần nhất.** Mỗi nút mở một cuộc mới thì một lộ
trình nhanh chóng có cả chục cuộc dở dang, người học không biết quay lại cuộc nào. Cuộc mới
là việc người học tự chọn.

**Trên điện thoại không hiện nhãn chế độ.** Đầu màn hẹp không đủ chỗ; gia sư vẫn đổi chế
độ khi người học yêu cầu.

**Công cụ đặt câu, chấm, bỏ câu chỉ dùng ở chế độ Học.** Lúc lập dàn ý chưa có gì để
kiểm tra.

**Câu bị bỏ không được lưu lại.** Câu bỏ qua hay hoãn không tính vào nắm vững hay lịch ôn,
nên không có gì cần tra về sau.

**Không phát sự kiện riêng của lộ trình.** Thẻ đọc kết quả chấm từ các bước của lượt, đã
lưu cùng cuộc trò chuyện; không có màn nào khác cần cập nhật trực tiếp.

**Mức nhớ nhắm tới mặc định 0,9.** Người học chỉnh ở kế hoạch ôn.

**Không có bản ghi theo từng màn khác.** Chỉ cuộc trò chuyện của lộ trình chấm câu hỏi,
nên lịch ôn không ghi nguồn của từng lần chấm.

## 6. Kiểm thử

- Chấm ba loại câu, phân loại lỗi, công thức nắm vững.
- Đọc phương án từ câu gõ tay tiếng Anh, tiếng Việt; câu hỏi lại không tính là chọn.
- Khoảng ôn theo loại điểm, độ bền sau đúng và sai, làm lại trong ngày, hàng đợi ôn; chạy lại từ các dòng ra đúng trạng thái.
- Bước tiếp theo: câu đang chờ, ôn đến hạn, điểm hoãn.
- Đặt, giữ, chấm, chấm lại, hủy, sửa đáp án, hoãn, tự luận, dàn ý đổi.
- Với database: dòng `assessments` ghi cùng `state`, thay đổi lỗi không ghi gì, tài khoản khác không đọc được, điểm rời dàn ý mang theo dòng của nó.
- Công cụ: đặt câu ra thẻ không có đáp án, đặt lại khi đang có câu chờ, chấm và trả đáp án, chấm lại trả kết quả cũ, câu trắc nghiệm không đọc được thì không chấm, bỏ câu; kiểm đề và phương án; xáo giữ đáp án theo nội dung.
- Vòng gia sư: đặt câu kết thúc lượt, đòi đặt câu mà không có thẻ, câu hứa câu hỏi tiếng Việt, tiếng Anh, câu hỏi viết thành chữ thường, báo kết quả thẻ cho gia sư.
- Chấm tự giải thích mở cổng điểm khái niệm, từ chối điểm ghi nhớ; sửa đáp án rồi chấm lại, hủy câu hỏi; hoãn điểm không tính nắm vững.
- Bộ chạy lượt: câu trả lời từ thẻ được chấm trước khi gia sư chạy, bỏ thẻ đúng câu, lượt chỉ có thẻ được lưu là hoàn thành.
- Chế độ: luật vào chế độ, công cụ bị từ chối chỉ đúng chế độ cần đổi, gia sư đổi chế độ (lượt và cuộc trò chuyện cùng đổi, lời dẫn mới trả về), nút của người học theo cùng luật, cuộc mới mở đúng chế độ khi vào được, cuộc lưu chế độ `review` đọc ra là Học, sự kiện đổi chế độ gửi về web.

## 7. Giới hạn

- Chấm trả lời ngắn, tự luận theo luật nên dễ sai với cách diễn đạt khác.
