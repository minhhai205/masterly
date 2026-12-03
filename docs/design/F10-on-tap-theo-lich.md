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
   │  Kế hoạch ôn và nút "Bắt đầu ôn" ở trang lộ trình; dải bài đến hạn ở danh sách lộ trình
   │  REST /api/v1/learning-paths/{id} (kế hoạch ôn), /review-settings (mức ghi nhớ)
   ▼
Backend (FastAPI)
   ├─ Router lộ trình: đổi chế độ của cuộc trò chuyện sang Ôn (nút của người học);
   │     trả kế hoạch ôn tính tại lúc đọc; đổi mức ghi nhớ mong muốn
   ├─ Gia sư: lời dẫn của chế độ Ôn; công cụ đổi chế độ nhận Ôn;
   │     công cụ đặt câu, chấm tự giải thích từ chối điểm chưa nắm vững khi đang ôn
   └─ Phần lõi lộ trình (không gọi mô hình, không lưu trữ)
         ├─ Chế độ: luật vào chế độ, công cụ nào thuộc chế độ nào
         ├─ Tóm tắt dàn ý: hạn ôn của từng điểm, lần ôn gần nhất sắp tới
         ├─ Kế hoạch ôn: mọi bài ôn với nguy cơ quên, khả năng nhớ tại lúc đọc
         └─ Mức ghi nhớ: đổi mục tiêu, xếp lại hạn ôn từ lần xếp lịch gần nhất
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
| Kế hoạch ôn (lõi) | Dựng lại hàng đợi ôn tại lúc đọc, không lưu: hạn ôn, đến hạn chưa, nguy cơ quên, khả năng nhớ, số lần quên, có lỗi sai chưa sửa |
| Mức ghi nhớ (lõi) | Đổi mục tiêu của cả lộ trình (70–99%); với từng điểm giữ độ bền, tính lại khoảng ôn từ lần xếp lịch gần nhất; dựng lại hàng đợi ôn |
| Đổi mức ghi nhớ | API nhận mức mới, ghi trong giao dịch khóa dòng lộ trình |
| Khung kế hoạch ôn | Trên trang lộ trình, dưới dàn ý: chọn mức ghi nhớ, số bài đến hạn, danh sách bài ôn, tên điểm mở chi tiết điểm, nút ôn ngay từng điểm |
| Nút chính trang lộ trình | Có bài đến hạn thì là "Bắt đầu ôn", mở cuộc mới ở chế độ Ôn |
| Dải bài đến hạn | Trên danh sách lộ trình, khi có bài đến hạn: tổng số bài, số lộ trình, nút vào thẳng buổi ôn của lộ trình đầu tiên |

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

**Vào chế độ Ôn.** Người học bấm nút Ôn, hoặc nói với gia sư là muốn ôn; gia sư đổi chế độ bằng
công cụ như với hai chế độ còn lại. Các nút ôn ở trang lộ trình và danh sách lộ trình mở thẳng
một cuộc mới ở chế độ Ôn (xem "Vào buổi ôn từ các màn").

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

**Vào buổi ôn từ các màn.** Ba lối vào đều mở một cuộc trò chuyện mới ở chế độ Ôn và tự gửi câu
mở đầu thay người học:

| Lối vào | Câu mở đầu |
|---|---|
| Nút chính "Bắt đầu ôn" ở trang lộ trình (có bài đến hạn) | "Hãy ôn các điểm đến hạn hôm nay: …" (tối đa 5 điểm) |
| Nút ▶ của một dòng trong kế hoạch ôn | "Hãy ôn lại …" (chỉ điểm đó, đến hạn hay chưa) |
| Nút "Bắt đầu ôn: <lộ trình>" ở dải bài đến hạn | Như nút chính, cho lộ trình đầu tiên có bài đến hạn |

Câu mở đầu chỉ gửi khi cuộc trò chuyện đã ở chế độ Ôn, nên câu hỏi đầu tiên đi kèm đúng chế độ.

**Đổi mức ghi nhớ.** Người học chọn mức trong khung kế hoạch ôn. Máy chủ khóa dòng lộ trình,
đặt mức mới cho lộ trình và cho trạng thái nhớ của từng điểm, tính lại hạn ôn của từng điểm
từ lần xếp lịch gần nhất, dựng lại hàng đợi ôn, rồi trả lộ trình mới; khung hiện ngay lịch mới.

## 5. Quyết định thiết kế

**Chế độ Ôn chỉ kiểm tra điểm đã nắm vững, và máy chặn điều đó.** Ôn là củng cố điều đã chứng
minh; hỏi một điểm chưa học trong buổi ôn sẽ đẩy người học sang nội dung mới trong một buổi họ
mở ra để củng cố. Chặn ở công cụ thay vì chỉ dặn trong lời dẫn, nên mô hình không vượt qua được.

**Vào chế độ Ôn không cần có bài đến hạn.** Hạn ôn là lời nhắc, không phải điều kiện; người học
luôn được ôn lại điều mình đã nắm vững.

**Chế độ Học vẫn hỏi bài ôn đến hạn trước điểm mới,** thay vì chờ người học chuyển sang Ôn.
Người học hay chỉ bấm học tiếp; để bài ôn chờ tới khi họ tự mở chế độ Ôn thì điểm đó bị quên
dần, và đặc tả yêu cầu ôn trước nội dung mới.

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

**Có bài đến hạn thì nút chính của trang lộ trình mở buổi ôn, không mở cuộc gần nhất.** Bài
đến hạn là việc nên làm trước; một cuộc riêng ở chế độ Ôn giữ buổi ôn tách khỏi buổi học.

**Dải bài đến hạn ở danh sách lộ trình vào thẳng buổi ôn.** Dẫn về trang lộ trình rồi mới có nút
ôn là bắt người học tìm cửa hai lần.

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
- Mức ghi nhớ: mức cao làm hạn ôn gần lại, mức thấp giãn ra; các lần trả lời giữ nguyên; đặt lại
  cùng mức thì không đổi gì; ngoài khoảng bị từ chối.
- Kế hoạch ôn: điểm đến hạn, đánh dấu lỗi sai chưa sửa, khả năng nhớ trong 0–1.
- API: lộ trình mới có kế hoạch ôn trống và mức 0,9; đổi mức lưu lại và đọc lại được; mức sai
  trả 422; lộ trình không có trả 404.

## 7. Giới hạn

- Gia sư biết bài đến hạn từng điểm một qua bước tiếp theo, không có danh sách cả buổi.
- Kế hoạch ôn liệt kê mọi điểm đã có lịch ôn, kể cả điểm chưa nắm vững; chế độ Ôn chỉ hỏi điểm
  đã nắm vững, nên ôn những điểm đó diễn ra trong chế độ Học.
- Đổi mức ghi nhớ tăng phiên bản của lộ trình, nên hộp sửa dàn ý đang mở cùng lúc phải mở lại.
- Đơn vị ngày đổi thành giây khi bật chế độ thử của lịch ôn, để thử mà không phải chờ.
