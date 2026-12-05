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
   ├─ Router lộ trình: danh sách, tạo kèm nguồn, mở, đổi tên, sửa dàn ý bằng tay, xóa
   ├─ Kho đính kèm (F04): tệp tải lên, bản sao cuộc trò chuyện cũ, mục lục tệp dài
   ├─ Bộ chạy lượt: cuộc trò chuyện của lộ trình do gia sư trả lời;
   │     nguồn của lộ trình đứng đầu bảng đính kèm của mỗi lượt;
   │     mỗi lộ trình một lượt tại một thời điểm
   ├─ Gia sư: vòng trả lời của F04 với lời dẫn riêng
   │     ├─ Chế độ của cuộc trò chuyện: lập dàn ý (F08), học (F09), ôn (F10)
   │     └─ Công cụ: xem lộ trình, ghi hồ sơ, dựng dàn ý, sửa một phần
   │        (cùng các công cụ của chat: hỏi lại, đọc đính kèm, tìm web)
   ├─ Đặt tên lộ trình: mô hình cho việc nền
   ├─ Kho lộ trình: một dòng learning_paths cho mỗi lộ trình, theo tài khoản
   └─ Phần lõi lộ trình (không gọi mô hình, không lưu trữ)
         ├─ Dữ liệu: dàn ý, hồ sơ người học, nguồn, mức nắm vững
         ├─ Luật: nắm vững hay chưa, bước tiếp theo, tóm tắt dàn ý
         ├─ Thay đổi: dựng, thêm, sửa dàn ý (gia sư, bằng tay); ghi hồ sơ; đổi tên
         └─ Quan hệ: điểm tiên quyết, nguồn của từng điểm
   ▼
