# Quy ước nhãn và phạm vi đánh giá

Đối chiếu ngày 2026-11-15, sau khi khôi phục ID và chạy lại baseline/evaluate.

## ID và nhãn

- `hand_labels.csv` có 100 ID nguyên vẹn, duy nhất và khớp chính xác với nội dung
  trong `reviews_C07_G13_LLM_2500.csv`. Đã sửa 63 ID bị lưu dạng khoa học; nhãn,
  nội dung và thứ tự bản ghi giữ nguyên. Nhật ký: `hand_label_id_repairs.csv`.
- Bộ nhãn chung trong `src/sentiment.py`: `pos` (tích cực), `mixed` (vừa khen
  vừa chê), `neg` (tiêu cực). `positive`/`negative` chỉ là tên đầy đủ tương ứng.
  `neutral` không phải tên khác của `mixed`; evaluator từ chối nhãn này.
- LLM dùng cùng bộ nhãn trong schema và prompt, phiên bản
  `airbnb-review-analysis-v3-labels`.
- Baseline dùng VADER với từ điển Airbnb. Gán `mixed` khi cả tỷ trọng `pos` và
  `neg` của VADER đạt 0,05. Nếu không thuộc trường hợp mixed, dùng dấu compound
  khi trị tuyệt đối đạt 0,05; trường hợp còn lại để trống (abstain).
  Đây là quy tắc xấp xỉ dựa trên từ điển, không bảo đảm hiểu đúng ngữ nghĩa hoặc
  mọi ngôn ngữ. Ngưỡng không được tối ưu trên 100 nhãn dùng để đánh giá.
- Các nhãn tay được giữ nguyên; lần sửa này không tái gán nhãn. Nhóm nên rà soát
  các review có cả lời khen/chê nhưng đang được gán pos hoặc neg để bảo đảm
  cách gán tay cũng tuân thủ định nghĩa mixed đã thống nhất.
- Abstain không phải lớp sentiment thứ tư. Review đã có kết quả nhưng abstain
  vẫn nằm trong mẫu chấm, được tính sai và làm giảm recall của lớp thật.
- Evaluator báo lỗi nếu ID không phải chuỗi chữ số hoặc bị trùng; không âm thầm
  bỏ nhãn lạ để làm giảm mẫu chấm.

## Vì sao LLM chưa được đánh giá đủ?

File đầu vào có 2.500 review: 1.000 `official_1000` và 1.500 `supplement_1500`.
Cả 100 review gán tay đều thuộc `official_1000`.

Trước khi điều chỉnh, `llm.run` lấy ngẫu nhiên 1.000 review từ toàn bộ 2.500,
seed 42; `max_reviews: 1000` không có nghĩa là chọn 1.000 review official.
Theo yêu cầu tiếp theo của người dùng, `configs/lisbon.yaml` đã đổi thành
`max_reviews: 2500`: toàn bộ 2.500 review được chọn, gồm đủ 100 nhãn tay.

| Giai đoạn | Tổng review | Review có nhãn tay khớp ID |
| --- | ---: | ---: |
| File đầu vào đầy đủ | 2.500 | 100 |
| Mẫu theo cấu hình cũ: 400 official + 600 supplement | 1.000 | 39 |
| Cùng mẫu cũ trên, trước khi sửa ID | 1.000 | 14 |
| Tập dự kiến gửi LLM theo cấu hình mới | 2.500 | 100 |
| Kết quả đang lưu trong cache cũ | 22 | 1 |
| Cache khớp model/prompt đang cấu hình | 0 | 0 |

39 là số review gán tay nằm trong mẫu cũ, không phải số review đã được LLM
phân tích. Cache hiện tại chỉ chứa 22 kết quả từ model `gemini-3.5-flash` và
prompt `airbnb-review-analysis-v1`, trong khi cấu hình là
`gemini-3.5-flash-lite` và prompt hiện tại là `airbnb-review-analysis-v3-labels`.
Evaluator bỏ qua các kết quả khác model/prompt và ghi cảnh báo.

Sửa ID giải quyết lỗi ghép dữ liệu; tăng giới hạn lên 2.500 giải quyết việc mẫu
đầu vào thiếu review gán tay. Đã kiểm tra toàn bộ 2.500 dòng có ID duy nhất và
ID/comments không rỗng, nên không review nào bị loại bởi bước làm sạch của LLM.
Để chấm đủ 100 nhãn tay vẫn cần chạy LLM thành công và có cache tương thích
cho cả 100 review đó. Báo cáo hiện chưa có dòng LLM hợp lệ; không thể kết luận
LLM tốt hơn hay kém hơn baseline.

Lần sửa cấu hình này không gọi Gemini API. Cache và kết quả đánh giá chưa đổi.

## Kết quả baseline đã cập nhật

Đã chạy lại trên 2.500 review bằng quy tắc nhãn mới. Phân bố đầu ra:
1.746 pos, 183 mixed, 155 neg và 416 abstain. Khi ghép riêng bộ 100 nhãn tay:

| Nhãn tay \\ Dự đoán | pos | mixed | neg | abstain |
| --- | ---: | ---: | ---: | ---: |
| pos | 84 | 5 | 0 | 0 |
| mixed | 7 | 3 | 0 | 0 |
| neg | 0 | 1 | 0 | 0 |

Accuracy = 0,87; precision macro = 0,418803; recall macro = 0,414607;
F1 macro = 0,416374. Mẫu chấm có đủ 100 review, không có abstain, coverage = 1.
Bộ nhãn vẫn lệch lớp (89 pos, 10 mixed, 1 neg); các chỉ số này chưa đủ để
kết luận chắc về chất lượng lớp tiêu cực. Không so trực tiếp với báo cáo 37
review trước đây vì cả phạm vi chấm và quy tắc baseline đã thay đổi.

`evaluation_report.csv` bổ sung `n_hand_labels`, `n_evaluated` (số review ghép
được, gồm abstain), `n_predicted`, `n_abstained` và `coverage` = số dự đoán có
nhãn / tổng nhãn tay. Accuracy và macro metrics tính trên `n_evaluated`.
Khi so sánh hai phương pháp, cần dùng cùng một tập ID; không so trực tiếp một
phương pháp được chấm trên 100 review với phương pháp chỉ có kết quả cho 39.

Kiểm tra bằng: `python -m unittest discover -s tests -v`.
