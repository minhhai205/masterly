# F14 – Ghi chép trong lúc học: ghi chú thiết kế

Ghi chú này viết trong lúc làm F14, làm nguyên liệu cho chương 3 (thiết kế). Người học viết ghi
chép Markdown ở trang Ghi chép hoặc ngay cạnh cuộc trò chuyện, xếp chúng vào thư mục, và nhờ AI
sửa giúp. Bảng `notes` và cột thư mục ở `docs/design/co-so-du-lieu.md`.

Liên quan đặc tả: UC2.3 – Ghi chép trong lúc học.

## 1. Vị trí trong kiến trúc

```text
Web (Next.js)
   │  REST /api/v1/notes, /api/v1/sessions/{id}/note, /api/v1/learning-paths
   │  WebSocket /ws: câu hỏi kèm ghi chép đang mở và các dòng đã chọn
   ▼
Backend (FastAPI)
   ├─ Router ghi chép: ghi chép và thư mục của tài khoản đang đăng nhập
   ├─ Kho lưu ghi chép: đọc, ghi, tìm, chuyển thư mục trong các không gian học của tài khoản
   ├─ Router cuộc trò chuyện: nhớ ghi chép mở lần cuối cạnh mỗi cuộc
   ├─ Router lộ trình (F08): nhận ghi chép làm nguồn
   ├─ Tệp đính kèm (F04): bản chép ghi chép gửi kèm câu hỏi
   ├─ Sửa bằng AI: sửa đoạn chọn
   │    ├─ Tìm trong kho tài liệu (F07) hoặc tìm web, khi người học chọn
   │    └─ Model chat của nhóm
   └─ Lượt trả lời (F04, F08): gia sư đọc ghi chép đang mở và ghi chép nguồn của lộ trình,
        sửa ghi chép đang mở bằng công cụ
   ▼
PostgreSQL: notes, workspaces (thư mục ghi chép)
```

## 2. Thành phần

| Thành phần | Việc |
|---|---|
| Router ghi chép | Liệt kê, tìm, tạo, đọc, sửa, chuyển, xóa ghi chép; tạo, chuyển, đổi tên, xóa thư mục |
| Kho lưu ghi chép | Mọi đọc ghi giới hạn trong các không gian học của tài khoản; lấy tên hiện và đoạn xem trước từ nội dung; tăng số phiên bản mỗi lần ghi chép đổi |
| Ghi chép trong lượt trả lời | Đọc ghi chép đang mở cạnh cuộc trò chuyện và các dòng đã chọn vào lời dẫn của gia sư; cho gia sư công cụ sửa ghi chép (thay hoặc xóa một đoạn, ghi thêm ở cuối, viết lại hoặc xóa sạch cả bản) mà không đè phần người học vừa đổi |
| Dùng lại ghi chép | Chép ghi chép thành tệp Markdown đính kèm câu hỏi; ghi chép làm nguồn lộ trình được đọc như một tài liệu của lộ trình, theo nội dung lúc đọc |
| Sửa bằng AI | Lấy tư liệu từ một kho tài liệu hoặc từ web nếu người học chọn, rồi nhờ model viết lại đoạn chọn; trả đoạn mới cho trình soạn |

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
| `POST /api/v1/notes/{id}/attachment` | | 201 kèm tệp đính kèm Markdown chép từ ghi chép lúc đó; ghi chép trống 422 `empty` |
| `POST /api/v1/learning-paths` | thêm loại nguồn `note` (mã ghi chép) | lộ trình; ghi chép không có hoặc của tài khoản khác 422 `note_not_found` |
| `PUT /api/v1/sessions/{id}/note` | ghi chép (trống là không có) | ghi chép cuộc trò chuyện mở lại lần sau; ghi chép hay cuộc của tài khoản khác 404 |
| `POST /api/v1/notes/ai/edit-selection` | đoạn chọn, yêu cầu, kiểu sửa (viết lại, rút gọn, mở rộng, không), nguồn (kho tài liệu, web), kho | luồng sự kiện: từng bước tìm, chữ model đang viết, cuối cùng đoạn đã sửa |

