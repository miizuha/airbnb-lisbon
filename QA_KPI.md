# QA và KPI thị trường Airbnb tại Lisbon

Phân tích thị trường Airbnb tại Lisbon dùng toàn bộ dữ liệu có sẵn trong ba bảng gốc `listings`, `calendar` và `reviews` qua bốn snapshot từ 21/09/2025 đến 23/06/2026. Kết quả dưới đây dùng cấu hình và mã QA/KPI đã cập nhật trong workspace.

## 1. QA — Quy tắc, chuẩn hóa và tác động

### 1.1. Bộ luật QA và kết quả qua bốn snapshot

Cấu hình Lisbon bật **31 luật QA**. Nhật ký ghi **148 lượt** theo luật, bảng và snapshot, gồm **120 đạt, 26 vi phạm và 2 bỏ qua**. Cột `passed` của CSV ghi `True` cho cả hai lượt bỏ qua vì thiếu cột `calendar.price` tại 26/03/2026 và 23/06/2026. `file_readable` được ghi khi có lỗi đọc tệp. Lần chạy này đọc được cả 12 tệp.

Luật đạt hoặc được bỏ qua sẽ giữ dữ liệu ở bước kiểm tra đó. Cột «Xử lý khi vi phạm» ghi quyết định khi luật không đạt. Các ô theo ngày là số vi phạm của từng lượt. `0` là không phát hiện vi phạm, `—` là bỏ qua. Riêng luật độ phủ đếm số listing thiếu ngày và luật nội dung review đếm số nhận xét rỗng. Một dòng có thể vi phạm nhiều luật, nên số vi phạm giữa các luật có thể trùng nhau.

#### `listings`

| Luật | Tiêu chí | Xử lý khi vi phạm | 2025-09-21 | 2025-12-25 | 2026-03-26 | 2026-06-23 |
|---|---|---|---:|---:|---:|---:|
| `missing_columns` | Đủ cột bắt buộc của từng bảng. | **Loại cả bảng** khỏi KPI cần bảng đó. | 0 | 0 | 0 | 0 |
| `row_count` | Có dữ liệu, số dòng không giảm quá 30% so với snapshot trước. | **Giữ** dữ liệu hiện có và ghi cảnh báo. | 0 | 0 | 0 | 0 |
| `id_uniqueness` | ID không rỗng và xuất hiện tối đa một lần. | **Loại** ID rỗng và các dòng trùng sau lần xuất hiện đầu. | 0 | 0 | 0 | 0 |
| `price_range` | Giá hữu hạn, dương và ≤ 10 × P99 của giá dương hữu hạn cùng snapshot. | **Loại khỏi mẫu tính giá** dòng thiếu giá, giá không hợp lệ hoặc vượt ngưỡng. Giữ listing cho KPI không yêu cầu giá hợp lệ. Tập listing dùng để tính mùa vụ review cũng có điều kiện về giá. | **3.615** | **25.277** | **3.496** | **2.252** |
| `neighbourhood_not_blank` | Khu vực đã chuẩn hóa không rỗng. | **Loại dòng listings** vi phạm khỏi đầu vào KPI. | 0 | 0 | 0 | 0 |
| `room_type_valid` | Loại phòng thuộc một trong bốn nhãn cho phép. | **Loại dòng listings** vi phạm khỏi đầu vào KPI. | 0 | 0 | 0 | 0 |
| `minimum_nights_valid` | Số đêm tối thiểu là số nguyên ≥ 1. | **Loại dòng listings** vi phạm khỏi đầu vào KPI. | 0 | **9** | **18** | **1** |
| `maximum_nights_valid` | Số đêm tối đa là số nguyên ≥ 1. | **Loại dòng listings** vi phạm khỏi đầu vào KPI. | 0 | **9** | **18** | **1** |
| `nights_range_consistent` | Số đêm tối thiểu không vượt số đêm tối đa. | **Loại dòng listings** vi phạm khỏi đầu vào KPI. | **1** | 0 | 0 | **1** |
| `accommodates_valid` | Sức chứa là số nguyên ≥ 1. | **Loại dòng listings** vi phạm khỏi đầu vào KPI. | 0 | 0 | 0 | 0 |
| `bedrooms_nonnegative` | Số phòng ngủ ≥ 0 nếu có giá trị. | **Loại dòng** có giá trị sai. Giữ ô trống. | 0 | 0 | 0 | 0 |
| `beds_nonnegative` | Số giường ≥ 0 nếu có giá trị. | **Loại dòng** có giá trị sai. Giữ ô trống. | 0 | 0 | 0 | 0 |
| `latitude_valid` | Vĩ độ từ −90 đến 90. | **Loại dòng listings** vi phạm khỏi đầu vào KPI. | 0 | 0 | 0 | 0 |
| `longitude_valid` | Kinh độ từ −180 đến 180. | **Loại dòng listings** vi phạm khỏi đầu vào KPI. | 0 | 0 | 0 | 0 |
| `review_scores_rating_valid` | Điểm đánh giá từ 0 đến 100 nếu có giá trị. | **Loại dòng** có điểm sai. Giữ ô trống. | 0 | 0 | 0 | 0 |
| `number_of_reviews_valid` | Số review là số nguyên ≥ 0. | **Loại dòng listings** vi phạm khỏi đầu vào KPI. | 0 | 0 | 0 | 0 |
| `review_dates_consistent` | Ngày review đầu không sau ngày cuối nếu cả hai ngày đều phân tích được. | **Loại dòng listings** vi phạm khỏi đầu vào KPI. | 0 | 0 | 0 | 0 |

