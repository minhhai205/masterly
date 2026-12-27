# Thiết kế cơ sở dữ liệu

Bản thiết kế lưu trữ cho bản chạy thật của Masterly, triển khai trên AWS. Đây là
nguyên liệu cho mục thiết kế cơ sở dữ liệu ở chương 3, và là căn cứ khi tạo bảng
cho từng chức năng.

Liên quan đặc tả: mục 2.2.1 (tác nhân Chủ nhóm và Người học, nhóm tách biệt nhau),
mục 2.3 (dữ liệu mỗi người tách riêng; khóa truy cập không bao giờ hiển thị đầy đủ).

## 1. Tổng quan

| Dữ liệu | Khi phát triển | Trên AWS |
|---|---|---|
| Dữ liệu nghiệp vụ và vector tài liệu | PostgreSQL (pgvector) trong Docker | RDS PostgreSQL (pgvector) |
| Tệp: tài liệu gốc, ảnh đại diện, tệp đính kèm | Thư mục trên máy | S3 |
| Bí mật và cấu hình triển khai | Tệp `.env` | Secrets Manager, đưa vào biến môi trường |

Nguyên tắc:

- Một cơ sở dữ liệu chung; dữ liệu các nhóm và người dùng tách nhau bằng khóa ngoại.
- Mỗi thực thể một bảng. Phần chỉ đọc và ghi cả khối, không cần nối hay lọc, để
  trong cột `jsonb` của chính bảng đó, không tách bảng phụ.
- Mã định danh UUID; thời gian `timestamptz`.
- Xóa tài khoản thì xóa theo mọi dữ liệu của tài khoản (`ON DELETE CASCADE`).
- Khóa API và phiên ChatGPT được mã hóa trước khi lưu.
- Thay đổi cấu trúc bảng qua migration (Alembic); truy cập qua SQLAlchemy 2.

## 2. Sơ đồ thực thể – liên kết

```mermaid
erDiagram
    groups ||--|{ accounts : "gồm"
    accounts ||--|{ workspaces : "sở hữu"
    accounts ||--o{ memories : "có"
    workspaces ||--o{ document_libraries : "chứa"
    document_libraries ||--o{ documents : "gồm"
    documents ||--o{ document_sections : "chia thành"
    document_sections ||--o{ document_concepts : "dạy"
    document_sections ||--o{ chunks : "cắt thành"
    document_images |o--o{ chunks : "đọc thành"
    documents ||--o{ document_images : "có ảnh"
    workspaces ||--o{ learning_paths : "chứa"
    learning_paths }o--o{ documents : "lập từ"
    learning_paths ||--o{ path_parts : "gồm"
    path_parts ||--o{ path_concepts : "dạy"
    path_concepts }o--o{ document_concepts : "lấy từ"
    path_concepts }o--o{ path_concepts : "cần biết trước"
    path_concepts ||--o{ questions : "được kiểm bằng"
    learning_paths |o--o{ sessions : "học qua"
    workspaces ||--o{ sessions : "chứa"
    sessions ||--o{ messages : "gồm"
    sessions ||--o{ turns : "gồm"
    turns |o--o| messages : "tạo câu trả lời"
    messages |o--o{ messages : "tin nhắn trước"
    turns ||--o{ turn_events : "phát"
    sessions |o--o{ notes : "ghi lúc"
    workspaces ||--o{ notes : "chứa"
```

22 bảng, chia ba vùng:

- Nhóm và tài khoản: `groups`, `accounts`.
- Theo tài khoản: `workspaces`, `memories`.
- Theo không gian học: trò chuyện (`sessions`, `messages`, `turns`, `turn_events`),
  lộ trình (`learning_paths`, `path_documents`, `path_parts`, `path_concepts`,
  `path_concept_sources`, `path_concept_prerequisites`, `questions`), tài liệu (`document_libraries`,
  `documents`, `document_sections`, `document_concepts`, `document_images`, `chunks`), ghi chép (`notes`).

## 3. Các bảng

### 3.1. Nhóm và tài khoản

`groups`: một nhóm, lập khi chủ nhóm đăng ký; giữ luôn cấu hình dịch vụ của nhóm.

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| model_catalog | jsonb | Cấu hình dịch vụ AI của nhóm (xem dưới bảng) |
| catalog_revision | int | Tăng mỗi lần cấu hình đổi |
| codex_session | bytea | Phiên đăng nhập ChatGPT, đã mã hóa |
| created_at | timestamptz | |

