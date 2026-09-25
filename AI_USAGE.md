# Báo cáo sử dụng AI (AI Usage Report)

> **BẮT BUỘC** theo quy định của môn học **Lập trình xử lý dữ liệu** (UET, 2627-1).
>
> Nhóm phải ghi lại **minh bạch** mọi việc sử dụng công cụ AI trong dự án:
> công cụ nào, dùng để làm gì, prompt quan trọng, lỗi mà AI gây ra
> và cách nhóm kiểm chứng kết quả. File này được nộp cùng dự án và sẽ
> được xem xét khi chấm điểm.

---

## 1. Các công cụ AI đã sử dụng

| # | Công cụ | Phiên bản / Model | Mục đích sử dụng | Ai dùng (slot thành viên) | Ngày |
|---|---------|-------------------|------------------|---------------------------|------|
| 1 | _ví dụ: ChatGPT_ | _gpt-4o_ | _Giải thích cách dùng groupby trong pandas_ | _Member 3_ | _YYYY-MM-DD_ |
| 2 |  |  |  |  |  |
| 3 |  |  |  |  |  |
| 4 |  |  |  |  |  |
| 5 |  |  |  |  |  |

<!-- TODO (cả nhóm): Điền đầy đủ bảng trên trong suốt quá trình làm dự án.
     Mỗi lần dùng AI cho việc gì đó quan trọng (viết code, giải thích, gỡ lỗi,
     dịch, tóm tắt tài liệu) thì thêm 1 dòng mới. Ghi trung thực. -->

---

## 2. Các prompt quan trọng đã dùng

<!-- Ghi lại 5–10 prompt quan trọng nhất (có tác động lớn đến kết quả dự án).
     Với mỗi prompt: (a) prompt gốc, (b) dùng cho việc gì, (c) kết quả AI trả về
     có dùng được không, nhóm đã phải sửa gì. -->

### Prompt 1 — _<tên ngắn gọn: ví dụ "Viết hàm parse giá"_

- **Người dùng:** _<slot thành viên>_
- **Prompt gốc:**

  ```
  <dán prompt gốc vào đây>
  ```

- **Dùng cho:** _<module/file cụ thể>_
- **Kết quả & điều chỉnh:** _<AI trả về thế nào, nhóm sửa/kiểm tra gì trước khi dùng>_

### Prompt 2 — _<tên ngắn gọn>_

- **Người dùng:**
- **Prompt gốc:**

  ```
  
  ```

- **Dùng cho:**
- **Kết quả & điều chỉnh:**

### Prompt 3 — _<tên ngắn gọn>_

- **Người dùng:**
- **Prompt gốc:**

  ```

  ```

- **Dùng cho:**
- **Kết quả & điều chỉnh:**

### Prompt 4 — _<tên ngắn gọn>_

- **Người dùng:**
- **Prompt gốc:**

  ```

  ```

- **Dùng cho:**
- **Kết quả & điều chỉnh:**

### Prompt 5 — _<tên ngắn gọn>_

- **Người dùng:**
- **Prompt gốc:**

  ```

  ```

- **Dùng cho:**
- **Kết quả & điều chỉnh:**

<!-- TODO: Thêm các prompt 6–10 nếu cần (tối đa ghi lại ~10 prompt quan trọng nhất). -->

---

## 3. Các lỗi thực tế mà AI gây ra (bắt buộc trung thực)

<!-- Ghi lại ít nhất một số trường hợp AI trả về SAI và nhóm phát hiện ra.
    Đây là phần quan trọng nhất để chứng minh nhóm không "tin mù quáng" vào AI.
    Ví dụ: AI dùng cột `neighbourhood` thay vì `neighbourhood_cleansed`;
    AI đọc id kiểu float làm tròn 18–19 chữ số; AI tự bịa hàm geopandas không tồn tại... -->

### Lỗi 1

- **Người dùng / module:** _<slot thành viên / file>_
- **Việc nhờ AI:** _<mô tả ngắn>_
- **AI trả về sai như thế nào:** _<mô tả lỗi cụ thể>_
- **Nhóm phát hiện bằng cách nào:** _<kiểm tra kết quả, đọc tài liệu, chạy thử...>_
- **Cách sửa:** _<đã xử lý thế nào>_

### Lỗi 2

- **Người dùng / module:**
- **Việc nhờ AI:**
- **AI trả về sai như thế nào:**
- **Nhóm phát hiện bằng cách nào:**
- **Cách sửa:**

<!-- TODO: Tiếp tục thêm các lỗi khác khi gặp phải. Nếu nhóm chưa gặp lỗi nào
     thì ghi rõ "chưa gặp" — KHÔNG được bịa lỗi giả. -->

---

## 4. Phương pháp kiểm chứng kết quả AI

<!-- Liệt kê các cách nhóm dùng để đảm bảo code/ kết quả từ AI là đúng.
     Ví dụ: chạy pipeline 2 lần so sánh số; kiểm tra vài dòng dữ liệu thủ công;
    đối chiếu với tài liệu thư viện; so sánh KPI với con số công bố của Inside Airbnb... -->

- **Cách 1:** _<mô tả>_
- **Cách 2:** _<mô tả>_
- **Cách 3:** _<mô tả>_

<!-- TODO: Điền các cách kiểm chứng cụ thể của nhóm. -->

---

## 5. Cam kết

Chúng tôi cam kết nội dung file này là **trung thực và đầy đủ**. Chúng tôi hiểu rằng
khai báo sai việc sử dụng AI có thể bị xem là vi phạm quy định học thuật của trường.