#### `calendar`

| Luật | Tiêu chí | Xử lý khi vi phạm | 2025-09-21 | 2025-12-25 | 2026-03-26 | 2026-06-23 |
|---|---|---|---:|---:|---:|---:|
| `missing_columns` | Đủ cột bắt buộc của từng bảng. | **Loại cả bảng** khỏi KPI cần bảng đó. | 0 | 0 | 0 | 0 |
| `row_count` | Có dữ liệu, số dòng không giảm quá 30% so với snapshot trước. | **Giữ** dữ liệu hiện có và ghi cảnh báo. | 0 | 0 | 0 | 0 |
| `calendar_listing_id_not_blank` | `listing_id` không rỗng. | **Loại dòng calendar** vi phạm khỏi đầu vào KPI. | 0 | 0 | 0 | 0 |
| `calendar_date_valid` | Ngày lịch không rỗng và chuyển được sang kiểu ngày. | **Loại dòng calendar** vi phạm khỏi đầu vào KPI. | 0 | 0 | 0 | 0 |
| `calendar_available_valid` | `available` thuộc `t`, `f`, `true`, `false` sau chuẩn hóa. | **Loại dòng calendar** vi phạm khỏi đầu vào KPI. | 0 | 0 | 0 | 0 |
| `calendar_price_valid` | Giá có giá trị phải chuyển được sang số và ≥ 0. | **Loại dòng** theo bộ lọc giá calendar. Bỏ qua luật nếu thiếu cột `price`.* | 0 | 0 | — | — |
| `calendar_nights_consistent` | Min/max nights là số ≥ 1 và min ≤ max. | **Loại dòng calendar** vi phạm khỏi đầu vào KPI. | **7** | **7** | **286** | **551** |
| `calendar_unique_listing_date` | Mỗi cặp listing–ngày xuất hiện tối đa một lần. | **Loại** các dòng lặp của cặp listing–ngày. Giữ dòng đầu. | 0 | 0 | 0 | 0 |
| `calendar_date_coverage` | Mỗi listing trong calendar có ≥ 365 ngày duy nhất. | **Loại toàn bộ dòng calendar** của listing có dưới 365 ngày duy nhất. | 0 | 0 | 0 | 0 |
| `listing_reference_exists` | `listing_id` có trong bảng listings của cùng snapshot. | **Loại dòng** có `listing_id` vắng mặt trong `listings` cùng snapshot. | 0 | 0 | 0 | **13.140** |

#### `reviews`