`model_catalog` gồm hai phần:

- `connections`: các nhà cung cấp đã khai báo (loại, địa chỉ, khóa API). Mỗi nhà cung
  cấp nhập một lần và dùng chung cho nhiều dịch vụ, ví dụ một khóa OpenAI vừa cho trả
  lời vừa cho embedding.
- `services`: bốn dịch vụ là trả lời (`llm`), việc nền (`task`), embedding và tìm
  kiếm (`search`). Mỗi dịch vụ có danh sách cấu hình, mỗi cấu hình trỏ tới một nhà
  cung cấp và chứa các mô hình; kèm cấu hình và mô hình đang dùng. Riêng `task` có
  thêm mô hình chọn riêng cho từng việc nền.

Mỗi thay đổi của chủ nhóm (lưu một nhà cung cấp, thêm mô hình, đổi mô hình đang dùng)
có hiệu lực ngay, không qua bản nháp: backend đọc `model_catalog`, sửa đúng phần đó,
ghi lại và tăng `catalog_revision`. Backend giữ bản cấu hình đã giải mã trong bộ nhớ
theo từng nhóm và làm mới khi `catalog_revision` đổi. Khóa API được mã hóa từng giá trị
trước khi ghi, chỉ giải mã trong backend lúc gọi nhà cung cấp, và không bao giờ gửi ra
trình duyệt.

`accounts`: mọi tài khoản, cả chủ nhóm và người học.

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| group_id | uuid, FK `groups` | Nhóm của tài khoản |
| role | text | `owner` hoặc `learner` |
| email | text, duy nhất | Dùng để đăng nhập |
| password_hash | text | Băm bằng bcrypt |
| display_name | text | |
| avatar | text | Rỗng, `icon:<name>:<color>`, hoặc `img:<version>` khi đã tải ảnh lên (tăng mỗi lần tải để trình duyệt lấy ảnh mới) |
| theme, language | text | Cài đặt giao diện |
| disabled | bool | Khóa tài khoản: không đăng nhập, không gọi được gì; đặt ngay khi bắt đầu xóa người học (F02) |
| created_at | timestamptz | Ngày tham gia |

- Mỗi nhóm có đúng một `owner`: ràng buộc duy nhất trên `group_id` với điều kiện
  `role = 'owner'`.
- Đăng ký: tạo nhóm và tài khoản chủ nhóm trong cùng một giao dịch.

### 3.2. Theo tài khoản

`workspaces`: không gian học.

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| account_id | uuid, FK `accounts` | |
| name | text | |
| is_default | bool | Không gian mặc định, tạo cùng tài khoản |
| archived_at | timestamptz | Đã lưu trữ |
| note_folders | jsonb | Đường dẫn thư mục ghi chép, để thư mục trống vẫn hiện |
| created_at | timestamptz | |

`memories`: bộ nhớ người học, dùng chung cho mọi không gian.

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| account_id | uuid, PK, FK `accounts` | |
| slot | text, PK | Phần bộ nhớ (xem dưới bảng) |
| content | text | Markdown; người học xem, sửa, xóa được |
| updated_at | timestamptz | |

Có hai loại phần bộ nhớ:

- Hồ sơ chung, tổng hợp từ mọi nơi: `profile` (người học là ai), `preferences` (thích
  được giải thích thế nào), `scope` (đã biết, đang học gì), `recent` (các buổi học gần
  đây). AI đọc hồ sơ chung ở mỗi lượt trả lời.
- Tóm tắt theo nơi phát sinh: `surface:chat`, `surface:kb`, `surface:notes`. Cập nhật
  ở nền sau mỗi buổi học, rồi tổng hợp vào hồ sơ chung.

Mỗi ý nhớ trong `content` là một gạch đầu dòng có mã riêng, để xóa hoặc sửa đúng ý đó,
và chú thích nguồn (cuộc trò chuyện, ghi chép hay tài liệu đã sinh ra ý đó).

### 3.3. Trò chuyện

