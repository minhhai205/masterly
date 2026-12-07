# F04 – Trò chuyện với AI: ghi chú thiết kế

Ghi chú này viết trong lúc làm F04, làm nguyên liệu cho chương 3 (thiết kế).
F04 dựng lượt hỏi đáp mà các chức năng sau dùng lại: học theo lộ trình (F08, F09) chạy
trên cùng vòng trả lời, chỉ thêm công cụ và lời dẫn riêng. Thiết kế các bảng nằm ở
`docs/design/co-so-du-lieu.md`; lớp gọi dịch vụ AI ở `docs/design/F03-cau-hinh-dich-vu.md`.

Liên quan đặc tả: UC2.1 – Trò chuyện với AI.

## 1. Vị trí trong kiến trúc

```text
Trình duyệt
   │  Màn trò chuyện: một kết nối WebSocket cho mọi cuộc trò chuyện đang mở
   ▼
Ứng dụng web (proxy chuyển /api và /ws sang backend)
   ▼
Backend
   ├─ Router trò chuyện (/ws): nhận lệnh, gửi sự kiện của lượt
   ├─ Router cuộc trò chuyện (/api/v1/sessions): danh sách, mở, tìm, đổi tên, lưu trữ, xóa
   ├─ Router mô hình (/api/v1/models): các mô hình chọn được
   ├─ Router đính kèm (/api/v1/attachments): tải lên, tải về, bỏ
   ├─ Bộ chạy lượt: lưu câu hỏi, chạy lượt thành tác vụ riêng, lưu câu trả lời
   ├─ Ghép ngữ cảnh: lịch sử trong ngân sách, phần cũ được tóm tắt; mục đính kèm
   ├─ Vòng trả lời: gọi mô hình, gọi công cụ nếu cần, viết câu trả lời
   │     └─ Công cụ: tìm web, đọc trang, đọc đính kèm, hỏi lại người học
   ├─ Kho trò chuyện: cuộc trò chuyện, tin nhắn, lượt, sự kiện của một tài khoản
   └─ Kho đính kèm: tệp gốc, phần chữ, mục lục của tệp dài, bản ghi của một tài khoản
   ▼
PostgreSQL: sessions, messages, turns, turn_events
Lớp lưu tệp: mục đính kèm
Bên ngoài: nhà cung cấp mô hình, dịch vụ tìm kiếm, trang web
```

- REST dùng để đọc những gì đã lưu. WebSocket dùng để chạy lượt: backend đẩy sự kiện
  liên tục và nhận lệnh dừng ngay giữa lúc trả lời.
- Lượt chạy độc lập với kết nối. Đóng trang chỉ bớt một người nghe; mở lại thì nhận
  tiếp từ sự kiện cuối đã có.

## 2. Thành phần

| Thành phần | Tầng | Làm gì |
|---|---|---|
| Router trò chuyện | API | Xác thực kết nối, kiểm tra từng lệnh, gửi sự kiện; kiểm tra lại tài khoản trước mỗi lượt |
| Router cuộc trò chuyện | API | Danh sách, tìm kiếm, mở, đổi tên, lưu trữ, khôi phục, xóa cuộc trò chuyện; xem các bước phía sau một câu trả lời |
| Router mô hình | API | Tên, nhà cung cấp và độ dài ngữ cảnh của các mô hình trong nhóm |
| Router đính kèm | API | Nhận tệp, trả tệp gốc, bỏ mục chưa gửi |
| Bộ chạy lượt | Dịch vụ | Bắt đầu, trả lời lại, dừng, chờ người học, theo dõi lượt; gom sự kiện ghi theo đợt; lưu phần đang viết khi dừng hay khi máy chủ tắt |
| Kho trò chuyện | Dịch vụ | Đọc, ghi bốn bảng, luôn giới hạn trong không gian học của tài khoản |
| Ghép ngữ cảnh | Dịch vụ | Chọn phần lịch sử gửi cho mô hình theo nhánh đang hỏi; tóm tắt phần cũ |
| Kệ đính kèm | Dịch vụ | Các mục đính kèm trên nhánh đang hỏi: liệt kê, chữ hoặc mục lục đi cùng câu hỏi, đọc từng phần, ảnh |
| Vòng trả lời | Dịch vụ | Một vòng lặp cho mỗi câu hỏi: gọi mô hình, chạy công cụ được gọi, lặp tới khi mô hình viết câu trả lời (tối đa 8 vòng theo mặc định) |
| Trình khách mô hình và chạy công cụ | Dịch vụ | Giữ kết nối tới nhà cung cấp, chạy nhiều công cụ song song, đọc dòng trả lời theo luồng |
| Công cụ tìm web | Dịch vụ | Tìm bằng dịch vụ chủ nhóm đã chọn (F03), trả về các kết quả có số; dịch vụ lỗi thì chuyển sang dịch vụ khác đã cấu hình |
| Công cụ đọc trang | Dịch vụ | Tải một trang công khai, lấy phần nội dung chính thành Markdown |
| Sổ trích dẫn | Dịch vụ | Đánh số các trang web tìm được, một số cho mỗi trang trong cả cuộc trò chuyện |
| Công cụ đọc đính kèm | Dịch vụ | Đọc từ một trang, một vị trí, hoặc quanh một cụm từ; xem lại mục lục của tệp dài |
| Công cụ hỏi lại | Dịch vụ | Kiểm tra và chuẩn hóa thẻ câu hỏi (1–4 câu, mỗi câu có lựa chọn), yêu cầu dừng lượt |
| Kho đính kèm | Dịch vụ | Kiểm tra loại và kích thước, rút chữ, lập mục lục cho tệp dài, lưu theo tài khoản qua lớp lưu tệp |
| Mục lục tệp dài | Dịch vụ | Chia phần chữ của tệp dài thành từng đoạn, mô hình cho việc nền tóm mỗi đoạn vài dòng kèm trang và vị trí |
| Bộ rút chữ | Tiến trình riêng | PDF, Word, PowerPoint, Excel, văn bản và mã nguồn; giữ dấu trang |
| Đặt tên cuộc trò chuyện | Dịch vụ | Sinh tên sau câu trả lời đầu tiên, bằng mô hình cho việc nền; câu đầu bị dừng hoặc lỗi thì lấy phần đầu câu hỏi |
| Ô chọn mô hình | Web | Danh sách mô hình ở thanh chat; nhớ lựa chọn theo cuộc trò chuyện |
| Kết nối trò chuyện | Web | Tự nối lại, gửi tín hiệu giữ kết nối, xin phát lại sự kiện còn thiếu |
| Danh sách cuộc trò chuyện | Web | Giữ danh sách của không gian học đang mở, cập nhật theo sự kiện của lượt |
| Trạng thái cuộc trò chuyện | Web | Áp sự kiện lên cuộc trò chuyện, giữ mọi nhánh đã sửa |
| Màn trò chuyện | Web | Danh sách tin nhắn, ô nhập, câu trả lời đang viết (Markdown, công thức, khối mã) |
| Các bước và trích dẫn | Web | Đặt các bước vào đúng chỗ trong câu trả lời; đổi số trích dẫn thành liên kết; liệt kê nguồn |
| Thẻ câu hỏi | Web | Hiện dần khi mô hình đang viết, nhận lựa chọn, rồi hiện lại những gì đã trả lời |
| Bảng tài nguyên | Web | Nút "Tài nguyên" mở bảng: đính kèm tệp, các loại tài nguyên có bảng chọn riêng (kho tài liệu); chip những gì đã chọn trên ô nhập; thu nhỏ ảnh trước khi gửi; kéo thả, dán |

