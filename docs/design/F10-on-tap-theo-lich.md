# F10 – Ôn tập theo lịch: ghi chú thiết kế

Ghi chú này viết trong lúc làm F10, làm nguyên liệu cho chương 3 (thiết kế). F10 ôn lại các
điểm kiến thức đã nắm vững đúng lúc, theo lịch riêng của từng điểm. Lịch ôn được tính khi
chấm ở F09 (`docs/design/F09-hoc-mot-diem.md`); F10 đưa việc ôn vào chế độ Học, đưa các nút ôn
về cuộc trò chuyện đang học, và cho người học thấy, chỉnh lịch đó. Thiết kế các bảng nằm ở `docs/design/co-so-du-lieu.md`.

Liên quan đặc tả: UC1.3 – Ôn tập theo lịch.

## 1. Vị trí trong kiến trúc

```text
Web (Next.js)
   │  Kế hoạch ôn và nút "Bắt đầu ôn" ở trang lộ trình; dải bài đến hạn ở danh sách lộ trình;
   │  các nút ôn gửi yêu cầu vào cuộc trò chuyện gần nhất của lộ trình
   │  REST /api/v1/learning-paths/{id} (kế hoạch ôn), /review-settings (mức ghi nhớ)
   ▼
Backend (FastAPI)
   ├─ Router lộ trình: trả kế hoạch ôn tính tại lúc đọc; đổi mức ghi nhớ mong muốn
   ├─ Gia sư: lời dẫn chế độ Học gồm cả việc ôn bài đến hạn
   └─ Phần lõi lộ trình (không gọi mô hình, không lưu trữ)
         ├─ Tóm tắt dàn ý: hạn ôn của từng điểm, lần ôn gần nhất sắp tới
         ├─ Kế hoạch ôn: mọi bài ôn với nguy cơ quên, khả năng nhớ tại lúc đọc
         └─ Mức ghi nhớ: đổi mục tiêu, xếp lại hạn ôn từ lần xếp lịch gần nhất
   ▼
PostgreSQL: learning_paths (state), assessments
```

## 2. Thành phần

| Thành phần | Việc |
|---|---|
| Lời dẫn chế độ Học | Bài ôn đến hạn được hỏi trước điểm mới, từng điểm một, có một câu báo trước; người học muốn ôn một điểm đã nắm vững chưa đến hạn thì ôn luôn; hết bài đến hạn thì báo xong, nói lần ôn tới, rồi học tiếp, trừ khi người học nói hôm nay chỉ ôn |
| Tóm tắt dàn ý | Thêm hạn ôn của từng điểm và lần ôn gần nhất chưa đến hạn (điểm nào, còn bao nhiêu ngày) |
| Kế hoạch ôn (lõi) | Dựng lại hàng đợi ôn tại lúc đọc, không lưu: hạn ôn, đến hạn chưa, nguy cơ quên, khả năng nhớ, số lần quên, có lỗi sai chưa sửa |
| Mức ghi nhớ (lõi) | Đổi mục tiêu của cả lộ trình (70–99%); với từng điểm giữ độ bền, tính lại khoảng ôn từ lần xếp lịch gần nhất; dựng lại hàng đợi ôn |
| Đổi mức ghi nhớ | API nhận mức mới, ghi trong giao dịch khóa dòng lộ trình |
| Khung kế hoạch ôn | Trên trang lộ trình, dưới dàn ý: chọn mức ghi nhớ, số bài đến hạn, danh sách bài ôn, tên điểm mở chi tiết điểm, nút ôn ngay từng điểm |
| Nút chính trang lộ trình | Có bài đến hạn thì là "Bắt đầu ôn", gửi yêu cầu ôn vào cuộc trò chuyện gần nhất |
| Dải bài đến hạn | Trên danh sách lộ trình, khi có bài đến hạn: tổng số bài, số lộ trình, nút ôn ngay ở lộ trình đầu tiên có bài đến hạn |
| Vào cuộc trò chuyện gần nhất | Trang trung gian của các nút học và ôn: tìm cuộc trò chuyện gần nhất của lộ trình, chưa có thì mở cuộc mới ở chế độ Học; chuyển cuộc đó sang Học nếu đang lập dàn ý, rồi gửi yêu cầu một lần |

## 3. Dữ liệu

Không đổi cấu trúc bảng. Hàng đợi ôn (`review_queue`) và trạng thái nhớ của từng điểm
(`repetition_states`) đã nằm trong `learning_paths.state` từ F09 và được dựng lại mỗi lần chấm.

