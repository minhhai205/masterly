# Thiết kế cơ sở dữ liệu, bản 2

Bản nháp, chờ duyệt. Cập nhật 27/12/2026 theo phần lõi mới. Vòng học mà thiết kế này phục vụ: `docs/researchs/04-khung-loi.md`.

## 1. Tổng quan

19 bảng, chia năm nhóm:

| Nhóm | Bảng |
|---|---|
| Tài liệu | `document_libraries`, `documents`, `document_sections`, `document_concepts`, `chunks`, `document_images` |
| Lộ trình | `learning_paths`, `path_parts`, `path_concepts`, `questions` |
| Trò chuyện | `sessions`, `messages`, `turns`, `turn_events` |
| Tài khoản | `groups`, `accounts`, `workspaces`, `memories` |
| Ghi chép | `notes` |

Nguyên tắc:

- Một cơ sở dữ liệu PostgreSQL có pgvector. Dữ liệu của mỗi người tách nhau bằng khóa ngoại;
  xóa tài khoản thì xóa theo mọi dữ liệu của tài khoản đó.
- Mỗi thực thể một bảng. Trong phần tài liệu và lộ trình, bảng nào liên quan tới bảng nào đều
  nối bằng khóa ngoại. Cột `jsonb` chỉ giữ danh sách nhỏ luôn đọc và ghi cả khối.
- Không thêm bảng, cột cho thứ lấy được từ dữ liệu khác, trừ trạng thái, mức nắm vững và lịch ôn của
  khái niệm, lưu sẵn để hiện tiến độ và tìm cái đến hạn cho nhanh. Các cột này tính lại được từ
  `questions`.
- Mã định danh là UUID, thời gian là `timestamptz`.
- Khóa API và phiên đăng nhập dịch vụ ngoài được mã hóa trước khi lưu.
- Tệp gốc và ảnh lưu ngoài cơ sở dữ liệu, bảng chỉ giữ khóa tệp.

## 2. Sơ đồ thực thể – liên kết

![Sơ đồ thực thể – liên kết](images/co-so-du-lieu-v2.png)

Đầu có ba nhánh là phía "nhiều", hai gạch là đúng một, vòng tròn là có thể không có. Ngoài các
đường trong hình, mỗi tin nhắn còn trỏ tới tin nhắn đứng trước nó. Đường vòng ở `path_concepts` là
quan hệ khái niệm này cần biết trước khái niệm kia.

Phần chính là hai chuỗi:

- tài liệu dạy những gì: `documents` → `document_sections` → `document_concepts`;
- người học phải học gì: `learning_paths` → `path_parts` → `path_concepts`.

Hai chuỗi nối với nhau ở hai chỗ, đều là quan hệ nhiều–nhiều. `learning_paths` nối với `documents`
cho biết lộ trình lập từ những tài liệu nào. `path_concepts` nối với `document_concepts` cho biết từng
khái niệm phải học lấy từ đâu: một khái niệm có thể lấy từ nhiều tài liệu, và một khái niệm của tài
liệu dùng được cho nhiều lộ trình.

Mỗi khái niệm phải học được kiểm bằng nhiều câu trong `questions`, mỗi câu có câu trả lời và kết quả
chấm riêng.

## 3. Các bảng

### 3.1. Tài liệu

Tài liệu được chia thành các mục. Mỗi mục có các khái niệm xuất hiện trong đó, và các đoạn chữ để
tìm kiếm. Tài liệu nào cũng có ít nhất một mục: không có đề mục thì mỗi mục là một cụm trang,
tài liệu ngắn thì cả bài là một mục. Tệp tải lên lúc tạo lộ trình và trang web tìm được cho lộ
trình cũng vào kho: kho người học đã chọn, chưa chọn thì tạo kho mới theo tên lộ trình.

#### `document_libraries`: kho tài liệu

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| workspace_id | uuid, FK `workspaces` | |
| name | text | |
| embedding_model | text | Mô hình embedding đã dùng cho các đoạn của kho; khác mô hình của nhóm thì phải xử lý lại |
| folders | jsonb | Danh sách đường dẫn thư mục, để thư mục trống vẫn hiện |
| created_at | timestamptz | |

