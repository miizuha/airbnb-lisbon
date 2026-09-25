# Notebooks — chỉ dùng để KHÁM PHÁ, không phải pipeline chính

> ⚠️ **Quy tắc quan trọng:** Mọi xử lý chính của dự án phải nằm trong `src/`
> và chạy được qua `python run_pipeline.py --config configs/bangkok.yaml`.
> Notebook **chỉ** dùng để xem nhanh dữ liệu, thử ý tưởng, vẽ thử hình...
> Không được dùng notebook để tính các con số nộp bài.

## Quy ước đặt tên

```
01-explore-listings.ipynb    # khám phá bảng listings
02-explore-calendar.ipynb    # khám phá bảng calendar
...
```

- Tiền tố số thứ tự + mô tả ngắn bằng tiếng Anh, chữ thường, gạch nối.
- Mỗi notebook mở đầu bằng một cell markdown: **mục đích**, **người thực hiện**, **ngày**.

## TODO

- [ ] Tạo notebook khám phá đầu tiên sau khi tải xong dữ liệu snapshot mới nhất.
- [ ] Xoá các notebook thử nghiệm không còn dùng trước khi nộp bài.
- [ ] Đảm bảo notebook đã chạy hết cell và output được lưu (trước khi commit).
