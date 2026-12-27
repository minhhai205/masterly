# F07 – Tải lên và sắp xếp tài liệu học: ghi chú thiết kế

Ghi chú này viết trong lúc làm F07, làm nguyên liệu cho chương 3 (thiết kế). F07 cho người học
đưa tài liệu của môn học lên các kho, để gia sư tìm đúng đoạn liên quan khi trả lời trong chat
và khi dạy theo lộ trình, rồi dẫn nguồn. Thiết kế các bảng nằm ở `docs/design/co-so-du-lieu.md`.

Liên quan đặc tả: UC2.2 – Tải lên và sắp xếp tài liệu học; UC2.1 luồng thay thế 1 (đính kèm
kho); UC1.1 (chọn nguồn cho lộ trình).

Kho khác với tệp đính kèm. Tệp đính kèm là vài tệp cho một câu hỏi hay một lộ trình, đưa cả
cho gia sư. Kho giữ lâu dài và nhiều tệp, quá nhiều để đưa hết, nên phải tìm trước những đoạn
liên quan; việc tìm theo nghĩa cần mô hình embedding của nhóm.

## 1. Vị trí trong kiến trúc

```text
Web (Next.js)
   │  REST /api/v1/knowledge-bases          │  /ws (lượt chat, kèm kho đã chọn)
   ▼                                        ▼
Backend (FastAPI)
   ├─ Vòng trả lời của chat và của gia sư lộ trình: công cụ tìm trong kho, liệt kê tài liệu
   ├─ Router lộ trình (F08, REST /api/v1/learning-paths): nhận kho, tài liệu trong kho làm nguồn
   ├─ Router kho tài liệu: kho, thư mục, tải lên, tải về, thử lại, xóa, xử lý lại
   ├─ Kho lưu tài liệu: bảng kho, tài liệu, đoạn; tệp gốc qua lớp lưu tệp
   ├─ Tách khái niệm (chạy nền, khi có lộ trình hoặc người học cần): mô hình chat đọc từng mục
   └─ Hàng xử lý (chạy nền, hai tài liệu một lúc)
         ├─ Đọc chữ (tiến trình riêng, dùng chung với tệp đính kèm)
         ├─ Lấy ảnh (tiến trình riêng) và đọc ảnh (mô hình chat của nhóm)
         ├─ Chia mục, cắt đoạn
         └─ Embedding (mô hình của nhóm)
   ▼
PostgreSQL: document_libraries, documents, document_sections, document_concepts,
            document_images, chunks (pgvector, tsvector)
Lớp lưu tệp: thư mục khi phát triển, S3 khi triển khai
```

## 2. Thành phần

| Thành phần | Việc |
|---|---|
| Kho lưu tài liệu | Kho, thư mục, tài liệu và đoạn của một tài khoản; mọi đọc ghi giới hạn trong các không gian học của tài khoản đó |
| Hàng xử lý | Nhận tài liệu vừa tải lên hoặc cần thử lại, xử lý nền, ghi tiến độ; tài liệu bị xóa giữa chừng thì dừng |
| Đọc chữ | Lấy chữ và số trang từ PDF, Word, PowerPoint, văn bản, Markdown trong một tiến trình riêng có giới hạn bộ nhớ và thời gian |
| Lấy ảnh | Lấy hình trong PDF, Word, PowerPoint, vẽ trang scan thành ảnh, thu nhỏ ảnh tải lên, trong một tiến trình riêng có giới hạn bộ nhớ và thời gian |
| Đọc ảnh | Gửi từng ảnh cho mô hình chat của nhóm để mô tả hình hoặc chép chữ |
| Chia mục | Chia chữ theo đề mục, hoặc theo cụm trang khi không có đề mục |
| Cắt đoạn | Chia chữ của mỗi mục thành các đoạn gối lên nhau, mỗi đoạn nhớ trang hoặc slide đầu và cuối |
| Tách khái niệm | Cho mô hình chat đọc từng mục để lấy khái niệm và các ý cần nắm, kiểm câu trích, ghi trang |
| Tìm | Tìm các đoạn của một kho theo nghĩa và theo từ khóa, gộp hai bảng xếp hạng |
| Công cụ của gia sư | Tìm trong kho (đoạn đánh số để dẫn nguồn), liệt kê tài liệu của kho |
| Kho của lượt | Các kho một lượt được tìm: kho chọn ở cuộc trò chuyện, hoặc kho làm nguồn của lộ trình kèm tài liệu được chọn; lập bản kê cho lời dẫn |
| Router kho tài liệu | Các thao tác của người học; mỗi từ chối có mã lỗi để trang dịch |

## 3. Kho

- Kho thuộc một không gian học, do người học tự tạo; không gian mới chưa có kho nào. Không có
  kho mặc định: gia sư chỉ tìm trong kho người học đã chọn, nên không có kho nào được chọn hộ.