#### `documents`: một tệp hoặc một trang web

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| library_id | uuid, FK `document_libraries` | Kho tài liệu chứa tài liệu này |
| folder | text | Đường dẫn thư mục trong kho, ví dụ `Chương 1/Bài đọc` |
| file_name | text | |
| storage_key | text | Khóa tệp gốc trên S3 (hoặc thư mục) |
| size_bytes | bigint | |
| status | text | `processing`, `ready`, `failed` |
| stage, progress | text, int | Bước đang xử lý và tiến độ 0–100 |
| pages | int | Số trang hoặc số slide đã đọc |
| error | text | Mã lỗi xử lý, để báo và thử lại |
| notes | jsonb | Phần ảnh bị thiếu khi xử lý (số ảnh bỏ qua, ảnh lỗi, hình và trang scan vượt giới hạn), để báo dưới tên tài liệu |
| source_url | text | Địa chỉ gốc, với trang web |
| created_at, updated_at | timestamptz | |

Trang web được lấy toàn bộ phần chữ và lưu thành một tệp như tài liệu tải lên. Mỗi tên tệp chỉ
có một lần trong một thư mục của kho; tải lên tệp trùng tên thì thay tài liệu cũ.

#### `document_sections`: mục của tài liệu

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| document_id | uuid, FK `documents` | |
| ordinal | int | Thứ tự trong tài liệu |
| title | text | Tên mục, ví dụ "2.1 Đạo hàm" |
| content | text | Toàn bộ chữ của mục, giữ dấu trang; để tách khái niệm, tìm câu trích và giảng |
| page_from, page_to | int, có thể trống | Trang hoặc slide đầu và cuối; trống khi tài liệu không có số trang |
| concepts_status | text | Tình trạng lấy khái niệm: `pending` chưa đọc, `ready` xong, `failed` lỗi |

`concepts_status` phân biệt mục chưa đọc với mục đã đọc mà không có khái niệm nào, như lời nói
đầu. Mọi mục `ready` thì tài liệu mới dùng được để dựng dàn ý.

#### `document_concepts`: khái niệm có trong mục

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| section_id | uuid, FK `document_sections` | |
| ordinal | int | Thứ tự trong mục, theo vị trí câu trích |
| name | text | |
| role | text | Vai trò trong mục: `definition` mục này dạy khái niệm đó, `example` chỉ minh họa |
| ideas | jsonb | Các ý cần nắm mà mục này dạy, mỗi ý kèm câu trích và trang; trống khi `role` là `example` |
| page | int, có thể trống | Trang có câu trích |
| quote | text | Câu trích nguyên văn, đã đối chiếu với tài liệu |

Một khái niệm xuất hiện ở mấy mục thì có bấy nhiêu dòng. Dòng `definition` dùng để lập lộ trình và để
biết trang nào dùng để giảng; dòng `example` cho biết chỗ có ví dụ. Thứ tự của tài liệu lấy từ thứ tự mục,
rồi thứ tự khái niệm trong mục. Không phụ thuộc mục tiêu của ai, nên nhiều lộ trình dùng chung được.

#### `chunks`: đoạn chữ để tìm kiếm

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| section_id | uuid, FK `document_sections` | |
| ordinal | int | Thứ tự trong mục |
| content | text | |
| page_from, page_to | int, có thể trống | Trang hoặc slide đầu và cuối |
| image_id | uuid, FK `document_images`, có thể trống | Hình mà đoạn này được viết ra từ đó, để đưa kèm hình khi tìm thấy đoạn |
| embedding | vector | Tìm theo nghĩa; số chiều theo mô hình nên không đặt chỉ mục, tìm chính xác trong kho |
| search_text | tsvector | Tìm theo từ khóa (chỉ mục GIN), sinh từ `content` |
| term_count | int | Số từ trong `search_text`, để xếp hạng theo từ khóa |