`sessions`: cuộc trò chuyện.

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| workspace_id | uuid, FK `workspaces` | |
| path_id | uuid, FK `learning_paths`, có thể trống | Lộ trình đang học trong cuộc trò chuyện này |
| title | text | |
| summary | jsonb | Tóm tắt phần đầu khi cuộc trò chuyện dài |
| preferences | jsonb | Mô hình, kho tài liệu đang chọn; với lộ trình: đang học hay ôn tới đâu |
| archived_at | timestamptz | |
| created_at, updated_at | timestamptz | |

`messages`: tin nhắn.

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | bigint, PK, tự tăng | |
| session_id | uuid, FK `sessions` | |
| parent_id | bigint, FK `messages` | Tin nhắn trước trên cùng nhánh (sửa tin nhắn thì rẽ nhánh) |
| role | text | `user` hoặc `assistant` |
| content | text | |
| extra | jsonb | Nguồn trích dẫn, bản ghi mục đính kèm, phần riêng của mô hình để gửi lại ở lượt sau |
| created_at | timestamptz | |

`turns`: một lượt hỏi đáp đang chạy hoặc đã xong.

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| session_id | uuid, FK `sessions` | |
| message_id | bigint, FK `messages` | Câu trả lời của lượt |
| capability | text | Phần chạy lượt: trò chuyện, sau này lộ trình |
| status | text | `queued` (chờ chạy), `running`, `waiting_input` (chờ người học trả lời câu AI hỏi lại), `completed`, `failed`, `cancelled` |
| error | text | |
| failure_code | text | Loại lỗi khi lượt thất bại |
| retryable | bool | Thử lại có thể thành công không |
| created_at, finished_at | timestamptz | |

Mỗi cuộc trò chuyện chỉ có một lượt chưa xong (`queued`, `running`, `waiting_input`)
tại một thời điểm; chỉ mục duy nhất có điều kiện giữ ràng buộc này kể cả khi chạy
nhiều tiến trình backend.

`turn_events`: sự kiện phát ra trong lượt, để phát lại khi tải lại trang hay mất kết
nối.

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| turn_id | uuid, PK, FK `turns` | |
| seq | int, PK | Thứ tự |
| type | text | |
| data | jsonb | |
| created_at | timestamptz | |

### 3.4. Lộ trình

Lộ trình gồm các phần, mỗi phần dạy vài khái niệm. Phần, khái niệm và quan hệ của chúng chỉ được
ghi khi đã lập xong cả lộ trình.

`learning_paths`

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| workspace_id | uuid, FK `workspaces` | |
| name, emoji | text | Tên và biểu tượng hiển thị |
| goal | text | Mục tiêu học |
| prior_knowledge | text | Điều người học cho biết đã biết |
| review_reminders | bool | Có nhắc ôn không |
| status | text | `draft` chưa duyệt, `active` đã duyệt |
| stage, progress | text, int | Bước đang chạy khi lập lộ trình và tiến độ 0–100; `stage` trống khi không chạy |
| error | text | Vì sao lần lập gần nhất dừng (mã, trang tự dịch) |
| candidates | jsonb | Khái niệm tìm thấy mà không đưa vào lộ trình, kèm quan hệ và thứ tự gốc, để người học thêm lại; duyệt xong thì bỏ |
| revision | int | Tăng mỗi lần ghi; thay đổi gửi kèm revision lúc đọc thì bị từ chối khi không còn khớp, tránh ghi đè lên bản mới hơn |
| created_at, updated_at | timestamptz | |

`path_documents`: bảng nối lộ trình với các tài liệu nó lập từ đó (`path_id`, `document_id`).

`path_parts`

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| path_id | uuid, FK `learning_paths` | |
| position | int | Thứ tự trong lộ trình |
| name, objective | text | Tên và điều làm được sau khi học |
| status | text | `new` chưa học, `learning` đang học, `passed` đã qua câu cuối phần, `later` để sau, `known` người học đã biết, đã hỏi kiểm |
| created_at, updated_at | timestamptz | |