- Tên kho không trùng trong một không gian (không phân biệt hoa thường).
- Xóa kho xóa mọi tài liệu, đoạn và tệp gốc của kho, và dừng các tài liệu đang xử lý.

## 4. Thư mục

- Thư mục chỉ để sắp xếp, không ảnh hưởng việc tìm. Đường dẫn gồm các tên ngăn bằng "/", sâu
  tối đa năm tầng.
- Kho giữ danh sách thư mục để thư mục trống vẫn hiện; tài liệu ghi đường dẫn thư mục của nó.
- Tạo thư mục, chuyển tài liệu sang thư mục khác, chuyển cả một thư mục (kèm thư mục con và
  tài liệu) vào thư mục khác. Không chuyển được thư mục vào chính nó hay thư mục con của nó,
  hay vào nơi đã có thư mục cùng tên.
- Tải lên cả một thư mục từ máy thì giữ nguyên cấu trúc thư mục con.

## 5. Tải lên và xử lý một tài liệu

Tải lên: mỗi lần tối đa 20 tệp; từng tệp được nhận hoặc từ chối riêng (sai loại, rỗng, quá
dung lượng tải lên chung), tệp bị từ chối trả về kèm mã lỗi. Tệp trùng tên trong cùng thư mục
thay tệp cũ. Tệp gốc lưu trước, rồi mới ghi dòng tài liệu ở trạng thái đang xử lý và đưa vào
hàng xử lý; trang nhận kết quả ngay, không chờ xử lý xong.

Các bước xử lý, mỗi bước ghi tiến độ để trang hiện:

| Bước | Tiến độ | Việc |
|---|---|---|
| Đọc | 2% | Đọc chữ và số trang. PDF đọc tới khoảng ba triệu ký tự (cỡ một nghìn trang) |
| Đọc ảnh | 5–50% | Lấy ảnh và cho mô hình chat đọc (mục 6) |
| Chia mục, cắt đoạn | 8% hoặc 52% | Chia thành các mục, mỗi mục thành các đoạn |
| Embedding | 10–99% hoặc 54–99% | Gửi từng nhóm 64 đoạn cho mô hình embedding của nhóm |
| Lưu | 100% | Ghi các mục và đoạn trong một giao dịch; tài liệu sẵn sàng |

Chia mục:

- Mục là đơn vị mô hình đọc để tách khái niệm. Đọc theo đoạn nhỏ thì ý bị cắt ngang và ra khái
  niệm vụn; đọc cả tài liệu một lượt thì quá dài và dễ sót.
- Đề mục lấy từ chính tệp khi có: dấu trang (bookmark) của PDF, kiểu đề mục của Word. Không có
  thì nhận trong chữ: "Chương 2", "Bài 3", "1.2 Cây nhị phân", "## Đệ quy". Bỏ dòng của mục lục,
  dòng lặp lại ở nhiều trang, câu văn bắt đầu bằng "Chương 1 nói về…" và danh sách đánh số.
- Không có đề mục nào thì cứ khoảng 1.500 token một mục, cắt ở ranh giới trang. PowerPoint cũng
  chia nhỏ như vậy vì mỗi slide ít chữ. Các trang liền nhau cùng tiêu đề, kiểu "Mô hình (1/2)" và
  "Mô hình (2/2)", ở chung một mục nếu vừa cỡ.
- Đề mục chỉ có số ("Bài 3:") thì lấy thêm dòng ngay dưới làm tên.
- Mục dưới 250 token nhập với mục bên cạnh, mục trên 3.500 token bị cắt. Các số này tự đặt.
- Nhận đề mục sai không làm mất chữ nào: mọi chữ đều nằm trong một mục, chỉ tên mục hoặc chỗ cắt
  kém đẹp.

Cắt đoạn, trong phạm vi một mục:

- Mỗi đoạn tối đa 512 token, đoạn sau lặp lại khoảng 50 token cuối của đoạn trước, để một ý
  bị cắt đôi vẫn đọc trọn được ở một trong hai đoạn.
- Chữ được xếp theo đoạn văn; đoạn văn dài hơn một đoạn thì tách theo câu, câu quá dài thì tách
  theo token. Phần lặp lại là những câu cuối, không có câu nào vừa thì là những từ cuối.
- Một đoạn có thể nối qua nhiều trang và ghi trang đầu, trang cuối, để khi dẫn nguồn người học
  mở đúng chỗ. Word, văn bản, Markdown không có trang nên đoạn không ghi trang.
- Chữ được chuẩn hóa Unicode về dạng dựng sẵn, để cùng một chữ tiếng Việt gõ theo hai cách vẫn
  khớp nhau khi tìm.

Lỗi, mỗi lỗi một mã để trang báo và cho thử lại:

