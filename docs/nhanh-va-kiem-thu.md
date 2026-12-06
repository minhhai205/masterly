# Các nhánh và kiểm thử theo chức năng

Mỗi chức năng có một nhánh `feat/Fxx-<tên>`. Các phần của chức năng làm trên nhánh con
`feat/Fxx-<tên>--<phần>` rồi gộp vào nhánh chức năng. Đủ phần thì nhánh chức năng vào `dev`,
sau đó `dev` vào `main`. Tệp này chỉ ghi các nhánh con chia lúc làm chức năng, tới lần đầu
chức năng vào `dev`; nhánh thêm sau và nhánh sửa lỗi không ghi. Số trong ngoặc là số PR.

Một chức năng chỉ được thêm vào tệp này khi đã xác nhận merge vào `dev`.

Phần kiểm thử là các bước thử bằng tay trên giao diện, mỗi dòng gồm việc làm và kết quả
phải thấy. Mọi chức năng đều thử ở cả nền sáng, nền tối, tiếng Việt, tiếng Anh và trên
điện thoại.

## F01 – Đăng nhập

Nhánh `feat/F01-login` (#46): làm thẳng trên nhánh chức năng, chưa chia nhánh con.

Kiểm thử:

1. Đăng ký bằng email mới → vào thẳng trang chủ. Đăng ký lại bằng email đó → báo email đã có.
2. Mật khẩu dưới 8 ký tự, hoặc nhập lại không khớp → không cho tạo.
3. Đăng nhập sai mật khẩu → báo lỗi. Đăng nhập đúng → vào trang chủ.
4. Đăng xuất, rồi mở thẳng một trang bên trong → bị đưa về trang đăng nhập.
5. Hồ sơ: đổi ảnh đại diện bằng ảnh tải lên, rồi bằng biểu tượng và màu → thanh bên đổi theo.
   Ảnh trên 1 MB → bị từ chối.
6. Cài đặt: đổi nền tối và ngôn ngữ, tải lại trang → vẫn giữ; đăng nhập trình duyệt khác → vẫn giữ.

## F03 – Cấu hình dịch vụ bên ngoài

Nhánh `feat/F03-services`:

| Nhánh con | Nội dung |
|---|---|
| `--ai-clients` (#50) | Lớp gọi dịch vụ AI |
| `--catalog` (#51) | Danh mục mô hình và API cài đặt |
| `--probe` (#52) | Kiểm tra kết nối, chạy thử mô hình |
| `--codex` (#53) | Đăng nhập ChatGPT (Codex) |
| `--settings-shell` (#54) | Khung trang cài đặt |
| `--providers-llm` (#55) | Trang nhà cung cấp, mô hình ngôn ngữ, mô hình cho việc nền |
| `--embedding-search` (#56) | Trang mô hình embedding, tìm kiếm |
| `--design-note` (#57) | Ghi chú thiết kế |


Kiểm thử (đăng nhập bằng chủ nhóm):

1. Thêm nhà cung cấp với khóa đúng, bấm kiểm tra → xanh. Sửa khóa sai → đỏ, kèm lý do.
2. Thêm mô hình ngôn ngữ, chọn mã từ danh sách lấy về, chạy thử → có câu trả lời. Đặt làm mặc định.
3. Mô hình cho việc nền: chọn một mô hình chung, rồi chọn riêng một việc → tải lại trang vẫn giữ.
4. Cấu hình tìm kiếm web, chạy thử → có kết quả.
5. Sửa một mục rồi rời trang khi chưa lưu → hỏi tiếp tục sửa hay rời đi.
6. Đăng nhập ChatGPT → mô hình của ChatGPT dùng được trong trò chuyện.
7. Đăng nhập chủ nhóm của nhóm khác → không thấy cấu hình của nhóm trước.

## F04 – Trò chuyện

Nhánh `feat/F04-chat`:

| Nhánh con | Nội dung |
|---|---|
| `--chat-store` (#78) | Lưu cuộc trò chuyện trên PostgreSQL |
| `--chat-turn` (#93) | Hỏi và nhận câu trả lời hiện dần |
| `--turn-design-note` (#94) | Ghi chú thiết kế phần lưu trữ và lượt |
| `--history` (#95) | Xem lại, lưu trữ, khôi phục cuộc trò chuyện |
| `--web-search` (#96) | Tìm web, trích nguồn |
| `--ask-user` (#97) | AI hỏi lại bằng thẻ lựa chọn |
| `--response-language` (#98) | Trả lời bằng ngôn ngữ của câu hỏi |
| `--attachments` (#101) | Đính kèm tệp, ảnh, cuộc trò chuyện cũ |
| `--design-note` (#102) | Rà ghi chú thiết kế |


Kiểm thử:

1. Hỏi một câu ở trang chủ → chuyển sang trang cuộc trò chuyện, câu trả lời hiện dần, có tên mô hình.
2. Bấm dừng giữa chừng → câu trả lời dừng và ghi đã bị dừng. Trả lời lại → có bản mới, chuyển qua lại được giữa các bản.
3. Sửa câu hỏi rồi gửi lại → nhánh mới, bản cũ vẫn còn.
4. Hỏi tin tức mới → có bước tìm web, số trích dẫn bấm mở được trang gốc.
5. Hỏi một câu mơ hồ → AI hỏi lại bằng thẻ; chọn đáp án → AI trả lời tiếp.
6. Hỏi bằng tiếng Anh khi giao diện tiếng Việt → trả lời bằng tiếng Anh.
7. Bấm "Tài nguyên" → "Đính kèm tệp", chọn ảnh, tệp Word, tệp PDF dài 30–50 trang → mỗi tệp thành chip "Chỉ lượt này"; hỏi chi tiết ở trang cuối của PDF, trả lời đúng.
8. Đổi mô hình ở ô nhập → câu sau dùng mô hình mới; mở lại cuộc trò chuyện → vẫn giữ mô hình đó.
9. Lưu trữ một cuộc trò chuyện → biến khỏi thanh bên, có trong "Đã lưu trữ"; khôi phục → quay lại.
10. Bấm "…" ở một dòng → Đổi tên, gõ tên mới, Enter → thanh bên hiện tên mới; Xóa cuộc trò chuyện, xác nhận → biến khỏi thanh bên. Ở "Đã lưu trữ" bấm thùng rác → biến khỏi danh sách.
11. Tắt mạng rồi bật lại khi đang trả lời → báo mất kết nối, tự nối lại, câu trả lời đầy đủ.

## F08 – Lập lộ trình

Nhánh `feat/F08-learning-path` (vào `dev` qua #123):

| Nhánh con | Nội dung |
|---|---|
| `--engine` (#117) | Lõi lộ trình, lưu trữ, API danh sách, tạo, xem, đổi tên, xóa |
| `--tutor` (#118) | Gia sư lập dàn ý trong cuộc trò chuyện |
| `--atlas` (#119) | Các màn: danh sách, tạo, trang lộ trình, cuộc trò chuyện lập dàn ý |
| `--sources` (#120) | Tài liệu của lộ trình (tệp tải lên, cuộc trò chuyện cũ); thanh bên gom theo lộ trình; dàn ý bên trái |
| `--edit` (#121) | Sửa dàn ý bằng tay |
| `--design-note` (#122) | Rà ghi chú thiết kế |

Kiểm thử:

1. Tạo lộ trình: viết mục tiêu, chọn biểu tượng, tải một PDF dài
   → tự mở cuộc trò chuyện và gửi câu mở đầu; lộ trình có tên ngắn do AI đặt.
2. Gia sư hỏi về bạn (đã biết gì, muốn tới đâu, thời gian, muốn được dạy theo kiểu nào)
   → trả lời xong, mục "Về bạn" ở trang lộ trình có nội dung đó.
3. Gia sư dựng dàn ý bằng tiếng Việt, các phần bám theo tài liệu đã chọn → dàn ý hiện ở bên trái màn trò chuyện.
4. Bảo gia sư sửa một phần → chỉ phần đó đổi.
5. Mở cuộc trò chuyện thứ hai của lộ trình, hỏi khi cuộc thứ nhất đang trả lời
   → bị từ chối, có liên kết tới cuộc đang trả lời.
6. Đổi tên lộ trình ngay trên trang; để trống → quay về tên AI đặt.
7. Thanh bên: cuộc trò chuyện nằm dưới tên lộ trình, thu gọn được, tải lại trang vẫn giữ.
8. Xóa lộ trình → hộp xác nhận nêu số cuộc trò chuyện; xác nhận → lộ trình, các cuộc trò chuyện của nó và tài liệu tải lên cho nó bị xóa.
9. Đăng nhập tài khoản khác → không thấy lộ trình của tài khoản trước.

## F09 – Học một điểm kiến thức

Nhánh `feat/F09-study-point` (vào `dev` qua #131):

| Nhánh con | Nội dung |
|---|---|
| `--grading` (#126) | Chấm điểm, mức nắm vững, lịch ôn; lưu từng câu trả lời |
| `--question-card` (#127) | Thẻ câu hỏi trắc nghiệm: chọn, gửi, bỏ qua, hiện đúng/sai |
| `--study` (#128) | Chế độ Học, nút đổi chế độ, gợi ý mở đầu, vào học từ trang lộ trình |
| `--repair` (#129) | Chấm phần tự giải thích, sửa câu hỏi sai, hoãn một điểm |
| `--design-note` (#130) | Rà ghi chú thiết kế |

Kiểm thử:

1. Lộ trình đã có dàn ý, bấm "Bắt đầu học" ở ô "Dàn ý đã sẵn sàng" đầu cuộc trò chuyện → chính cuộc đó sang chế độ Học, tự gửi "Bắt đầu học thôi.", nhãn đầu màn đổi từ "Lập dàn ý" sang "Học".
2. Bấm "+" để mở cuộc mới → chế độ Học, tiêu đề là tên điểm, có 3 gợi ý mở đầu; bấm một gợi ý → gia sư dạy hoặc hỏi, câu hỏi hiện thành thẻ.
3. Chọn đúng một phương án rồi gửi → thẻ hiện đúng, đáp án, giải thích; dàn ý bên trái cập nhật.
4. Chọn sai → thẻ hiện sai và đáp án đúng; gia sư giảng lại.
5. Gõ "chọn B" vào ô nhập thay vì bấm thẻ → vẫn được chấm.
6. Bấm "Bỏ qua câu này" → câu bị bỏ, gia sư chuyển sang câu khác.
7. Điểm khái niệm → gia sư nhờ tự giải thích rồi báo đạt hay chưa.
8. Nói "câu này sai đáp án" → gia sư sửa câu hỏi; nói "để điểm này sau" → điểm bị hoãn, gia sư sang điểm khác.
9. Đang học, nói "tôi muốn sửa dàn ý" → gia sư chuyển sang Lập dàn ý, sửa, rồi quay lại Học trong cùng cuộc.
10. Tải lại trang → các thẻ đã trả lời vẫn hiện kết quả, chỉ thẻ mới nhất còn trả lời được.

## F10 – Ôn tập theo lịch

Nhánh `feat/F10-review-schedule` (vào `dev` qua #136):

| Nhánh con | Nội dung |
|---|---|
| `--review-mode` (#133) | Chế độ Ôn chỉ kiểm tra điểm đã nắm vững; ở chế độ Học bài ôn đến hạn được hỏi trước; gia sư báo lần ôn tới |
| `--review-plan` (#134) | Kế hoạch ôn, mục tiêu ghi nhớ, nút "Bắt đầu ôn", dải bài đến hạn ở danh sách lộ trình |
| `--design-note` (#135) | Rà ghi chú thiết kế |

Kiểm thử (bật `LEARNING_DEBUG` để một ngày của lịch ôn chỉ là một giây):

1. Lộ trình đã có điểm nắm vững → trang lộ trình có kế hoạch ôn dưới dàn ý: hạn ôn, nguy cơ quên, khả năng nhớ của từng điểm.
2. Đổi mục tiêu ghi nhớ lên cao → hạn ôn gần lại; tải lại trang vẫn giữ mức đã chọn.
3. Có bài đến hạn → nút chính là "Bắt đầu ôn"; bấm → về cuộc trò chuyện gần nhất ở chế độ Học, tự gửi câu "Hãy ôn các điểm đến hạn hôm nay: …".
4. Bấm ▶ ở một dòng của kế hoạch ôn → cũng cuộc đó, gia sư ôn riêng điểm đó.
5. Danh sách lộ trình có dải báo số bài đến hạn; bấm → vào cuộc gần nhất của lộ trình và ôn.
6. Trả lời hết bài đến hạn → gia sư báo ôn xong, nói lần ôn tới rồi học tiếp điểm mới.
7. Nói "hôm nay tôi chỉ muốn ôn" → ôn xong bài đến hạn thì gia sư dừng, không sang điểm mới.
8. Ở chế độ Học, có bài đến hạn → gia sư báo một câu rồi hỏi lại điểm đó trước điểm mới.
9. Chưa có bài đến hạn, nhờ ôn một điểm đã nắm vững → gia sư hỏi lại điểm đó.

## F11 – Theo dõi tiến độ lộ trình

Nhánh `feat/F11-track-progress` (vào `dev` qua #142):

| Nhánh con | Nội dung |
|---|---|
| `--point-detail` (#138) | Chi tiết một điểm: ngưỡng nắm vững, lịch ôn, các lần làm, lỗi đã mắc; mở từ dàn ý và kế hoạch ôn |
| `--next-step` (#139) | Lý do của bước tiếp theo; học lại lộ trình từ đầu |
| `--board` (#140) | Xem dàn ý dạng Bảng, nút "Học điểm này" |
| `--design-note` (#141) | Rà ghi chú thiết kế |

Kiểm thử:

1. Lộ trình đã học vài điểm, bấm một điểm trong dàn ý → chi tiết mở ngay dưới: thanh nắm vững có vạch ngưỡng, lịch ôn, các lần làm kèm đề và câu trả lời, lỗi đã mắc.
2. Bấm lại điểm đó → đóng; bấm điểm chưa làm → báo chưa có lần làm nào.
3. Điểm khái niệm đã tự giải thích → thanh đầy, lần làm là "Tự giải thích đạt" kèm nhận xét của gia sư.
4. Bấm tên điểm trong kế hoạch ôn → trang mở chi tiết điểm đó trong dàn ý và cuộn tới.
5. Ô "Tiếp theo" → tên phần kèm câu lý do (học trước rồi kiểm tra, luyện tới ngưỡng, đến hạn ôn…).
6. Bấm "Bảng" → mỗi phần một cột, mỗi điểm một thẻ có trạng thái, loại, mức nắm vững, lần ôn tới.
7. Mở một thẻ, bấm "Học điểm này" → về cuộc trò chuyện gần nhất ở chế độ Học, tự gửi "Hãy dạy tôi …".
8. Đang xem Bảng, bấm tên điểm trong kế hoạch ôn → chuyển về Dàn ý, mở điểm đó.
9. Bấm "Học lại từ đầu" → hộp hỏi lại; xác nhận → tiến độ về 0, mọi điểm chưa học, kế hoạch ôn trống, dàn ý và cuộc trò chuyện còn nguyên.

## F07 – Tải lên và sắp xếp tài liệu học

Nhánh `feat/F07-documents` (vào `dev` qua #150):

| Nhánh con | Nội dung |
|---|---|
| `--library` (#144) | Kho, thư mục, tải lên, đọc chữ, cắt đoạn, embedding, thử lại, xóa, xử lý lại khi đổi mô hình embedding |
| `--library-ui` (#145) | Trang Tài liệu: danh sách kho, chi tiết kho, cây thư mục, xem trước, tải về, cài đặt kho |
| `--images` (#146) | Mô tả hình trong tài liệu, chép chữ trang PDF scan và tệp ảnh bằng mô hình chat của nhóm |
| `--chat-search` (#147) | Chọn kho ở chat, gia sư tìm trong kho, nguồn có trang, hình kèm khi tìm trúng |
| `--path-source` (#148) | Kho hoặc tài liệu trong kho làm nguồn lộ trình, gia sư lộ trình tìm trong kho |
| `--design-note` (#149) | Rà ghi chú thiết kế |

Kiểm thử (nhóm đã cấu hình mô hình chat và mô hình embedding):

1. Tài khoản mới mở "Tài liệu" ở thanh bên → báo chưa có kho nào, có nút tạo kho.
2. Tạo kho mới bằng một tên → mở ngay kho đó; tạo kho trùng tên → báo tên đã có.
3. Thẻ "Thêm tài liệu", chọn PDF, Word, Markdown và một tệp sai loại → tệp sai loại hiện lý do, không gửi; các tệp còn lại hiện tiến độ rồi sẵn sàng.
4. Chọn cả một thư mục có thư mục con → cấu trúc thư mục giữ nguyên trong kho.
5. Tạo thư mục, chuyển tài liệu và thư mục bằng kéo thả hoặc menu "Chuyển đến" → cây cập nhật đúng.
6. Bấm một tài liệu → PDF, văn bản, Markdown, ảnh có bản xem trước; Word, PowerPoint chỉ có nút tải về.
7. Tải lên một tệp hỏng → báo lỗi kèm lý do và nút thử lại; xóa tài liệu → hỏi lại rồi mất khỏi danh sách.
8. Tải lên PDF scan, tệp Word có hình, ảnh PNG → cả ba sẵn sàng; hỏi gia sư về chữ trong ảnh thì tìm ra.
9. Mô hình chat của nhóm không đọc được ảnh → tài liệu có chữ vẫn sẵn sàng, dưới tên có dòng nhắc ảnh bị bỏ qua.
10. Đổi mô hình embedding ở trang Mô hình → kho báo cần xử lý lại; bấm xử lý lại → tài liệu xử lý lại rồi sẵn sàng.
11. Xóa kho → hỏi lại kèm số tài liệu rồi kho mất khỏi danh sách.
12. Cuộc trò chuyện mới → "Tài nguyên" → "Kho tài liệu" chưa chọn kho nào; chọn một kho (thành chip có ghim trên ô nhập) rồi hỏi về nội dung tài liệu → bước "Đã tìm … trong tài liệu", câu trả lời có số nguồn.
13. Bấm một nguồn tài liệu → mở trang Tài liệu đúng tài liệu, PDF ở đúng trang.
14. Bỏ chọn kho, tải lại trang → lựa chọn được giữ; không chọn kho nào thì gia sư không tìm trong tài liệu.
15. Tạo lộ trình, thẻ "Kho tài liệu" → chọn cả kho, hoặc mở kho chọn một tài liệu; chọn cả kho thì tài liệu trong kho hiện đã gồm.
16. Trong cuộc trò chuyện của lộ trình, gia sư tìm trong kho đã chọn và dẫn nguồn; trang lộ trình hiện nguồn là kho, bấm mở đúng kho hoặc tài liệu.
17. Xóa lộ trình → kho và tài liệu vẫn còn ở trang Tài liệu.

## F02 – Cấp và thu hồi tài khoản

Nhánh `feat/F02-accounts` (vào `dev` qua #156):

| Nhánh con | Nội dung |
|---|---|
| `--api` (#153) | API danh sách, tạo, xóa tài khoản trong nhóm cho chủ nhóm; xóa người học dừng câu trả lời đang chạy, xóa dữ liệu và tệp |
| `--admin-page` (#154) | Trang Quản lý tài khoản, mục ở thanh bên cho chủ nhóm |
| `--design-note` (#155) | Rà ghi chú thiết kế |

Kiểm thử (đăng nhập bằng tài khoản chủ nhóm):

1. Thanh bên có mục "Quản lý tài khoản" giữa Hồ sơ và Đăng xuất; bấm → trang danh sách, dòng của mình ghi "(bạn)", vai trò Chủ nhóm, nút xóa mờ.
2. Chưa có người học → bảng có dòng "Tài khoản bạn tạo sẽ hiện ở đây."
3. "Thêm tài khoản", bấm Tạo khi để trống, mật khẩu 7 ký tự, email sai dạng, email đã có → mỗi lần báo lỗi tương ứng, hộp vẫn mở.
4. Nhập email mới và mật khẩu 8 ký tự → hộp đóng, tài khoản hiện trong bảng với vai trò Người học.
5. Đăng nhập bằng tài khoản vừa tạo ở trình duyệt khác → vào được ngay, hỏi được gia sư bằng mô hình của nhóm, không thấy mục "Quản lý tài khoản" và trang Mô hình.
6. Người học mở thẳng địa chỉ trang quản lý tài khoản → báo chỉ chủ nhóm mới vào được.
7. Gõ một phần tên hoặc email vào ô tìm → chỉ còn tài khoản khớp, có số "x trên y"; gõ chữ không khớp → báo không có tài khoản nào khớp, có nút xóa ô tìm.
8. Bấm xóa một người học → hộp xác nhận nêu tên, vai trò, ngày tham gia; xác nhận → tài khoản mất khỏi bảng.
9. Đăng nhập bằng tài khoản vừa bị xóa → báo sai email hoặc mật khẩu.

## F14 – Ghi chép trong lúc học

Nhánh `feat/F14-notes` (vào `dev` qua #173):

| Nhánh con | Nội dung |
|---|---|
| `--store` (#160) | Bảng ghi chép và thư mục; API tạo, sửa, tìm, chuyển, xóa |
| `--notes-page` (#161) | Mục Ghi chép ở thanh bên; trang Ghi chép có cây thư mục và trình soạn |
| `--ai-edit` (#162) | AI sửa đoạn chọn ở trang Ghi chép |
| `--chat-panel` (#163) | Ô ghi chú cạnh màn chat và màn học lộ trình, mở ghi chép cũ |
| `--chat-tools` (#164) | Chip dòng đã chọn; gia sư đọc và sửa ghi chú đang mở; hoàn tác |
| `--reuse` (#165) | Đính kèm ghi chép vào câu hỏi; ghi chép làm nguồn lộ trình |
| `--design-note` (#166) | Rà ghi chú thiết kế |

Kiểm thử (nhóm đã cấu hình mô hình chat):

1. Thanh bên có mục "Ghi chép" sau "Tài liệu"; bấm → trang Ghi chép, chưa có ghi chép thì có lời nhắc và nút Ghi chép mới.
2. Bấm Ghi chép mới, gõ "# Đạo hàm" và vài dòng → danh sách hiện tên "Đạo hàm", góc trên chuyển "Đang lưu…" rồi "Đã lưu"; tải lại trang → chữ còn nguyên.
3. Bấm bút cạnh tên, đặt tên khác → danh sách đổi theo.
4. Thư mục mới "Toán/Giải tích" → cây có hai cấp; kéo ghi chép vào "Giải tích" → ghi chép nằm trong đó.
5. Rê chuột lên thư mục → hiện bốn nút, dòng không xê dịch; xóa thư mục → hộp hỏi lại nêu số ghi chép sẽ mất.
6. Gõ một chữ có trong nội dung vào ô tìm → hiện ghi chép kèm đoạn quanh chỗ khớp.
7. Kéo mép phải danh sách → rộng ra; bấm thu gọn → còn dải hẹp có nút mở lại, Ghi chép mới, Tìm; tải lại → vẫn thu gọn.
8. Bôi đen một đoạn, gõ "viết ngắn lại" rồi gửi → chữ hiện dần, đoạn được thay; Ctrl+Z → về đoạn cũ.
9. Tải về → tệp `.md` đúng nội dung.
10. Mở một cuộc trò chuyện, bấm "Ghi chú" ở góc trên bên phải → ô bên phải hiện cây thư mục; chọn ghi chép vừa viết → mở ra, có thẻ Soạn, Xem.
11. Chuyển sang cuộc trò chuyện khác rồi quay lại → ô vẫn mở, giữ độ rộng, đúng ghi chép đã mở ở cuộc đó.
12. Bôi đen hai dòng trong ô ghi chú → trên ô chat hiện chip "2 dòng được chọn · tên"; hỏi "giải thích đoạn này" → gia sư trả lời, ghi chú không đổi.
13. Nhờ "thêm một ví dụ vào cuối ghi chú" → câu trả lời có dòng "Đã ghi thêm vào ghi chú", ô ghi chú có chữ mới; Ctrl+Z → chữ mới mất.
14. Nhờ xóa một mục trong ghi chú → mục đó mất; Ctrl+Z → lấy lại.
15. Đóng ô ghi chú rồi hỏi về ghi chú → gia sư không đọc được ghi chú.
16. "Tài nguyên" → "Ghi chép", chọn một ghi chép → chip "tên.md" trên ô chat; gửi câu hỏi về nội dung → gia sư trả lời đúng.
17. Tạo lộ trình, bước Tài liệu, thẻ "Ghi chép" → chọn một ghi chép; tạo xong trang lộ trình có chip ghi chép, bấm → mở ghi chép đó ở trang Ghi chép.
18. Trong cuộc trò chuyện của lộ trình, sửa ghi chép nguồn rồi hỏi về phần vừa sửa → gia sư đọc được bản mới.
19. Xóa lộ trình → ghi chép vẫn còn ở trang Ghi chép.
