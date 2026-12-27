# F09 – Học và kiểm tra một khái niệm: ghi chú thiết kế

F09 đưa người học đi qua lộ trình đã duyệt, từng khái niệm một: giảng, hỏi, chấm, giảng lại chỗ sai, và chỉ
sang khái niệm sau khi người học đã nắm. Các quy tắc và công thức ở `docs/researchs/04-khung-loi.md` mục 3;
các bảng ở `docs/design/co-so-du-lieu.md`; lập lộ trình ở `docs/design/F08-lap-lo-trinh.md`; ôn tập ở
`docs/design/F10-on-tap-theo-lich.md`.

Liên quan đặc tả: UC1.2.

## 1. Vị trí trong kiến trúc

```text
Web (Next.js)
   │  Trang lộ trình: nút học, trạng thái từng khái niệm
   │  Trang học: danh sách khái niệm bên trái, cuộc trò chuyện với thẻ câu hỏi bên phải
   │  WebSocket /ws: start_turn kèm việc người học vừa làm (study)
   ▼
Backend (FastAPI)
   ├─ Bộ chạy lượt: lưu tin nhắn, chạy lượt học, giữ trạng thái đang dở của cuộc trò chuyện
   ├─ Lượt học: chấm → chọn bước → giảng và soạn câu hỏi cùng lúc → đưa thẻ câu hỏi
   │     ├─ Soạn câu hỏi, chấm từng ý, xem lại câu hỏi: mỗi việc một lần gọi mô hình riêng
   │     └─ Giảng: vòng trả lời của phần trò chuyện, nhận sẵn việc phải nói và đoạn tài liệu
   └─ Phần lõi (không gọi mô hình, không lưu trữ)
         ├─ Mức nắm: tính lại từ các câu đã trả lời
         ├─ Chọn bước và chọn ý để hỏi
         └─ Trí nhớ: ngày ôn (F10)
   ▼
PostgreSQL: path_parts, path_concepts, questions, sessions
```

Hệ thống quyết mọi bước. Mô hình chỉ làm bốn việc: giảng, soạn câu hỏi, chấm từng ý, xem lại câu hỏi khi người
học trả lời sai hoặc báo sai.

## 2. Một lượt học

1. **Nhận việc.** Mỗi lượt mang một việc: học tiếp, trả lời, nói không biết, xin gợi ý, báo câu hỏi sai, xin
   chấm lại, để sau, chọn học một khái niệm hay một phần, ôn. Tin nhắn tự gõ thì mô hình phân loại trước: trả
   lời câu đang mở, hỏi thêm, muốn đi tiếp, hay chuyện khác.
2. **Chấm và ghi.** Kết quả được lưu trước khi gia sư nói. Lượt bị đứt sau đó thì chạy lại không chấm hay tính
   lần thứ hai.
3. **Chọn bước.** Theo bảng ở mục 3.
4. **Giảng và soạn câu cùng lúc.** Gia sư viết ra trong lúc câu hỏi đang được soạn, nên người học đọc xong thì
   câu hỏi thường đã có.
5. **Đưa thẻ.** Câu hỏi hiện thành thẻ dưới lời giảng, không kèm đáp án. Trả lời đúng mà chưa đủ căn cứ thì chỉ
   có kết quả và câu kế, không có lời giảng.

Trạng thái đang dở (đang ôn hay đang học, phần đang chọn, đang rẽ sang khái niệm nền) nằm ở cuộc trò chuyện.
Mọi thứ khác suy ra từ các câu hỏi đã lưu.

## 3. Quy tắc chọn bước

| Tình huống | Bước kế |
|---|---|
| Khái niệm mới | Giảng, rồi hỏi |
| Đủ căn cứ và mọi ý đã trả lời đúng | Tạm đạt, sang khái niệm sau |
| Câu cuối đúng, chưa đủ căn cứ | Hỏi câu mới |
| Câu cuối chưa đúng | Giải thích đúng chỗ sai, hỏi lại chỗ đó |
| Nói không biết | Giảng lại theo cách khác, hỏi lại |
| Sai hai câu liền, có khái niệm nền | Hỏi thử khái niệm nền chưa chắc nhất; nền hổng thì dạy bù rồi quay lại |
| Đã giúp ba lần mà câu mới vẫn chưa đúng | Đưa lời giải đầy đủ, để khái niệm lại sau |

Câu mới nhắm lần lượt vào: chỗ vừa sai, hiểu sai cũ chưa hỏi lại, ý chưa trả lời đúng. Sau một câu trắc nghiệm
sai thì câu kế là câu tự viết.

Hết các khái niệm của phần thì làm câu cuối phần, mỗi khái niệm đã đạt một câu. Câu nào chưa đúng thì khái niệm
đó quay lại luyện, rồi có câu cuối phần mới cho riêng nó.