| Mã | Khi nào |
|---|---|
| `unreadable` | Tệp hỏng, sai định dạng, đọc quá lâu |
| `protected` | PDF có mật khẩu |
| `no_text` | Không có chữ và không có ảnh đọc được |
| `needs_vision` | Chữ chỉ nằm trong ảnh mà mô hình chat của nhóm không đọc ảnh được |
| `images_failed` | Chữ chỉ nằm trong ảnh và mô hình chat đọc ảnh lỗi |
| `missing` | Mất tệp gốc |
| `embedding_not_set` | Nhóm bỏ mô hình embedding sau khi tài liệu đã tải lên |
| `embedding_failed` | Dịch vụ embedding lỗi |
| `embedding_changed` | Kho đã có đoạn của mô hình embedding khác |

- Thử lại chỉ áp dụng cho tài liệu lỗi; tài liệu đọc lại từ tệp gốc.
- Xóa tài liệu xóa luôn các đoạn của nó trong cùng thao tác, nên từ lúc đó gia sư không tìm
  thấy tài liệu này nữa, không cần xử lý lại cả kho.
- Tài liệu bị xóa hay bị thay trong lúc đang xử lý thì việc xử lý dừng và không ghi gì.
- Máy chủ dừng giữa chừng: khi chạy lại, các tài liệu còn đang xử lý được xử lý lại từ đầu, dưới
  tài khoản sở hữu tài liệu, nên không có tài liệu nào kẹt mãi ở trạng thái đang xử lý.

Trạng thái, lỗi và thử lại tính theo từng tài liệu chứ không theo cả kho: một tệp hỏng chỉ cần
thử lại hoặc xóa tệp đó, các tệp khác vẫn dùng được.

## 6. Ảnh trong tài liệu

Nhiều tài liệu học giữ nội dung trong ảnh: sơ đồ, bảng chụp, công thức, cả cuốn giáo trình
scan. Gia sư chỉ đọc chữ, nên ảnh được đổi thành chữ lúc xử lý, rồi cắt đoạn và tìm như phần
chữ còn lại.

| Loại | Lấy từ đâu | Mô hình chat viết gì | Thành |
|---|---|---|---|
| Hình | Ảnh trong PDF, Word, PowerPoint | Mô tả ngắn: hình gì, chữ, nhãn, số, công thức trong hình, ý nghĩa với môn học | Một đoạn riêng, ghi trang hoặc slide và ảnh nguồn |
| Trang scan | Trang PDF có ảnh mà gần như không có chữ, vẽ cả trang thành ảnh | Chép nguyên chữ theo thứ tự đọc, bảng thành bảng, công thức thành LaTeX | Chữ của đúng trang đó, cắt đoạn cùng các trang khác |
| Tệp ảnh | Ảnh PNG, JPG tải lên | Chép chữ nếu ảnh chủ yếu là chữ, không thì mô tả | Chữ của tài liệu |

- Dùng mô hình chat của nhóm, không thêm dịch vụ nhận dạng chữ riêng: một mô hình vừa chép được
  chữ in, chữ viết tay, công thức, vừa mô tả được hình. Lời dặn yêu cầu không bịa, chỗ không đọc
  được thì ghi là không đọc được.
- Bỏ ảnh quá nhỏ hay quá dẹt (biểu tượng, gạch trang trí) và ảnh lặp lại (logo trên mỗi trang).
  Mỗi tài liệu đọc tối đa 64 hình và 100 trang scan; phần dư được ghi lại và hiện dưới tên tài
  liệu.
- Ảnh được thu nhỏ về cỡ mô hình đọc tốt (cạnh dài khoảng 1.600 điểm ảnh, trang scan lớn hơn một
  chút cho chữ nhỏ), để không gửi thừa dung lượng.
- Lời mô tả được giữ theo mã băm của ảnh. Thử lại hay xử lý lại (kể cả khi đổi mô hình
  embedding) chỉ gửi những ảnh chưa đọc, nên không tốn thêm lượt gọi mô hình cho ảnh đã đọc.
- Mỗi tài liệu gửi tối đa bốn ảnh cùng lúc; một ảnh lỗi chỉ làm thiếu ảnh đó, phần còn lại vẫn
  dùng được và tài liệu ghi số ảnh chưa đọc được.
- Mô hình chat không được biết là đọc ảnh được thì gửi thử một ảnh trước; không được thì không gửi
  tiếp, tài liệu vẫn sẵn sàng với phần chữ và ghi số ảnh bị bỏ qua. Chỉ khi tài liệu không có chữ
  nào ngoài ảnh mới báo lỗi (`needs_vision`, `images_failed`); đổi sang mô hình đọc được ảnh rồi
  thử lại.