Chỗ nối chừa sẵn: khối bộ nhớ người học trong lời dẫn (F06); thêm loại tài nguyên vào bảng
tài nguyên (ghi chép F14); khối kho tài liệu trong lời dẫn và mục Kho tài liệu trong bảng tài
nguyên (F07); phần mở rộng của vòng trả lời (công cụ, lời dẫn riêng) cho lộ trình.

## 3. Dữ liệu

| Bảng | Dùng ở F04 |
|---|---|
| `sessions` | Cuộc trò chuyện, gắn với không gian học. Chưa có bộ chọn không gian (F05) nên cuộc trò chuyện mới vào không gian mặc định. `archived_at` có giá trị là đã lưu trữ. `preferences` giữ mô hình đã chọn |
| `messages` | Câu hỏi và câu trả lời. `parent_id` trỏ tới tin nhắn trước nó trên cùng nhánh; sửa câu hỏi hay trả lời lại thì thêm một tin nhắn cùng cha |
| `turns` | Một lần trả lời: trạng thái, loại lỗi, có thử lại được không, câu trả lời sinh ra |
| `turn_events` | Các sự kiện của lượt, đánh số `seq` từ 1, để phát lại |

Nguồn (số, địa chỉ, tên trang) và tên mô hình của một câu trả lời lưu trong phần phụ của
tin nhắn đó.
Các bước đã làm không lưu riêng: chúng đọc lại từ sự kiện của lượt.

Câu hỏi giữ bản ghi của các mục đính kèm (mã, loại, tên, kích thước, số trang) trong
phần phụ của tin nhắn. Nội dung nằm ở lớp lưu tệp, theo tài khoản:

| Khóa | Nội dung |
|---|---|
| `<nhóm>/<tài khoản>/attachments/<mã>.<đuôi>` | Tệp gốc |
| `…/<mã>.text` | Phần chữ, tối đa 500.000 ký tự; ảnh không có |
| `…/<mã>.outline` | Mục lục của tệp dài; bản ghi đánh dấu khi có |
| `…/<mã>.record` | Bản ghi, ghi sau cùng |

Phần riêng của mô hình (tin nhắn đầy đủ của lượt, trạng thái suy luận mà nhà cung cấp
yêu cầu gửi lại) nằm trong phần phụ của câu trả lời và không bao giờ gửi ra trình duyệt.

Trạng thái của lượt:

```text
running ◄──► waiting_input   AI hỏi lại; người học trả lời thì về running
   │
   ├──────► completed   có câu trả lời
   │
   ├──────► cancelled   người học dừng; giữ phần đã viết
   └──────► failed      lỗi nhà cung cấp, chưa cấu hình mô hình, câu trả lời rỗng,
                        hoặc máy chủ khởi động lại; giữ phần đã viết nếu có
```

Từ `waiting_input` cũng có thể sang `cancelled`, `failed`. Lượt đang chờ vẫn là lượt
chưa xong, nên cuộc trò chuyện không nhận câu hỏi mới. `queued` có trong bảng cho các
phần sau; hiện lượt bắt đầu thẳng ở `running`.

Câu trả lời của người học cho thẻ câu hỏi nằm trong sự kiện của lượt, không phải một tin
nhắn riêng.

## 4. Giao tiếp

### 4.1. REST

Mọi đường cần phiên đăng nhập; cuộc trò chuyện hay mục đính kèm của tài khoản khác trả về
404.