`path_concepts`

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| part_id | uuid, FK `path_parts` | |
| position | int | Thứ tự trong phần |
| name | text | |
| status | text | `new` chưa học, `learning` đang học, `passed` tạm đạt, `mastered` nắm vững, `relearn` quên khi ôn, `later` để sau, `claimed` người học nói đã biết và chờ hỏi, `known` đã hỏi và đúng |
| ideas | jsonb | Các ý cần nắm, tối đa 4: nội dung, câu trích, trang, khái niệm của tài liệu mà ý lấy từ |
| mastery | real | Xác suất đã nắm, ban đầu 0,10 |
| stability, difficulty | real, có thể trống | Độ bền (ngày) và độ khó của trí nhớ, để hẹn ôn |
| last_review_at, next_review_at | timestamptz, có thể trống | Lần ôn gần nhất và ngày ôn tới |

`path_concept_sources`: bảng nối khái niệm của lộ trình với các khái niệm của tài liệu mà nó gộp
từ đó (`concept_id`, `document_concept_id`). Xóa tài liệu thì mất các dòng này, khái niệm vẫn còn.

`path_concept_prerequisites`: khái niệm cần biết trước.

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| concept_id | uuid, PK, FK `path_concepts` | Khái niệm đang xét |
| requires_id | uuid, PK, FK `path_concepts` | Khái niệm cần biết trước |
| reason | text | Vì sao cần |
| moved_up | bool | Vì quan hệ này mà khái niệm cần biết trước được thêm vào, hoặc đứng sớm hơn so với tài liệu |

`questions`: mỗi câu hỏi là một dòng, kèm câu trả lời và kết quả. Mức nắm, số lần đã giúp và các ý đã
trả lời đúng đều tính lại được từ đây.

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| concept_id | uuid, FK `path_concepts` | Khái niệm mà câu hỏi kiểm |
| purpose | text | `practice` luyện, `final` cuối phần, `review` ôn, `probe` hỏi thử khái niệm nền hoặc phần đã biết |
| type | text | `choice` trắc nghiệm, `short` đáp án ngắn, `open` tự luận |
| prompt | text | Đề |
| options | jsonb, có thể trống | Các lựa chọn, với câu trắc nghiệm; mỗi lựa chọn sai kèm hiểu sai mà nó thể hiện |
| explanation | text | Lời giải dựa trên đoạn nguồn, hiện cho người học sau khi chấm |
| answer | text | Đáp án |
| ideas | jsonb | Số thứ tự các ý được hỏi, trong `ideas` của khái niệm; trắc nghiệm và đáp án ngắn hỏi một ý |
| quote | text | Câu trích từ tài liệu làm căn cứ |
| page | int, có thể trống | Trang của câu trích |
| status | text | `waiting` đang chờ trả lời hoặc chấm, `done` đã chấm, `skipped` bỏ qua, `void` hủy vì câu có lỗi |
| response | text, có thể trống | Câu trả lời của người học; trống khi người học nói không biết |
| assisted | bool | Người học đã được gợi ý trước khi trả lời |
| result | text, có thể trống | `correct` đúng, `partial` thiếu ý, `incorrect` sai; trống khi chưa chấm |
| detail | jsonb | Từng ý có, thiếu, sai hay chưa chắc, kèm chỗ người học đã viết; hiểu sai rút ra; kết quả cũ nếu đã chấm lại; lý do nếu câu bị hủy |
| review_no | int, có thể trống | Câu thuộc lần ôn thứ mấy của khái niệm; trống với câu không phải câu ôn |
| answered_at | timestamptz, có thể trống | Lúc trả lời; trống khi chưa trả lời |
| created_at | timestamptz | |

### 3.5. Tài liệu

`document_libraries`: kho tài liệu.

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| workspace_id | uuid, FK `workspaces` | |
| name | text | |
| embedding_model | text | Mô hình embedding đã dùng cho các đoạn của kho; khác mô hình của nhóm thì phải xử lý lại |
| folders | jsonb | Danh sách đường dẫn thư mục, để thư mục trống vẫn hiện |
| created_at | timestamptz | |

`documents`

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| library_id | uuid, FK `document_libraries` | Kho tài liệu chứa tài liệu này |
| folder | text | Đường dẫn thư mục trong kho, ví dụ `Chương 1/Bài đọc` |
| file_name | text | |
| storage_key | text | Khóa tệp gốc trên S3 (hoặc thư mục) |
| size_bytes | bigint | |
| status | text | `processing`, `ready`, `failed` |
| stage, progress | text, int | Bước đang xử lý và tiến độ 0–100; tài liệu đã `ready` mà `stage` là `concepts` thì đang được tách khái niệm |
| pages | int | Số trang hoặc số slide đã đọc |
| error | text | Mã lỗi xử lý, để báo và thử lại |
| notes | jsonb | Phần ảnh bị thiếu khi xử lý (số ảnh bỏ qua, ảnh lỗi, hình và trang scan vượt giới hạn), để báo dưới tên tài liệu |
| source_url | text | Địa chỉ gốc, với trang web tìm cho lộ trình |
| created_at, updated_at | timestamptz | |

