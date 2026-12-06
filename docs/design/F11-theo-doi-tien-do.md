# F11 – Theo dõi tiến độ lộ trình: ghi chú thiết kế

Ghi chú này viết trong lúc làm F11, làm nguyên liệu cho chương 3 (thiết kế). F11 cho người học
thấy toàn cảnh một lộ trình: điểm nào đã nắm vững, vì sao, và nên làm gì tiếp theo. Mức nắm
vững và lịch ôn được tính ở F09 (`docs/design/F09-hoc-mot-diem.md`), kế hoạch ôn và mức ghi nhớ
ở F10 (`docs/design/F10-on-tap-theo-lich.md`); F11 đọc lại các số liệu đó. Thiết kế các bảng nằm
ở `docs/design/co-so-du-lieu.md`.

Liên quan đặc tả: UC1.4 – Theo dõi tiến độ lộ trình.

## 1. Vị trí trong kiến trúc

```text
Web (Next.js)
   │  Trang lộ trình: bấm một điểm trong dàn ý (hoặc tên điểm trong kế hoạch ôn)
   │  mở chi tiết điểm ngay dưới điểm đó; dàn ý xem dạng Bảng; "Tiếp theo" kèm lý do;
   │  nút Học lại từ đầu
   │  REST /api/v1/learning-paths/{id}/points/{điểm}, /reset
   ▼
Backend (FastAPI)
   ├─ Router lộ trình: trả chi tiết một điểm; học lại từ đầu (từ chối khi đang trả lời)
   └─ Phần lõi lộ trình (không gọi mô hình, không lưu trữ)
         ├─ Chi tiết một điểm: ngưỡng, các lần làm, lỗi đã mắc, lịch ôn tại lúc đọc
         └─ Học lại từ đầu: xóa tiến độ, giữ dàn ý và mức ghi nhớ
   ▼
PostgreSQL: learning_paths (state), assessments
```

## 2. Thành phần

| Thành phần | Việc |
|---|---|
| Chi tiết một điểm (lõi) | Từ trạng thái lộ trình và sổ chấm, dựng mọi điều biết về một điểm: trạng thái, loại ngưỡng, mức nắm vững so với ngưỡng, có bị hoãn không, các lần làm được tính, số câu đúng, lỗi đã mắc, lịch ôn tại lúc đọc |
| API chi tiết điểm | Trả chi tiết một điểm kèm phiên bản lộ trình |
| Khung chi tiết điểm | Mở ngay dưới điểm trong dàn ý; tải lại khi lộ trình đổi |
| Dàn ý trên trang lộ trình | Mỗi điểm là một nút mở, đóng chi tiết; mỗi lúc mở một điểm |
| Bảng | Nút chuyển Dàn ý / Bảng; mỗi phần một cột, mỗi điểm một thẻ (tên, trạng thái, loại, mức nắm vững, lần ôn tới); thẻ mở chi tiết điểm kèm nút Học điểm này |
| Học điểm này | Về cuộc trò chuyện gần nhất của lộ trình (chưa có thì mở cuộc mới), sang chế độ Học và tự gửi câu nhờ gia sư dạy điểm đó |
| Kế hoạch ôn | Tên điểm mở chi tiết điểm đó trong dàn ý (chuyển về Dàn ý nếu đang xem Bảng) và cuộn tới |
| Lý do của bước tiếp theo | Mỗi loại bước một câu, theo ngôn ngữ giao diện: học trước rồi kiểm tra, luyện tới ngưỡng, tự giải thích, ôn bài đến hạn, trả lời câu đang chờ |
| Học lại từ đầu (lõi) | Xóa mức nắm vững, kết quả tự giải thích, trạng thái nhớ, hàng đợi ôn, điểm hoãn, câu hỏi đang chờ và mọi lần chấm; giữ dàn ý và mức ghi nhớ |
| Nút Học lại từ đầu | Trên trang lộ trình khi đã có dàn ý; hỏi lại, báo rõ cái gì giữ, cái gì mất |

## 3. Dữ liệu

Không đổi cấu trúc bảng. Chi tiết một điểm được dựng mỗi lần đọc từ `learning_paths.state` (mức
nắm vững, trạng thái nhớ, hoãn) và các dòng `assessments` của điểm đó.

| Đường | Trả |
|---|---|
| `GET /api/v1/learning-paths/{id}/points/{điểm}` | `revision` và `point`; lộ trình hoặc điểm không có thì 404 |
| `POST /api/v1/learning-paths/{id}/reset` | Lộ trình sau khi học lại từ đầu; đang có lượt trả lời thì 409 `path_busy`; lộ trình không có thì 404 |