Đoạn được cắt từ `content` của mục, không vắt qua hai mục. Khái niệm và đoạn không nối thẳng với nhau, vì một khái
niệm có thể trải qua nhiều đoạn và một đoạn có thể chứa nhiều khái niệm; cả hai cùng thuộc về
mục. Đổi mô hình embedding thì chỉ tính lại `embedding`, giữ mục, khái niệm và đoạn.

#### `document_images`: hình trong tài liệu

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| document_id | uuid, FK `documents` | |
| kind | text | `figure` (hình trong tài liệu), `scan` (trang PDF scan), `file` (tài liệu là một ảnh) |
| page | int, có thể trống | Trang hoặc slide của ảnh |
| ordinal | int | Thứ tự trong tài liệu |
| sha256 | text | Mã băm của ảnh đã thu nhỏ |
| storage_key | text | Khóa tệp ảnh; trống với trang scan (vẽ lại được từ tệp gốc) |
| mime | text | Loại ảnh |
| text | text | Mô tả hình hoặc chữ chép từ ảnh; trống khi chưa đọc được |
| created_at | timestamptz | |

Mô tả của hình được lưu thành một đoạn trong `chunks`, nhờ đó biết hình thuộc mục nào. Tài liệu là
một ảnh nhiều chữ thì có thể thành nhiều đoạn cùng trỏ tới ảnh đó.

### 3.2. Lộ trình

Lộ trình gồm các phần, mỗi phần dạy một hay nhiều khái niệm, mỗi khái niệm được kiểm bằng nhiều câu
hỏi.

#### `learning_paths`: lộ trình

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| workspace_id | uuid, FK `workspaces` | |
| name, emoji | text | Tên và biểu tượng hiển thị |
| goal | text | Mục tiêu học |
| prior_knowledge | text | Điều người học đã biết, để gợi ý phần bỏ qua được |
| review_reminders | bool | Có nhắc ôn không |
| status | text | `draft` chưa duyệt, `active` đã duyệt |
| stage, progress | text, int | Bước đang chạy khi lập lộ trình và tiến độ 0–100; `stage` trống khi không chạy |
| error | text | Mã lỗi khi lập, để báo và thử lại |
| candidates | jsonb | Các khái niệm tách được mà chưa đưa vào lộ trình, kèm ý, nguồn và quan hệ của chúng, để người học chọn thêm; duyệt xong thì bỏ |
| revision | int | Tăng mỗi lần ghi, để không ghi đè lên bản mới hơn |
| created_at, updated_at | timestamptz | |

Các tài liệu mà lộ trình dùng là quan hệ nhiều–nhiều với `documents`, lưu bằng bảng nối
`path_documents` gồm hai khóa ngoại. Bảng nối được ghi ngay khi tạo lộ trình, để hệ thống biết phải
chờ tài liệu nào xử lý xong; chọn cả một kho thì ghi từng tài liệu của kho đó.

Lập lộ trình chạy nền qua nhiều bước, nên bước đang chạy lưu ở `stage`: đóng trang vẫn chạy tiếp, máy chủ
khởi động lại thì chạy lại từ các khái niệm đã tách của tài liệu. Thêm tài liệu vào lộ trình đang học cũng
dùng các cột này, `status` vẫn là `active` nên người học vẫn học được.

Lộ trình từ nhiều tài liệu, từ trang web hoặc không có tài liệu thì hiện rõ thứ tự là do hệ thống đề xuất;
điều này biết được từ `path_documents`, không lưu thành cột.

#### `path_parts`: phần của lộ trình

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| path_id | uuid, FK `learning_paths` | |
| position | int | Thứ tự trong lộ trình |
| name | text | |
| objective | text | Mục tiêu: học xong làm được gì |
| status | text | `new` chưa học, `learning` đang học, `passed` đã qua bài cuối phần, `later` để sau, `known` người học đã biết, đã hỏi kiểm |
| created_at, updated_at | timestamptz | |

Nguồn của phần là nguồn của các khái niệm trong đó. Lộ trình hoàn thành khi mọi phần đều `passed`
hoặc `known`. Lịch ôn nằm ở từng khái niệm; phần `known` không hẹn ôn.

