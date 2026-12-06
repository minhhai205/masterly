# F14 – Ghi chép trong lúc học: ghi chú thiết kế

Ghi chú này viết trong lúc làm F14, làm nguyên liệu cho chương 3 (thiết kế). Người học viết ghi
chép Markdown ở trang Ghi chép hoặc ngay cạnh cuộc trò chuyện, xếp chúng vào thư mục, và nhờ AI
ghi giúp, sửa giúp. Bảng `notes` và cột thư mục ở `docs/design/co-so-du-lieu.md`.

Liên quan đặc tả: UC2.3 – Ghi chép trong lúc học.

## 1. Vị trí trong kiến trúc

```text
Web (Next.js)
   │  REST /api/v1/notes
   ▼
Backend (FastAPI)
   ├─ Router ghi chép: ghi chép và thư mục của tài khoản đang đăng nhập
   └─ Kho lưu ghi chép: đọc, ghi, tìm, chuyển thư mục trong các không gian học của tài khoản
   ▼
PostgreSQL: notes, workspaces (thư mục ghi chép)
```

## 2. Thành phần

| Thành phần | Việc |
|---|---|
| Router ghi chép | Liệt kê, tìm, tạo, đọc, sửa, chuyển, xóa ghi chép; tạo, chuyển, đổi tên, xóa thư mục |
| Kho lưu ghi chép | Mọi đọc ghi giới hạn trong các không gian học của tài khoản; lấy tên hiện và đoạn xem trước từ nội dung; tăng số phiên bản mỗi lần ghi chép đổi |

## 3. Giao tiếp

Mọi đường cần phiên đăng nhập. Ghi chép, thư mục hay không gian học của tài khoản khác trả về
404 như không tồn tại. Từ chối mang mã trong `detail` để trang dịch.

| Đường API | Vào | Ra |
|---|---|---|
| `GET /api/v1/notes` | không gian học (trống là mặc định), chữ cần tìm | thư mục; ghi chép mới đổi trước, mỗi cái có tên, tên lấy từ nội dung, đoạn xem trước (khi tìm thì cắt quanh chỗ khớp), thư mục, phiên bản, cuộc trò chuyện nguồn |
| `POST /api/v1/notes` | tên, nội dung, thư mục, không gian học, cuộc trò chuyện đang mở | 201 kèm ghi chép |
| `GET /api/v1/notes/{id}` | | ghi chép kèm nội dung |
| `PATCH /api/v1/notes/{id}` | tên và/hoặc nội dung; phiên bản đã đọc (không bắt buộc) | ghi chép; phiên bản đã cũ thì 409 `changed` |
| `POST /api/v1/notes/{id}/move` | thư mục đích | ghi chép |
| `DELETE /api/v1/notes/{id}` | | `{deleted: true}` |
| `POST /api/v1/notes/folders` | đường dẫn | danh sách thư mục |
| `POST /api/v1/notes/folders/move` | thư mục, thư mục đích | danh sách thư mục; vào chính nó 422 `into_itself`, trùng tên 409 `folder_taken` |
| `POST /api/v1/notes/folders/rename` | thư mục, tên mới | danh sách thư mục; trùng tên 409 `folder_taken` |
| `POST /api/v1/notes/folders/delete` | thư mục | số ghi chép đã xóa theo |

Mã từ chối khác: `bad_folder` (đường dẫn sai, sâu quá năm cấp), `too_many_folders` (quá 500
thư mục), `title_too_long` (tên quá 200 ký tự), `too_long` (nội dung quá 600.000 ký tự),
`no_session` (cuộc trò chuyện không thuộc không gian học đó), `no_folder` (404).

## 4. Luồng chính

Lưu ghi chép:

1. Ghi chép mới chưa có tên; danh sách hiện dòng tiêu đề đầu tiên của nội dung, không có thì
   dòng đầu tiên.
2. Mỗi lần ghi, tên và nội dung được so với bản đang lưu; có đổi thì số phiên bản tăng một.
3. Người ghi gửi kèm phiên bản đã đọc thì bản đã đổi giữa chừng không bị đè: kho từ chối và
   người ghi đọc lại.

Thư mục:

1. Thư mục là đường dẫn tên (`Toán/Giải tích`), tối đa năm cấp. Không gian học giữ danh sách
   đường dẫn để thư mục trống vẫn hiện; tạo thư mục con thì có luôn các thư mục cha.
2. Chuyển hoặc đổi tên một thư mục thì đổi đường dẫn của nó, các thư mục con và mọi ghi chép
   bên trong trong cùng một giao dịch.