| Luật | Tiêu chí | Xử lý khi vi phạm | 2025-09-21 | 2025-12-25 | 2026-03-26 | 2026-06-23 |
|---|---|---|---:|---:|---:|---:|
| `missing_columns` | Đủ cột bắt buộc của từng bảng. | **Loại cả bảng** khỏi KPI cần bảng đó. | 0 | 0 | 0 | 0 |
| `row_count` | Có dữ liệu, số dòng không giảm quá 30% so với snapshot trước. | **Giữ** dữ liệu hiện có và ghi cảnh báo. | 0 | 0 | 0 | 0 |
| `id_uniqueness` | ID không rỗng và xuất hiện tối đa một lần. | **Loại** ID rỗng và các dòng trùng sau lần xuất hiện đầu. | 0 | 0 | 0 | 0 |
| `duplicate_reviews` | Review xuất hiện một lần theo ID hoặc bộ khóa nội dung. | **Loại** các dòng review trùng. Giữ lần xuất hiện đầu. | **2** | **2** | **2** | **4** |
| `review_listing_id_not_blank` | `listing_id` không rỗng. | **Loại dòng reviews** vi phạm khỏi đầu vào KPI. | 0 | 0 | 0 | 0 |
| `review_date_valid` | Ngày review không rỗng và chuyển được sang kiểu ngày. | **Loại dòng reviews** vi phạm khỏi đầu vào KPI. | 0 | 0 | 0 | 0 |
| `review_date_not_future` | Ngày review ≤ ngày snapshot. | **Loại dòng reviews** vi phạm khỏi đầu vào KPI. | **133** | **22** | **1.061** | **316** |
| `reviewer_id_not_blank` | `reviewer_id` không rỗng. | **Loại dòng reviews** vi phạm khỏi đầu vào KPI. | 0 | 0 | 0 | 0 |
| `review_comments_completeness` | Tỷ lệ nội dung review rỗng ≤ 10%. | **Giữ** cả dòng có `comments` rỗng nếu tỷ lệ rỗng ≤ 10%. Nếu vượt ngưỡng, **loại dòng** có `comments` rỗng. | 119 | 123 | 127 | 140 |
| `listing_reference_exists` | `listing_id` có trong bảng listings của cùng snapshot. | **Loại dòng** có `listing_id` vắng mặt trong `listings` cùng snapshot. | 0 | 0 | 0 | **195** |

Quyết định **giữ** ở một luật cho phép dòng tiếp tục qua các luật còn lại. Pipeline hợp các dòng bị đánh dấu và chỉ loại một lần khi một dòng vi phạm nhiều luật. Nếu `file_readable` phát hiện lỗi đọc, KPI phụ thuộc sẽ loại cả bảng. Pipeline áp dụng các quyết định trên dữ liệu đầu vào KPI và giữ nguyên tệp gốc.

*Với `calendar_price_valid`, bước kiểm tra chấp nhận ô trống. Khi một giá sai làm luật thất bại, bộ lọc hiện tại cũng loại các ô trống. Bốn snapshot Lisbon không kích hoạt bộ lọc này.*

### 1.2. Chuẩn hóa và điều kiện tính KPI

| Trường | Chuẩn hóa khi kiểm tra hoặc tính KPI | Xử lý dữ liệu thiếu hoặc sai |
|---|---|---|
| `id`, `listing_id`, `reviewer_id` | Đọc ID dưới dạng chuỗi để giữ chính xác ID dài. QA bỏ khoảng trắng ở hai đầu khi kiểm tra ID rỗng, ID trùng hoặc tham chiếu, tùy luật. | Loại dòng có khóa rỗng hoặc không có tham chiếu theo luật tương ứng. Với khóa trùng, giữ lần xuất hiện đầu. |
| `room_type`, `neighbourhood_cleansed` | QA bỏ khoảng trắng ở hai đầu để đối chiếu `room_type` với `Entire home/apt`, `Private room`, `Shared room`, `Hotel room`. KPI phân nhóm theo nhãn nguồn. `neighbourhood_cleansed` là trường khu vực đã chuẩn hóa do nguồn cung cấp. | Loại listing có loại phòng sai danh mục hoặc khu vực rỗng. |
| Giá niêm yết | Bỏ `$`, `€`, khoảng trắng và dấu phẩy phân cách hàng nghìn rồi chuyển sang số. Nhãn EUR/đêm theo cấu hình Lisbon. | Loại khỏi mẫu giá nếu thiếu, không chuyển được sang số, không hữu hạn, ≤ 0 hoặc vượt 10 × P99 trong snapshot. Khi thiếu toàn bộ giá, hiển thị `—`. |
| `date`, `first_review`, `last_review` | Chuyển sang kiểu ngày khi kiểm tra và tính KPI. Gom `reviews.date` theo `YYYY-MM` để đếm review. Tỷ số mùa vụ chỉ dùng tháng hoàn chỉnh. | Loại dòng calendar/review có ngày thiếu hoặc sai định dạng. Loại review có ngày sau snapshot. Khi kiểm tra thứ tự review đầu và cuối, so sánh các cặp ngày chuyển đổi được. |
| `available` | QA bỏ khoảng trắng và chuyển về chữ thường để kiểm tra tập giá trị hợp lệ. Phép tính occupancy dùng `f` hoặc `False` làm dấu hiệu đêm không sẵn sàng. | Loại dòng calendar có cờ rỗng hoặc sai tập giá trị khi luật thất bại. Sau QA, occupancy chỉ tính listing có đủ 90 ngày quan sát trong cửa sổ. |
| `minimum_nights`, `maximum_nights` | Chuyển sang số rồi kiểm tra miền giá trị và thứ tự min/max. KPI tỷ lệ ở 1–2 đêm chỉ dùng `minimum_nights` nguyên từ 1 đến 365. | Loại dòng vi phạm luật min/max. Với KPI ở ngắn, bỏ giá trị ngoài khoảng 1–365 khỏi mẫu số. |
| `host_id`, `estimated_revenue_l365d` | Phân nhóm host theo số listing mỗi snapshot. Chuyển doanh thu ước tính sang số và giữ đơn vị gốc của trường. | KPI theo quy mô host chỉ dùng listing có `host_id`. Khi tính trung vị doanh thu, bỏ giá trị thiếu hoặc không chuyển được sang số và giữ giá trị 0. |