| Đường API | Vào | Ra |
|---|---|---|
| `GET /api/v1/sessions` | không gian học (tùy chọn), phân trang | cuộc trò chuyện chưa lưu trữ, mới nhất trước |
| `GET /api/v1/sessions/search` | từ khóa | cuộc trò chuyện có tên hoặc tin nhắn chứa từ khóa, kèm đoạn trích |
| `GET /api/v1/sessions/archived` | không gian học (tùy chọn), phân trang | cuộc trò chuyện đã lưu trữ, mới lưu trữ trước |
| `POST /api/v1/sessions/{id}/archive` | | đã lưu trữ; lượt chưa xong (kể cả đang chờ người học) thì 409 |
| `POST /api/v1/sessions/{id}/restore` | | đã khôi phục |
| `PATCH /api/v1/sessions/{id}` | tên mới (1–100 ký tự, bỏ khoảng trắng hai đầu) | tên đã lưu |
| `DELETE /api/v1/sessions/{id}` | | đã xóa cùng tin nhắn, lượt, sự kiện; tệp đính kèm không còn câu hỏi hay lộ trình nào dùng thì xóa theo; lượt chưa xong thì 409 |
| `GET /api/v1/sessions/{id}` | | cuộc trò chuyện, mọi tin nhắn (mọi nhánh), lượt đang chạy; lượt lỗi chưa có câu trả lời gắn vào câu hỏi của nó |
| `GET /api/v1/sessions/{id}/messages/{message_id}/events` | vị trí bắt đầu | từng trang sự kiện phía sau câu trả lời |
| `GET /api/v1/models` | | các mô hình của nhóm, đánh dấu mô hình mặc định; không có khóa hay địa chỉ |
| `POST /api/v1/attachments` | tệp | bản ghi; bị từ chối thì kèm mã lý do (trống, quá lớn, loại chưa hỗ trợ, không đọc được, có mật khẩu, không có chữ) |
| `GET /api/v1/attachments/{id}` | | tệp gốc |
| `DELETE /api/v1/attachments/{id}` | | đã bỏ; đã thuộc một câu hỏi thì 409 |

### 4.2. WebSocket `/ws`

Lệnh nào cũng kèm `protocol_version`; lệnh lạ, sai trường hoặc sai phiên bản bị từ chối
và kết nối vẫn giữ.

| Lệnh | Vào | Tác dụng |
|---|---|---|
| `start_turn` | câu hỏi (tối đa 100.000 ký tự), cuộc trò chuyện và tin nhắn cha (tùy chọn), tối đa 10 mục đính kèm, mô hình | Lưu câu hỏi, chạy lượt, theo dõi lượt. Không có cuộc trò chuyện thì tạo mới |
| `regenerate` | cuộc trò chuyện, mô hình | Trả lời lại câu hỏi cuối |
| `subscribe_turn`, `unsubscribe` | lượt, `seq` cuối đã có | Nhận các sự kiện còn thiếu rồi theo dõi tiếp; thôi theo dõi |
| `cancel_turn` | lượt | Dừng, trả về có nhận lệnh không |
| `submit_reply` | lượt; câu trả lời cho từng câu, hoặc một đoạn chữ chung (tối đa 4.000 ký tự) | Trả lời thẻ câu hỏi, trả về có nhận không |
| `check_active_turn` | cuộc trò chuyện | Lượt đang chạy, nếu có |
| `ping` | | `pong` |

Mô hình để trống nghĩa là mô hình mặc định của nhóm; bỏ hẳn trường này thì cuộc trò chuyện
giữ mô hình đang dùng.

Sự kiện chính của một lượt: `session` (mã cuộc trò chuyện, lượt, câu hỏi), `content`
(một đoạn câu trả lời), `progress`, `tool_call`, `tool_result`, `error` (lỗi làm hỏng
lượt, kèm mã), `done` (trạng thái cuối, mã câu trả lời, tên mô hình), `session_meta` (tên mới của
cuộc trò chuyện, có thể đến sau `done`).

Sự kiện của công cụ: `tool_call` mang tên công cụ, từ khóa, địa chỉ hoặc mục được đọc, và
vị trí trong câu trả lời; `tool_result` mang kết quả có thành công không, các nguồn tìm
được hoặc tên mục đã đọc, và dịch vụ tìm kiếm không trả lời nếu phải dùng dịch vụ khác.
Khi mở lại cuộc trò chuyện, nội dung `tool_result` được cắt còn 500 ký tự vì giao diện
không cần.

Sự kiện của thẻ câu hỏi: `progress` mang thẻ đang viết dở, `tool_result` mang thẻ hoàn
chỉnh, `progress` mang câu trả lời đã nhận.

Lỗi từ chối:

| Khi | Mã |
|---|---|
| Lệnh sai | `invalid_command`, `internal_error` |
| Bắt đầu lượt | `turn_active`, `session_not_found`, `session_archived`, `workspace_not_found`, `message_not_found`, `attachment_not_found`, `nothing_to_regenerate`, `not_signed_in`, `server_shutdown` |
| Theo dõi lượt | `turn_not_found`, `subscription_failed` |

## 5. Luồng chính

Hỏi và nhận câu trả lời:

1. Người học gửi câu hỏi. Web hiện ngay câu hỏi và gửi `start_turn`, kèm tin nhắn cuối
   của nhánh đang xem.
2. Backend kiểm tra tài khoản còn hiệu lực, tạo lượt (từ chối nếu cuộc trò chuyện đang
   có lượt), lưu câu hỏi, rồi chạy lượt thành tác vụ riêng.
3. Sự kiện `session` cho web mã thật; cuộc trò chuyện mới được chuyển tới trang riêng.
4. Ghép ngữ cảnh của nhánh, gọi vòng trả lời. Mỗi đoạn chữ thành một sự kiện gửi ngay
   cho người đang theo dõi; sự kiện được ghi xuống cơ sở dữ liệu mỗi giây một đợt.
5. Xong thì lưu câu trả lời, ghi hết sự kiện, chốt trạng thái lượt, rồi mới gửi `done`.
6. Cuộc trò chuyện chưa có tên thì đặt tên và gửi `session_meta`.

Ghép ngữ cảnh:

1. Lấy các tin nhắn từ đầu tới tin nhắn cha của câu hỏi, chỉ theo một nhánh.
2. Lịch sử dùng tối đa 35% cửa sổ ngữ cảnh của mô hình và không quá 131.072 token.
3. Vượt ngân sách thì tóm tắt phần cũ, giữ nguyên văn phần gần nhất; bản tóm tắt lưu
   cùng cuộc trò chuyện và dùng lại ở lượt sau. Bản tóm tắt thuộc nhánh khác thì bỏ,
   tóm tắt lại.
