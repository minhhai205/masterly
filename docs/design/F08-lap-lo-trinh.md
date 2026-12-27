# F08 – Lập lộ trình: ghi chú thiết kế

Người học viết mục tiêu và chọn tài liệu; hệ thống tìm các khái niệm trong tài liệu, sắp thứ tự học,
chia thành phần, rồi người học xem lại, sửa và duyệt. Cơ sở của cách làm nằm ở
`docs/researchs/04-khung-loi.md` mục 2; các bảng ở `docs/design/co-so-du-lieu.md`; cắt tài liệu thành
mục và tách khái niệm ở `docs/design/F07-tai-lieu-hoc.md`.

Liên quan đặc tả: UC1.1 – Lập lộ trình.

## 1. Vị trí trong kiến trúc

```text
Web (Next.js)
   │  REST /api/v1/learning-paths
   ▼
Backend (FastAPI)
   ├─ Router lộ trình: tạo, nhận tệp, lập, dừng, sửa, duyệt, đổi tên, xóa
   ├─ Bộ lập lộ trình (chạy nền)
   │     ├─ Tìm trang web, khi không có tài liệu
   │     ├─ Chờ tài liệu xử lý xong, tách khái niệm (F07)
   │     ├─ Gộp khái niệm trùng
   │     ├─ Lập đồ thị khái niệm cần biết trước
   │     ├─ Chọn khái niệm theo mục tiêu
   │     └─ Sắp thứ tự, chia phần
   ├─ Phần lõi sắp thứ tự (không gọi mô hình, không lưu trữ)
   └─ Kho lộ trình: phần, khái niệm, quan hệ, theo tài khoản
   ▼
PostgreSQL
```

## 2. Các bước lập

| Bước | Ai làm | Việc |
|---|---|---|
| Tìm tài liệu trên web | Mô hình và công cụ tìm web | Chỉ khi không có tài liệu. Mô hình lập danh sách chủ đề theo thứ tự dạy (tham khảo đề cương tìm được), hệ thống tìm trang cho từng chủ đề, mô hình giữ những trang thật sự giảng. Trang được lưu thành tài liệu trong một kho mới mang tên lộ trình |
| Xử lý tài liệu | Hệ thống | Chờ mọi tài liệu đọc xong |
| Tách khái niệm | Mô hình | Đọc các mục chưa đọc. Kết quả nằm ở tài liệu nên lộ trình khác dùng lại |
| Gộp khái niệm trùng | Embedding và mô hình | Mỗi khái niệm được so với ba khái niệm gần nghĩa nhất; mô hình quyết cặp nào là một. Các ý được gộp lại, quá bốn ý thì tách thành khái niệm riêng. Ý nào mô hình bỏ sót thì hệ thống thêm lại |
| Tìm khái niệm cần học trước | Mô hình | Đọc cả danh sách, cho biết mỗi khái niệm cần khái niệm nào trước và vì sao, tối đa ba. Quan hệ ngược thứ tự tài liệu phải có đoạn văn làm chứng và được xác nhận lại |
| Chọn theo mục tiêu | Mô hình | Mỗi khái niệm: mục tiêu có cần không, người học đã nói là biết chưa. Mục tiêu là chủ đề của tài liệu người học chọn thì cần cả tài liệu; chỉ là một phần thì cần phần đó. Không chắc thì coi là cần |
| Sắp thứ tự, chia phần | Hệ thống, mô hình | Hệ thống thêm kiến thức nền, sắp thứ tự; mô hình chỉ chọn chỗ cắt phần, đặt tên và mục tiêu của phần |

Sắp thứ tự gồm bốn việc, theo đúng thứ tự này:

1. Thứ tự gốc là thứ tự các khái niệm trong tài liệu. Có nhiều tài liệu thì đi theo tài liệu có nhiều
   khái niệm cần nhất; khái niệm chỉ có ở tài liệu khác đứng ngay sau khái niệm mà nó cần, không cần gì thì
   đứng cuối. Trang tìm trên web thì đi lần lượt theo chủ đề.
2. Bỏ quan hệ gây vòng: trong mỗi vòng bỏ quan hệ đi ngược thứ tự gốc xa nhất.
3. Từ các khái niệm mục tiêu cần, thêm mọi khái niệm chúng dựa vào; gặp khái niệm người học đã biết thì dừng.
4. Đi theo thứ tự gốc; tới một khái niệm mà còn thiếu khái niệm cần trước thì đưa khái niệm đó lên trước.

