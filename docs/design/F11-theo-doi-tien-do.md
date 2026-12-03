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
   │  mở chi tiết điểm ngay dưới điểm đó
   │  REST /api/v1/learning-paths/{id}/points/{điểm}
   ▼
Backend (FastAPI)
   ├─ Router lộ trình: trả chi tiết một điểm
   └─ Phần lõi lộ trình (không gọi mô hình, không lưu trữ)
         └─ Chi tiết một điểm: ngưỡng, các lần làm, lỗi đã mắc, lịch ôn tại lúc đọc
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
| Kế hoạch ôn | Tên điểm mở chi tiết điểm đó trong dàn ý và cuộn tới |

## 3. Dữ liệu

Không đổi cấu trúc bảng. Chi tiết một điểm được dựng mỗi lần đọc từ `learning_paths.state` (mức
nắm vững, trạng thái nhớ, hoãn) và các dòng `assessments` của điểm đó.

| Đường | Trả |
|---|---|
| `GET /api/v1/learning-paths/{id}/points/{điểm}` | `revision` và `point`; lộ trình hoặc điểm không có thì 404 |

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
4. Bấm lại điểm đó thì đóng; bấm điểm khác thì mở điểm khác. Lộ trình đổi (sau một lượt, sau khi
   đổi mức ghi nhớ) thì khung tải lại.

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

## 7. Giới hạn

- Câu trả lời của phần tự giải thích là nhận xét của gia sư, không phải nguyên văn người học.
- Mỗi lúc chỉ mở một điểm.