3. Xóa một thư mục thì xóa luôn các thư mục con và ghi chép bên trong.

## 5. Quyết định thiết kế

- **Tên trống tới khi người học đặt.** Tên hiện lấy từ dòng đầu mỗi lần đọc, nên đổi dòng đầu
  thì tên hiện đổi theo; lưu luôn tên lấy được sẽ giữ mãi những chữ gõ dở lúc tự lưu lần đầu.
- **Thư mục là đường dẫn, danh sách thư mục nằm ở không gian học.** Cùng cách với thư mục trong
  kho tài liệu; ghi chép không thuộc kho nào nên danh sách đặt ở không gian học.
- **Số phiên bản cho mỗi ghi chép.** Ghi chép được viết từ hai nơi (trang Ghi chép, ô ghi chú
  cạnh chat) và cả gia sư; số phiên bản cho biết ghi chép đã đổi từ lúc đọc mà không phải so
  cả nội dung.
- **Trang Ghi chép là mục riêng ở thanh bên, cạnh Tài liệu.** Tài liệu là thứ người học đưa vào
  cho gia sư tìm; ghi chép là thứ người học tự viết, nên tách hai chỗ cho khỏi lẫn.
- **Gõ là tự lưu, không có nút Lưu hay bản nháp.** Lưu sau 1,5 giây ngừng gõ, và lưu ngay khi
  rời ghi chép hoặc đóng trang; người học không phải nhớ bấm lưu, cũng không có hai bản khác nhau.
- **Ghi chép đổi ở nơi khác thì hiện bản mới, không ghi đè.** Trình soạn gửi kèm phiên bản đã
  đọc; bị từ chối thì tải bản mới nhất và báo một dòng.
- **Tìm bằng so khớp chữ, không theo nghĩa.** Người học tìm lại ghi chép của mình theo chữ đã
  viết; ghi chép đổi liên tục khi gõ, tính embedding mỗi lần lưu là tốn mà không cần.

## 6. Giao diện

| Màn | Gồm |
|---|---|
| Thanh bên | Mục "Ghi chép" sau "Tài liệu" |
| Trang Ghi chép, bên trái | Tên trang kèm số ghi chép; nút Thư mục mới, Ghi chép mới; ô tìm (kết quả hiện tên, thư mục, đoạn quanh chỗ khớp); cây thư mục và ghi chép. Rê chuột lên thư mục: ghi chép mới trong thư mục, đổi tên tại chỗ, chuyển đến, xóa (hỏi lại, nêu số ghi chép sẽ mất). Rê lên ghi chép: chuyển đến, xóa (hỏi lại). Kéo thả ghi chép hay thư mục vào thư mục khác hoặc ra ngoài cùng |
| Trang Ghi chép, bên phải | Chưa chọn thì lời nhắc và nút Ghi chép mới. Đã chọn: tên (bấm bút hoặc bấm đúp để đổi), số từ, số ký tự, "Đang lưu…/Đã lưu"; nút xóa hết nội dung (hỏi lại, hoàn tác được), tải về Markdown. Thanh định dạng: hoàn tác, làm lại, tiêu đề 1–6, đậm, nghiêng, gạch ngang, code, trích dẫn, ba loại danh sách, đường kẻ, bảng, liên kết, ảnh, khối code, khối công thức; nút cuộn theo nhau. Khung soạn và khung xem kéo được độ rộng (bấm đúp về một nửa), thu gọn được từng khung |

Ghi chép mở nằm trên địa chỉ trang, nên tải lại hay gửi đường dẫn vẫn mở đúng ghi chép đó.

## 7. Kiểm thử

- Không phiên 401; tài khoản khác không đọc, sửa, chuyển, xóa được ghi chép, không xem được
  không gian học, không gắn được cuộc trò chuyện của người khác.
- Tạo, đổi tên (gộp khoảng trắng; tên không đổi thì phiên bản giữ nguyên), tìm không phân biệt
  hoa thường, ký tự `%` không khớp mọi thứ, xóa.
- Phiên bản cũ bị từ chối và nội dung giữ nguyên.
- Thư mục: tạo kèm thư mục cha; chuyển ghi chép tạo thư mục đích; chuyển thư mục kéo theo thư
  mục con và ghi chép, không vào được chính nó; đổi tên trùng bị từ chối; xóa thư mục chỉ xóa
  ghi chép bên trong.
- Tên lấy từ dòng tiêu đề đầu hoặc dòng đầu; đoạn xem trước gộp dòng, cắt ở 160 ký tự.