### 1.3. Tác động của QA lên KPI

| Snapshot | Listing đầu vào → sau QA phi giá | Giá thiếu | Giá vượt ngưỡng | Mẫu giá trước → sau QA | Trung vị trước → sau (EUR/đêm) | Trung bình trước → sau (EUR/đêm) |
|---|---:|---:|---:|---:|---:|---:|
| 2025-09-21 | 25.449 → 25.448 | 3.579 | 36 | 21.870 → 21.834 | 110,00 → 110,00 | 248,12 → 180,12 |
| 2025-12-25 | 25.277 → 25.268 | 25.277 | 0 | 0 → 0 | — | — |
| 2026-03-26 | 24.950 → 24.932 | 3.484 | 12 | 21.466 → 21.437 | 131,33 → 131,33 | 186,75 → 180,27 |
| 2026-06-23 | 24.876 → 24.874 | 2.240 | 12 | 22.636 → 22.623 | 136,00 → 135,80 | 189,79 → 183,63 |

Mẫu giá trước QA gồm giá dương hữu hạn. Mẫu sau QA áp dụng cả luật giá và các luật khác của `listings`. Tệp gốc được giữ nguyên, không điền thay giá thiếu. Tại 21/09/2025, giá trung bình giảm 68,00 EUR/đêm sau lọc, còn trung vị giữ ở 110,00 EUR/đêm. Toàn bộ giá niêm yết bị thiếu tại 25/12/2025 nên KPI giá để trống.

Tại 23/06/2026, QA phát hiện 13.140 dòng calendar từ 36 ID không có trong `listings`, 551 dòng calendar có min/max nights vi phạm và 195 review có ID tham chiếu thiếu. Sau lọc, mẫu occupancy 90 ngày giảm từ **24.912** xuống **24.848 listing** và tỷ lệ đêm không sẵn sàng thay đổi từ **49,98%** lên **50,03%**.

## 2. KPI — Định nghĩa, công thức và kết quả

### 2.1. Định nghĩa

| KPI | Công thức và phạm vi | Đơn vị |
|---|---|---|
| Giá niêm yết trung vị | P50 của `listings.price` sau QA theo snapshot. Mẫu gồm các listing có giá hợp lệ. | EUR/đêm |
| Giá niêm yết trung bình | Tổng giá niêm yết sau QA ÷ số listing có giá hợp lệ. | EUR/đêm |
| Nguồn cung quan sát | Số `id` listing duy nhất sau các luật QA áp dụng cho `listings`, ngoại trừ luật giá. | Listing |
| Occupancy proxy | Tổng số đêm `available = f` ÷ (90 × số listing có đủ 90 ngày quan sát). Cửa sổ bắt đầu từ ngày sớm nhất của từng listing. Mỗi cặp listing–ngày được tính một lần. | % đêm |
| Tỷ lệ cho phép ở 1–2 đêm | Số listing có `minimum_nights` bằng 1 hoặc 2 ÷ số listing có `minimum_nights` là số nguyên từ 1 đến 365. | % listing |
| Tập trung theo quy mô host | Với từng nhóm `1`, `2–4`, `5+`, tính số host nhóm ÷ tổng số host và số listing nhóm ÷ tổng số listing có `host_id`. Quy mô host tính theo snapshot. | Số host, số listing và % tương ứng |
| Cơ cấu loại hình | Số listing thuộc từng `room_type` ÷ số listing có `room_type`. | % listing |
| Số review theo tháng | Đếm review sau QA theo tháng từ `reviews.date` trong từng snapshot. | Review |
| Tỷ số mùa vụ review | Số review tháng 4–5 ÷ số review tháng 1–2 cùng năm. Tính trên review sau QA từ snapshot Lisbon 23/06/2026, cho nhóm listing có giá hợp lệ ở cả ba mốc có giá và có review trước 01/01/2024. | Lần |
| Doanh thu ước tính theo loại hình | Trung vị `estimated_revenue_l365d` trong từng `room_type`, bỏ giá trị thiếu hoặc không chuyển được thành số, giữ giá trị 0. | Đơn vị tiền tệ gốc/listing/365 ngày |