Mỗi tên tệp chỉ có một lần trong một thư mục của kho; tải lên tệp trùng tên thì thay tệp cũ.

`document_images`: ảnh của một tài liệu và chữ mô hình chat đọc được từ ảnh. Giữ lời đọc
theo mã băm để xử lý lại không gửi lại ảnh đã đọc.

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| document_id | uuid, FK `documents` | |
| kind | text | `figure` (hình trong tài liệu), `scan` (trang PDF scan), `file` (tài liệu là một ảnh) |
| page | int, có thể trống | Trang hoặc slide của ảnh |
| ordinal | int | Thứ tự trong tài liệu |
| sha256 | text | Mã băm của ảnh đã thu nhỏ |
| storage_key | text | Khóa tệp ảnh; trống với trang scan (vẽ lại được từ tệp gốc) |
| mime, size_bytes | text, int | |
| text | text | Mô tả hình hoặc chữ chép từ ảnh; trống khi chưa đọc được |
| created_at | timestamptz | |

`document_sections`: mục của tài liệu, là phần dưới một đề mục hoặc một cụm trang khi không
có đề mục.

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| document_id | uuid, FK `documents` | |
| ordinal | int | Thứ tự trong tài liệu |
| title | text | Tên mục; mục dài bị cắt thì các phần sau thêm số |
| content | text | Toàn bộ chữ của mục, giữ dấu trang để biết câu trích ở trang nào |
| page_from, page_to | int, có thể trống | Trang hoặc slide đầu và cuối |
| concepts_status | text | `pending` chưa đọc, `ready` đã tách khái niệm, `failed` mô hình không trả lời |

`document_concepts`: khái niệm có trong mục. Không phụ thuộc mục tiêu của ai, nên nhiều lộ
trình dùng chung được.

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| section_id | uuid, FK `document_sections` | |
| ordinal | int | Thứ tự trong mục, theo vị trí câu trích |
| name | text | |
| role | text | `definition` mục này dạy khái niệm đó, `example` chỉ minh họa |
| ideas | jsonb | Các ý cần nắm, mỗi ý kèm câu trích và trang; trống với `example` |
| page, quote | int, text | Câu trích đã đối chiếu với tài liệu và trang của nó |

`chunks`: đoạn cắt từ một mục, để tìm kiếm.

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| section_id | uuid, FK `document_sections` | |
| ordinal | int | Thứ tự trong mục |
| content | text | |
| page_from, page_to | int, có thể trống | Trang hoặc slide đầu và cuối |
| image_id | uuid, FK `document_images`, có thể trống | Ảnh mà đoạn này được đọc ra từ đó |
| embedding | vector | Tìm theo nghĩa; số chiều theo mô hình nên không đặt chỉ mục, tìm chính xác trong kho |
| search_text | tsvector | Tìm theo từ khóa (chỉ mục GIN), sinh từ `content` |
| term_count | int | Số từ trong `search_text`, để xếp hạng theo từ khóa |

### 3.6. Ghi chép

`notes`

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| workspace_id | uuid, FK `workspaces` | |
| session_id | uuid, FK `sessions`, có thể trống | Cuộc trò chuyện đang mở khi ghi |
| folder | text | Đường dẫn thư mục (`a/b`), trống là ngoài cùng |
| title | text | Tên người học đặt; trống thì hiện dòng đầu của nội dung |
| content | text | Markdown |
| revision | int | Tăng mỗi lần đổi tên hoặc nội dung, để biết ghi chép đã đổi từ lúc đọc |
| created_at, updated_at | timestamptz | |

## 4. Lưu tệp

- Tệp tải lên đi qua backend: backend kiểm tra loại và kích thước, lưu bản gốc, ghi
  `documents` với trạng thái `processing` rồi trả lời ngay; việc xử lý chạy nền.
  Thử lại hoặc đổi mô hình embedding thì đọc lại bản gốc.