Khái niệm không đưa vào lộ trình (mục tiêu không cần, hoặc người học đã biết) vẫn được giữ tới khi duyệt,
để người học thêm lại.

## 3. Giao tiếp

| Đường | Gửi | Trả |
|---|---|---|
| `GET /api/v1/learning-paths` | | các lộ trình, mới đổi trước |
| `POST /api/v1/learning-paths` | mục tiêu, điều đã biết, biểu tượng, mã tài liệu trong kho (tối đa 50), có lập ngay không | lộ trình |
| `GET …/{id}` | | lộ trình kèm tài liệu, các phần, khái niệm chưa chọn |
| `POST …/{id}/documents` | tệp, mã kho (trống là tạo kho mới) | tệp nhận, tệp từ chối kèm lý do |
| `POST …/{id}/build` | mục tiêu và điều đã biết nếu đổi, có bỏ qua phần lỗi không | lộ trình đang lập |
| `POST …/{id}/stop` | | lộ trình |
| `PUT …/{id}/outline` | phiên bản, các phần với khái niệm theo thứ tự | lộ trình |
| `POST …/{id}/concepts` | phiên bản, mã các khái niệm muốn thêm | lộ trình |
| `POST …/{id}/approve` | phiên bản | lộ trình |
| `PATCH …/{id}`, `DELETE …/{id}` | tên | lộ trình; `{deleted: true}` |

Từ chối trả mã trong `detail`: `building` (đang lập), `approved` (đã duyệt), `changed` (đã sửa ở nơi khác),
`bad_outline`, `empty`, `embedding_not_set`, `document_not_found`. Lộ trình của tài khoản khác trả 404.

Lần lập dừng giữa chừng để lại mã ở lộ trình: `documents_failed`, `concepts_failed` (thử lại, hoặc bỏ qua
phần lỗi mà làm tiếp), `no_concepts`, `nothing_to_learn`, `model_failed`, `embedding_not_set`,
`embedding_failed`, `stopped`.

## 4. Quyết định thiết kế

Lập:

- **Mô hình đọc và phán đoán, hệ thống sắp thứ tự.** Mô hình xếp thẳng thứ tự thì mỗi lần một kiểu và không
  kiểm được. Tách ra thì chỗ nào khái niệm bị đưa lên trước cũng có lý do để hiện cho người học.
- **Thứ tự tài liệu là chính, đồ thị chỉ sửa.** Tác giả đã sắp để dạy được. Thứ tự gốc đã ổn thì kết quả
  giữ nguyên nó.
- **Quan hệ ngược tài liệu phải được xác nhận.** Quan hệ thuận mà sai thì chỉ thừa một khái niệm; quan hệ
  ngược mà sai thì đảo hỏng một thứ tự đang đúng. Tìm đoạn văn làm chứng thì chấp nhận cả cách gọi tắt: sách
  viết "gọi đệ quy" vẫn là nhắc tới "Hàm đệ quy".
- **Khái niệm gần nghĩa phải được mô hình xác nhận mới gộp.** Ngăn xếp và hàng đợi cũng gần nghĩa mà không
  phải một.
- **Lộ trình viết theo ngôn ngữ của mục tiêu.** Mục tiêu không cho biết (chỉ có tên riêng, từ tiếng Anh) thì
  theo tài liệu, sau cùng mới theo ngôn ngữ giao diện, để tên phần và khái niệm không lẫn hai thứ tiếng.
  Tên khái niệm giữ như tài liệu gọi.
- **Chỉ ghi khi lập xong cả lộ trình.** Dừng hay lỗi giữa chừng thì lộ trình cũ còn nguyên.
- **Mô hình không trả lời thì chỉ dừng khi buộc phải dừng.** Không gộp được ý thì giữ các ý như cũ; không
  chia được phần thì cứ bốn khái niệm một phần. Thiếu câu trả lời ở bước tìm cặp trùng, tìm quan hệ hoặc
  chọn theo mục tiêu thì mới dừng và cho thử lại.
- **Chạy nền, chạy tiếp được.** Đóng trang vẫn chạy; máy chủ khởi động lại thì lập lại, phần tài liệu đã đọc
  không đọc nữa.