Câu hỏi gửi qua WebSocket (`start_turn`, `regenerate`) có thêm trường ghi chép: mã ghi chép
đang mở, và nếu có thì các dòng đã chọn (chữ, dòng đầu, dòng cuối). Ghi chép không phải của
tài khoản thì lượt chạy như không có ghi chép. Kết quả công cụ sửa ghi chép mang mã: `edited`,
`changed` (người học đã đổi phần đó), `not_found`, `ambiguous` (đoạn cần thay xuất hiện nhiều
lần), `too_long`, `gone` (ghi chép đã bị xóa).

Mã từ chối khác: `bad_folder` (đường dẫn sai, sâu quá năm cấp), `too_many_folders` (quá 500
thư mục), `title_too_long` (tên quá 200 ký tự), `too_long` (nội dung quá 600.000 ký tự),
`no_session` (cuộc trò chuyện không thuộc không gian học đó), `no_folder` (404). Sửa bằng AI:
`no_selection` (đoạn chọn trống), `no_instruction` (thiếu yêu cầu), `failed` (sự kiện lỗi trong
luồng khi model lỗi).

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

Sửa đoạn chọn bằng AI:

1. Người học bôi đen trong khung soạn; ô yêu cầu hiện cạnh đoạn chọn. Người học gõ yêu cầu,
   có thể chọn kiểu sửa và nguồn tư liệu.
2. Có nguồn thì backend tìm trước (trong kho đã chọn, hoặc trên web) và báo từng bước; nguồn lỗi
   thì sửa không có tư liệu.
3. Model viết đoạn mới, chữ hiện dần trong ô. Viết xong, đoạn mới thay đoạn chọn.
4. Trong lúc chờ mà người học đã sửa ghi chép thì không thay, chỉ báo một dòng. Thay rồi thì
   hoàn tác đưa về đoạn cũ.

Ghi cạnh cuộc trò chuyện:

1. Người học bấm "Ghi chú" ở góc màn chat (cả khi học lộ trình); ô ghi chú mở bên phải.
2. Cuộc trò chuyện đã có ghi chép mở lần trước thì mở luôn ghi chép đó; chưa có thì hiện cây thư
   mục để chọn ghi chép cũ hoặc tạo ghi chép mới (ghi lại cuộc trò chuyện đang mở làm nguồn).
3. Gõ là tự lưu như ở trang Ghi chép. Đổi sang ghi chép khác thì cuộc trò chuyện nhớ ghi chép
   mới; cuộc mới chưa gửi câu nào thì nhớ ngay khi câu đầu tiên tạo ra cuộc trò chuyện.

Hỏi gia sư về ghi chép:

1. Người học bôi đen trong ô ghi chú; trên ô chat hiện chip "n dòng được chọn · tên ghi chép"
   (bấm × để bỏ). Không bôi đen thì gia sư vẫn đọc cả ghi chép đang mở.
2. Khi gửi, chữ vừa gõ trong ô được lưu trước, rồi câu hỏi đi kèm ghi chép và các dòng đã chọn.
   Câu hỏi đã gửi giữ chip để xem lại sau.
3. Hỏi thì gia sư trả lời trong chat. Nhờ sửa thì gia sư gọi công cụ: thay đoạn (đoạn cũ phải
   còn nguyên trong ghi chép lúc đó; thay bằng chữ rỗng là xóa đoạn), ghi thêm ở cuối, hoặc viết
   lại cả bản (ghi chép phải chưa đổi từ lúc gia sư đọc; chữ rỗng là xóa sạch). Không thỏa thì
   không sửa, gia sư nói lại với người học.