4. Tóm tắt lỗi thì lượt đó tạm bỏ bớt phần cũ, không đánh dấu là đã tóm tắt.
5. Cùng với lịch sử là danh sách mục đính kèm của nhánh. Trong một lượt, khi yêu cầu gần
   đầy cửa sổ (90%) thì bỏ bớt kết quả công cụ cũ của lượt đó.

Ngôn ngữ trả lời:

1. Câu trả lời và thẻ câu hỏi viết bằng ngôn ngữ của câu hỏi mới nhất, tiếng Việt hoặc
   tiếng Anh, xét theo lời của người học. Đoạn trích, trang web, mã không làm đổi ngôn
   ngữ.
2. Câu hỏi không có chữ để nhận ra (chỉ có công thức, mã) thì giữ ngôn ngữ của cuộc trò
   chuyện; là câu đầu tiên thì dùng ngôn ngữ giao diện.
3. Người học yêu cầu rõ một ngôn ngữ thì dùng ngôn ngữ đó cho tới khi yêu cầu khác.
4. Tên cuộc trò chuyện và bản tóm tắt cũng theo ngôn ngữ của người học.

Chọn mô hình:

1. Ai trong nhóm cũng chọn được một trong các mô hình trả lời mà chủ nhóm đã khai báo. Cuộc
   trò chuyện mới dùng mô hình mặc định của nhóm.
2. Lựa chọn gửi kèm câu hỏi và được nhớ theo cuộc trò chuyện; trả lời lại cũng dùng mô
   hình đang chọn. Cả lượt chạy bằng mô hình đó, kể cả khi ghép ngữ cảnh theo cửa sổ của nó.
3. Mô hình đã chọn bị xóa thì lượt dùng mô hình mặc định, lựa chọn được bỏ và người học
   được báo.
4. Tên mô hình đã trả lời hiện dưới câu trả lời.

Đính kèm:

1. Chọn tệp thì web tải lên ngay. Backend nhận loại ảnh theo nội dung, loại tài liệu
   theo đuôi; rút chữ trong một tiến trình riêng. Phần chữ dài hơn 16.000 ký tự được chia thành từng đoạn khoảng 12.000 ký tự, cắt ở đầu trang
   hoặc cuối dòng; mô hình cho việc nền tóm mỗi đoạn vài dòng, sáu đoạn cùng lúc, tối
   đa 150 giây cho cả tệp. Các đoạn ghép thành mục lục, mỗi đoạn ghi trang và vị trí;
   đoạn không tóm được thì ghi là phải đọc trực tiếp. Xong mới trả bản ghi, nên thẻ đính
   kèm còn quay và câu hỏi chưa gửi được. Mục lỗi hiện lý do và phải bỏ đi mới gửi được
   câu hỏi.
2. Câu hỏi gửi kèm mã các mục. Sửa câu hỏi hay trả lời lại thì các mục đi theo.
3. Chữ của các mục đi cùng câu hỏi, nguyên vẹn khi tổng không quá 16.000 ký tự. Mục dài
   hơn đi bằng mục lục, kèm lời dặn: đọc những phần câu trả lời cần, và nói rõ khi câu
   trả lời chỉ dựa trên mục lục hay một số phần. Mục dài không có mục lục (mô hình việc
   nền lỗi hết các đoạn) thì chỉ có 2.000 ký tự đầu.
4. Ở mọi lượt sau trên nhánh, mô hình nhận danh sách các mục và tự mở phần cần đọc, mỗi
   lần tối đa 12.000 ký tự, hoặc xem lại mục lục. Phần đã gửi hay đã đọc còn trong lịch
   sử cho tới khi được tóm tắt.
5. Ảnh gửi thẳng cho mô hình và giữ trong tầm nhìn ở các lượt sau, 6 ảnh mới nhất.
   Mô hình không nhận ảnh thì lượt đó chạy lại không có ảnh.
6. Không đính kèm được cuộc trò chuyện cũ. Bản sao cuộc trò chuyện đã đính kèm từ trước
   vẫn được đọc như một mục chỉ có chữ, hiện tên nhưng không mở được.

Tìm kiếm web:

1. Mô hình tự quyết định có tìm hay không, được dặn chỉ tìm khi câu trả lời phụ thuộc
   thông tin mới, cần chính xác, còn tranh cãi, hoặc người học yêu cầu nguồn. Chủ nhóm
   tắt tìm kiếm ở cấu hình thì mô hình không thấy công cụ này.
2. Mỗi kết quả có số, tên trang, địa chỉ và đoạn trích. Nhiều lần tìm trong một vòng
   chạy song song. Một dịch vụ có tối đa 15 giây, cả lần tìm tối đa 45 giây.
3. Đoạn trích chưa đủ thì mô hình đọc trang, tối đa 20.000 ký tự nếu không xin thêm.
4. Mô hình ghi số nguồn ngay sau ý dùng nguồn đó. Web đổi số thành liên kết; số không
   ứng với nguồn nào, số trong mã và trong công thức giữ nguyên.
5. Dưới câu trả lời là các nguồn được trích dẫn. Mô hình không trích dẫn nguồn nào thì
   hiện các trang đã xem.
6. Một lần tìm hay một trang lỗi thì lỗi đó thành kết quả của công cụ: mô hình biết và
   trả lời bằng phần còn lại, người học thấy bước đó không thành công.

AI hỏi lại:

1. Mô hình chỉ hỏi khi có điều thật sự do người học quyết định và làm câu trả lời khác
   hẳn; mọi điều cần hỏi gộp vào một thẻ.