#### `path_concepts`: khái niệm mà người học phải học

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| part_id | uuid, FK `path_parts` | Phần dạy khái niệm này |
| position | int | Thứ tự dạy trong phần |
| name | text | |
| status | text | `new` chưa học, `learning` đang học, `passed` tạm đạt, `mastered` nắm vững, `relearn` quên khi ôn, cần học lại, `later` để sau, `claimed` người học nói đã biết và chờ hỏi, `known` đã hỏi và đúng |
| ideas | jsonb | Các ý cần nắm của khái niệm, tối đa 4, mỗi ý kèm câu trích, trang và khái niệm của tài liệu mà ý đó lấy từ |
| mastery | real | Xác suất đã nắm P, từ 0 đến 1; ban đầu 0,10 |
| stability | real, có thể trống | Độ bền trí nhớ S, tính bằng ngày; trống khi chưa tạm đạt lần nào |
| difficulty | real, có thể trống | Độ khó D, từ 1 đến 10 |
| last_review_at | timestamptz, có thể trống | Lần tạm đạt hoặc ôn gần nhất, để tính khả năng còn nhớ hôm nay |
| next_review_at | timestamptz, có thể trống | Ngày ôn tới; trống khi không hẹn |

`ideas` được ghi lúc lập lộ trình, gộp từ các ý của những khái niệm tài liệu mà nó lấy từ, rồi giữ nguyên
để giảng, soạn câu hỏi, chấm và xét đạt theo cùng một danh sách. Lộ trình không có tài liệu thì các ý không
có câu trích. Ý nào đã được trả lời đúng thì tính từ `questions`, không lưu riêng.

Mỗi khái niệm chỉ thuộc một phần, để tiến độ không bị đếm ở hai nơi. Lập và kiểm xong mới ghi phần và
khái niệm vào bảng. Khái niệm chưa chọn nằm ở `candidates` của lộ trình; người học chọn thêm cái nào thì cái
đó và kiến thức nền của nó mới thành dòng ở đây.

Nguồn của khái niệm là quan hệ nhiều–nhiều với `document_concepts`, lưu bằng bảng nối
`path_concept_sources` gồm hai khóa ngoại. Tên tài liệu, mục, trang và câu trích lấy từ phía tài liệu,
không chép lại. Ví dụ một khái niệm gộp từ hai tài liệu:

| Khái niệm phải học | Khái niệm trong tài liệu |
|---|---|
| Định nghĩa đạo hàm | "Định nghĩa đạo hàm", Giáo trình.pdf, mục 2.1, trang 34 |
| Định nghĩa đạo hàm | "Đạo hàm là gì", Bài giảng 3.pptx, trang 5 |

Khái niệm cần biết trước là quan hệ nhiều–nhiều của `path_concepts` với chính nó, lưu bằng bảng nối
`path_concept_prerequisites`:

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| concept_id | uuid, PK, FK `path_concepts` | Khái niệm đang xét |
| requires_id | uuid, PK, FK `path_concepts` | Khái niệm cần biết trước |
| reason | text | Vì sao cần biết trước, ví dụ "thao tác trên cây viết bằng đệ quy" |
| moved_up | bool | Vì quan hệ này mà khái niệm cần biết trước được thêm vào lộ trình hoặc được đưa lên trước so với tài liệu |

Quan hệ nằm ở lộ trình chứ không ở tài liệu, vì chỉ xét giữa các khái niệm đã chọn và đã gộp, có thể từ
nhiều tài liệu. Quan hệ dùng để thêm kiến thức nền và đưa nền lên trước khi lập lộ trình, tìm kiến thức hổng
khi người học bị kẹt, và ưu tiên khi ôn. `moved_up` để lúc duyệt hiện được lý do, ví dụ "Đệ quy học trước vì
Cây cần".