- Đọc ảnh tốn lượt gọi mô hình chat của nhóm, cỡ một lượt mỗi hình hay mỗi trang scan; giáo trình
  scan trăm trang là trăm lượt, chậm hơn hẳn tài liệu có chữ.
- Khi tìm, mô tả hình là một đoạn riêng, không trộn vào chữ của trang, để trúng hình nào thì mở đúng
  hình đó; đoạn vẫn ghi trang để dẫn nguồn.
- Khi tách khái niệm, mô tả hình nằm ngay trong chữ của mục, ở cuối trang có hình; Word không có trang
  thì nằm sau đoạn văn đứng trước hình. Slide bài giảng hay để cả nội dung trong sơ đồ hoặc bảng, chỉ
  đọc chữ thì mất phần đó.

## 7. Mô hình embedding của kho

- Vector của hai mô hình embedding khác nhau không so được với nhau. Kho ghi mô hình đã dùng cho
  các đoạn của nó (tên dịch vụ, mô hình, số chiều).
- Chủ nhóm đổi mô hình embedding: kho báo cần xử lý lại; tải lên và thử lại bị từ chối cho tới
  khi người học bấm xử lý lại. Xử lý lại chỉ tính lại vector của các đoạn; mục, khái niệm và đoạn
  giữ nguyên, vì lộ trình đang dùng các khái niệm đó làm nguồn.
- Nhóm chưa có mô hình embedding: danh sách kho báo chưa sẵn sàng và không nhận tài liệu tải lên
  (`embedding_not_set`), vì tài liệu tải lên lúc đó không dùng được vào việc gì.

## 8. Lưu trữ

- Tệp gốc nằm ở lớp lưu tệp, dưới khóa riêng của tài khoản; bảng chỉ giữ khóa tệp.
- Hình và tệp ảnh đã thu nhỏ được lưu ở lớp lưu tệp cạnh tệp gốc, để sau này mở lại đúng ảnh
  từ nguồn dẫn; trang scan không lưu ảnh vì vẽ lại được từ tệp gốc. Mỗi ảnh một dòng ghi loại,
  trang, mã băm, khóa tệp và lời mô tả. Xóa tài liệu, xóa kho thì xóa luôn ảnh.
- Mỗi đoạn có cột vector cho tìm theo nghĩa và cột tìm theo từ khóa sinh tự động từ chữ của
  đoạn, kèm số từ của đoạn để xếp hạng theo từ khóa.
- Cột vector không cố định số chiều vì mỗi nhóm có thể dùng mô hình khác nhau, nên không đặt chỉ
  mục tìm gần đúng. Mỗi lần tìm chỉ xét các đoạn của kho đang tìm (vài nghìn đoạn với kho của
  một người học), tìm chính xác đủ nhanh và không bỏ sót.
- Cách xử lý tự viết trên PostgreSQL, không dùng thư viện xử lý tài liệu riêng: dữ liệu nằm theo
  tài khoản cùng các bảng khác, xóa tài liệu là xóa luôn đoạn, và không thêm phụ thuộc nặng.

## 9. Tìm trong kho khi trò chuyện

Mỗi cuộc trò chuyện chọn những kho gia sư được tìm. Gia sư tự quyết khi nào tìm, tìm gì,
tìm ở kho nào, như với tìm web, rồi dẫn nguồn bằng số.

Chọn kho:

- Chọn kho ở mục "Kho tài liệu" trong bảng Tài nguyên của khung soạn tin: danh sách kho có ô
  tìm, bấm để bật tắt từng kho. Mục chỉ hiện khi không gian học có kho.
  Chọn được nhiều kho hoặc không kho nào; tối đa năm kho: mỗi kho gia sư tìm riêng và bản kê
  trong lời dẫn dài thêm theo số kho. Cuộc trò chuyện mới chưa chọn kho nào.
- Kho đã chọn hiện thành chip có dấu ghim trên ô nhập, bỏ được ngay ở chip.
- Lựa chọn lưu theo cuộc trò chuyện và giữ cho các câu hỏi sau, như mô hình đã chọn: kho là
  phạm vi của cả cuộc trò chuyện, không phải thứ đính kèm cho một câu hỏi.
- Cuộc trò chuyện chưa từng chọn thì không tìm trong kho nào. Kho bị xóa thì tự rời khỏi lựa chọn;
  kho của tài khoản khác không bao giờ được nhận.
- Cuộc trò chuyện của lộ trình không có mục này: nó tìm trong các kho chọn làm nguồn của lộ
  trình (mục 10).

Gia sư biết gì về kho đã chọn:

- Lời dẫn của lượt có bản kê các kho đã chọn: tên, số tài liệu (bao nhiêu tìm được, bao nhiêu
  đang xử lý hay lỗi) và tên hai mươi tài liệu đầu. Tìm kiếm chỉ trả về những đoạn khớp, nên
  không trả lời được "kho có mấy tài liệu", "đã tải tệp X chưa"; bản kê trả lời những câu đó mà
  không cần gọi công cụ.
