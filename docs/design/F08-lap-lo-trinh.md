# F08 – Lập lộ trình: ghi chú thiết kế

Ghi chú này viết trong lúc làm F08, làm nguyên liệu cho chương 3 (thiết kế). F08 dựng
lộ trình và dàn ý mà F09 (học một điểm kiến thức) học theo. Thiết kế các bảng nằm ở
`docs/design/co-so-du-lieu.md`; lượt hỏi đáp và vòng trả lời ở `docs/design/F04-tro-chuyen.md`.

Liên quan đặc tả: UC1.1 – Lập lộ trình.

## 1. Vị trí trong kiến trúc

```text
Web (Next.js)
   │  REST /api/v1/learning-paths, /api/v1/sessions?path_id=…
   │  WebSocket /ws: start_turn kèm path_id
   ▼
Backend (FastAPI)
   ├─ Router lộ trình: danh sách, tạo, mở, đổi tên, xóa
   ├─ Bộ chạy lượt: cuộc trò chuyện của lộ trình do gia sư trả lời;
   │     mỗi lộ trình một lượt tại một thời điểm
   ├─ Gia sư: vòng trả lời của F04 với lời dẫn riêng
   │     ├─ Chế độ của cuộc trò chuyện: lập dàn ý (F08), học, ôn (F09)
   │     └─ Công cụ: xem lộ trình, ghi hồ sơ, dựng dàn ý, sửa một phần
   │        (cùng các công cụ của chat: hỏi lại, đọc đính kèm, tìm web)
   ├─ Đặt tên lộ trình: mô hình cho việc nền
   ├─ Kho lộ trình: một dòng learning_paths cho mỗi lộ trình, theo tài khoản
   └─ Phần lõi lộ trình (không gọi mô hình, không lưu trữ)
         ├─ Dữ liệu: dàn ý, hồ sơ người học, nguồn, mức nắm vững
         ├─ Luật: nắm vững hay chưa, bước tiếp theo, tóm tắt dàn ý
         ├─ Thay đổi: dựng, thêm, sửa dàn ý; ghi hồ sơ; đổi tên
         └─ Quan hệ: điểm tiên quyết, nguồn của từng điểm
   ▼
PostgreSQL: learning_paths, sessions (path_id, preferences.learning_mode), turns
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
| Gia sư | Dịch vụ | Chạy lượt của cuộc trò chuyện thuộc lộ trình: vòng trả lời của chat, lời dẫn mở đầu bằng vai gia sư và chế độ của cuộc trò chuyện, thêm bốn công cụ của gia sư |
| Chế độ | Lõi | Lập dàn ý, học, ôn; công cụ nào thuộc chế độ nào. F08 chỉ có lập dàn ý |
| Xem lộ trình (`mastery_status`) | Công cụ | Mục tiêu, nguồn, chế độ, hồ sơ và việc còn phải hỏi; lộ trình chưa có dàn ý thì nói rõ việc của cuộc trò chuyện là bản nháp đầu tiên; đã có thì dàn ý và bước tiếp theo |
| Ghi hồ sơ (`mastery_profile`) | Công cụ | Gộp câu trả lời của người học vào hồ sơ, báo trường nào thật sự đổi |
| Dựng dàn ý (`mastery_build`) | Công cụ | Dựng mới hoặc thêm phần; đọc được cả những dạng dàn ý lệch khuôn mà mô hình nhỏ hay gửi |
| Sửa một phần (`mastery_revise`) | Công cụ | Viết lại, thêm, bớt điểm trong một phần, giữ nguyên câu "học xong làm được gì"; từ chối điểm đã nắm vững và điểm còn là tiên quyết của điểm khác |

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

Cuộc trò chuyện của lộ trình là một dòng `sessions` có `path_id`, nằm trong không gian học
của lộ trình; chế độ của nó lưu ở `sessions.preferences.learning_mode`, mở ra là `outline`.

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

Cuộc trò chuyện:

| Đường | Gửi | Trả |
|---|---|---|
| `GET /api/v1/sessions?path_id=…` | | các cuộc trò chuyện của lộ trình |
| `GET /api/v1/sessions` | | các cuộc trò chuyện không thuộc lộ trình nào |
| `/ws` `start_turn` | thêm `path_id` (chỉ khi chưa có `session_id`) | lượt đầu tiên của một cuộc trò chuyện mới trên lộ trình |

Bắt đầu lượt bị từ chối với `path_not_found` khi lộ trình không có hoặc của tài khoản khác,
và `path_busy` (kèm mã lượt và cuộc trò chuyện đang chạy) khi một cuộc trò chuyện khác của
cùng lộ trình chưa trả lời xong.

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

Một lượt lập dàn ý:

1. Câu hỏi đầu tiên gửi kèm `path_id`: một cuộc trò chuyện mới gắn với lộ trình được tạo, ở
   chế độ lập dàn ý. Các câu sau, kể cả trả lời lại, vẫn do gia sư trả lời.
2. Bắt đầu lượt khóa dòng lộ trình và kiểm tra không có lượt nào đang chạy ở các cuộc trò
   chuyện khác của lộ trình.
3. Lời dẫn mở bằng vai gia sư, rồi việc của chế độ hiện tại, rồi cách một vòng chạy và cách
   làm việc. Máy chủ gắn mã lộ trình, chế độ, cuộc trò chuyện và lượt vào mỗi lời gọi công
   cụ của gia sư; mô hình không tự điền.
4. Gia sư gọi xem lộ trình trước tiên. Hồ sơ còn trống thì đọc nguồn, hỏi bằng thẻ hỏi lại,
   ghi hồ sơ; rồi dựng dàn ý, giải thích từng phần và sửa theo ý người học tới khi xong.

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
- **Gia sư là vòng trả lời của chat với lời dẫn riêng,** không phải một máy trạng thái. Mô
  hình quyết hỏi gì, dựng gì; công cụ và luật quyết điều gì được lưu. Lời dẫn mở bằng vai gia
  sư thay cho vai trò chuyện, để "cuộc trò chuyện này dùng để lập dàn ý" là điều đầu tiên mô
  hình đọc, không phải một ngoại lệ chêm vào giữa lời dẫn của chat. Công cụ của chat vẫn
  giữ nguyên, nên vào lộ trình không mất công cụ nào.
- **Cuộc trò chuyện thuộc lộ trình do máy chủ quyết, không do trình duyệt gửi.** Lượt của
  cuộc trò chuyện có `path_id` luôn chạy bằng gia sư; trình duyệt chỉ chọn lộ trình lúc mở
  cuộc trò chuyện mới. Một cuộc trò chuyện thuộc đúng một lộ trình.
- **Chế độ thuộc cuộc trò chuyện, kiểm lúc gọi công cụ.** Mọi công cụ của gia sư có mặt ở
  mọi lượt; công cụ không thuộc chế độ hiện tại từ chối khi được gọi và nói chế độ nó cần.
  Danh sách công cụ của một lượt cố định từ vòng đầu, nên đây là cách duy nhất để một chế độ
  đổi giữa lượt có hiệu lực ngay (F09).
- **Một lộ trình một lượt tại một thời điểm.** Mọi cuộc trò chuyện của lộ trình cùng đọc và
  sửa một dàn ý; hai lượt chạy song song có thể dựng hai dàn ý chồng lên nhau. Khóa nằm ở
  lúc bắt đầu lượt nên lượt thứ hai bị từ chối ngay, kèm cuộc trò chuyện đang chạy để mở tới.
- **Cuộc trò chuyện của lộ trình không nằm trong danh sách trò chuyện chung,** mà ở trang
  lộ trình: đó là các buổi của một khóa học, không phải những câu hỏi rời.
- **Hồ sơ đọc lại ở mọi vòng.** Xem lộ trình trả hồ sơ mỗi lần, vì hồ sơ phải định hình mọi
  vòng (bắt đầu từ đâu, dài bao nhiêu), không chỉ lúc dựng dàn ý.
- **Dựng dàn ý đọc ý, không bắt đúng khuôn.** Mô hình nhỏ hay gửi `objectives` thay cho
  `modules`, `title` thay cho `name`, chuỗi thay cho đối tượng, hoặc một danh sách phẳng
  không có phần. Từ chối những dạng đó thì lộ trình trống mà người học không biết vì sao.
- **Tạo lộ trình là mở luôn cuộc trò chuyện lập dàn ý và tự gửi câu mở đầu.** Nút người học
  vừa bấm đã là yêu cầu; bắt họ gõ lại "hãy lập dàn ý" là thêm một bước thừa. Cuộc trò chuyện
  mở thêm từ trang lộ trình thì không tự gửi gì.
- **Câu hỏi mở cuộc trò chuyện mới bị từ chối thì không để lại cuộc trò chuyện rỗng.** Khi
  lộ trình đang bận, cuộc trò chuyện vừa tạo cho câu hỏi đó bị xóa ngay.
- **Dàn ý cạnh cuộc trò chuyện và trang lộ trình tải lại sau mỗi câu trả lời,** không qua
  một kênh riêng: đổi dàn ý chỉ xảy ra trong một lượt, nên lúc lượt xong là đủ.
- **Quan hệ giữa các điểm chỉ để mô tả.** Điểm tiên quyết không quyết định thứ tự học; thứ
  tự dàn ý mới quyết định. Chúng chỉ phải hợp lệ.

## 7. Giao diện

| Màn | Nội dung |
|---|---|
| Thanh bên | Mục "Lộ trình"; dưới đó danh sách "Lộ trình của bạn" (biểu tượng, tên), mỗi lộ trình đại diện cho các cuộc trò chuyện của nó. Danh sách trò chuyện chung không có cuộc trò chuyện của lộ trình |
| Danh sách lộ trình | Thẻ từng lộ trình: biểu tượng, tên, mục tiêu, thanh tiến độ, số phần, số điểm đã nắm vững trên tổng, số cuộc trò chuyện; nút "Lộ trình mới"; màn trống mời tạo lộ trình đầu tiên |
| Tạo lộ trình | Hộp thoại: mục tiêu (tối đa 2.000 ký tự) và biểu tượng; nút "Lập dàn ý cùng gia sư". Tạo xong chuyển thẳng vào cuộc trò chuyện mới của lộ trình và tự gửi câu mở đầu "Hãy dùng tài liệu tôi đã chọn và cùng tôi lập dàn ý cho mục tiêu này." |
| Cuộc trò chuyện của lộ trình | Đầu màn: nút về trang lộ trình, biểu tượng, tên, nhãn "Đang lập dàn ý". Giữa: trò chuyện như F04, các bước của gia sư hiện thành dòng (đã đọc lộ trình, đã ghi lại điều bạn kể, đã dựng dàn ý, đã sửa một phần dàn ý). Bên phải (màn rộng): dàn ý với trạng thái từng điểm, cập nhật sau mỗi câu trả lời |
| Trang lộ trình | Tên (đổi tên ngay tại chỗ; để trống là dùng tên gia sư đặt), mục tiêu, nguồn, tiến độ; "Tiếp theo" với điểm kế tiếp và nút lập hoặc chỉnh dàn ý cùng gia sư (mở cuộc trò chuyện gần nhất, chưa có thì mở cuộc mới và tự gửi câu mở đầu); dàn ý theo phần với câu "học xong làm được gì" và loại của từng điểm; "Về bạn" (hồ sơ, chỉ xem); các cuộc trò chuyện của lộ trình và nút mở cuộc mới; xóa lộ trình có hỏi lại |
| Lộ trình đang bận | Câu hỏi bị từ chối trả lại ô nhập, kèm báo "Một cuộc trò chuyện khác của lộ trình này đang được trả lời" và liên kết mở cuộc trò chuyện đó |

Mở một cuộc trò chuyện của lộ trình bằng đường dẫn chat thường thì được chuyển sang trang
cuộc trò chuyện của lộ trình.

## 8. Giới hạn

- Mục tiêu tối đa 2.000 ký tự, tên 200 ký tự, biểu tượng 16 ký tự.
- Lộ trình chỉ nằm ở không gian học mặc định cho tới khi có F05.
- Mỗi phần tối đa 7 điểm khi sửa một phần; mỗi trường của hồ sơ tối đa 600 ký tự.