2. Thẻ hiện dần khi mô hình viết và chưa bấm được. Viết xong, lượt sang `waiting_input`.
3. Thẻ hiện từng câu một; nhiều câu thì có hàng nút số ở trên (câu đã trả lời có dấu ✓) và
   nút "Câu trước", "Câu tiếp". Lựa chọn là danh sách đánh số, bấm hoặc gõ phím số để chọn
   (một hoặc nhiều); dòng cuối "Ý khác…" mở ô tự viết. Chọn xong một câu chỉ nhận một ý thì
   thẻ sang câu chưa trả lời. "Bỏ qua" bỏ câu đang xem; ở câu cuối thì gửi luôn, câu chưa trả
   lời gửi là bỏ qua. Người học cũng có thể trả lời bằng ô nhập. Tải lại trang hay mở ở nơi
   khác vẫn trả lời được.
4. Backend kiểm tra lại tài khoản, nhận câu trả lời đầu tiên, đưa lượt về `running`. Câu
   trả lời thành kết quả của công cụ và mô hình viết tiếp trong cùng câu trả lời.
5. Câu trả lời gửi lần hai, hoặc cho lượt đã dừng, bị từ chối và người học được báo.
6. Các lượt sau thấy câu hỏi và câu trả lời ở đúng chỗ của chúng trong lịch sử.

Dừng: web gửi `cancel_turn`; backend hủy phần đang gọi mô hình, đang chạy công cụ hoặc
đang chờ người học, lưu phần đã viết, chốt lượt `cancelled`. Cuộc trò chuyện dùng tiếp
được ngay.

Tải lại trang hoặc mất kết nối:

1. Web đọc cuộc trò chuyện qua REST; còn lượt đang chạy thì gửi `subscribe_turn` từ
   `seq` cuối đã có (tải lại trang thì từ đầu).
2. Backend gửi các sự kiện còn thiếu rồi gửi tiếp sự kiện mới, không lặp, không hụt.
3. Lượt không còn chạy ở tiến trình này thì đọc từ cơ sở dữ liệu. Thiếu `done` (máy chủ
   từng bị ngắt đột ngột) thì backend tạo một `done` từ trạng thái đã lưu.
4. Câu hỏi đã gửi mà chưa được xác nhận khi mất kết nối thì trả lại ô nhập, và tải lại
   cuộc trò chuyện để biết máy chủ đã nhận hay chưa.

Máy chủ tắt hoặc khởi động lại:

1. Khi tắt bình thường, backend không nhận lượt mới, dừng các lượt, chờ tối đa 8 giây
   để lưu phần đã viết; lượt thành `failed`, thử lại được.
2. Khi bị ngắt đột ngột, lần khởi động sau đóng mọi lượt chưa xong, để cuộc trò chuyện
   không bị kẹt.

Xem lại, đổi tên, lưu trữ, xóa:

1. Thanh bên hiện các cuộc trò chuyện của không gian học đang mở, hoạt động gần nhất
   trước, mỗi lần 30. Cuộc trò chuyện đang được trả lời có dấu chấm.
2. Đặt câu hỏi thì cuộc trò chuyện lên đầu danh sách; đặt tên thì giữ nguyên chỗ. Danh
   sách tải lại khi quay về trang hoặc nối lại kết nối, để thấy thay đổi ở nơi khác.
3. Lưu trữ thì cuộc trò chuyện rời danh sách, vẫn mở đọc được nhưng không hỏi tiếp được.
   Trang "Đã lưu trữ" và chính cuộc trò chuyện đó đều có nút khôi phục.
4. Nút "…" ở mỗi dòng của thanh bên mở menu: Đổi tên (sửa ngay trên dòng, Enter hoặc
   bấm ra ngoài thì lưu, Esc thì bỏ), Lưu trữ, Xóa cuộc trò chuyện (hỏi xác nhận). Dòng
   cuộc trò chuyện của lộ trình chỉ có Đổi tên và Xóa. Xóa cuộc trò chuyện đang mở thì về
   trang chủ, hoặc về trang lộ trình nếu là cuộc trò chuyện của lộ trình.
5. Trang "Đã lưu trữ" có nút xóa hẳn cạnh nút khôi phục.

## 6. Quyết định thiết kế

### 6.1. Lượt và kết nối

- **Lượt tách khỏi kết nối.** Nếu lượt sống trong kết nối thì tải lại trang là mất câu
  trả lời đang viết và vẫn tốn tiền gọi mô hình. Tác vụ riêng cùng sự kiện đánh số cho
  phép rời đi rồi quay lại.
- **Ghi sự kiện theo đợt, ghi hết trước `done`.** Mỗi đoạn chữ là một sự kiện, ghi từng
  cái thì mỗi câu trả lời thành hàng nghìn lần ghi. Một giây một đợt giới hạn phần có
  thể mất khi máy chủ bị ngắt đột ngột; ghi hết trước `done` bảo đảm ai thấy lượt xong
  thì đọc lại được toàn bộ.
- **Một cuộc trò chuyện một lượt.** Hai lượt song song sẽ trộn ngữ cảnh của nhau. Ràng
  buộc đặt ở cơ sở dữ liệu (chỉ mục duy nhất có điều kiện), nên đúng cả khi có nhiều
  tiến trình.
- **Chạy trong một tiến trình, không điều phối nhiều tiến trình.** Khóa thuê và hàng
  đợi lệnh dùng chung thêm một dịch vụ phải vận hành mà quy mô hiện tại không cần. Đổi
  lại, dừng lượt chỉ có tác dụng ở tiến trình đang chạy lượt đó; chạy nhiều tiến trình
  thì phải thêm phần này.
- **Giữ kết nối bằng tín hiệu 25 giây.** Nginx ngắt kết nối im lặng quá 300 giây; tín
  hiệu cũng giúp web nhận ra kết nối đã chết.
- **Ký tự NUL bị loại trước khi lưu**, vì PostgreSQL không nhận và một ký tự như vậy
  làm hỏng cả lượt.

### 6.2. Cuộc trò chuyện

