# F08 – Lập lộ trình: ghi chú thiết kế

Ghi chú này viết trong lúc làm F08, làm nguyên liệu cho chương 3 (thiết kế). F08 dựng
lộ trình và dàn ý mà F09 (học một điểm kiến thức) học theo. Thiết kế các bảng nằm ở
`docs/design/co-so-du-lieu.md`; lượt hỏi đáp và vòng trả lời ở `docs/design/F04-tro-chuyen.md`.

Liên quan đặc tả: UC1.1 – Lập lộ trình.

## 1. Vị trí trong kiến trúc

```text
Web (Next.js)
   │  REST /api/v1/learning-paths
   ▼
Backend (FastAPI)
   ├─ Router lộ trình: danh sách, tạo, mở, đổi tên, xóa
   ├─ Đặt tên lộ trình: mô hình cho việc nền
   ├─ Kho lộ trình: một dòng learning_paths cho mỗi lộ trình, theo tài khoản
   └─ Phần lõi lộ trình (không gọi mô hình, không lưu trữ)
         ├─ Dữ liệu: dàn ý, hồ sơ người học, nguồn, mức nắm vững
         ├─ Luật: nắm vững hay chưa, bước tiếp theo, tóm tắt dàn ý
         ├─ Thay đổi: dựng, thêm, sửa dàn ý; ghi hồ sơ; đổi tên
         └─ Quan hệ: điểm tiên quyết, nguồn của từng điểm
   ▼
PostgreSQL: learning_paths, sessions (path_id)
```

## 2. Thành phần

| Thành phần | Loại | Việc |
|---|---|---|
| Router lộ trình | API | Danh sách, tạo từ mục tiêu, mở, đổi tên, xóa |
| Đặt tên lộ trình | Dịch vụ | Một lời gọi ngắn tới mô hình cho việc nền; lỗi hay quá 8 giây thì lấy vế đầu của mục tiêu |
| Kho lộ trình | Dịch vụ | Đọc, ghi trạng thái lộ trình trong một giao dịch có khóa dòng; chỉ trong không gian học của tài khoản |
| Luật lộ trình | Lõi | Điểm đã nắm vững chưa, bước tiếp theo, tóm tắt dàn ý kèm trạng thái từng điểm |
| Thay đổi dàn ý | Lõi | Dựng lại hoặc thêm phần, giữ mã và tiến độ của điểm không đổi; ghi hồ sơ người học; đổi tên |
| Quan hệ giữa các điểm | Lõi | Kiểm tra điểm tiên quyết (có thật, không vòng) và nguồn (có trong lộ trình, không phải mục tiêu) |

## 3. Dữ liệu

Mỗi lộ trình là một dòng `learning_paths`. Mục tiêu và trạng thái là cột riêng; phần
còn lại nằm trong `state`:

| Trường | Nội dung |
|---|---|
| `name` | Tên hiển thị; trống thì lấy tên phần đầu tiên, rồi vế đầu của mục tiêu |
| `emoji` | Biểu tượng của lộ trình |
| `learner_profile` | Đã biết gì, muốn tới đâu, thời gian có, cách học ưa thích, dạy trước hay kiểm tra trước, ghi chú; trống nghĩa là chưa hỏi |
| `sources` | Nguồn của lộ trình: tệp tải lên, cuộc trò chuyện cũ; chừa sẵn kho tài liệu, ghi chép |
| `modules` | Các phần theo thứ tự; mỗi phần có tên, câu "học xong làm được gì" và các điểm kiến thức |
| `mastery_levels` | Độ chính xác có trọng số theo thời gian của mỗi điểm đã được hỏi |
| `qualitative_mastery` | Điểm kiểm bằng tự giải thích: đạt hay chưa |

Mỗi điểm kiến thức có mã, tên, loại (ghi nhớ, quy trình, khái niệm, thiết kế), các điểm
tiên quyết và các nguồn nó dựa vào. Mã phần là `<mã lộ trình>_m<số>`, mã điểm là
`<mã phần>_kp<số>`; mã sinh thêm có đuôi ngẫu nhiên.

Không đổi cấu trúc bảng: `learning_paths`, `assessments` và cột `sessions.path_id` đã có
từ thiết kế dữ liệu.

## 4. Giao tiếp

| Đường | Gửi | Trả |
|---|---|---|
| `GET /api/v1/learning-paths` | | các lộ trình đang dùng, mới đổi trước |
| `POST /api/v1/learning-paths` | mục tiêu (1–2.000 ký tự), biểu tượng | lộ trình vừa tạo, chưa có dàn ý |
| `GET /api/v1/learning-paths/{id}` | | một lộ trình |
| `PATCH /api/v1/learning-paths/{id}` | tên (trống là trả về tên tự suy) | lộ trình sau khi đổi |
| `DELETE /api/v1/learning-paths/{id}` | | `{deleted: true}` |