### 2.2. Bảng tổng hợp theo snapshot

Giá trị trong ngoặc ở cột lịch là số listing có đủ 90 ngày. Tỷ lệ ở ngắn đi kèm tử số và mẫu số để phân biệt mức tối thiểu niêm yết với tỷ lệ đêm trên lịch.

| Snapshot | Nguồn cung | Giá trung vị (EUR/đêm) | Đêm không sẵn sàng (n lịch) | Tỷ lệ ở 1–2 đêm (n/N) | Entire home/apt | Listing thuộc host 5+ |
| ---|---:|---:|---:|---:|---:|---:|
| 2025-09-21 | 25.448 | 110,00 | 48,06% (25.447) | 59,02% (15.018/25.444) | 73,97% | 51,58% |
| 2025-12-25 | 25.268 | — | 39,26% (25.275) | 65,35% (16.509/25.264) | 74,30% | 48,42% |
| 2026-03-26 | 24.932 | 131,33 | 52,13% (24.922) | 70,03% (17.457/24.928) | 73,99% | 51,42% |
| 2026-06-23 | 24.874 | 135,80 | 50,03% (24.848) | 71,26% (17.725/24.873) | 74,14% | 52,16% |

Từ 21/09/2025 đến 23/06/2026, nguồn cung quan sát giảm **2,26%**, từ 25.448 xuống 24.874 listing. Giá niêm yết trung vị ở hai đầu kỳ tăng từ **110,00** lên **135,80 EUR/đêm**. Mốc 25/12/2025 thiếu giá nên chưa thể mô tả diễn biến qua đủ bốn mốc. Tỷ lệ listing cho phép ở 1–2 đêm tăng từ **59,02%** lên **71,26%**, tương đương **12,24 điểm phần trăm**. Cờ lịch `available = f` có thể phản ánh cả ngày khách đã đặt và ngày chủ nhà chặn, vì vậy số liệu lịch chỉ đo mức không sẵn sàng.

### 2.3. KPI theo quy mô host, loại hình và mùa vụ

| Quy mô host, 23/06/2026 | số host (%) | số listing (%) |
| --- | ---: | ---: |
| 1 | 6.270 (65,87%) | 6.270 (25,21%) |
| 2–4 | 2.187 (22,98%) | 5.630 (22,63%) |
| 5+ | 1.062 (11,16%) | 12.974 (52,16%) |


| Loại hình, 23/06/2026 | Tỷ trọng (% listing) | doanh thu trung vị (n có số) |
| --- | ---: | ---: |
| Entire home/apt | 74,14% | 10.198,50 (16.880) |
| Private room | 24,65% | 1.062,00 (5.464) |
| Shared room | 0,59% | 360,00 (141) |
| Hotel room | 0,62% | 0,00 (150) |

Doanh thu là ước tính từ trường do nguồn cung cấp. Ở mốc 23/06/2026, **22.635/24.874** listing có giá trị số, trong đó **4.908** bằng 0. Toàn bộ giá trị doanh thu ước tính bị thiếu ở mốc 25/12/2025.

| Năm | Lisbon, review tháng 1–2 | Lisbon, review tháng 4–5 | Tỷ số tháng 4–5 / tháng 1–2 |
|---|---:|---:|---:|
| 2024 | 26.514 | 48.678 | 1,84× |
| 2025 | 24.259 | 44.919 | 1,85× |
| 2026 | 20.460 | 41.781 | 2,04× |

Tập mùa vụ gồm **10.945 listing Lisbon** thỏa điều kiện theo dõi xuyên các mốc có giá. Tỷ số phản ánh hành vi đăng review của tập này.

### Nguồn đối chiếu

- Quy tắc, cấu hình và công thức trong repo. [QA](src/qa.py) · [KPI](src/kpi.py) · [Cấu hình Lisbon](configs/lisbon.yaml)
- Kết quả pipeline Lisbon. [Nhật ký QA](reports/qa_report.csv) · [Bảng trước/sau QA](reports/qa_kpi_comparison.csv) · [CSV KPI Lisbon](data/processed/kpi_lisbon.csv)
- Đầu vào kiểm tra lại. [Snapshot gốc Lisbon](data/raw/lisbon)