Tóm tắt dàn ý mà gia sư và các màn đọc có thêm:

| Trường | Nội dung |
|---|---|
| `next_review_at` (mỗi điểm) | Thời điểm điểm đó đến hạn ôn; trống khi điểm chưa có lịch ôn |
| `next_review` | Lần ôn gần nhất chưa đến hạn: mã và tên điểm, thời điểm, số ngày còn lại; trống khi không có |

Mức ghi nhớ mong muốn là `desired_retention` của `state`, mặc định 0,9; mỗi điểm cũng giữ mức
của mình trong trạng thái nhớ để khoảng ôn tính đúng.

Một lộ trình trả về có thêm:

| Trường | Nội dung |
|---|---|
| `reviews` | Kế hoạch ôn: với mỗi điểm có lịch ôn, mã và tên điểm, loại, hạn ôn, đã đến hạn chưa, nguy cơ quên, khả năng nhớ, mức ghi nhớ, số lần quên, có lỗi sai chưa sửa. Điểm đến hạn đứng đầu |
| `review_settings` | `desired_retention` của lộ trình |

| Đường | Gửi | Trả |
|---|---|---|
| `PUT /api/v1/learning-paths/{id}/review-settings` | `desired_retention` (0,7–0,99) | lộ trình sau khi đổi; ngoài khoảng thì 422, lộ trình không có thì 404 |

## 4. Luồng chính

**Ôn trong lúc học.** Việc ôn diễn ra trong chế độ Học, ở cùng cuộc trò chuyện với việc học.

1. Gia sư xem lộ trình. Còn bài đến hạn thì bước tiếp theo là ôn điểm có nguy cơ quên cao nhất,
   trước mọi điểm mới; gia sư báo một câu trước khi ôn.
2. Gia sư đặt câu hỏi về điểm đó (điểm ghi nhớ, quy trình) hoặc nhờ người học tự giải thích
   (điểm khái niệm, thiết kế).
3. Người học trả lời; câu trả lời được chấm, mức nắm vững và lịch ôn của điểm đó cập nhật như ở
   F09. Đúng thì lần ôn sau giãn ra, sai thì gần lại.
4. Lặp lại tới khi hết bài đến hạn. Gia sư báo đã ôn xong, nhắc điểm vừa ôn và nói lần ôn tới
   (điểm nào, còn bao nhiêu ngày), rồi sang điểm mới; người học đã nói hôm nay chỉ ôn thì dừng
   và mời học tiếp.

**Ôn trước hạn.** Người học muốn ôn lại một điểm đã nắm vững chưa đến hạn thì nói với gia sư,
hoặc bấm ▶ ở dòng của điểm đó trong kế hoạch ôn.

**Vào ôn từ các màn.** Ba lối vào đều đưa người học tới cuộc trò chuyện gần nhất của lộ trình
(chưa có thì mở cuộc mới ở chế độ Học) và gửi yêu cầu thay người học:

| Lối vào | Câu mở đầu |
|---|---|
| Nút chính "Bắt đầu ôn" ở trang lộ trình (có bài đến hạn) | "Hãy ôn các điểm đến hạn hôm nay: …" (tối đa 5 điểm) |
| Nút ▶ của một dòng trong kế hoạch ôn | "Hãy ôn lại …" (chỉ điểm đó, đến hạn hay chưa) |
| Nút "Bắt đầu ôn: <lộ trình>" ở dải bài đến hạn | Như nút chính, cho lộ trình đầu tiên có bài đến hạn |

Cuộc trò chuyện đang ở chế độ Lập dàn ý thì được chuyển sang Học trước khi gửi. Yêu cầu chỉ gửi
một lần, rồi địa chỉ bỏ yêu cầu đi để tải lại không gửi lần nữa. Gia sư đang trả lời, hay cuộc đó
đang chờ người học trả lời một câu hỏi, thì chỉ mở cuộc trò chuyện, không gửi.

**Đổi mức ghi nhớ.** Người học chọn mức trong khung kế hoạch ôn. Máy chủ khóa dòng lộ trình,
đặt mức mới cho lộ trình và cho trạng thái nhớ của từng điểm, tính lại hạn ôn của từng điểm
từ lần xếp lịch gần nhất, dựng lại hàng đợi ôn, rồi trả lộ trình mới; khung hiện ngay lịch mới.

## 5. Quyết định thiết kế