Một lộ trình trả về gồm: mã, tên, mục tiêu, biểu tượng, trạng thái, số phiên bản, nguồn,
dàn ý kèm trạng thái từng điểm và số đếm (đã nắm vững, đang học, mới, tổng), bước tiếp
theo, hồ sơ người học (trống thì `null`), số cuộc trò chuyện, thời điểm tạo và đổi. Lộ
trình của tài khoản khác trả 404.

## 5. Luồng chính

Tạo lộ trình:

1. Người học gửi mục tiêu và biểu tượng.
2. Mô hình cho việc nền đặt tên từ mục tiêu; không được thì lấy vế đầu của mục tiêu.
3. Lộ trình được lưu trong không gian học mặc định, chưa có dàn ý, phiên bản 1.

Đổi dàn ý (gia sư dựng ở F08 `--tutor`, người học sửa tay ở `--edit`):

1. Kho đọc dòng lộ trình và khóa nó tới hết giao dịch.
2. Dàn ý mới được gán mã: điểm cùng tên và cùng loại với một điểm cũ (và chỉ có một điểm
   như vậy ở cả hai bên) giữ mã cũ; điểm khác nhận mã chưa từng dùng.
3. Các tham chiếu trong yêu cầu (điểm tiên quyết, nguồn) được đổi sang mã cuối cùng, rồi
   cả dàn ý được kiểm tra. Sai thì báo lỗi và không ghi gì.
4. Tiến độ của điểm không còn trong dàn ý bị bỏ; dàn ý mới được ghi, phiên bản tăng 1.

Bước tiếp theo: điểm đầu tiên theo thứ tự dàn ý chưa nắm vững. Điểm mới thì kiểm tra trước,
hoặc dạy trước nếu hồ sơ chọn vậy; điểm đã hỏi mà chưa đạt thì luyện tiếp (ghi nhớ, quy
trình) hoặc kiểm bằng tự giải thích (khái niệm, thiết kế). Hết điểm thì hoàn thành.

## 6. Quyết định thiết kế

- **Bước tiếp theo tính lại mỗi lần, không lưu con trỏ.** Điểm đã nắm vững tự được bỏ qua,
  nên người học đã biết một điểm thì vượt qua ngay khi chứng minh được, và đổi dàn ý không
  làm lệch vị trí đang học.
- **Mã điểm theo nội dung, không theo vị trí.** Đổi thứ tự hay chèn thêm phần không được
  làm tiến độ của điểm này rơi sang điểm khác. Chỉ giữ mã khi tên và loại khớp duy nhất;
  trùng tên thì coi là điểm mới để không đoán sai.
- **Mã đã dùng không cấp lại.** Điểm mới không bao giờ nhận mã từng có tiến độ, kể cả khi
  điểm cũ đã bị xóa.
- **Dựng lại dàn ý không đổi tên lộ trình.** Tên do gia sư đặt khi lộ trình chưa có tên,
  sau đó là của người học; dàn ý là nội dung, tên là lộ trình nào.
- **Tên do mô hình cho việc nền đặt.** Mục tiêu là một câu dài, tên là nhãn ngắn để nhận
  ra trong danh sách. Không bắt người học đặt tên khi tạo; lỗi thì không chặn việc tạo.
- **Hồ sơ người học được gộp, không ghi đè.** Một câu trả lời mới chỉ đổi đúng trường đó.
  Mỗi trường tối đa 600 ký tự vì cả hồ sơ đi vào mọi lượt của gia sư.
- **Cả trạng thái trong một cột JSON, ghi khi đang khóa dòng.** Mỗi lần đổi dàn ý chạm tới
  nhiều phần cùng lúc (mã điểm, tiến độ, quan hệ); một dòng một giao dịch giữ chúng khớp
  nhau. Số phiên bản cho phép từ chối một thay đổi dựa trên bản đã cũ.
- **Xóa lộ trình giữ lại các cuộc trò chuyện của nó,** thành cuộc trò chuyện thường: đó là
  những gì người học đã hỏi và đã được trả lời.
- **Quan hệ giữa các điểm chỉ để mô tả.** Điểm tiên quyết không quyết định thứ tự học; thứ
  tự dàn ý mới quyết định. Chúng chỉ phải hợp lệ.

## 7. Giới hạn

- Mục tiêu tối đa 2.000 ký tự, tên 200 ký tự, biểu tượng 16 ký tự.
- Lộ trình chỉ nằm ở không gian học mặc định cho tới khi có F05.