- Công cụ liệt kê tài liệu cho danh sách đầy đủ, lọc được theo tên (ví dụ chỉ các tệp PDF).
- Không chọn kho nào thì gia sư không có hai công cụ này và lời dẫn không nhắc tới kho.

Tìm một kho:

| Bước | Việc |
|---|---|
| Theo nghĩa | Câu tìm qua mô hình embedding của nhóm, lấy các đoạn gần nhất (khoảng cách cosine) |
| Theo từ khóa | Xếp các đoạn theo BM25 trên chính các đoạn của kho đó |
| Gộp | Mỗi cách lấy gấp đôi số đoạn cần; gộp theo thứ hạng (reciprocal rank fusion), giữ năm đoạn đầu |

- Hai cách bù nhau: theo nghĩa bắt được câu hỏi diễn đạt khác tài liệu, theo từ khóa bắt được
  tên riêng, ký hiệu, thuật ngữ mà embedding hay bỏ qua. Gộp theo thứ hạng không cần đưa hai
  loại điểm về cùng thang, và đoạn cả hai cách cùng tìm thấy lên đầu.
- BM25 tính ngay trong PostgreSQL từ cột tìm theo từ khóa và số từ của mỗi đoạn: độ hiếm của
  từ tính trên các đoạn của kho đang tìm. Không cần dựng và giữ một chỉ mục riêng ngoài cơ sở
  dữ liệu, nên tài liệu vừa xử lý xong là tìm được ngay, xóa là hết.
- Chỉ tìm tài liệu đã sẵn sàng. Kho làm bằng mô hình embedding khác mô hình của nhóm bây giờ
  thì gia sư được báo là kho cần xử lý lại; dịch vụ embedding lỗi thì báo tìm không được, câu
  trả lời vẫn tiếp tục.

Dẫn nguồn:

- Mỗi đoạn tìm được mang một số, dùng chung dãy số với nguồn web của cuộc trò chuyện; cùng một
  trang của cùng tài liệu tìm lại vẫn giữ số cũ. Gia sư ghi số ngay sau câu dùng đoạn đó.
- Nguồn ghi tên tệp và trang hoặc slide (ví dụ "tr. 3–4"). Bấm vào nguồn mở trang Tài liệu ở
  đúng tài liệu; PDF mở tới đúng trang.
- Bước tìm hiện trong câu trả lời ("Đã tìm … trong tài liệu", số kết quả), mở ra xem các nguồn.

Hình khi tìm trúng:

- Đoạn là mô tả của một hình (hoặc một tệp ảnh) và mô hình chat đọc được ảnh thì kèm luôn ảnh
  đó, tối đa hai ảnh một lần tìm, để gia sư nhìn hình thật thay vì chỉ đọc lời mô tả.
- Ảnh chỉ đi kèm lượt gọi mô hình, không lưu vào lịch sử trò chuyện, nên không hiện thành tin
  nhắn của người học và không làm phình các lượt sau.
- Mô hình không đọc được ảnh thì gia sư được dặn chỉ dựa vào lời mô tả, không nói là đã nhìn
  thấy hình.

## 10. Kho làm nguồn lộ trình

Khi tạo lộ trình, bước chọn tài liệu có thẻ "Kho tài liệu" bên cạnh "Tệp" và "Cuộc trò
chuyện". Người học chọn cả một kho, hoặc mở kho ra chọn riêng vài tài liệu trong đó.

- Chọn cả kho là "lập lộ trình cho cả môn này"; chọn một tài liệu là "lập lộ trình quanh
  chương này". Hai yêu cầu khác nhau, và tìm theo độ giống không tự phân biệt được, nên lộ
  trình ghi rõ tài liệu nào được chọn.
- Chọn cả kho thì các tài liệu đã chọn riêng trong kho đó bị thay bằng cả kho, tài liệu trong
  kho hiện đã gồm và không chọn riêng được nữa. Máy chủ cũng bỏ chọn trùng như vậy.
- Kho phải thuộc không gian học của lộ trình; tài liệu phải nằm trong kho đã nêu. Sai thì từ
  chối cả yêu cầu, không tạo lộ trình dở.
- Lộ trình chỉ giữ tham chiếu tới kho, không chép tài liệu: gia sư tìm trong kho như nó đang
  là, tài liệu thêm sau cũng tìm được. Xóa lộ trình không đụng tới kho. Đây là chỗ khác với
  tệp tải lên khi tạo lộ trình, vốn thuộc riêng lộ trình.
- Kho dùng chung số nguồn tối đa của lộ trình (16) với tệp và cuộc trò chuyện.