`point` gồm:

| Trường | Nội dung |
|---|---|
| `status`, `gate`, `mastered` | Chưa học, đang học, đã nắm vững; ngưỡng bằng câu hỏi hay bằng tự giải thích; đã qua chưa |
| `mastery`, `threshold` | Mức nắm vững và ngưỡng (0,9 cho điểm ghi nhớ, quy trình) |
| `deferred` | Điểm đang bị hoãn |
| `attempts` | Mọi lần chấm còn được tính, theo thời gian: loại (câu hỏi, ôn, tự giải thích), đề, câu trả lời (với tự giải thích là nhận xét của gia sư), đúng hay không, loại lỗi, đã sửa đáp án chưa, lúc nào |
| `answered_count`, `correct_count` | Số câu hỏi đã trả lời và số câu đúng |
| `errors` | Mỗi câu từng trả lời sai: đề, loại lỗi, số lần làm lại sau lần sai đầu, đã trả lời đúng lại chưa |
| `review` | Hạn ôn, đã đến hạn chưa, khả năng nhớ, nguy cơ quên, mức ghi nhớ, số lần quên, độ bền trí nhớ (ngày); trống khi điểm chưa có lịch ôn |

Học lại từ đầu xóa các dòng `assessments` của lộ trình cùng lúc với việc đặt lại `state`, trong
một giao dịch.

## 4. Luồng chính

**Xem chi tiết một điểm.**

1. Người học bấm một điểm trong dàn ý của trang lộ trình, hoặc bấm tên điểm trong kế hoạch ôn
   (trang mở điểm đó trong dàn ý và cuộn tới).
2. Web gọi API chi tiết điểm; máy chủ dựng chi tiết từ trạng thái lộ trình và sổ chấm.
3. Khung hiện ngay dưới điểm:
   - thanh nắm vững với vạch ngưỡng; điểm khái niệm, thiết kế hiện ngưỡng tự giải thích, đầy khi
     đã đạt;
   - lịch ôn: còn bao lâu và ngày nào, khả năng nhớ, độ bền trí nhớ, nguy cơ quên, số lần quên;
   - các lần làm, mới nhất trước: đề, câu trả lời, đúng sai, lúc nào; lần tự giải thích kèm nhận
     xét của gia sư;
   - lỗi đã mắc: câu nào, bỏ trống hay trả lời sai, làm lại mấy lần, đã sửa chưa.
4. Bấm lại điểm đó thì đóng; bấm điểm khác thì mở điểm khác. Trang có phiên bản lộ trình mới
   (ví dụ sau khi đổi mức ghi nhớ) thì khung tải lại.

**Xem dạng bảng.** Người học bấm Bảng: mỗi phần thành một cột, cuộn ngang khi nhiều phần. Bấm
một thẻ thì mở chi tiết điểm ngay dưới thẻ; nút "Học điểm này" về cuộc trò chuyện gần nhất ở
chế độ Học và gửi "Hãy dạy tôi …". Bảng dùng cùng dữ liệu với dàn ý, nên đổi qua lại không tải thêm gì.

**Bước tiếp theo.** Trang lộ trình hiện điểm kế tiếp, phần chứa nó và một câu lý do theo loại
bước. Học hết dàn ý thì báo đã nắm vững cả dàn ý.

**Học lại từ đầu.**

1. Người học bấm "Học lại từ đầu"; hộp thoại nói dàn ý và cuộc trò chuyện được giữ, tiến độ,
   câu trả lời, câu đang chờ và lịch ôn bị xóa.
2. Xác nhận: máy chủ khóa dòng lộ trình; đang có lượt trả lời thì từ chối và hộp thoại báo thử
   lại sau.
3. Không bận: đặt lại trạng thái, xóa các lần chấm, trả lộ trình mới; mọi điểm về chưa học, bước
   tiếp theo là điểm đầu tiên.

## 5. Quyết định thiết kế

**Chi tiết một điểm đọc riêng khi mở, không nằm trong tóm tắt dàn ý.** Tóm tắt dàn ý đi vào mọi
lượt của gia sư nên phải gọn; các lần làm của một điểm chỉ cần khi người học mở điểm đó.

**Một danh sách các lần làm, không tách riêng bằng chứng ghi nhớ.** Mọi lần chấm, kể cả tự giải
thích, nằm ở cùng một sổ chấm; hai danh sách sẽ lặp lại cùng các dòng.