#### `questions`: câu hỏi, câu trả lời và kết quả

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
| response | text, có thể trống | Câu trả lời của người học; trống khi người học nói không nhớ |
| assisted | bool | Người học đã được gợi ý trước khi trả lời |
| result | text, có thể trống | `correct` đúng, `partial` thiếu ý, `incorrect` sai; trống khi chưa chấm |
| detail | jsonb | Từng ý có, thiếu, sai hay chưa chắc, kèm chỗ người học đã viết; hiểu sai rút ra; kết quả cũ nếu đã chấm lại; lý do nếu câu bị hủy |
| review_no | int, có thể trống | Câu thuộc lần ôn thứ mấy của khái niệm; trống với câu không phải câu ôn |
| answered_at | timestamptz, có thể trống | Lúc trả lời; trống khi chưa trả lời |
| created_at | timestamptz | |

Mỗi câu kiểm một khái niệm; câu dùng tới nhiều khái niệm thì ghi khái niệm chính mà câu muốn kiểm.
Một khái niệm có bao nhiêu câu cũng được.

Bài cuối phần là một bộ câu `final`, khái niệm nào của phần, trừ khái niệm `later`, cũng có ít nhất một câu, nhiều nội dung
thì nhiều câu hơn. Ví dụ:

| Câu | Khái niệm | Loại | Kết quả |
|---|---|---|---|
| 1 | Định nghĩa đạo hàm | `choice` | `correct` |
| 2 | Định nghĩa đạo hàm | `short` | `correct` |
| 3 | Ý nghĩa hình học | `open` | `incorrect` |

Hiểu sai của người học về một khái niệm lấy từ các câu của khái niệm đó, không lưu bảng riêng. Ý còn chưa
chắc thì câu vẫn `waiting`, hỏi lại cho rõ rồi mới có `result`.

Mỗi câu chỉ lưu và chấm câu trả lời đầu tiên. Trả lời sai lần đầu thì người học được gợi ý để tự
sửa; phần sửa nằm trong cuộc trò chuyện, không tính thêm là đúng hay sai. Trả lời trống được chấm là
`incorrect`.

### 3.3. Trò chuyện

#### `sessions`: cuộc trò chuyện

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| workspace_id | uuid, FK `workspaces` | |
| path_id | uuid, FK `learning_paths`, có thể trống | Lộ trình đang học trong cuộc trò chuyện này; xóa lộ trình thì xóa luôn cuộc trò chuyện |
| title | text | |
| summary | jsonb | Tóm tắt phần đầu khi cuộc trò chuyện dài |
| preferences | jsonb | Lựa chọn trên màn hình: mô hình, kho tài liệu đang chọn, ghi chép mở lần cuối |
| archived_at | timestamptz | |
| created_at, updated_at | timestamptz | |

#### `messages`: tin nhắn

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | bigint, PK, tự tăng | |
| session_id | uuid, FK `sessions` | |
| parent_id | bigint, FK `messages` | Tin nhắn trước trên cùng nhánh (sửa tin nhắn thì rẽ nhánh) |
| role | text | `user` hoặc `assistant` |
| content | text | |
| extra | jsonb | Nguồn trích dẫn, mã câu hỏi hiện trong tin nhắn (để mở đúng cuộc trò chuyện có câu đang chờ), bản ghi mục đính kèm, phần riêng của mô hình để gửi lại ở lượt sau |
| created_at | timestamptz | |

#### `turns`: một lượt hỏi đáp

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| session_id | uuid, FK `sessions` | |
| message_id | bigint, FK `messages` | Câu trả lời của lượt |
| capability | text | Phần chạy lượt: trò chuyện hoặc lộ trình |
| status | text | `queued` (chờ chạy), `running`, `waiting_input` (chờ người học trả lời câu AI hỏi lại), `completed`, `failed`, `cancelled` |
| error | text | |
| failure_code | text | Loại lỗi khi lượt thất bại |
| retryable | bool | Thử lại có thể thành công không |
| created_at, finished_at | timestamptz | |

#### `turn_events`: sự kiện phát ra trong lượt, để phát lại khi mất kết nối

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| turn_id | uuid, PK, FK `turns` | |
| seq | int, PK | Thứ tự |
| type | text | |
| data | jsonb | |
| created_at | timestamptz | |