Trong cuộc trò chuyện của lộ trình:

- Gia sư có công cụ tìm và liệt kê tài liệu trên các kho là nguồn của lộ trình, cùng bản kê
  kho trong lời dẫn như ở chat (mục 9), dẫn nguồn bằng số như ở chat. Lộ trình không có kho nào
  làm nguồn thì gia sư không có hai công cụ này.
- Kho chỉ chọn vài tài liệu thì bản kê nêu đúng các tài liệu đó, và gia sư được dặn chỉ dạy từ
  đoạn của chúng. Việc tìm vẫn chạy trên cả kho.
- Khi xem lộ trình, gia sư thấy nguồn là kho kèm tên kho để tìm; kho hay tài liệu đã bị xóa thì
  báo là không đọc được, để gia sư không mô tả thứ nó không có. Lời dẫn của gia sư nói kho là
  để tìm, không đọc hết, và nên tìm vài câu sát với từng điểm kiến thức thay vì một câu chung.
- Trang lộ trình hiện nguồn là kho với biểu tượng kho; bấm vào mở kho đó ở trang Tài liệu, hay
  đúng tài liệu nếu chỉ chọn một tài liệu.

## 11. Trang Tài liệu

Mục "Tài liệu" ở thanh bên mở danh sách kho của không gian học: tên, số tài liệu, số đang xử lý hay lỗi, và kho cần xử lý lại. Có ô tìm theo tên khi nhiều hơn sáu
kho. Chưa có kho nào thì trang nói vậy, kèm nút tạo kho. Tạo kho chỉ cần tên, tạo xong mở ngay kho đó để thêm tài liệu. Nhóm chưa có mô hình
embedding thì trang báo trước, để người học biết vì sao tài liệu chưa dùng được.

Một kho có ba thẻ:

| Thẻ | Gồm |
|---|---|
| Tệp | Cây thư mục và tài liệu bên trái, bản xem trước bên phải |
| Thêm tài liệu | Chọn hoặc kéo thả tệp, hoặc chọn cả thư mục; chọn thư mục đích; tải lên |
| Cài đặt | Tổng quan (số tài liệu, mô hình embedding, số thư mục, ngày tạo); xử lý lại; xóa kho |

- Mỗi tài liệu hiện trạng thái của riêng nó: đang chờ, đang đọc, đang đọc ảnh, đang chia đoạn,
  đang lập chỉ mục kèm phần trăm, hoặc lỗi kèm lý do bằng lời và nút thử lại. Tài liệu sẵn sàng
  thì không gắn nhãn, cho danh sách gọn; tài liệu sẵn sàng nhưng thiếu phần ảnh (ảnh bỏ qua, ảnh
  lỗi, hình hay trang scan vượt giới hạn) hiện một dòng nhắc màu vàng dưới tên. Tệp ảnh có biểu
  tượng riêng.
- Trong lúc còn tài liệu đang xử lý, trang hỏi lại kho mỗi hai giây; xử lý xong thì thôi hỏi.
  Tiến độ chỉ đổi theo vài bước và mỗi nhóm đoạn embedding, nên hỏi lại là đủ, không cần giữ
  một kết nối mở, và chạy được qua mọi lớp proxy.
- Tệp được kiểm loại và dung lượng ngay khi chọn: tệp sẽ bị bỏ qua hiện lý do và không gửi đi.
  Tải nhiều hơn 20 tệp thì trang chia thành nhiều lần gửi. Tệp máy chủ từ chối được liệt kê kèm
  lý do; không tệp nào bị từ chối thì trang chuyển sang thẻ Tệp để người học theo dõi tiến độ.
- Chọn cả thư mục thì đường dẫn của từng tệp trong thư mục được gửi kèm, nên cấu trúc thư mục
  con giữ nguyên dưới thư mục đích.
- Chuyển tài liệu hay thư mục bằng kéo thả vào thư mục (hoặc ra ngoài cùng), hoặc bằng menu
  "Chuyển đến". Menu chỉ liệt kê những nơi chuyển được, không có chính thư mục đó và thư mục con
  của nó. Xóa tài liệu cần xác nhận ngay trên dòng; tài liệu
  đang được lộ trình nào dùng thì dòng đó nêu tên các lộ trình sẽ mất liên kết tới nó.
- Xem trước PDF bằng trình xem PDF của trình duyệt; văn bản hiện nguyên dạng; Markdown hiện như
  tin nhắn của gia sư (có công thức); ảnh hiện nguyên ảnh. Văn bản dài chỉ hiện phần đầu. Word,
  PowerPoint không có bản xem trước, chỉ có nút tải về: dựng lại đúng bố cục của chúng cần thêm
  một bộ chuyển đổi lớn, trong khi người học chỉ cần mở tệp trên máy. Mọi tài liệu đều tải về
  được.