4. Sửa xong, câu trả lời có dòng "Đã sửa ghi chú"; ô ghi chú nhận bản mới thành một bước hoàn
   tác, Ctrl+Z đưa về bản trước. Người học đang gõ dở (chưa kịp lưu) thì bản sửa được đặt lên chữ
   đang gõ; không đặt được (người học đang sửa chính đoạn đó) thì giữ chữ của người học và báo
   trong ô.

Dùng lại ghi chép:

1. Đính kèm vào câu hỏi: trong bảng Tài nguyên của ô chat, người học mở mục "Ghi chép", tìm và
   bấm chọn một hay nhiều ghi chép. Chữ đang gõ dở trong ghi chép được lưu trước, rồi một bản chép
   thành tệp Markdown nằm trên ô chat như tệp đính kèm khác. Bấm lại thì bỏ.
2. Làm nguồn lộ trình: ở bước Tài liệu khi tạo lộ trình, thẻ "Ghi chép" cho chọn ghi chép (tính
   chung giới hạn 16 tài liệu). Lộ trình chỉ giữ mã ghi chép.
3. Mỗi lượt trong cuộc trò chuyện của lộ trình, gia sư thấy ghi chép đó trong danh sách tài liệu
   của lộ trình và đọc nội dung lúc đó. Ghi chép đã xóa hoặc đang trống thì không có trong danh
   sách, gia sư báo không đọc được. Xóa lộ trình không xóa ghi chép.
4. Trang lộ trình hiện ghi chép là một chip; bấm mở ghi chép ở trang Ghi chép.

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
- **Ô ghi chú cạnh chat là bản gọn của trình soạn.** Cạnh cuộc trò chuyện chỉ đủ chỗ cho một
  khung; người học ghi nhanh rồi xem lại, việc định dạng, sửa bằng AI làm ở trang Ghi chép (có
  nút mở thẳng ghi chép đó). Hai nơi dùng chung cách lưu và hoàn tác nên ghi chép không lệch nhau.
- **Mỗi cuộc trò chuyện nhớ ghi chép của nó; ô mở hay đóng thì chung mọi cuộc.** Học tiếp một
  chủ đề thì ghi tiếp đúng ghi chép đó; người đã quen ghi cạnh chat thì sang cuộc khác ô vẫn mở.
- **Mở ghi chép không đẩy cuộc trò chuyện lên đầu lịch sử.** Lịch sử xếp theo lần hỏi đáp cuối;
  chỉ mở một ghi chép thì chưa phải học tiếp cuộc đó.
- **Gia sư chỉ đọc ghi chép khi ô ghi chú đang mở.** Ô mở là người học đang làm việc với ghi
  chép đó; ô đóng thì câu hỏi không kéo theo nội dung người học không nhìn thấy.
- **Gia sư sửa trên máy chủ, ô ghi chú nhận lại thay đổi.** Ghi chép được sửa ngay cả khi người
  học đóng ô hay tải lại trang giữa chừng; ô ghi chú nhận thay đổi thành một bước hoàn tác.
- **Không đè theo từng đoạn, không theo cả ghi chép.** Thay một đoạn chỉ cần đoạn đó còn nguyên,
  nên người học sửa chỗ khác trong lúc chờ vẫn không chặn được việc sửa; viết lại cả bản thì
  đụng mọi chỗ nên cần ghi chép chưa đổi.
- **Gia sư xóa được như mọi sửa khác, kể cả xóa sạch.** Gia sư chỉ sửa khi được nhờ, và mỗi lần
  sửa là một bước hoàn tác trong ô ghi chú; xóa là thay bằng chữ rỗng, còn thiếu hẳn chữ thì không
  sửa để một lời gọi sai không làm mất ghi chép.
- **Lưu chữ đang gõ trước khi gửi câu hỏi.** Gia sư đọc ghi chép trên máy chủ; chữ vừa gõ chưa
  tới lượt tự lưu thì gia sư sẽ đọc bản cũ.
- **Đính kèm là bản chép, nguồn lộ trình là bản đang có.** Câu hỏi đã gửi phải đọc lại được
  đúng như lúc hỏi, nên đính kèm chép nội dung lúc đó. Lộ trình dùng lâu dài, người học ghi tiếp
  trong lúc học, nên gia sư đọc bản mới nhất mỗi lượt.