- **Kho trò chuyện gắn với tài khoản.** Mọi câu truy vấn lọc qua không gian học của tài
  khoản, nên đoán được mã cũng không đọc, dừng hay hỏi tiếp được cuộc trò chuyện của
  người khác. Kết nối sống lâu hơn một yêu cầu nên tài khoản được kiểm tra lại trước
  mỗi lượt.
- **Trả lời lại và sửa câu hỏi không xóa bản cũ.** Bản mới nằm cạnh bản cũ, nên lần
  trả lời lại bị lỗi không làm mất câu trả lời đang có, và người học so sánh được.
- **Không lưu trữ khi câu trả lời đang được viết.** Lưu trữ và bắt đầu lượt khóa cùng
  một dòng của cuộc trò chuyện, nên không có lượt nào chen vào một cuộc trò chuyện vừa
  lưu trữ. Việc từ chối lượt mới đặt ở kho, áp dụng cho cả hỏi tiếp và trả lời lại.
- **Lưu trữ không tính là hoạt động.** Khôi phục xong, cuộc trò chuyện về đúng chỗ theo
  lần hỏi gần nhất, không nhảy lên đầu.
- **Xóa bị từ chối khi câu trả lời đang được viết**, như lưu trữ: xóa khóa cùng dòng
  của cuộc trò chuyện với việc bắt đầu lượt, nên không có lượt nào đang ghi vào một cuộc
  trò chuyện đã mất. Người học dừng câu trả lời rồi xóa.
- **Xóa cuộc trò chuyện dọn luôn tệp chỉ nó dùng.** Tệp đính kèm thuộc tài khoản, không
  thuộc cuộc trò chuyện, nên chỉ xóa tệp không còn câu hỏi nào khác hay nguồn lộ trình nào
  dùng; để lại thì tệp nằm mãi trong kho lưu tệp mà không ai mở được.
- **Cuộc trò chuyện của lộ trình đổi tên, xóa được nhưng không lưu trữ.** Chúng luôn nằm
  dưới tên lộ trình, không có chỗ trong trang "Đã lưu trữ".

### 6.3. Vòng trả lời và ngôn ngữ

- **Một vòng trả lời cho mọi chức năng.** Trò chuyện là vòng không có phần mở rộng; lộ
  trình thêm công cụ và lời dẫn qua phần mở rộng thay vì một luồng riêng.
- **Trình khách mô hình giữ theo thông tin đăng nhập, đủ chỗ cho nhiều nhóm.** Giữ quá
  ít thì nhóm này hỏi sẽ đóng kết nối của nhóm kia giữa câu trả lời. Đổi khóa thì tự
  thành trình khách khác, nên lưu cấu hình không cần đóng trình khách đang dùng.
- **Ai trong nhóm cũng chọn được mô hình.** Chủ nhóm quyết định danh sách khi khai báo, nên
  không cần phân quyền riêng cho từng mô hình. Đổi lại, người học có thể chọn mô hình tốn
  tiền hơn bằng khóa của chủ nhóm; chủ nhóm chỉ khai báo mô hình chấp nhận cho cả nhóm.
- **Nhớ mô hình theo cuộc trò chuyện.** Mỗi chủ đề hợp một mô hình khác nhau; nhớ chung cho
  tài khoản thì đổi ở cuộc này làm đổi cuộc khác. Chọn đúng mô hình mặc định
  được lưu là không chọn, nên khi chủ nhóm đổi mô hình mặc định, cuộc trò chuyện đổi theo.
- **Mô hình mất thì dùng mặc định, không báo lỗi.** Câu hỏi vẫn đáng được trả lời; người học
  chọn lại sau.
- **Phần riêng của mô hình lưu kèm câu trả lời.** Gửi lại đúng những gì mô hình đã thấy
  giúp các lượt sau giữ được bộ nhớ đệm của nhà cung cấp và trạng thái suy luận; phần
  này bị gỡ trước khi trả về trình duyệt.
- **Lời dẫn bằng tiếng Anh, ngôn ngữ trả lời là một chỉ dẫn riêng.** Một bộ lời dẫn dễ
  giữ nhất quán.
- **Trả lời theo ngôn ngữ của câu hỏi, không theo giao diện.** Người học hỏi tiếng Việt
  hay tiếng Anh thì nhận câu trả lời bằng tiếng đó mà không phải chỉnh gì, kể cả khi
  giao diện là tiếng khác. Vì vậy không có cài đặt riêng cho ngôn ngữ trả lời.
- **Mô hình tự nhận ngôn ngữ, không dò bằng mã.** Câu ngắn, tiếng Việt không dấu hay câu
  trích nhiều tiếng Anh khiến cách dò theo ký tự dễ sai; mô hình đọc được ý của câu hỏi.
- **Ngôn ngữ cố định vẫn có sẵn** cho nội dung không sinh ra từ một câu hỏi, như của lộ
  trình.
- **Màn bám đáy, kéo lên thì thôi bám.** Chữ mới, thẻ câu hỏi, kết quả chấm đều hiện ngay ở
  đáy, và thẻ vừa trả lời vẫn nằm ngay trên câu tiếp theo, nên người học thấy mình đúng hay
  sai trước khi đọc tiếp. Người học kéo lên (lăn chuột, vuốt, kéo thanh cuộn) thì màn đứng
  yên để đọc lại; quay xuống gần đáy thì bám tiếp. Nội dung co lại (thẻ gập sau khi trả lời)
  không bị coi là kéo lên. Mở lại cuộc trò chuyện thì ở cuối.
- **Chữ hiện đều, tách khỏi nhịp gửi của mô hình.** Mô hình gửi theo từng cụm; trình duyệt
  giữ lại rồi cho hiện đều, có giới hạn tốc độ. Viết xong, phần còn lại hiện hết trong tối đa
  khoảng ba giây để người học không phải chờ lâu; bấm dừng thì hiện ngay phần đã có. Câu
  hỏi tiếp theo gửi được ngay khi mô hình viết xong.