- Đổi mô hình embedding: đầu trang kho báo gia sư chưa tìm được trong kho cho đến khi xử lý lại,
  kèm nút xử lý lại ngay đó.
- Xóa kho cần xác nhận, nói rõ số tài liệu sẽ mất.
- Trên điện thoại, danh sách và bản xem trước hiện lần lượt, có nút quay lại; các nút chuyển,
  xóa trên mỗi dòng luôn hiện vì không có di chuột.

- Bên cạnh bản xem trước, thẻ "Khái niệm" hiện các mục của tài liệu và khái niệm trong từng mục
  kèm các ý cần nắm; bấm số trang thì mở tài liệu ở trang đó. Tài liệu chưa tách thì có nút tách
  ngay; mục mô hình không trả lời thì đọc lại riêng những mục đó.

## 12. Tách khái niệm

Khái niệm là một lượng kiến thức vừa một lần giảng và hỏi riêng được, bên trong có 2–4 ý cần nắm.
Lộ trình được lập từ các khái niệm này (F08).

| Bước | Việc |
|---|---|
| Đọc | Mỗi mục một lượt mô hình, gồm chữ và lời mô tả hình: tên khái niệm, vai trò (mục này dạy hay chỉ minh họa), câu trích, các ý kèm câu trích |
| Đọc lại | Mục dài thêm một lượt hỏi còn sót khái niệm nào, kèm danh sách đã có |
| Kiểm câu trích | Tìm câu trích trong chữ của mục, chỉ so chữ và số. Không thấy thì xin lại mô hình một lần; vẫn không thấy thì bỏ |
| Ghi | Trang lấy từ chỗ tìm thấy câu trích, không lấy từ mô hình; thứ tự theo vị trí câu trích, ưu tiên chỗ chữ của tài liệu dạy nó hơn hình |

- Không tự tách mọi tài liệu tải lên, vì mỗi mục tốn một, hai lượt gọi mô hình mà nhiều tài liệu
  chỉ dùng để hỏi đáp. Tách khi lập lộ trình từ tài liệu đó, hoặc khi người học bấm.
- Kết quả giữ theo tài liệu, không phụ thuộc mục tiêu, nên lộ trình sau dùng lại, không tách nữa.
- Bảng hay sơ đồ là một khái niệm, không tách mỗi hàng thành một khái niệm; bảng chỉ gom lại những gì
  chữ đã dạy từng phần thì bổ sung ý cho các khái niệm đó. Hình trang trí bị bỏ qua.
- Ý lấy từ hình được đánh dấu và hiện là "Theo hình", vì câu trích là lời mô tả của mô hình chứ không
  phải nguyên văn tài liệu.
- So câu trích chỉ theo chữ và số vì chữ lấy từ PDF hay thừa khoảng trắng, ngắt dòng giữa từ.
- Câu trích có thật chỉ chứng minh câu đó có trong tài liệu, không chứng minh mô hình hiểu đúng.
- Mục mô hình không trả lời được đánh dấu lỗi, khác với mục đọc rồi mà không dạy khái niệm nào.
- Năm mục đọc cùng lúc. Máy chủ dừng giữa chừng thì khi chạy lại đọc tiếp các mục chưa xong.
- Dùng mô hình chat của nhóm; chủ nhóm chọn được mô hình riêng cho việc "Tách khái niệm".

## 13. Đã kiểm

- Kiểm thử cắt đoạn: đoạn nhớ trang, không vượt cỡ, gối lên nhau, đoạn văn dài được tách, trang
  trống bị bỏ, chữ được chuẩn hóa.
- Kiểm thử chia mục: đề mục đánh số, đề mục Markdown, đề mục khai báo trong tệp; mục lục, danh sách,
  dòng lặp không bị nhận nhầm; không có đề mục; mục dài bị cắt mà không mất chữ. Chạy trên tài liệu
  thật (PDF 41 và 92 trang, PowerPoint 20 và 31 slide, tiếng Việt và tiếng Anh): tên mục và trang
  hợp lý.
- Kiểm thử tách khái niệm (mô hình giả): trang và thứ tự theo câu trích; câu trích sai xin lại rồi
  bỏ; đọc lại mục dài; mục lỗi đọc lại được; hình đứng đúng trang, đúng đoạn văn; ý lấy từ hình được đánh
  dấu.
- Thử tách khái niệm với mô hình thật trên một bộ slide PDF 26 trang, 10 trang chỉ có hình: đủ bốn nội
  dung bài giảng nêu. **Chưa đo** trên nhiều tài liệu.
- Kiểm thử kho lưu: không gian mới chưa có kho; tạo, xếp theo tên, xóa kho; tài khoản khác không thấy gì; thay tệp trùng tên; chuyển tài liệu, thư mục; thử lại.
- Kiểm thử xử lý (mô hình embedding giả): tài liệu sẵn sàng với đoạn nhớ trang; các lỗi có mã;
  tài liệu bị xóa giữa chừng; đổi mô hình embedding giữ mục và khái niệm.