- **Ghi chép đính kèm đi đường tệp đính kèm.** Gia sư đọc nó như mọi tệp: ngắn thì đi kèm câu
  hỏi, dài thì đọc từng phần; không cần cách đọc thứ hai.
- **AI sửa thẳng vào ghi chép, không hỏi chấp nhận.** Kết quả thay luôn chỗ cần sửa và vào
  lịch sử hoàn tác, nên không vừa ý thì hoàn tác một lần; thêm bước chấp nhận chỉ làm chậm việc
  hay gặp nhất.
- **Không thay khi ghi chép đã đổi trong lúc chờ.** Thay lên bản người học vừa gõ sẽ mất chữ
  của họ, mà đoạn chọn có thể đã không còn ở chỗ cũ.
- **Trang Ghi chép chỉ có AI sửa đoạn chọn; sửa nhiều chỗ hay cả bài thì nhờ gia sư trong
  chat.** Sửa cả bài hiếm khi xong trong một lần; trong chat người học sửa qua nhiều lượt, và
  gia sư biết người học vừa học gì.
- **Model viết theo ngôn ngữ của đoạn được sửa.** Người học có thể gõ yêu cầu tiếng Việt cho
  một đoạn tiếng Anh; đoạn sửa xong vẫn phải cùng ngôn ngữ với phần còn lại của ghi chép.
- **Tìm bằng so khớp chữ, không theo nghĩa.** Người học tìm lại ghi chép của mình theo chữ đã
  viết; ghi chép đổi liên tục khi gõ, tính embedding mỗi lần lưu là tốn mà không cần.

## 6. Giao diện