- Mã gọi một lớp lưu tệp chung, có hai cách lưu: thư mục khi phát triển, S3 khi
  triển khai. Khóa tệp giống nhau ở cả hai:

```text
<group_id>/<account_id>/avatar
<group_id>/<account_id>/documents/<document_id>.<ext>
<group_id>/<account_id>/documents/<document_id>-<băm ảnh>.jpg   ảnh của tài liệu
<group_id>/<account_id>/attachments/<file_id>.<ext>      tệp gốc
<group_id>/<account_id>/attachments/<file_id>.text       phần chữ đã rút
<group_id>/<account_id>/attachments/<file_id>.record     bản ghi
```

- Ảnh đại diện là một tệp duy nhất cho mỗi tài khoản, tải ảnh mới thì ghi đè; loại
  ảnh (PNG, JPEG, WebP) xác định theo nội dung tệp, không theo tên hay loại trình
  duyệt gửi lên.

## 5. Cấu hình triển khai

Cấu hình cần lúc khởi động đặt bằng biến môi trường. Khi phát triển, các biến nằm
trong tệp `.env` (không đưa lên Git; repo có `.env.example` liệt kê tên biến). Trên
AWS, biến bí mật lấy từ Secrets Manager, các biến còn lại đặt trong cấu hình chạy ứng
dụng. Cột "Bí mật" đánh dấu biến không được để lộ.

Backend:

| Nhóm | Biến | Bí mật | Ý nghĩa |
|---|---|---|---|
| Cơ sở dữ liệu | `DB_HOST`, `DB_PORT`, `DB_NAME` | | Máy, cổng và tên cơ sở dữ liệu |
| | `DB_USER` | | Tài khoản kết nối |
| | `DB_PASSWORD` | Có | Mật khẩu kết nối |
| Khóa | `AUTH_SECRET` | Có | Khóa ký phiên đăng nhập |
| | `ENCRYPTION_KEY` | Có | Khóa mã hóa khóa API và phiên ChatGPT |
| Lưu tệp | `STORAGE_BACKEND` | | `local` hoặc `s3` |
| | `STORAGE_LOCAL_DIR` | | Thư mục lưu tệp khi `local` |
| | `S3_BUCKET`, `AWS_REGION` | | Bucket và vùng khi `s3` |
| Mạng | `PUBLIC_URL` | | Địa chỉ công khai của trang web; gửi kèm khi đọc trang web khác |
| | `CORS_ORIGINS` | | Nguồn được phép gọi API |
| | `BACKEND_PORT` | | Cổng backend |
| Đăng nhập | `SESSION_TTL_HOURS` | | Thời hạn phiên đăng nhập |
| | `COOKIE_SECURE` | | Cookie chỉ gửi qua HTTPS; bật khi chạy thật |
| Giới hạn | `UPLOAD_MAX_MB` | | Kích thước tối đa mỗi tệp tải lên |
| Nhật ký | `LOG_LEVEL` | | Mức ghi nhật ký |

Web:

| Biến | Ý nghĩa |
|---|---|
| `MASTERLY_API_BASE_URL` | Địa chỉ backend, để web chuyển tiếp `/api` |
| `PORT` | Cổng của web |

- Backend tự ghép các biến `DB_*` thành chuỗi kết nối. Trên AWS, Secrets Manager của
  RDS giữ sẵn các trường này và có thể tự đổi mật khẩu định kỳ.
- Quyền đọc ghi S3 trên AWS cấp cho máy chạy ứng dụng bằng IAM role, không đặt khóa
  AWS trong biến môi trường.
- Các tham số khác của ứng dụng (lọc nguồn khi tìm web, giới hạn số chữ của tệp đính
  kèm…) là giá trị mặc định trong mã, không phải biến môi trường. Các tệp cấu hình
  `system.json`, `auth.json` không còn dùng.

## 6. Tạo bảng và các chức năng sử dụng

Toàn bộ bảng được tạo trong migration đầu tiên, khi chuyển sang PostgreSQL. Về sau,
chức năng nào cần đổi bảng thì thêm migration mới và sửa bản thiết kế này trong cùng PR.