- **Chữ của mô hình không bao giờ chạy như HTML.** Markdown được dựng an toàn, thẻ HTML
  trong câu trả lời hiện thành chữ.

### 6.4. Tìm kiếm web

- **Số nguồn chạy suốt cuộc trò chuyện.** Đánh số theo từng lần tìm thì hai lần tìm
  song song đều có nguồn 1, và câu trả lời sau không nhắc lại được nguồn cũ. Số lấy
  tiếp từ các nguồn trên nhánh đang hỏi; cùng một trang luôn cùng một số. Số chú thích
  có sẵn trong trang bị bỏ, vì sẽ trùng với số của mình.
- **Mô hình chọn nguồn, hệ thống giữ địa chỉ.** Mô hình chỉ viết số; địa chỉ lấy từ kết
  quả tìm kiếm nên liên kết không thể là địa chỉ mô hình bịa ra.
- **Đưa đoạn trích, không đưa câu trả lời viết sẵn của dịch vụ tìm kiếm.** Một số dịch
  vụ tự tóm tắt, nhưng bản tóm tắt không cho biết ý nào từ trang nào.
- **Đọc trang chỉ tới được Internet công khai.** Địa chỉ do mô hình chọn và có thể bị
  một trang web dẫn dắt, nên phải chặn mạng nội bộ của máy chủ. Mọi tên miền, kể cả sau
  mỗi lần chuyển hướng, được phân giải và kiểm tra; kết nối tới đúng địa chỉ IP đã kiểm
  tra để tên miền không kịp trỏ sang chỗ khác; chứng chỉ vẫn kiểm tra theo tên miền.
  Chỉ nhận cổng 80, 443, trang dạng chữ, tối đa 4 MB và 30 giây.
- **Tự nhận diện khi đọc trang.** Một số trang, như Wikipedia, từ chối chương trình
  không cho biết nó từ đâu tới, nên yêu cầu kèm địa chỉ trang web của hệ thống
  (`PUBLIC_URL`, có thể để trống).
- **Lý do lỗi tìm kiếm chỉ ghi vào nhật ký.** Lý do có thể chứa địa chỉ máy chủ hoặc
  proxy của nhóm, mà người học cũng xem được các bước.
- **Bước nằm trong câu trả lời, không gom vào một khung riêng.** Mô hình nói sắp làm gì
  rồi mới gọi công cụ, nên đặt bước ngay dưới câu đó thì đọc liền mạch.

### 6.5. AI hỏi lại

- **Hỏi lại trong cùng một lượt.** Nếu kết thúc lượt rồi coi câu trả lời là câu hỏi mới
  thì mô hình phải đọc lại từ đầu, dễ quên yêu cầu ban đầu, và câu trả lời bị tách làm
  hai. Dừng giữa lượt giữ nguyên những gì mô hình đã làm, như các trang đã tìm.
- **Chờ không giới hạn thời gian.** Người học có thể rời đi rồi quay lại. Lượt đang chờ
  không giữ kết nối nào tới mô hình. Đổi lại, máy chủ khởi động lại thì lượt thành lỗi,
  thử lại được, và AI hỏi lại từ đầu.
- **Chỉ nhận câu trả lời đầu tiên.** Cùng một thẻ có thể mở ở hai nơi; nhận cả hai thì
  mô hình đọc hai ý trái nhau.
- **Thẻ có chỗ tự viết và nút bỏ qua từng câu.** Lựa chọn do mô hình đoán trước, có thể
  không có ý của người học, và người học không bắt buộc phải trả lời câu nào.
- **Mỗi lần một câu, lựa chọn là danh sách đánh số.** Xếp mọi câu và ô lựa chọn liền nhau
  trông như một tờ đơn phải điền; một câu với vài dòng đánh số thì đọc như một câu hỏi, và
  số trên mỗi dòng là phím để chọn.

### 6.6. Đính kèm

- **Đính kèm không qua kho tài liệu.** Một tệp hỏi ngay không cần chia đoạn hay vector,
  và không bắt nhóm phải có mô hình embedding. Kho tài liệu (F07) dành cho tài liệu học
  lâu dài; hai bên dùng chung lớp lưu tệp và phần rút chữ.
- **Tệp dài không đi cùng câu hỏi.** Gửi hết thì một tệp chiếm hết ngữ cảnh và tốn tiền ở
  mỗi câu. Danh sách cùng công cụ đọc cho phép hỏi tới trang cuối của tệp mà không phải
  cắt bỏ.
- **Tệp dài đi bằng mục lục của cả tệp.** Chỉ thấy phần đầu thì mô hình có thể trả lời như
  đã đọc hết, nhất là khi được hỏi về cả tài liệu. Mục lục cho mô hình biết toàn bộ tệp
  có gì, ở trang nào, để đọc đúng phần cần.
- **Mục lục lập một lần lúc tải lên, không đọc lại ở mỗi câu hỏi.** Đọc tài liệu trước mỗi
  câu trả lời làm câu nào cũng chậm và tốn thêm nhiều lần gọi mô hình, kể cả câu không
  liên quan tới tệp, mà vẫn chỉ đọc được một phần tệp dài. Mục lục phủ cả tệp, tốn một
  lần, và lưu lại cho mọi câu hỏi sau. Lập ngay lúc tải lên vì thẻ đính kèm đã có trạng
  thái đang tải, nên người học thấy đang chờ gì; dùng mô hình cho việc nền vì đây là
  việc tóm tắt ngắn, lặp nhiều lần.
- **Rút chữ trong tiến trình riêng.** Tệp hỏng hoặc cố ý phá có thể ngốn bộ nhớ hay chạy
  mãi; tiến trình riêng bị giới hạn 1 GB, 60 giây CPU và bị dừng sau 90 giây mà không
  ảnh hưởng người khác. Tối đa hai tệp được đọc cùng lúc.
