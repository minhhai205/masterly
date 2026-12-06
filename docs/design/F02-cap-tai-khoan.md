# F02 – Cấp và thu hồi tài khoản: ghi chú thiết kế

Ghi chú này viết trong lúc làm F02, làm nguyên liệu cho chương 3 (thiết kế). Chủ nhóm tạo tài
khoản cho người học trong nhóm của mình và xóa tài khoản không còn dùng. Đăng ký, đăng nhập,
vai trò và phiên nằm ở F01 (`docs/design/F01-dang-nhap.md`); mô hình của nhóm ở F03
(`docs/design/F03-cau-hinh-dich-vu.md`). F02 không đổi cấu trúc dữ liệu; các bảng ở
`docs/design/co-so-du-lieu.md`.

Liên quan đặc tả: UC3.1 – Cấp và thu hồi tài khoản.

## 1. Vị trí trong kiến trúc

```text
Web (Next.js)
   │  Trang quản lý tài khoản (chỉ chủ nhóm)
   │  REST /api/v1/accounts
   ▼
Backend (FastAPI)
   ├─ Router tài khoản: chỉ chủ nhóm, chỉ tài khoản trong nhóm mình
   ├─ Dịch vụ tài khoản: liệt kê tài khoản của nhóm, tạo người học, xóa người học
   ├─ Bộ chạy lượt: dừng các câu trả lời của người học sắp bị xóa
   └─ Lớp lưu tệp: xóa mọi tệp dưới tiền tố của tài khoản
   ▼
PostgreSQL: accounts, workspaces (và mọi bảng nối theo tài khoản)   Lưu tệp: thư mục hoặc S3
```

## 2. Thành phần

| Thành phần | Việc |
|---|---|
| Router tài khoản | Danh sách tài khoản của nhóm, tạo người học, xóa người học; cả router yêu cầu chủ nhóm |
| Dịch vụ tài khoản | Liệt kê tài khoản của nhóm, chủ nhóm trước rồi người học theo thứ tự tạo; tạo người học kèm không gian học mặc định (có từ F01); xóa người học: khóa, dừng câu trả lời, xóa dữ liệu, xóa tệp |
| Bộ chạy lượt | Dừng các lượt được nêu mà tiến trình này đang chạy, chờ phần đã viết được lưu (tối đa 8 giây) |
| Lớp lưu tệp | Xóa mọi tệp dưới một tiền tố; thư mục thì xóa cả thư mục, S3 thì liệt kê từng trang rồi xóa theo lô |

## 3. Giao tiếp

Mọi đường cần phiên của chủ nhóm: không có phiên 401, người học 403. Tài khoản của nhóm khác
trả về 404 như không tồn tại.

| Đường API | Vào | Ra |
|---|---|---|
| `GET /api/v1/accounts` | | tài khoản của nhóm: mã, email, tên hiển thị, vai trò, ảnh đại diện, ngày tham gia, có phải mình không |
| `POST /api/v1/accounts` | email, mật khẩu (8 ký tự đến 72 byte) | 201 kèm tài khoản vừa tạo; email đã có ở bất kỳ nhóm nào thì 409; sai dạng hay có trường lạ thì 422 |
| `DELETE /api/v1/accounts/{id}` | | `{deleted: true}`; chính mình thì 400; không có trong nhóm thì 404 |

## 4. Luồng chính

Tạo người học:

1. Chủ nhóm nhập email và mật khẩu ban đầu.
2. Router kiểm tra email chưa có (không phân biệt hoa thường), rồi trong một giao dịch tạo tài
   khoản người học trong nhóm và không gian học mặc định của người đó.
3. Người học đăng nhập ngay bằng email và mật khẩu đó, dùng mô hình chủ nhóm đã cấu hình, không
   thấy trang cấu hình mô hình.

Xóa người học:

1. Trong một giao dịch, tìm tài khoản (chỉ người học trong nhóm của chủ nhóm), đánh dấu là đã
   khóa, và đọc các lượt đang chạy của người đó.
2. Từ lúc này mọi yêu cầu, kết nối và lượt mới của người đó bị từ chối, vì lớp kiểm tra quyền
   đọc lại tài khoản ở mỗi yêu cầu và trước mỗi lượt.
