# F10 – Ôn tập theo lịch: ghi chú thiết kế

Ghi chú này viết trong lúc làm F10, làm nguyên liệu cho chương 3 (thiết kế). F10 ôn lại các
điểm kiến thức đã nắm vững đúng lúc, theo lịch riêng của từng điểm. Lịch ôn được tính khi
chấm ở F09 (`docs/design/F09-hoc-mot-diem.md`); F10 thêm chế độ Ôn và cho người học thấy,
chỉnh lịch đó. Thiết kế các bảng nằm ở `docs/design/co-so-du-lieu.md`.

Liên quan đặc tả: UC1.3 – Ôn tập theo lịch.

## 1. Vị trí trong kiến trúc

```text
Web (Next.js)
   │  Nút Ôn trong ba nút chế độ ở đầu cuộc trò chuyện của lộ trình
   ▼
Backend (FastAPI)
   ├─ Router lộ trình: đổi chế độ của cuộc trò chuyện sang Ôn (nút của người học)
   ├─ Gia sư: lời dẫn của chế độ Ôn; công cụ đổi chế độ nhận Ôn;
   │     công cụ đặt câu, chấm tự giải thích từ chối điểm chưa nắm vững khi đang ôn
   └─ Phần lõi lộ trình (không gọi mô hình, không lưu trữ)
         ├─ Chế độ: luật vào chế độ, công cụ nào thuộc chế độ nào
         └─ Tóm tắt dàn ý: hạn ôn của từng điểm, lần ôn gần nhất sắp tới
   ▼
PostgreSQL: learning_paths (state), assessments
```

## 2. Thành phần

| Thành phần | Việc |
|---|---|
| Chế độ | Ôn vào được bất cứ lúc nào, không cần có bài đến hạn; Học vẫn cần có dàn ý |
| Giới hạn của chế độ Ôn | Đặt câu và chấm tự giải thích ở chế độ Ôn chỉ nhận điểm đã nắm vững; điểm khác bị từ chối kèm lời bảo chuyển sang Học |
| Lời dẫn chế độ Ôn | Chỉ kiểm tra lại điểm đã nắm vững; điểm đến hạn đi trước, từng điểm một; không dạy điểm mới; ôn hết bài đến hạn thì báo xong và nói lần ôn tới |
| Lời dẫn chế độ Học | Bài ôn đến hạn được hỏi trước điểm mới, có một câu báo trước; muốn ôn dài thì chuyển sang Ôn |
| Tóm tắt dàn ý | Thêm hạn ôn của từng điểm và lần ôn gần nhất chưa đến hạn (điểm nào, còn bao nhiêu ngày) |
| Nút chế độ | Ba nút Lập dàn ý · Học · Ôn đều bấm được |

## 3. Dữ liệu

Không đổi cấu trúc bảng. Hàng đợi ôn (`review_queue`) và trạng thái nhớ của từng điểm
(`repetition_states`) đã nằm trong `learning_paths.state` từ F09 và được dựng lại mỗi lần chấm.

Tóm tắt dàn ý mà gia sư và các màn đọc có thêm:

| Trường | Nội dung |
|---|---|
| `next_review_at` (mỗi điểm) | Thời điểm điểm đó đến hạn ôn; trống khi điểm chưa có lịch ôn |
| `next_review` | Lần ôn gần nhất chưa đến hạn: mã và tên điểm, thời điểm, số ngày còn lại; trống khi không có |

## 4. Luồng chính

**Vào chế độ Ôn.** Người học bấm nút Ôn, hoặc nói với gia sư là muốn ôn; gia sư đổi chế độ bằng
công cụ như với hai chế độ còn lại. Cuộc trò chuyện mới mở thẳng ở chế độ Ôn khi được yêu cầu.

**Một buổi ôn.**