| Migration | Chức năng | Thay đổi |
|---|---|---|
| 0001 | F01 | Tạo 14 bảng |
| 0002 | F04 | `turns`: thêm trạng thái `queued`, `waiting_input`; thêm `capability`, `failure_code`, `retryable`; mỗi cuộc trò chuyện một lượt chưa xong |
| 0003 | F07 | `knowledge_bases`: thêm `is_default` (mỗi không gian một kho mặc định), `folders`; `documents`: thêm `stage`, `progress`, `pages`, `updated_at`, tên tệp không trùng trong một thư mục; `chunks`: thêm `term_count` |
| 0004 | F07 | Thêm `document_images`; `documents`: thêm `notes` |
| 0005 | F07 | `knowledge_bases`: bỏ `is_default`; các kho từng là mặc định giữ lại như kho thường |
| 0006 | F14 | `notes`: thêm `folder`, `revision`; `workspaces`: thêm `note_folders` |
| 0007 | Phần lõi | `knowledge_bases` đổi tên thành `document_libraries`; thêm `document_sections`, `document_concepts`; `chunks` thuộc về mục, ghi trang và ảnh bằng cột riêng; `documents`: thêm `source_url`. Đoạn cũ bị xóa, tài liệu được xử lý lại từ tệp gốc |
| 0008 | Phần lõi | Thêm `path_documents`, `path_parts`, `path_concepts`, `path_concept_sources`, `path_concept_prerequisites`; `learning_paths`: thêm tên, biểu tượng, điều đã biết, bước lập, tiến độ, lỗi, khái niệm chưa chọn, trạng thái `draft`. Lộ trình cũ và cuộc trò chuyện của chúng bị xóa |
| 0009 | Phần lõi | Thêm `questions`, bỏ `assessments` và `learning_paths.state`; khái niệm thêm trạng thái `claimed`, `known` |

| Chức năng | Ghi | Đọc thêm |
|---|---|---|
| F01 Đăng ký và đăng nhập | `groups`, `accounts`, `workspaces` | |
| F02 Cấp và thu hồi tài khoản | `accounts` | |
| F03 Cấu hình dịch vụ bên ngoài | `groups` (cột cấu hình) | |
| F04 Trò chuyện với AI | `sessions`, `messages`, `turns`, `turn_events` | `groups`, `memories`, `chunks` |
| F05 Tổ chức không gian học | `workspaces`, `sessions` | |
| F06 Điều chỉnh bộ nhớ người học | `memories` | `messages` |
| F07 Tải lên và sắp xếp tài liệu học | `document_libraries`, `documents`, `document_sections`, `document_concepts`, `document_images`, `chunks` | `groups` |
| F08 Lập lộ trình | `learning_paths`, `path_*`, `document_libraries`, `documents` (trang tìm trên web), `document_concepts` | `document_sections` |
| F09 Học và kiểm tra một khái niệm | `questions`, `path_concepts`, `path_parts`, `sessions` | `path_concept_sources`, `document_sections`, `chunks` |
| F10 Ôn tập theo lịch | `questions`, `path_concepts` | `path_concept_prerequisites` |
| F11 Theo dõi tiến độ lộ trình | `learning_paths` (nhắc ôn), `questions` và `path_*` (học lại từ đầu) | |
| F14 Ghi chép trong lúc học | `notes`, `workspaces` (thư mục ghi chép) | |

## 7. Chạy cơ sở dữ liệu khi phát triển

```bash
cp .env.example .env              # lần đầu
docker compose up -d db           # PostgreSQL có pgvector, cổng 5432
.venv/bin/alembic upgrade head    # tạo hoặc nâng cấu trúc bảng
```

- Mô hình bảng nằm ở `masterly/db/models.py`; migration ở
  `masterly/db/migrations/versions/`. Thêm một thay đổi cấu trúc:
  `alembic revision --autogenerate -m "<mô tả>"`, đọc và sửa bản nháp, rồi
  `alembic upgrade head`. Không sửa migration đã merge vào `dev`.
- Test cơ sở dữ liệu (`tests/db/`) tạo một cơ sở dữ liệu tạm cho mỗi lần chạy, nâng
  lên bản mới nhất rồi xóa; không có PostgreSQL thì các test này được bỏ qua.
- Trên AWS, `alembic upgrade head` chạy một lần ở bước triển khai, trước khi bật ứng
  dụng.