### 3.4. Tài khoản

#### `groups`: nhóm và cấu hình dịch vụ của nhóm

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| model_catalog | jsonb | Cấu hình dịch vụ AI của nhóm |
| catalog_revision | int | Tăng mỗi lần cấu hình đổi |
| codex_session | bytea | Phiên đăng nhập ChatGPT, đã mã hóa |
| created_at | timestamptz | |

#### `accounts`: tài khoản chủ nhóm và người học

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
| memory_enabled | bool | Bật bộ nhớ; tắt thì không ghi nhớ thêm và không dùng khi trả lời |
| disabled | bool | Khóa tài khoản: không đăng nhập, không gọi được gì; đặt ngay khi bắt đầu xóa người học |
| created_at | timestamptz | Ngày tham gia |

#### `workspaces`: không gian học

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| account_id | uuid, FK `accounts` | |
| name | text | |
| is_default | bool | Không gian mặc định, tạo cùng tài khoản |
| archived_at | timestamptz | Đã lưu trữ |
| note_folders | jsonb | Đường dẫn thư mục ghi chép, để thư mục trống vẫn hiện |
| created_at | timestamptz | |

#### `memories`: bộ nhớ người học

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| account_id | uuid, PK, FK `accounts` | |
| slot | text, PK | Phần bộ nhớ, ví dụ hồ sơ, sở thích, tóm tắt gần đây |
| content | text | Markdown, mỗi ý nhớ là một gạch đầu dòng có mã và nguồn riêng; người học xem, sửa, xóa được từng ý |
| updated_at | timestamptz | |

### 3.5. Ghi chép

#### `notes`: ghi chép của người học

| Cột | Kiểu | Ý nghĩa |
|---|---|---|
| id | uuid, PK | |
| workspace_id | uuid, FK `workspaces` | |
| folder | text | Đường dẫn thư mục (`a/b`), trống là ngoài cùng |
| title | text | Tên người học đặt; trống thì hiện dòng đầu của nội dung |
| content | text | Markdown |
| revision | int | Tăng mỗi lần đổi tên hoặc nội dung, để biết ghi chép đã đổi từ lúc đọc |
| created_at, updated_at | timestamptz | |

## 4. Dùng các bảng thế nào

### 4.1. Theo bước của vòng học

| Bước | Đọc | Ghi |
|---|---|---|
| Xử lý tài liệu | Tệp gốc | `documents`, `document_sections`, `chunks`, `document_images`, rồi `document_concepts` |
| Tạo lộ trình | Các tài liệu người học chọn | `learning_paths` (`draft`) và các tài liệu nối với nó |
| Gộp khái niệm trùng, lập đồ thị phụ thuộc | Mục và khái niệm của các tài liệu đó | `stage`, `progress`; khái niệm và quan hệ giữ tạm |
| Chọn theo mục tiêu, xếp, chia phần, kiểm | Khái niệm và quan hệ vừa tìm, thứ tự của tài liệu | `path_parts`, `path_concepts`, nguồn và khái niệm cần biết trước của chúng; `candidates` |
| Duyệt dàn ý | Dàn ý kèm nguồn, `candidates` | Khái niệm người học chọn thêm; câu `probe` cho phần người học nói đã biết, phần `known`, phần hay khái niệm người học bỏ, thứ tự người học đổi; đồng ý thì lộ trình thành `active`, bỏ `candidates` |
| Dạy một khái niệm | Khái niệm chưa tạm đạt đầu tiên của phần → nguồn → chữ của mục; hiểu sai đã ghi | |
| Hỏi và chấm | Các câu đã hỏi về khái niệm, để không hỏi trùng | `questions` |
| Cập nhật khái niệm | Các câu của khái niệm, theo thứ tự | `mastery`; tạm đạt thì `passed`, `stability`, `difficulty`, `next_review_at` |
| Người học bị kẹt | Khái niệm cần biết trước | Câu `probe` |
| Xong phần | Các câu cuối phần của từng khái niệm | Phần `passed` |
| Ôn | Các khái niệm có `next_review_at` đã tới | Như hỏi và chấm, rồi `stability`, `difficulty`, `next_review_at`, trạng thái mới |