1. Gia sư xem lộ trình. Còn bài đến hạn thì bước tiếp theo là ôn điểm có nguy cơ quên cao nhất.
2. Gia sư đặt câu hỏi về điểm đó (điểm ghi nhớ, quy trình) hoặc nhờ người học tự giải thích
   (điểm khái niệm, thiết kế). Điểm chưa nắm vững bị từ chối.
3. Người học trả lời; câu trả lời được chấm, mức nắm vững và lịch ôn của điểm đó cập nhật như ở
   F09. Đúng thì lần ôn sau giãn ra, sai thì gần lại.
4. Lặp lại tới khi hết bài đến hạn. Gia sư báo đã ôn xong, nhắc điểm vừa ôn và nói lần ôn tới
   (điểm nào, còn bao nhiêu ngày), rồi mời học tiếp.

**Ôn trước hạn.** Ở chế độ Ôn, người học muốn ôn lại một điểm đã nắm vững chưa đến hạn thì gia
sư ôn điểm đó.

**Ôn trong lúc học.** Ở chế độ Học, có bài đến hạn thì gia sư báo một câu rồi hỏi lại điểm đó
trước khi sang điểm mới.

## 5. Quyết định thiết kế

**Chế độ Ôn chỉ kiểm tra điểm đã nắm vững, và máy chặn điều đó.** Ôn là củng cố điều đã chứng
minh; hỏi một điểm chưa học trong buổi ôn sẽ đẩy người học sang nội dung mới trong một buổi họ
mở ra để củng cố. Chặn ở công cụ thay vì chỉ dặn trong lời dẫn, nên mô hình không vượt qua được.

**Vào chế độ Ôn không cần có bài đến hạn.** Hạn ôn là lời nhắc, không phải điều kiện; người học
luôn được ôn lại điều mình đã nắm vững.

**Chế độ Học vẫn hỏi bài ôn đến hạn trước điểm mới,** thay vì chờ người học chuyển sang Ôn. Người học hay chỉ bấm học tiếp; để bài ôn chờ tới khi họ tự
mở chế độ Ôn thì điểm đó bị quên dần, và đặc tả yêu cầu ôn trước nội dung mới.

**Gia sư đọc được hạn ôn của từng điểm và lần ôn tới,** không chỉ số bài đến hạn. Đặc tả yêu cầu báo lần ôn tiếp theo khi ôn xong; không có số liệu thì
gia sư chỉ có thể đoán. Số ngày còn lại được tính sẵn để gia sư nói theo ngày, không phải đọc
mốc thời gian.

**Không thêm công cụ cho chế độ Ôn.** Ôn dùng lại đặt câu, chấm, chấm tự giải thích của F09; chỉ
có lời dẫn và giới hạn điểm là khác, nên kết quả ôn vào cùng sổ chấm và lịch ôn như lúc học.

## 6. Kiểm thử

- Luật vào chế độ: Ôn vào được khi có hoặc chưa có dàn ý; Học vẫn cần dàn ý.
- Công cụ bị từ chối vì sai chế độ nêu cả Học và Ôn.
- Gia sư đổi sang Ôn: lượt và cuộc trò chuyện cùng đổi, lời dẫn chế độ Ôn trả về; nút của người
  học đổi sang Ôn được; cuộc mới mở thẳng ở chế độ Ôn.
- Ở chế độ Ôn: đặt câu cho điểm chưa nắm vững bị từ chối và không đặt câu nào; chấm tự giải thích
  điểm chưa nắm vững bị từ chối; điểm đã nắm vững đặt câu được.
- Tóm tắt dàn ý: hạn ôn từng điểm, lần ôn gần nhất chưa đến hạn và số ngày còn lại, không có lịch
  ôn thì trống.

## 7. Giới hạn

- Gia sư biết bài đến hạn từng điểm một qua bước tiếp theo, không có danh sách cả buổi.
- Đơn vị ngày đổi thành giây khi bật chế độ thử của lịch ôn, để thử mà không phải chờ.
