# F10 – Ôn tập theo lịch: ghi chú thiết kế

F10 hẹn ngày ôn cho từng khái niệm đã đạt và đưa người học qua một buổi ôn ngắn. Công thức ở
`docs/researchs/04-khung-loi.md` mục 4; cách hỏi, chấm ở `docs/design/F09-hoc-mot-khai-niem.md`; các bảng ở
`docs/design/co-so-du-lieu.md`.

Liên quan đặc tả: UC1.3.

## 1. Lịch ôn

Mỗi khái niệm có độ bền trí nhớ, tính bằng ngày, và độ khó. Cả hai cập nhật theo FSRS-6 với tham số mặc định,
dùng thư viện `fsrs`. Ngày ôn là lúc khả năng còn nhớ dự kiến xuống 90%.

| Lúc | Mức | Trạng thái |
|---|---|---|
| Vừa tạm đạt | Good; học chật vật (từng nói không biết, hoặc quá 7 câu) thì Hard | Tạm đạt |
| Ôn: đúng câu đầu | Good | Nắm vững |
| Ôn: câu đầu thiếu ý, câu hai đúng | Hard | Nắm vững |
| Ôn: sai, không nhớ, cần giúp, hoặc câu hai chưa đúng | Again | Cần học lại |

Độ bền từ 60 ngày thì không hẹn nữa.

## 2. Buổi ôn

1. Lấy các khái niệm đến hạn trong ngày, nhiều nhất 10: ưu tiên cái mà phần sắp học cần tới, rồi cái dễ quên nhất.
   Hỏi theo thứ tự của lộ trình.
2. Mỗi khái niệm một câu tự viết, không giảng trước. Câu đầu thiếu ý thì hỏi thêm một câu đúng vào ý thiếu; chưa
   cho xem ý thiếu trước câu đó.
3. Quên thì giảng lại và luyện tới khi đạt, ngay trong buổi ôn, rồi mới sang khái niệm kế.
4. Hết danh sách thì tóm tắt: còn nhớ, nhớ nhưng chật vật, đã quên và học lại.

Người học cũng ôn được bất cứ lúc nào: một khái niệm, một phần, hay cả lộ trình. Kết quả vẫn cập nhật lịch.

## 3. Quyết định thiết kế

- **Mời, không ép.** Khái niệm đến hạn hiện ở trang lộ trình, ở danh sách lộ trình và ở đầu trang học; người học bỏ
  qua hoặc tắt nhắc được. Tắt nhắc thì vẫn ôn được.
- **Ôn theo ngày, không theo giờ.** Cái đến hạn tối nay thì sáng nay đã ôn được. Vì vậy các bước học lại trong
  ngày của thư viện bị tắt: việc đó là của vòng học. Tắt cả phần làm lệch ngày ngẫu nhiên, để cùng dữ liệu luôn ra
  cùng một ngày.
- **Chỉ dùng câu tự viết.** Trắc nghiệm chỉ cho thấy nhận ra, không cho thấy nhớ lại.
- **Không có nút gợi ý trong câu ôn.** Cần giúp nghĩa là chưa nhớ; người học hỏi ở ô chat thì được trả lời, và lần
  đó tính là quên.
- **Quên thì mức nắm tính lại từ đầu, trí nhớ thì không.** Phải chứng minh lại là nắm, nhưng độ bền sau khi quên vẫn
  hơn người học lần đầu.
- **Ôn sớm hay trễ đều tính đúng,** vì công thức dùng số ngày thật đã qua.
- **Chấm lại một câu ôn cũ không đổi lịch** nếu sau nó đã có câu khác.

## 4. Giới hạn

- Tham số là mặc định của thư viện, chưa khớp theo từng người học.
- Nhắc ôn chỉ hiện trong ứng dụng, không gửi thư.
- Ngày tính theo giờ của máy chủ.