| Màn | Gồm |
|---|---|
| Thanh bên | Mục "Ghi chép" sau "Tài liệu" |
| Trang Ghi chép, bên trái | Kéo mép phải để đổi độ rộng (bấm đúp về mặc định, trình duyệt nhớ độ rộng); nút thu gọn thành dải hẹp có nút mở lại, Ghi chép mới, Tìm (mở ra và đặt con trỏ vào ô tìm), như thanh bên chính. Tên trang kèm số ghi chép; nút Thư mục mới, Ghi chép mới; ô tìm (kết quả hiện tên, thư mục, đoạn quanh chỗ khớp); cây thư mục và ghi chép. Rê chuột lên thư mục: ghi chép mới trong thư mục, đổi tên tại chỗ, chuyển đến, xóa (hỏi lại, nêu số ghi chép sẽ mất). Rê lên ghi chép: chuyển đến, xóa (hỏi lại). Kéo thả ghi chép hay thư mục vào thư mục khác hoặc ra ngoài cùng |
| Trang Ghi chép, bên phải | Chưa chọn thì lời nhắc và nút Ghi chép mới. Đã chọn: tên (bấm bút hoặc bấm đúp để đổi), số từ, số ký tự, "Đang lưu…/Đã lưu"; nút xóa hết nội dung (hỏi lại, hoàn tác được), tải về Markdown. Thanh định dạng: hoàn tác, làm lại, tiêu đề 1–6, đậm, nghiêng, gạch ngang, code, trích dẫn, ba loại danh sách, đường kẻ, bảng, liên kết, ảnh, khối code, khối công thức; nút cuộn theo nhau. Khung soạn và khung xem kéo được độ rộng (bấm đúp về một nửa), thu gọn được từng khung |
| Màn chat, màn học lộ trình | Nút "Ghi chú" ở góc trên bên phải. Ô ghi chú bên phải, kéo mép trái để đổi độ rộng (bấm đúp về mặc định). Đang mở ghi chép: nút mở ghi chép khác, tên (sửa tại chỗ, Enter lưu, Esc bỏ), "Đã lưu" hoặc vòng quay khi đang lưu, nút mở ở trang Ghi chép, nút đóng; hai thẻ Soạn, Xem; Ctrl+Z, Ctrl+Shift+Z hoàn tác, làm lại. Đang chọn: danh sách như bên trái trang Ghi chép, thêm nút quay lại ghi chép đang mở. Chuyển sang cuộc trò chuyện khác thì ô giữ nguyên chỗ và độ rộng; ghi chép đã mở trước đó hiện ngay rồi mới đối chiếu với máy chủ |
| Hỏi gia sư về ghi chép | Bôi đen trong ô ghi chú: chip "n dòng được chọn · tên" trên ô chat, nút × bỏ chip. Câu hỏi đã gửi có chip đó ở trên. Câu trả lời có dòng bước: "Đang sửa ghi chú…", "Đã sửa ghi chú", "Đã ghi thêm vào ghi chú", "Đã viết lại ghi chú", "Giữ nguyên ghi chú: bạn đã sửa đoạn đó trong lúc chờ", "Không sửa được ghi chú". Ô ghi chú báo khi bản sửa không được giữ |
| Bảng Tài nguyên của ô chat | Mục "Ghi chép": ô tìm (theo tên và nội dung), danh sách ghi chép mới đổi trước kèm thư mục và đoạn đầu; ghi chép đã chọn có dấu tích. Ghi chép đã chọn thành chip "tên.md" trên ô chat, bấm × để bỏ |
| Tạo lộ trình, bước Tài liệu | Thẻ "Ghi chép" sau "Tệp", "Kho tài liệu", cùng danh sách và ô tìm như trên; số đã chọn trên thẻ |
| Trang lộ trình | Ghi chép nguồn là chip, bấm mở ở trang Ghi chép |
| Sửa bằng AI | Bôi đen trong khung soạn: ô nổi cạnh đoạn chọn (kéo được) có ô yêu cầu, nút gửi, menu Công cụ (kho tài liệu, tìm web), menu kiểu sửa, chọn kho; khi chạy hiện từng bước tìm và chữ đang viết. Kết quả và lỗi báo ở dòng dưới đáy trình soạn |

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
- Cuộc trò chuyện nhớ ghi chép mà thời điểm cập nhật không đổi; bỏ nhớ được; ghi chép không có
  hoặc của tài khoản khác, cuộc trò chuyện của tài khoản khác bị từ chối.
- Công cụ sửa ghi chép: thay đoạn, ghi thêm, viết lại; xóa đoạn và xóa sạch bằng chữ rỗng đi qua được bước kiểm tham số trước khi gọi công cụ, thiếu hẳn chữ thì không sửa; người học đã đổi đoạn đó thì không thay,
  đã đổi chỗ khác thì vẫn thay; viết lại bị từ chối khi ghi chép đã đổi; đoạn xuất hiện hai lần,
  không có, ghi chép đã xóa, không có ghi chép mở; ghi chép của tài khoản khác không mở được.
- Lượt trả lời: không có ghi chép thì không có công cụ và lời dẫn; có thì lời dẫn có nội dung và
  dòng đã chọn, câu hỏi lưu chip; trả lời lại vẫn đọc ghi chép; ghi chép của người khác bị bỏ qua.
- Sửa bằng AI (model giả): luồng sự kiện có bước tìm, chữ, kết quả; đoạn chọn trống, thiếu
  yêu cầu bị từ chối; model lỗi báo `failed`; bỏ khung code bao ngoài; kho của tài khoản khác
  không cho tư liệu.
- Đính kèm: bản chép giữ nội dung lúc đính kèm, tên lấy theo ghi chép (dấu `/` đổi thành `-`);
  ghi chép trống, không có hay của tài khoản khác bị từ chối.
- Nguồn lộ trình: lưu mã và tên ghi chép; mỗi lượt đọc nội dung mới nhất; ghi chép trống thì
  không có trong danh sách; xóa lộ trình không xóa ghi chép; ghi chép của tài khoản khác bị từ chối.