Tài liệu:

- **Tệp tải lên khi tạo nằm trong một kho mới mang tên lộ trình.** Người học thấy và quản lý được chúng như
  mọi tài liệu khác, và một tệp trùng tên không thay mất tài liệu đang có. Xóa lộ trình không xóa kho.
- **Trang web cũng thành tài liệu.** Có câu trích, có nguồn, mở lại được, và đi qua đúng các bước như tệp.
  Không tìm được trang nào, hoặc nhóm chưa có mô hình embedding, thì mô hình tự viết khái niệm và trang nói rõ là
  không có tài liệu.
- **Có tài liệu thì cần mô hình embedding.** Thiếu thì từ chối ngay lúc chọn, không để lỗi giữa chừng.
- **Ghi chép không làm nguồn.** Ghi chép là phần người học viết lại, không phải tài liệu dạy có thứ tự.

Xem lại và duyệt:

- **Sửa tay trên bản nháp, lưu ngay từng thay đổi.** Đổi chỗ, tách, gộp, đổi tên phần, bỏ hay thêm khái niệm.
  Mỗi lần lưu gửi kèm phiên bản, nên trang cũ không ghi đè bản mới.
- **Người học được đặt sai thứ tự, nhưng có báo.** Khái niệm cần học trước mà đứng sau, hoặc đã bị bỏ ra, thì
  hiện cảnh báo và nút đưa về.
- **Thêm một khái niệm thì kiến thức nền của nó vào theo,** trừ cái người học đã biết. Nó đứng đúng chỗ theo thứ
  tự gốc, trước khái niệm cần nó.
- **Duyệt xong không sửa nữa.** Tiến độ học gắn với từng khái niệm; muốn khác thì lập lại.
- **Điều người học nói đã biết thành phần đầu tiên khi duyệt,** nếu mục tiêu hay một khái niệm của lộ trình cần tới
  nó. Mỗi khái niệm được hỏi một câu thay vì tin ngay; cái không cần tới thì bỏ.
- **Lập lại được với mục tiêu khác.** Nhanh hơn lần đầu vì khái niệm của tài liệu đã có. Tài liệu tìm trên web
  mà mục tiêu đổi thì tìm lại.

## 5. Giao diện

| Màn | Nội dung |
|---|---|
| Danh sách lộ trình | Thẻ từng lộ trình: biểu tượng, tên, mục tiêu, trạng thái (bước đang lập, lập chưa xong, chờ xem lại, đã duyệt), số phần, số khái niệm; đang học thì số khái niệm đã xong và cần ôn |
| Tạo lộ trình | Hai bước. Mục tiêu: mục tiêu, điều đã biết, biểu tượng. Tài liệu: tải tệp lên, hoặc chọn kho hay từng tài liệu trong kho; bỏ qua được. Tệp bị từ chối thì nêu lý do rồi mới đi tiếp |
| Đang lập | Các bước, bước đang chạy kèm tiến độ, danh sách tài liệu, nút Dừng |
| Lập chưa xong | Lý do, nút Thử lại, Bỏ qua và làm tiếp (khi có phần lỗi), Đổi mục tiêu; bản trước đó vẫn hiện bên dưới |
| Xem lại | Các phần và khái niệm, kéo thả hoặc dùng nút; mỗi khái niệm mở ra ý cần nắm kèm câu trích, khái niệm cần học trước kèm lý do, chỗ trong tài liệu (bấm mở đúng trang). Bên phải: khái niệm không đưa vào lộ trình, tài liệu. Nút Duyệt |
| Đã duyệt | Tiến độ và các nút học, ôn (F09–F11); nút Lập lại |

## 6. Giới hạn

- Mục tiêu và điều đã biết tối đa 2.000 ký tự; tối đa 50 tài liệu; mỗi lần tải 20 tệp.
- Trên 150 khái niệm thì hỏi quan hệ theo từng nhóm, chỉ gửi tên của cả danh sách.
- Tìm web: tối đa 12 chủ đề, mỗi chủ đề giữ nhiều nhất 2 trang, mỗi trang đọc 30.000 ký tự.
- Chưa thêm tài liệu được vào lộ trình đã duyệt.
- Lộ trình chỉ nằm ở không gian học mặc định.