Dàn ý đầu tiên được đối chiếu với danh sách khái niệm và thứ tự của tài liệu. Từ đó về sau, mỗi lần gia
sư sửa thì so với dàn ý trước khi sửa: chỉ khác ở chỗ người học yêu cầu. Dạy bù kiến thức nền diễn ra ngay trong cuộc trò chuyện, không thành phần mới của lộ trình.

### 4.2. Tính mức nắm vững

`mastery` tính từ `questions` theo công thức ở `docs/researchs/04-khung-loi.md` mục 3.4. Mỗi câu chấm xong thì
cập nhật tiếp; hủy câu hoặc chấm lại thì tính lại từ đầu, xét các câu theo `answered_at`.

- Không tính câu `void`, câu `skipped`, và câu `assisted` mà đúng. Câu `assisted` mà sai thì tính là sai.
- Tỉ lệ ý đúng của một câu đếm từ `detail`; trắc nghiệm và đáp án ngắn thì theo `result`.
- Khái niệm từng bị quên khi ôn thì tính lại từ 0,10, chỉ xét các câu sau lần quên gần nhất, kể cả khi xét
  các ý đã trả lời đúng.
- Khái niệm thành `passed` khi đạt luật ở mục 3.4 của tài liệu phần lõi. Các ý đã trả lời đúng, số lần sai
  liên tiếp và số lần đã giúp đếm từ `questions`, không lưu thành cột.
- Câu cuối phần và câu ôn cập nhật `mastery` cùng cách. Câu cuối phần trả lời chưa đúng
  thì khái niệm về `learning` để luyện lại, rồi làm câu cuối phần mới.
- Phần thành `passed` khi mọi khái niệm, trừ khái niệm `later`, đều có câu cuối phần làm đúng sau lần sai
  gần nhất, không khái niệm nào dưới ngưỡng, và không còn câu nào chờ.
- Câu `probe` về khái niệm nền ghi vào chính khái niệm nền đó.

### 4.3. Hẹn ôn

Lịch ôn theo từng khái niệm, tính bằng FSRS-6. Khả năng còn nhớ hôm nay không lưu, tính từ `stability` và
`last_review_at`.

| Lúc | `stability`, `difficulty` | `next_review_at` | Trạng thái |
|---|---|---|---|
| Vừa tạm đạt | Khởi tạo theo mức Good, học chật vật thì mức Hard | Hôm nay cộng `stability` ngày | `passed` |
| Ôn: đúng câu đầu | FSRS cập nhật theo mức Good | Hôm ôn cộng `stability` ngày | `mastered` |
| Ôn: thiếu ý ở câu đầu, đúng câu thứ hai | FSRS cập nhật theo mức Hard | Hôm ôn cộng `stability` ngày | `mastered` |
| Ôn: sai câu đầu, chưa đúng ở câu thứ hai, không nhớ, hoặc cần gợi ý | FSRS cập nhật theo mức Again | Hôm ôn cộng `stability` ngày | `relearn`; luyện đạt lại thì về `passed` |
| `stability` từ 60 ngày | Giữ nguyên | Trống, không hẹn nữa | `mastered` |

Ôn trễ hay ôn sớm đều tính đúng, vì FSRS dùng số ngày thật đã qua. Học lại không khởi tạo lại trí nhớ, chỉ
dùng tiếp giá trị sau khi quên.

### 4.4. Sửa dàn ý, học lại, xóa tài liệu

- Gộp hoặc tách phần: chuyển khái niệm sang phần mới trước khi bỏ phần cũ; câu hỏi đi theo khái niệm
  nên kết quả vẫn giữ.
- Người học bỏ một phần hay một khái niệm: xóa dòng đó, câu hỏi xóa theo.
- Học lại từ đầu: xóa `questions` của lộ trình; trạng thái, mức nắm vững và lịch ôn về ban đầu, dàn ý và
  quan hệ giữa các khái niệm giữ nguyên.