- Kiểm thử API: tải lên nhiều tệp kèm tệp bị từ chối, xem trước, tải về, thử lại, xóa, thư mục,
  tải cả thư mục, đổi mô hình embedding, tài khoản khác.
- Đọc và cắt đoạn ba PDF thật (40–61 trang, có một tài liệu tiếng Việt): mỗi tệp đọc dưới một
  giây, 46–110 đoạn, mỗi đoạn có trang.
- Thử trên trình duyệt với mô hình embedding giả: tạo kho, tải lên ba tệp kèm hai tệp bị bỏ qua,
  tiến độ rồi sẵn sàng; xem trước PDF, văn bản, Markdown; tạo thư mục lồng nhau, chuyển tài liệu
  và thư mục qua menu; tệp hỏng báo lỗi, thử lại, xóa; đổi mô hình embedding rồi xử lý lại;
  xóa kho; nền sáng, nền tối, tiếng Anh, màn hình điện thoại. Kéo thả chưa thử được tự
  động.
- Kiểm thử lấy ảnh: hình PDF lấy một lần, bỏ biểu tượng nhỏ và ảnh lặp; trang có ảnh không chữ vẽ
  thành trang scan, trang trắng thì không; giới hạn trang scan được đếm; hình Word theo thứ tự
  xuất hiện, hình PowerPoint giữ số slide; tệp ảnh lớn được thu nhỏ; tệp hỏng không có ảnh; chạy
  trong tiến trình riêng.
- Kiểm thử đọc ảnh và xử lý (mô hình chat giả): ảnh đã đọc không gửi lại khi xử lý lại; một ảnh lỗi
  không chặn các ảnh khác; mô hình không đọc ảnh được chỉ bị gửi một ảnh; PDF scan thành chữ có
  trang; hình thành đoạn riêng; tệp ảnh sẵn sàng và xem trước được; các mã lỗi mới.
- Thử trên trình duyệt với mô hình chat giả: tải lên cùng lúc PDF scan hai trang, tệp Word có hình
  và một ảnh PNG; cả ba sẵn sàng, đoạn lưu đúng trang và ảnh nguồn; xem trước ảnh. Chưa đo thời
  gian và chi phí với mô hình thật.
- Kiểm thử tìm (cơ sở dữ liệu thật, embedding giả): BM25 khớp với phép tính tay; theo nghĩa xếp
  đúng theo cosine; gộp thứ hạng đưa đoạn cả hai cùng thấy lên đầu; chỉ tìm tài liệu sẵn sàng
  của kho mình; mô hình embedding khác hay lỗi thì báo.
- Kiểm thử công cụ: đoạn đánh số kèm trang, số cũ được giữ; tên kho sai thì nêu các kho đã chọn;
  ảnh chỉ gửi cho mô hình đọc được ảnh, tối đa hai; liệt kê và lọc tài liệu; bản kê trong lời
  dẫn; ảnh chèn sau lô kết quả công cụ mà không vào lịch sử.
- Kiểm thử lượt chat: cuộc mới không tìm trong kho nào; chọn kho thì nhớ cho câu sau; kho của tài khoản
  khác bị bỏ; không chọn kho thì không có công cụ; kho bị xóa tự rời.
- Thử trên trình duyệt với mô hình giả: chọn kho trong ô chọn; gia sư tìm, bước tìm và
  nguồn hiện tên tệp, trang; bấm nguồn mở đúng PDF ở đúng trang; bỏ chọn kho được nhớ sau khi
  tải lại; nền tối, tiếng Anh, điện thoại. Chưa thử với mô hình thật (gia sư có tự tìm và dẫn
  số đúng chỗ không), chưa thử gửi hình cho mô hình đọc được ảnh.
- Kiểm thử nguồn lộ trình: tạo lộ trình với cả kho và một tài liệu, chọn trùng bị bỏ; kho không
  có, kho của tài khoản khác, tài liệu không thuộc kho bị từ chối; lượt của lộ trình có các kho
  với tài liệu được chọn; gia sư thấy nguồn là kho, kho hay tài liệu đã xóa báo không đọc được;
  xóa lộ trình giữ kho.
- Thử trên trình duyệt với mô hình giả: thẻ "Kho tài liệu" khi tạo lộ trình, mở kho chọn một
  tài liệu, chọn cả kho thì tài liệu trong kho hiện đã gồm; gia sư lộ trình tìm trong kho được;
  nguồn trên trang lộ trình mở đúng tài liệu. Chưa thử với mô hình thật, nền tối, tiếng Anh,
  điện thoại.