3. Bộ chạy lượt dừng các câu trả lời đó và chờ chúng lưu xong.
4. Xóa dòng tài khoản; cơ sở dữ liệu xóa theo không gian học, cuộc trò chuyện, tin nhắn, lượt,
   lộ trình, kho và tài liệu, bộ nhớ.
5. Xóa mọi tệp dưới tiền tố `<nhóm>/<tài khoản>/` trong lớp lưu tệp: ảnh đại diện, tệp đính
   kèm, tệp gốc và ảnh của tài liệu.

## 5. Quyết định thiết kế

- **Xóa là xóa hẳn mọi dữ liệu và tệp của người học.** Không có cách khôi phục một tài khoản
  đã xóa, nên giữ lại dữ liệu chỉ để lại thứ không ai mở được; xóa hẳn cũng đúng với việc
  người học rời nhóm.
- **Khóa trước, xóa sau.** Khóa ngay trong giao dịch đầu chặn người học bắt đầu thêm việc trong
  lúc đang dừng các câu trả lời; nếu bước sau lỗi, tài khoản vẫn không đăng nhập được.
- **Dừng câu trả lời rồi mới xóa dòng.** Một lượt đang ghi vào cuộc trò chuyện vừa bị xóa sẽ lỗi
  giữa chừng; dừng trước cho lượt kết thúc gọn.
- **Mọi tệp của một tài khoản nằm dưới một tiền tố.** Tệp đính kèm chưa gửi không có dòng nào
  trong cơ sở dữ liệu, nên chỉ xóa theo tiền tố mới dọn được hết.
- **Chỉ email và mật khẩu khi tạo.** Tên hiển thị lấy phần trước `@` của email; người học tự đổi
  ở trang hồ sơ.

## 6. Giao diện

| Màn | Gồm |
|---|---|
| Thanh bên | Mục "Quản lý tài khoản" giữa Hồ sơ và Đăng xuất, chỉ chủ nhóm thấy |
| Quản lý tài khoản | Trang riêng không có thanh bên, nút Quay lại; Thêm tài khoản, Làm mới; ô tìm theo tên hoặc email kèm số tài khoản ("1 trên 2" khi đang tìm); bảng tài khoản (ảnh đại diện, tên và email, vai trò, ngày tham gia, nút xóa); dòng của chính mình ghi "(bạn)", nút xóa mờ đi; chưa có người học thì một dòng nhắc |
| Thêm tài khoản | Hộp nhập email và mật khẩu; báo ngay khi trống, mật khẩu ngắn, email sai dạng, email đã có |
| Xóa tài khoản | Hộp xác nhận nêu tài khoản (tên, vai trò, ngày tham gia) và những gì sẽ mất |

Người học mở thẳng địa chỉ trang thì thấy dòng báo chỉ chủ nhóm mới vào được.

## 7. Kiểm thử

- Chỉ chủ nhóm gọi được; người học 403, không phiên 401.
- Tạo người học: đăng nhập được ngay, có đúng một không gian mặc định; email trùng (cả ở nhóm
  khác, khác hoa thường) 409; email sai dạng, mật khẩu ngắn hoặc dài quá, trường lạ 422.
- Xóa người học: tài khoản, cuộc trò chuyện, lượt đang chạy, tệp đính kèm của người đó mất; của
  người học khác còn nguyên; không đăng nhập lại được; xóa lần hai 404.
- Không xóa được chính mình (400) hay tài khoản nhóm khác (404).
- Lớp lưu tệp xóa đúng tiền tố, không đụng tiền tố trùng đầu (`g/a` không xóa `g/ab`), cả thư
  mục lẫn S3.
- Bộ chạy lượt chỉ dừng các lượt được nêu và chờ chúng lưu xong.

## 8. Giới hạn

- Chỉ dừng được câu trả lời do tiến trình đang xử lý yêu cầu xóa chạy; chạy nhiều tiến trình
  thì lượt ở tiến trình khác bị cắt ngang khi dòng của nó mất.
- Một tài liệu đang xử lý dở có thể ghi thêm ảnh vào lớp lưu tệp sau khi tiền tố đã bị xóa;
  tệp đó không còn ai tham chiếu.