- Xóa tài liệu, hoặc tải lên tệp trùng tên để thay: mục, khái niệm, đoạn của tài liệu cũ xóa theo.
  Lộ trình đang dùng tài liệu đó thì hệ thống cảnh báo trước, nói rõ lộ trình nào. Người học vẫn làm
  thì khái niệm và tiến độ giữ nguyên, chỉ mất nguồn từ tài liệu đó; không còn nguồn nào khác thì gia
  sư nói rõ là đang giảng không theo tài liệu.

### 4.5. Theo ca sử dụng

| Ca sử dụng | Bảng chính |
|---|---|
| UC1.1 Lập lộ trình | `learning_paths`, `documents`, `path_parts`, `path_concepts`, `document_concepts` |
| UC1.2 Học và kiểm tra nắm vững | `path_parts`, `path_concepts`, `questions`, `chunks` |
| UC1.3 Ôn tập theo lịch | Như UC1.2 |
| UC1.4 Theo dõi tiến độ lộ trình | `path_parts`, `path_concepts`, `questions` |
| UC2.1 Trò chuyện với AI | `sessions`, `messages`, `turns`, `turn_events`, `chunks` |
| UC2.2 Quản lý tài liệu học | `document_libraries`, `documents`, `document_sections`, `document_concepts`, `document_images`, `chunks` |
| UC2.3 Ghi chép trong lúc học | `notes` |
| UC2.4 Điều chỉnh bộ nhớ của AI | `memories`, `accounts` |
| UC2.5 Tổ chức không gian học | `workspaces` |
| UC3.1 Cấp và thu hồi tài khoản | `groups`, `accounts` |
| UC3.2 Cấu hình dịch vụ bên ngoài | `groups` |

## 5. Ràng buộc và chỉ mục

### 5.1. Cơ sở dữ liệu giữ

- Mỗi nhóm có đúng một chủ nhóm; mỗi tài khoản có một không gian mặc định; email không trùng.
- Mỗi cuộc trò chuyện chỉ có một lượt chưa xong.
- Tên tệp không trùng trong một thư mục của kho.
- Một lộ trình không nối hai lần tới cùng một tài liệu; một khái niệm phải học không nối hai lần tới cùng một khái niệm của tài liệu.
- Khái niệm phải học nào cũng thuộc một phần.
- `mastery` từ 0 đến 1, `difficulty` từ 1 đến 10, `stability` lớn hơn 0.
- Một khái niệm không cần chính nó, và một cặp khái niệm chỉ có một quan hệ.
- Câu hỏi nào cũng kiểm đúng một khái niệm.

### 5.2. Hệ thống giữ

- Quan hệ cần biết trước không tạo thành vòng, và chỉ nối các khái niệm cùng lộ trình.
- Khái niệm cần biết trước đứng trước khái niệm cần nó, trừ chỗ người học tự đổi.
- Lúc đối chiếu dàn ý, khái niệm phải học nào cũng có ít nhất một nguồn; trừ lộ trình lập khi
  không có tài liệu mà cũng không tìm được trên web.
- Cả lộ trình chỉ có một câu đang chờ, hoặc một bộ câu cuối phần.
- Câu hỏi chỉ hỏi các ý có trong `ideas` của khái niệm; câu ôn không dùng `choice`.
- Bài cuối phần có câu cho mọi khái niệm của phần, trừ khái niệm `later`.
- Cuộc trò chuyện, lộ trình và tài liệu nối với nhau phải cùng không gian học.
- Mỗi thay đổi trong một lộ trình khóa dòng `learning_paths` của nó trước khi ghi, để hai thay đổi
  cùng lúc không đè lên nhau.

### 5.3. Chỉ mục

Mọi cột khóa ngoại đều có chỉ mục. Thêm chỉ mục GIN trên `chunks.search_text` để tìm theo từ khóa,
và chỉ mục trên `path_concepts.next_review_at` để tìm khái niệm đến hạn ôn.