PostgreSQL: learning_paths, sessions (path_id, preferences.learning_mode), turns
```

## 2. Thành phần

| Thành phần | Loại | Việc |
|---|---|---|
| Router lộ trình | API | Danh sách, tạo từ mục tiêu và nguồn, mở, đổi tên, sửa dàn ý bằng tay, xóa (kèm nguồn chỉ lộ trình dùng) |
| Nguồn của lộ trình | Dịch vụ | Tệp tải lên và bản sao cuộc trò chuyện cũ, giữ trong kho đính kèm; mỗi lượt của gia sư có chúng ở đầu bảng đính kèm, đọc bằng công cụ đọc đính kèm. Kho tài liệu chọn làm nguồn thì gia sư tìm trong kho (F07) |
| Đặt tên lộ trình | Dịch vụ | Một lời gọi ngắn tới mô hình cho việc nền; lỗi hay quá 8 giây thì lấy vế đầu của mục tiêu |
| Kho lộ trình | Dịch vụ | Đọc, ghi trạng thái lộ trình trong một giao dịch có khóa dòng; chỉ trong không gian học của tài khoản |
| Luật lộ trình | Lõi | Điểm đã nắm vững chưa, bước tiếp theo, tóm tắt dàn ý kèm trạng thái từng điểm |
| Thay đổi dàn ý | Lõi | Dựng lại hoặc thêm phần, giữ mã và tiến độ của điểm không đổi; nhận dàn ý sửa tay sau khi kiểm chặt từng mục; ghi hồ sơ người học; đổi tên |
| Quan hệ giữa các điểm | Lõi | Kiểm tra điểm tiên quyết (có thật, không vòng) và nguồn (có trong lộ trình, không phải mục tiêu) |
| Gia sư | Dịch vụ | Chạy lượt của cuộc trò chuyện thuộc lộ trình: vòng trả lời của chat, lời dẫn mở đầu bằng vai gia sư và chế độ của cuộc trò chuyện, thêm bốn công cụ của gia sư |
| Chế độ | Lõi | Lập dàn ý, học, ôn; công cụ nào thuộc chế độ nào. F08 chỉ có lập dàn ý |
| Xem lộ trình (`mastery_status`) | Công cụ | Mục tiêu, nguồn (kèm mã để đọc, hay tên kho để tìm; nguồn không còn thì báo không đọc được), chế độ, hồ sơ và việc còn phải hỏi; lộ trình chưa có dàn ý thì nói rõ việc của cuộc trò chuyện là bản nháp đầu tiên; đã có thì dàn ý và bước tiếp theo |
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
| `learner_profile` | Đã biết gì, muốn tới đâu, thời gian có, cách học ưa thích, ghi chú; trống nghĩa là chưa hỏi |
| `sources` | Nguồn của lộ trình theo thứ tự chọn: mục tiêu (luôn đứng đầu), tệp tải lên, kho tài liệu (cả kho hay một tài liệu trong kho), cuộc trò chuyện cũ; mỗi nguồn có mã, tên và mã đính kèm hay mã kho chứa nội dung. Chừa sẵn ghi chép |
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
| `POST /api/v1/learning-paths` | mục tiêu (1–2.000 ký tự), biểu tượng, nguồn (tối đa 16: tệp theo mã đính kèm, kho theo mã kèm mã tài liệu nếu chỉ chọn một tài liệu, cuộc trò chuyện theo mã) | lộ trình vừa tạo, chưa có dàn ý |
| `GET /api/v1/learning-paths/{id}` | | một lộ trình |
| `PATCH /api/v1/learning-paths/{id}` | tên (trống là trả về tên tự suy) | lộ trình sau khi đổi |
| `PUT /api/v1/learning-paths/{id}/outline` | số phiên bản lúc đọc, cả dàn ý: các phần (mã nếu đã có, tên, câu "học xong làm được gì") và điểm (mã nếu đã có, tên, loại, điểm tiên quyết, nguồn) | lộ trình sau khi lưu |
| `DELETE /api/v1/learning-paths/{id}` | | `{deleted: true}`; tệp và bản sao làm nguồn bị xóa theo, trừ khi một câu hỏi cũng dùng |

Cuộc trò chuyện:

| Đường | Gửi | Trả |
|---|---|---|
| `GET /api/v1/sessions?path_id=…` | | các cuộc trò chuyện của lộ trình |
| `GET /api/v1/sessions` | | các cuộc trò chuyện không thuộc lộ trình nào |
| `/ws` `start_turn` | thêm `path_id` (chỉ khi chưa có `session_id`) | lượt đầu tiên của một cuộc trò chuyện mới trên lộ trình |

Lưu dàn ý sửa tay bị từ chối với 409 `stale` khi lộ trình đã đổi từ lúc đọc, 409 `path_busy` khi
một cuộc trò chuyện của lộ trình đang được trả lời, 422 kèm lý do khi dàn ý không hợp lệ (không
có phần, phần không tên hoặc không có điểm, tên điểm dưới 2 ký tự, loại lạ, quá 20 phần hoặc quá
7 điểm một phần, tiên quyết hay nguồn không có). Bị từ chối thì không gì thay đổi.

Tạo lộ trình bị từ chối (422, mã trong `detail`) khi một tệp không có (`attachment_not_found`),
không phải tài liệu (`not_a_document`), hay cuộc trò chuyện không có (`conversation_not_found`);
khi đó không bản sao nào được giữ lại.

Bắt đầu lượt bị từ chối với `path_not_found` khi lộ trình không có hoặc của tài khoản khác,
và `path_busy` (kèm mã lượt và cuộc trò chuyện đang chạy) khi một cuộc trò chuyện khác của
cùng lộ trình chưa trả lời xong.

Một lộ trình trả về gồm: mã, tên, mục tiêu, biểu tượng, trạng thái, số phiên bản, nguồn,
dàn ý kèm trạng thái từng điểm và số đếm (đã nắm vững, đang học, mới, tổng), bước tiếp
theo, hồ sơ người học (trống thì `null`), số cuộc trò chuyện, thời điểm tạo và đổi. Lộ
trình của tài khoản khác trả 404.

## 5. Luồng chính

Tạo lộ trình:

1. Người học viết mục tiêu, chọn biểu tượng, rồi chọn nguồn: tải tệp lên (tệp được đọc và
   làm mục lục ngay lúc tải, như đính kèm của F04), chọn kho tài liệu và chọn cuộc trò
   chuyện cũ. Bỏ qua bước nguồn cũng được.
2. Máy chủ kiểm từng tệp và từng kho, sao chép từng cuộc trò chuyện như nó đang là.
3. Mô hình cho việc nền đặt tên từ mục tiêu và tên các nguồn; không được thì lấy vế đầu của
   mục tiêu.
4. Lộ trình được lưu trong không gian học mặc định, chưa có dàn ý, phiên bản 1.

Đổi dàn ý (gia sư dựng hoặc người học sửa tay):

1. Kho đọc dòng lộ trình và khóa nó tới hết giao dịch. Sửa tay còn kiểm phiên bản lúc đọc và
   không có lượt nào đang chạy ở các cuộc trò chuyện của lộ trình.
2. Dàn ý mới được gán mã. Gia sư dựng lại cả dàn ý: điểm cùng tên và cùng loại với một điểm cũ
   (và chỉ có một điểm như vậy ở cả hai bên) giữ mã cũ. Sửa tay và sửa một phần gửi kèm mã:
   điểm giữ mã khi tên và loại không đổi, đổi tên hay đổi loại thì là điểm mới. Mọi điểm khác
   nhận mã chưa từng dùng.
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
4. Các nguồn còn giữ của lộ trình đứng đầu bảng đính kèm, tách khỏi những gì người học đính
   kèm vào câu hỏi; nội dung không gửi kèm, gia sư đọc phần cần bằng công cụ đọc đính kèm
   (tệp dài thì xem mục lục trước).
5. Gia sư gọi xem lộ trình trước tiên. Hồ sơ còn trống thì đọc nguồn, hỏi bằng thẻ hỏi lại,
   ghi hồ sơ; rồi dựng dàn ý, giải thích từng phần và sửa theo ý người học tới khi xong.

Bước tiếp theo: điểm đầu tiên theo thứ tự dàn ý chưa nắm vững. Điểm mới thì dạy trước rồi
mới kiểm tra; điểm đã hỏi mà chưa đạt thì luyện tiếp (ghi nhớ, quy
trình) hoặc kiểm bằng tự giải thích (khái niệm, thiết kế). Hết điểm thì hoàn thành.

## 6. Quyết định thiết kế

Dữ liệu và mã:

- **Cả trạng thái trong một cột JSON, ghi khi đang khóa dòng.** Mỗi lần đổi dàn ý chạm tới
  nhiều phần cùng lúc (mã điểm, tiến độ, quan hệ); một dòng một giao dịch giữ chúng khớp
  nhau. Số phiên bản cho phép từ chối một thay đổi dựa trên bản đã cũ.
- **Mã điểm theo nội dung, không theo vị trí.** Đổi thứ tự hay chèn thêm phần không được
  làm tiến độ của điểm này rơi sang điểm khác. Gia sư dựng lại cả dàn ý thì chỉ giữ mã khi tên
  và loại khớp duy nhất, trùng tên thì coi là điểm mới để không đoán sai; sửa tay và sửa một
  phần gửi kèm mã, giữ mã khi tên và loại không đổi.
- **Đổi tên hay đổi loại một điểm là điểm mới.** Tiến độ của "Định nghĩa giới hạn" không nên
  đi theo khi nó thành "Tính giới hạn bằng quy tắc L'Hôpital"; đổi chỗ thì giữ.
- **Mã đã dùng không cấp lại.** Điểm mới không bao giờ nhận mã từng có tiến độ, kể cả khi
  điểm cũ đã bị xóa.
- **Bước tiếp theo tính lại mỗi lần, không lưu con trỏ.** Điểm đã nắm vững tự được bỏ qua,
  nên người học đã biết một điểm thì vượt qua ngay khi chứng minh được, và đổi dàn ý không
  làm lệch vị trí đang học.
- **Quan hệ giữa các điểm chỉ để mô tả.** Điểm tiên quyết không quyết định thứ tự học; thứ
  tự dàn ý mới quyết định. Chúng chỉ phải hợp lệ.
- **Điểm mới luôn dạy trước rồi mới kiểm tra.** Kiểm tra trước một điểm chưa học thì người
  mới chỉ bị hỏi điều mình chưa biết. Những gì đã biết người học nói ngay ở câu hỏi đầu, nên
  hồ sơ không còn lựa chọn thứ tự này; điểm đã biết thì hoãn được.
- **Hỏi cách dạy kèm ví dụ.** Gia sư hỏi theo ý "Bạn muốn mình dạy theo kiểu nào, như đi từ
  ví dụ trước hay lý thuyết trước, giải thích kỹ hay ngắn gọn?". Hỏi mở hoàn toàn thì người
  mới không biết trả lời gì.
- **Hồ sơ người học được gộp, không ghi đè.** Một câu trả lời mới chỉ đổi đúng trường đó.
  Mỗi trường tối đa 600 ký tự vì cả hồ sơ đi vào mọi lượt của gia sư.

Tên lộ trình:

- **Tên do mô hình cho việc nền đặt.** Mục tiêu là một câu dài, tên là nhãn ngắn để nhận
  ra trong danh sách. Không bắt người học đặt tên khi tạo; lỗi thì không chặn việc tạo.
- **Dựng lại dàn ý không đổi tên lộ trình.** Tên do gia sư đặt khi lộ trình chưa có tên,
  sau đó là của người học; dàn ý là nội dung, tên là lộ trình nào.

Gia sư và lượt:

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

Nguồn:

- **Nguồn của lộ trình là đính kèm có sẵn từ đầu.** Cách đọc, mục lục tệp dài và cách báo
  phần chưa đọc dùng chung với F04, nên gia sư đọc tài liệu đúng như chat đọc tệp đính kèm.
  Gia sư đọc phần cần cho từng quyết định, không đọc hết trước.
- **Cuộc trò chuyện cũ được sao chép lúc tạo,** như khi đính kèm vào câu hỏi: dàn ý dựng từ
  những gì người học đã thấy, không đổi theo khi cuộc trò chuyện đó được hỏi tiếp.
- **Tệp tải lên khi tạo và bản sao cuộc trò chuyện thuộc riêng lộ trình,** nên xóa lộ trình
  thì xóa theo; để lại thì chúng thành dữ liệu không ai thấy và không ai dọn. Cuộc trò chuyện
  gốc không bị đụng. Kho và tài liệu chọn từ kho (F07) ở lại kho.
- **Xóa lộ trình xóa luôn các cuộc trò chuyện của nó,** cùng tệp đính kèm chỉ chúng dùng.
  Chúng là buổi lập dàn ý, học, ôn của chính lộ trình đó; để lại thì thành những cuộc trò
  chuyện lẻ không gắn với gì. Hộp xác nhận nói số cuộc trò chuyện sẽ mất. Đang có cuộc được
  trả lời thì từ chối, như học lại từ đầu.
- **Không báo nguồn mà dàn ý chưa dùng.** Lời dẫn đã yêu cầu gia sư đưa mọi nguồn vào ít
  nhất một phần, và người học đã chọn nguồn thì gần như cần dùng hết.

Sửa dàn ý bằng tay:

- **Lưu cả dàn ý cùng một lúc, kèm số phiên bản lúc mở.** Gia sư có thể đổi dàn ý trong lúc
  người học đang sửa; lưu đè sẽ xóa mất thay đổi đó, nên bản đã cũ bị từ chối và người học mở
  lại để sửa trên bản mới. Đang có lượt chạy thì cũng từ chối, vì gia sư có thể đang sửa.
- **Kiểm chặt, không âm thầm bỏ mục nào.** Dàn ý của mô hình được đọc dễ dãi (bỏ mục hỏng,
  giữ phần dùng được); dàn ý người học bấm lưu thì hoặc lưu đúng như vậy, hoặc báo mục nào sai.
- **Giữ và cho sửa câu "học xong làm được gì" của từng phần,** vì gia sư dựa vào câu đó khi
  sửa một phần; mất nó thì những lần sửa sau không còn mốc.
- **Xóa một điểm thì bỏ nó khỏi tiên quyết của các điểm khác,** thay vì từ chối lưu: xóa nó là
  câu trả lời của người học cho các quan hệ đó.
- **Hộp thoại nói trước điều gì giữ, điều gì mất tiến độ,** vì đổi tên một điểm trông như một
  sửa nhỏ nhưng làm điểm đó tính lại từ đầu.

Giao diện:

- **Cuộc trò chuyện của lộ trình gom dưới tên lộ trình ở thanh bên,** không lẫn với những câu
  hỏi rời: đó là các buổi của một khóa học. Các nhóm đứng đầu danh sách, lộ trình mới dùng ở
  trên, thu gọn được; danh sách trò chuyện thường tải dần từng trang nên nhóm không xen vào
  giữa, và chưa có kéo thả để tự sắp thứ tự.
- **Dàn ý nằm bên trái cuộc trò chuyện và chỉ hiện trên màn rộng.** Dàn ý là bản đồ của buổi
  học, đọc trước rồi mới tới trò chuyện; màn hẹp hơn 1280 px không đủ chỗ cho cả hai, và trang
  lộ trình vẫn hiện đủ dàn ý.
- **Dàn ý cạnh cuộc trò chuyện và trang lộ trình tải lại sau mỗi câu trả lời,** không qua
  một kênh riêng: đổi dàn ý chỉ xảy ra trong một lượt hoặc khi người học lưu, nên lúc đó là đủ.

## 7. Giao diện

| Màn | Nội dung |
|---|---|
| Thanh bên | Mục "Lộ trình"; trong "Cuộc trò chuyện", mỗi lộ trình có cuộc trò chuyện là một nhóm (biểu tượng, tên dẫn tới trang lộ trình, nút thu gọn được nhớ lại), hiện 5 cuộc rồi "Xem thêm"; dưới các nhóm là cuộc trò chuyện thường |
| Danh sách lộ trình | Thẻ từng lộ trình: biểu tượng, tên, mục tiêu, thanh tiến độ, số phần, số điểm đã nắm vững trên tổng, số cuộc trò chuyện; nút "Lộ trình mới"; màn trống mời tạo lộ trình đầu tiên |
| Tạo lộ trình | Hộp thoại hai bước. Mục tiêu: mục tiêu (tối đa 2.000 ký tự) và biểu tượng. Tài liệu: thẻ "Tệp" (tải lên hay kéo thả, mỗi tệp hiện lúc đang đọc, lỗi kèm lý do, bỏ được), thẻ "Kho tài liệu" (F07: cả kho hay mở kho chọn từng tài liệu) và thẻ "Cuộc trò chuyện" (tìm, đánh dấu nhiều cuộc), số đã chọn, tối đa 16; nút "Lập dàn ý cùng gia sư" chờ tệp đọc xong. Đóng hộp thoại thì tệp đã tải bị bỏ. Tạo xong chuyển thẳng vào cuộc trò chuyện mới của lộ trình và tự gửi câu mở đầu "Hãy dùng tài liệu tôi đã chọn và cùng tôi lập dàn ý cho mục tiêu này." |
| Cuộc trò chuyện của lộ trình | Đầu màn: nút về trang lộ trình, biểu tượng, tên, ba nút chế độ (F09). Giữa: trò chuyện như F04, các bước của gia sư hiện thành dòng (đã đọc lộ trình, đã ghi lại điều bạn kể, đã dựng dàn ý, đã sửa một phần dàn ý). Bên trái (màn rộng từ 1280 px): dàn ý với trạng thái từng điểm, cập nhật sau mỗi câu trả lời, thu gọn thành một dải hẹp và nhớ lại lần sau; màn hẹp hơn nhường chỗ cho trò chuyện |
| Sửa dàn ý | Nút "Sửa dàn ý" cạnh "Xóa lộ trình" mở hộp thoại: cảnh báo đổi tên, đổi loại, xóa điểm thì tính lại từ đầu; mỗi phần có số thứ tự, tên, câu "học xong làm được gì", nút lên xuống, xóa; mỗi điểm có tên, loại, nút lên xuống, xóa; thêm điểm (tối đa 7 một phần), thêm phần (tối đa 20). Mục sai được tô đỏ kèm lý do và nút Lưu khóa lại. Lưu xong trang và dàn ý cạnh cuộc trò chuyện tải lại |
| Trang lộ trình | Tên (đổi tên ngay tại chỗ; để trống là dùng tên gia sư đặt), mục tiêu, tối đa 5 nguồn (bấm nguồn là kho thì mở kho đó), tiến độ; "Tiếp theo" với điểm kế tiếp và lý do (F11); chưa có dàn ý thì nút "Lập dàn ý cùng gia sư" (mở cuộc trò chuyện gần nhất, chưa có thì mở cuộc mới và tự gửi câu mở đầu), có rồi thì nút học tiếp (F09); dàn ý theo phần với câu "học xong làm được gì" và loại của từng điểm, bấm điểm mở chi tiết, xem dạng Bảng (F11); kế hoạch ôn dưới dàn ý (F10); "Về bạn" (hồ sơ, chỉ xem); các cuộc trò chuyện của lộ trình và nút mở cuộc mới; sửa dàn ý bằng tay; học lại từ đầu (F11); xóa lộ trình có hỏi lại, nêu số cuộc trò chuyện bị xóa theo |
| Lộ trình đang bận | Câu hỏi bị từ chối trả lại ô nhập, kèm báo "Một cuộc trò chuyện khác của lộ trình này đang được trả lời" và liên kết mở cuộc trò chuyện đó |

Mở một cuộc trò chuyện của lộ trình bằng đường dẫn chat thường thì được chuyển sang trang
cuộc trò chuyện của lộ trình.

## 8. Giới hạn

- Mục tiêu tối đa 2.000 ký tự, tên 200 ký tự, biểu tượng 16 ký tự.
- Tối đa 16 nguồn. Nguồn chỉ là tệp có chữ và cuộc trò chuyện; ảnh không làm nguồn được.
  Nguồn chọn lúc tạo, chưa thêm bớt được sau đó.
- Dàn ý tối đa 20 phần khi sửa tay; mỗi phần tối đa 7 điểm khi sửa tay và khi gia sư sửa một
  phần.
- Mỗi trường của hồ sơ người học tối đa 600 ký tự.
- Lộ trình chỉ nằm ở không gian học mặc định cho tới khi có F05.