- **Không có bảng riêng cho mục đính kèm.** Bản ghi đi theo câu hỏi, nội dung ở lớp lưu
  tệp theo tài khoản, nên mã của người khác không tìm thấy gì. Đổi lại, tệp tải lên rồi
  không gửi và không bỏ thì còn nằm lại trong kho.
- **Không dùng cuộc trò chuyện làm tài liệu.** Người học chọn bỏ: tài liệu của câu hỏi là
  tệp và kho tài liệu.
- **Ảnh không lưu lại trong lịch sử gửi mô hình.** Lưu cả ảnh thì mỗi câu trả lời chép
  ảnh thêm một lần vào cơ sở dữ liệu, và ảnh bị đếm như chữ khi đo lịch sử. Lịch sử chỉ
  giữ một dấu, lúc gửi mới thay lại bằng ảnh.
- **Thu nhỏ ảnh ở trình duyệt.** Ảnh chụp điện thoại thường quá giới hạn của mô hình;
  thu còn cạnh dài 2.048 điểm vẫn đọc được chữ và tải lên nhanh hơn.
- **Tệp tải về không chạy trong trang.** Chỉ ảnh mở trực tiếp; tệp khác luôn là tải
  xuống, vì có thể chứa mã.

## 7. Giao diện

| Màn | Nội dung |
|---|---|
| Trang chủ | Câu chào và ô nhập; gửi câu hỏi đầu tiên thì chuyển tới trang của cuộc trò chuyện |
| Cuộc trò chuyện | Câu hỏi bên phải, câu trả lời bên trái; câu trả lời hiện dần đều và màn bám đáy theo chữ mới, kéo lên thì màn đứng yên; nút mũi tên đưa xuống cuối và bám tiếp |
| Ô nhập | Enter để gửi, Shift+Enter xuống dòng, không gửi nhầm khi đang gõ dấu tiếng Việt; nút gửi thành nút dừng khi đang trả lời; AI đang hỏi thì gõ vào ô nhập là trả lời thẻ |
| Chọn mô hình | Nút ở hàng dưới ô nhập, hiện biểu tượng nhà cung cấp và tên mô hình; mở ra các mô hình kèm nhà cung cấp, độ dài ngữ cảnh, nhãn mặc định; không tải được danh sách thì thành nút tải lại |
| Tài nguyên | Nút "Tài nguyên" (biểu tượng, chữ hiện khi rê chuột hoặc mở) mở bảng có ô tìm loại tài nguyên; mục "Tài liệu tham khảo" gồm "Đính kèm tệp" và "Kho tài liệu" (mở bảng chọn kho có ô tìm); kéo thả hoặc dán tệp; trên ô nhập là chip từng mục: tệp ghi "Chỉ lượt này", lúc tải có vòng quay, lỗi kèm lý do; kho có dấu ghim vì giữ cho các câu sau; câu hỏi đã gửi hiện ảnh và tên tệp |
| Câu hỏi | Sao chép, sửa rồi gửi lại, chuyển giữa các bản |
| Câu trả lời | Sao chép, trả lời lại (câu cuối), chuyển giữa các bản; tên mô hình đã trả lời; báo khi đã bị dừng |
| Các bước | Đang tìm, đã tìm (số kết quả), đã đọc trang nào, bước nào lỗi hoặc bị dừng; mở ra xem các trang |
| Thẻ câu hỏi | Nằm trong câu trả lời; các lựa chọn kèm giải thích, ô tự viết, nút gửi và nút để AI tự quyết. Đã trả lời thì thu gọn thành câu hỏi và đáp án; lượt đã dừng thì báo không còn chờ |
| Nguồn | Số trích dẫn trong câu bấm mở trang gốc; danh sách nguồn dưới câu trả lời |
| Lỗi | Khung báo lỗi dưới câu hỏi, một câu theo loại lỗi (sai khóa, không có mô hình, hết hạn mức, quá giờ, không kết nối được…), không hiện chữ gốc của nhà cung cấp; nút thử lại; chưa có mô hình hoặc lỗi do cấu hình (sai khóa, sai mã mô hình) thì chủ nhóm được dẫn tới trang cấu hình, người học được nhắc báo chủ nhóm |
| Thanh bên | Cuộc trò chuyện mới; danh sách cuộc trò chuyện, menu "…" ở từng dòng (đổi tên, lưu trữ, xóa), xem thêm |
| Đã lưu trữ | Danh sách đã lưu trữ kèm ngày hoạt động cuối, mở đọc, xóa hẳn, khôi phục |
| Kết nối | Báo khi mất kết nối và tự nối lại; phiên hết hạn thì về trang đăng nhập |

## 8. Cấu hình và giới hạn

| Biến | Ý nghĩa |
|---|---|
| `PUBLIC_URL` | Địa chỉ trang web, gửi kèm khi đọc trang khác; có thể để trống |
| `UPLOAD_MAX_MB` | Kích thước tối đa mỗi tệp (mặc định 20). Giao diện chặn trước từ 20 MB nên tăng thì phải sửa cả ở web; Nginx và proxy của web nhận tới 50 MB và chờ một lần tải lên tới 300 giây |

Những điều hiện chưa làm được:

- Chạy nhiều tiến trình backend: một lượt chỉ dừng được ở tiến trình đang chạy nó.
- Lượt đang viết hoặc đang chờ người học không sống qua lần khởi động lại; người học bấm
  thử lại.
- Đổi tên, xóa hẳn cuộc trò chuyện; ô tìm cuộc trò chuyện trên giao diện (API tìm đã có).
- Đọc PDF quét: phải gửi dưới dạng ảnh. Tệp dài quá 500.000 ký tự chỉ giữ phần đầu; cuộc
  trò chuyện cũ dài quá thì giữ phần cuối.
- Dọn tệp đã tải lên mà không gửi.
- Tìm web khi nhóm chưa có dịch vụ nào có khóa dựa vào DuckDuckGo, có lúc không trả kết
  quả.