**Ôn nằm trong chế độ Học, không là chế độ riêng.** Học đã hỏi hết bài đến hạn trước điểm mới,
nên một chế độ chỉ ôn chỉ khác ở chỗ ôn xong thì dừng; người học muốn dừng thì nói hoặc rời cuộc
trò chuyện. Thêm một chế độ để chọn làm người học phải hiểu ba thứ chồng lên nhau.

**Bài ôn đến hạn được hỏi trước điểm mới.** Người học hay chỉ bấm học tiếp; để bài ôn chờ thì
điểm đó bị quên dần, và đặc tả yêu cầu ôn trước nội dung mới.

**Gia sư đọc được hạn ôn của từng điểm và lần ôn tới,** không chỉ số bài đến hạn. Đặc tả
yêu cầu báo lần ôn tiếp theo khi ôn xong; không có số liệu thì gia sư chỉ có thể đoán. Số ngày còn lại được tính sẵn để gia sư nói theo ngày, không phải đọc
mốc thời gian.

**Kế hoạch ôn tính tại lúc đọc, không lưu.** Nguy cơ quên và khả năng nhớ đổi theo thời gian;
hàng đợi lưu từ lần chấm trước sẽ cho số của hôm đó.

**Đổi mức ghi nhớ không phải là một lần trả lời.** Độ bền trí nhớ và các lần trả lời giữ nguyên;
chỉ khoảng ôn kể từ lần xếp lịch gần nhất được tính lại theo mục tiêu mới, nên đổi qua đổi lại
không làm lệch lịch.

**Lý do của từng bài ôn hiện bằng số liệu, viết theo ngôn ngữ giao diện:** khả năng nhớ so với
mục tiêu, số lần quên, có lỗi sai chưa sửa. Câu lý do do phần lõi soạn chỉ có tiếng Anh, nên màn
không dùng.

**Tên điểm trong kế hoạch ôn mở chi tiết điểm, nút ▶ mở buổi ôn.** Xem vì sao một điểm cần ôn
và ôn ngay là hai việc khác nhau; chi tiết điểm ghi ở `docs/design/F11-theo-doi-tien-do.md`.

**Mọi nút học và ôn đưa về cuộc trò chuyện gần nhất của lộ trình.** Một quy tắc cho mọi nút:
học hay ôn đều ở cuộc đang học, cuộc mới chỉ mở khi người học bấm "+" hay "Bắt đầu từ một góc
nhìn mới". Mỗi nút ôn mở một cuộc riêng làm danh sách cuộc trò chuyện của lộ trình rối, và người
học không đoán được mình sẽ vào đâu.

**Dải bài đến hạn ở danh sách lộ trình vào thẳng việc ôn.** Dẫn về trang lộ trình rồi mới có nút
ôn là bắt người học tìm cửa hai lần.

**Không thêm công cụ cho việc ôn.** Ôn dùng lại đặt câu, chấm, chấm tự giải thích của F09, nên kết
quả ôn vào cùng sổ chấm và lịch ôn như lúc học.

## 6. Kiểm thử

- Cuộc trò chuyện lưu chế độ `review` đọc ra là Học; gia sư và nút của người học không nhận
  `review`; cuộc mới xin mở ở `review` thì mở ở Học.
- Tóm tắt dàn ý: hạn ôn từng điểm, lần ôn gần nhất chưa đến hạn và số ngày còn lại, không có lịch
  ôn thì trống.
- Mức ghi nhớ: mức cao làm hạn ôn gần lại, mức thấp giãn ra; các lần trả lời giữ nguyên; đặt lại
  cùng mức thì không đổi gì; ngoài khoảng bị từ chối.
- Kế hoạch ôn: điểm đến hạn, đánh dấu lỗi sai chưa sửa, khả năng nhớ trong 0–1.
- API: lộ trình mới có kế hoạch ôn trống và mức 0,9; đổi mức lưu lại và đọc lại được; mức sai
  trả 422; lộ trình không có trả 404.

## 7. Giới hạn

- Gia sư biết bài đến hạn từng điểm một qua bước tiếp theo, không có danh sách cả buổi.
- Kế hoạch ôn liệt kê mọi điểm đã có lịch ôn, kể cả điểm chưa nắm vững.
- Gửi yêu cầu vào cuộc gần nhất chưa thử với gia sư thật; nếu cuộc đó đang chờ trả lời, yêu cầu
  không được gửi và người học phải bấm lại sau khi trả lời.
- Đơn vị ngày đổi thành giây khi bật chế độ thử của lịch ôn, để thử mà không phải chờ.
