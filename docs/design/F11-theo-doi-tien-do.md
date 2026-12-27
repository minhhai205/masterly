# F11 – Theo dõi tiến độ lộ trình: ghi chú thiết kế

F11 cho người học thấy mình đang ở đâu trên lộ trình, đã trả lời những gì, và học lại từ đầu khi muốn. Cách tính ở
`docs/design/F09-hoc-mot-khai-niem.md` và `docs/design/F10-on-tap-theo-lich.md`.

Liên quan đặc tả: UC1.4.

## 1. Người học thấy gì

| Chỗ | Nội dung |
|---|---|
| Danh sách lộ trình | Số khái niệm đã xong trên tổng, số khái niệm cần ôn |
| Đầu trang lộ trình | Thanh tiến độ, phần đang học, số cần ôn hôm nay hoặc ngày ôn tới, nút bật tắt nhắc, ôn lại từ đầu, học lại từ đầu |
| Từng phần | Đã xong mấy khái niệm, có để sau không, nút học hoặc ôn phần đó |
| Từng khái niệm | Trạng thái; mở ra thấy mức nắm ước lượng, khả năng còn nhớ hôm nay, ngày ôn tới, các câu đã trả lời |
| Trang học | Trạng thái từng khái niệm ở danh sách bên trái, cập nhật sau mỗi lượt |

Trạng thái của khái niệm: chưa học, đang học, tạm đạt, nắm vững, cần học lại, để sau, bạn nói đã biết (chờ hỏi),
đã biết. Mỗi trạng thái có hình riêng, không chỉ khác màu.

## 2. API

| Đường dẫn | Việc |
|---|---|
| `GET /api/v1/learning-paths` | Mỗi lộ trình kèm số khái niệm đã xong và cần ôn |
| `GET …/{id}`, `GET …/{id}/progress` | Trạng thái từng phần, từng khái niệm |
| `GET …/{id}/concepts/{concept}/questions` | Các câu đã trả lời của một khái niệm, mới nhất trước |
| `PUT …/{id}/reminders` | Bật tắt nhắc ôn |
| `POST …/{id}/start-over` | Học lại từ đầu |

## 3. Quyết định thiết kế

- **Đếm khái niệm, không lấy trung bình mức nắm.** "Xong 5/17 khái niệm" thì hiểu ngay; một số phần trăm gộp thì
  không cho biết còn phải làm gì.
- **Gọi là ước lượng.** Mức nắm và khả năng còn nhớ là số tính từ công thức, nên giao diện ghi rõ là ước lượng.
- **Xem lại câu hỏi bằng chính thẻ của nó.** Câu bị hủy cũng hiện, kèm lý do.
- **Khả năng còn nhớ tính lúc xem, không lưu,** vì nó giảm từng ngày.
- **Học lại từ đầu xóa câu trả lời và lịch ôn, giữ lộ trình và cuộc trò chuyện.** Điều người học nói đã biết thì được
  hỏi lại. Từ chối khi một cuộc trò chuyện của lộ trình đang được trả lời.
- **Lập lại lộ trình đã học thì báo trước** là kết quả học sẽ mất, vì khái niệm được tạo mới.

## 4. Giới hạn

- Chưa có biểu đồ theo thời gian.
- Khái niệm để sau không tính là xong, nên lộ trình có khái niệm để sau trong phần đã qua vẫn hiện chưa đủ số.