Điều người học nói đã biết mà lộ trình cần thì thành phần đầu tiên khi duyệt: mỗi khái niệm một câu tự viết,
không giảng. Đúng thì bỏ qua, chưa đúng thì học như khái niệm mới.

## 4. Câu hỏi và chấm

| Loại | Chấm |
|---|---|
| Trắc nghiệm | So với đáp án |
| Đáp án ngắn | So chữ; khác chữ thì mô hình xem có cùng nghĩa không |
| Tự luận | Mô hình xét từng ý: có, thiếu, sai, chưa chắc. Hệ thống suy ra đúng, đúng một phần hay chưa đúng |

- **Kiểm được bằng chương trình thì kiểm trước khi đưa ra:** đủ trường, đúng loại, bốn lựa chọn khác nhau, đáp án
  là một trong bốn, không trùng câu cũ, không quá dài. Hỏng thì cho soạn lại một lần.
- **Trả lời sai câu trắc nghiệm hay đáp án ngắn thì xem lại câu hỏi trước khi báo sai.** Đáp án hóa ra có lỗi thì
  hủy câu, nói rõ lý do và không tính.
- **Ý chưa chắc thì hỏi lại người học một lần.** Phần viết thêm được chấm cùng câu đầu; vẫn chưa chắc thì tính là
  thiếu.
- **Câu trích phải có trong tài liệu.** Không tìm thấy thì dùng câu trích đã kiểm lúc xử lý tài liệu.

## 5. Quyết định thiết kế

- **Hệ thống chọn bước, không để mô hình tự gọi công cụ.** Mô hình tự quyết thì dễ quên hỏi, hỏi mà không ghi,
  hoặc cho qua vì muốn khích lệ. Quy tắc cố định thì kiểm thử được và giải thích được.
- **Chấm tách khỏi lời giảng.** Lần gọi chấm chỉ thấy câu hỏi, các ý và câu trả lời, không thấy cuộc trò chuyện.
- **Mức nắm luôn tính lại từ các câu đã trả lời.** Hủy câu hay chấm lại chỉ cần chạy lại, không phải trừ ngược.
  Mỗi câu giữ trạng thái khái niệm trước khi chấm, để khôi phục khi câu mới nhất bị hủy.
- **Đúng nhờ được giúp thì không tính, sai thì vẫn tính.** Xin gợi ý hay hỏi thêm về câu đang mở đều là được giúp.
- **Đúng mà chưa đủ căn cứ thì vẫn hỏi tiếp, kể cả đã giúp ba lần.** Chỉ để lại sau khi câu cuối chưa đúng.
  Khái niệm mở lại sau đó được giúp lại từ đầu.
- **Để sau không chặn phần.** Khái niệm hay cả phần để sau hiện là còn nợ, mở lại lúc nào cũng được.
- **Kết quả hiện ngay trên thẻ của câu.** Người học thấy đề, câu trả lời, từng ý và đáp án ở một chỗ. Khi có kết
  quả, màn hình dừng ở thẻ đó thay vì chạy theo cuối lời giảng.
- **Gợi ý thì thẻ chuyển xuống dưới lời gợi ý,** giữ nguyên phần đang viết.
- **Tự gõ vẫn được.** Trả lời hay hỏi ở ô chat đều được hiểu; không bắt buộc dùng thẻ.
- **Mỗi lúc một lượt cho cả lộ trình.** Hai cuộc trò chuyện của một lộ trình không chấm cùng lúc.

## 6. Giao diện

| Chỗ | Nội dung |
|---|---|
| Trang lộ trình | Số khái niệm đã xong, phần đang học, nút học tiếp (mở lại cuộc trò chuyện gần nhất), các cuộc trò chuyện; ở từng phần và khái niệm có nút học |
| Trang học, bên trái | Các phần, khái niệm kèm trạng thái; bấm một khái niệm để học hoặc ôn nó; để cả phần lại sau |
| Trang học, bên phải | Lời giảng, thẻ câu hỏi, nút Tiếp tục khi không có câu nào mở, ô chat |
| Thẻ câu hỏi | Trả lời, không biết, gợi ý, để khái niệm sau, báo câu hỏi sai; sau khi chấm: kết quả từng ý, đáp án, lời giải, câu trích, chấm lại |

Màn hình hẹp thì không có danh sách bên trái; trang lộ trình có đủ các nút đó.

## 7. Giới hạn

- Các số trong công thức là giá trị ban đầu, chưa ước lượng từ người học.
- Mỗi lần soạn hay chấm đọc tối đa khoảng 5.000 token tài liệu; mục dài thì lấy các trang quanh khái niệm.
- Đáp án sai mà người học trả lời đúng theo đáp án đó thì hệ thống không tự phát hiện; người học báo được.
- Khái niệm mở lại sau khi phần đã xong thì không có câu cuối phần riêng.