**Lần làm đã hủy không hiện.** Câu hỏi bị gia sư hủy vì sai không tính vào nắm vững hay lịch ôn;
hiện nó cạnh các lần được tính sẽ làm người học hiểu sai vì sao mình ở mức đó.

**Thanh của điểm tự giải thích là đạt hoặc chưa.** Ngưỡng của các điểm này là phán đoán của gia
sư; vẽ độ chính xác của câu hỏi lên thanh sẽ thành thanh đầy cạnh một điểm chưa qua.

**Có câu giải thích khi đúng hết mà chưa qua ngưỡng.** Mức nắm vững cần đủ số lần trả lời gần
đây; không có câu này, người học đúng 2/2 mà thấy chưa nắm vững sẽ tưởng là lỗi.

**Lỗi đã mắc suy ra từ sổ chấm.** Một câu từng sai là một lỗi; câu đó được trả lời đúng lại thì
lỗi đã sửa. Không cần bảng lỗi riêng phải giữ khớp với sổ chấm.

**Lý do bước tiếp theo viết theo loại bước, ở giao diện.** Mỗi loại bước có một lý do cố định;
câu lý do phần lõi soạn cho gia sư chỉ có tiếng Anh, nên màn không dùng.

**Học lại từ đầu xóa luôn các lần chấm.** Mức nắm vững và lịch ôn được tính lại từ sổ chấm khi
sửa câu hỏi; giữ các lần chấm cũ thì lần sửa sau sẽ làm tiến độ cũ quay lại.

**Học lại từ đầu giữ mức ghi nhớ và cuộc trò chuyện.** Mức ghi nhớ là lựa chọn của người học,
không phải tiến độ; cuộc trò chuyện là lịch sử người học có thể muốn đọc lại.

**Không học lại từ đầu khi gia sư đang trả lời.** Lượt đó có thể đang chấm một câu; đặt lại giữa
chừng sẽ để lại một lần chấm của tiến độ cũ.

**Bảng không có đường API riêng.** Tóm tắt dàn ý đã có trạng thái, mức nắm vững và lần ôn tới
của từng điểm; bảng chỉ xếp lại các số đó theo cột.

**Học điểm này chỉ là lời nhờ, không đổi thứ tự học.** Gia sư vẫn theo bước tiếp theo: còn câu
đang chờ hay bài ôn đến hạn thì làm trước. Cho người học nhảy cóc qua thứ tự sẽ phá luật ôn trước
nội dung mới.

**Mở chi tiết ngay dưới điểm, không mở trang riêng.** Người học xem chi tiết trong khi vẫn thấy
vị trí của điểm trong dàn ý và các điểm xung quanh.

## 6. Kiểm thử

- Chi tiết điểm mới: chưa học, ngưỡng bằng câu hỏi 0,9, không có lần làm, lịch ôn, lỗi.
- Sau một câu sai rồi đúng và một câu bị hủy: chỉ hai lần làm được tính, kèm đề; đúng 1/2; một
  lỗi đã sửa với một lần làm lại; có lịch ôn với độ bền, khả năng nhớ, mức ghi nhớ.
- Điểm khái niệm tự giải thích đạt: ngưỡng tự giải thích, đã nắm vững, mức 1,0; lần làm là tự
  giải thích kèm nhận xét của gia sư; không có câu hỏi, không có lỗi.
- Điểm không có trong lộ trình: không có chi tiết.
- API: trả chi tiết điểm và phiên bản lộ trình; điểm hoặc lộ trình không có trả 404.
- Học lại từ đầu (lõi): dàn ý và mức ghi nhớ giữ nguyên; nắm vững, tự giải thích, lịch ôn, hoãn,
  câu đang chờ, các lần chấm bị xóa.
- Học lại từ đầu (lưu trữ): các dòng chấm bị xóa trong database; đang có lượt trả lời thì bị từ
  chối, xong lượt thì làm được.
- API học lại từ đầu: mọi điểm về chưa học, kế hoạch ôn trống; lộ trình không có trả 404.

## 7. Giới hạn

- Câu trả lời của phần tự giải thích là nhận xét của gia sư, không phải nguyên văn người học.
- Mỗi lúc chỉ mở một điểm; chọn xem Dàn ý hay Bảng không được nhớ khi tải lại trang.
- Lộ trình chưa có cuộc trò chuyện nào thì cuộc mở từ "Học điểm này" lấy tên theo bước tiếp
  theo của lộ trình, không theo điểm được nhờ.
- Thẻ câu hỏi đang mở trong một cuộc trò chuyện vẫn hiện sau khi học lại từ đầu; trả lời nó
  không còn được chấm, vì lộ trình không còn câu hỏi chờ.
