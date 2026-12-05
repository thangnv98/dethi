# 📋 QUY TRÌNH CHUẨN TỰ ĐỘNG HÓA SƯU TẦM & XỬ LÝ ĐỀ THI (LGH)

## Tổng quan kiến trúc (3 cụm vận hành)

```text
[1. MÁY CHẠY CRAWL (Local/VPS)] ──► [2. GOOGLE SHEET + DRIVE] ◄──► [3. SERVER N8N + DOCKER RENDER]
   (Python + Playwright)               (Kho lưu trữ trung tâm)        (n8n + Gemini + Pandoc + LO)
```

---

## GIAI ĐOẠN 1: Thu thập dữ liệu Facebook (Chạy định kỳ 1–2 lần/ngày)

*Thực hiện trên 1 máy riêng đã đăng nhập sẵn tài khoản Facebook phụ (dùng **Python + Playwright** hoặc trình duyệt có profile cố định để chạy nhanh, không tốn quota chat).*

1. **Xử lý tồn đọng ảnh hết hạn (nếu có):**
   * Quét tab `Đề thi` tìm các dòng có `Trạng thái (E) = Lấy lại ảnh`.
   * Mở lại `Link bài gốc (C)` → lấy lại link ảnh mới → cập nhật cột `D` → đổi `E = Mới`. (Nếu bài đã bị xóa thì đổi `E = Loại – bài đã xoá`).
2. **Đọc danh sách nguồn từ tab `Nguồn`:**
   * Lấy link Group/Page và mốc thời gian `Lần quét gần nhất` (lần đầu lấy lùi 3 tháng).
   * Vào Group với `?sorting_setting=CHRONOLOGICAL` (bài mới nhất lên đầu).
3. **Lọc sơ bộ & Chống trùng thô ngay lúc Crawl:**
   * Chỉ lấy bài có ảnh đề thi (bỏ qua bài chỉ có chữ, link tải ngoài, spam).
   * Tách **Post ID** từ link bài viết → kiểm tra nếu `Link bài gốc (C)` đã có trong Sheet thì **bỏ qua**.
   * Mở lấy toàn bộ link ảnh chất lượng cao theo đúng thứ tự.
   * **Tối ưu chống chết link FB:** Nên tải ảnh về Google Drive ngay (hoặc gửi thẳng về API lưu trữ) rồi mới ghi vào Sheet; nếu vẫn ghi link `scontent...` thì cần đảm bảo n8n chạy xử lý trong ngày.
   * Lấy thêm **Caption bài viết** (để bước AI đọc chính xác tên trường/kỳ thi hơn).
4. **Ghi vào Google Sheet (Tab `Đề thi`):**
   * `A` (Ngày thu thập), `B` (Nhóm/Trang), `C` (Link bài gốc), `D` (Link ảnh, phân cách bằng `\n` hoặc dấu cách), `E` = **`Mới`**.
   * Cập nhật lại mốc thời gian quét xong vào tab `Nguồn`.

---

## GIAI ĐOẠN 2: n8n Phân loại, Trích xuất & Check trùng (Chạy mỗi 2–5 phút)

*Chạy trên Server n8n, mỗi lượt lấy **1 dòng** có `Trạng thái = Mới` (hoặc `Mới - duyệt tay`) trên cùng.*

1. **Khóa dòng & Tải ảnh:**
   * Đánh dấu ngay `Trạng thái (E) = Đang xử lý`, ghi `Cập nhật lúc (R)`. *(Nếu dòng nào treo > 30 phút tự động chuyển `Lỗi – quá thời gian`)*.
   * Tải toàn bộ ảnh từ cột `D` → **chuẩn hóa chiều xoay ảnh (EXIF)** ngay khi tải.
   * Nếu **0 ảnh tải được** → Ghi `E = Lấy lại ảnh`, dừng luồng (chờ Giai đoạn 1 hôm sau lấy lại).
2. **AI Tầng 1 – Phân loại & Trích xuất thông tin (Dùng model nhanh: Gemini Flash):**
   * Gửi **Caption (nếu có) + 2–3 ảnh đầu + ảnh cuối** cho Gemini trả về **JSON chuẩn**:
     * `don_vi`, `ky_thi`, `mon`, `khoi`, `nam_hoc`, `ma_de`
     * `phan_loai`: `CHINH_THONG` / `TU_SOAN` / `NGHI_NGO`
     * `ly_do` (1–2 câu giải thích)
   * **Rẽ nhánh:**
     * Nếu `TU_SOAN` → Ghi các cột `F..L`, đặt `E = Loại – tự soạn` → **Dừng**.
     * Nếu `NGHI_NGO` → Ghi các cột `F..L`, đặt `E = Cần xem` → **Dừng** (chờ BTV kiểm tra tay; nếu BTV muốn làm vẫn đổi thành `Mới - duyệt tay`).
     * Nếu `CHINH_THONG` (hoặc `Mới - duyệt tay`) → Đi tiếp bước Check trùng.
3. **Check trùng 2 lớp (Không tốn token AI):**
   * **Lớp 1:** Trùng `Link bài gốc (C)` với dòng đã xử lý/chờ duyệt/đã duyệt → `E = Loại – trùng`, ghi số dòng vào `Trùng với (N)` → **Dừng**.
   * **Lớp 2:** Chuẩn hóa key `chuan_hoa(don_vi) | ky_thi | mon | khoi | nam_hoc` (bỏ chữ "trường", "ubnd", bỏ dấu câu/khoảng trắng thừa để tránh lệch cách viết). Nếu trùng dòng đang có → `E = Loại – trùng`, ghi `Trùng với (N)` → **Dừng**.

---

## GIAI ĐOẠN 3: n8n + Docker Render Tạo nội dung (PDF + Word LGH)

*Áp dụng cho các đề đạt chuẩn đi tiếp.*

1. **AI OCR + Xác định tọa độ hình vẽ (Gemini Flash/Pro Vision):**
   * Gửi toàn bộ ảnh đề (đã xoay đúng chiều EXIF) cho Gemini:
     * Chép nguyên văn sang **Markdown + LaTeX** (`$...$`, `$$...$$`).
     * Chỗ có hình vẽ/đồ thị: Chèn thẻ `[HÌNH n]` **kèm mảng tọa độ `box_2d: [ymin, xmin, ymax, xmax]` (hệ 0–1000) và `anh_so`** để dịch vụ Python cắt hình.
     * Chỗ mờ không đọc được: ghi `[KHÔNG RÕ]`.
     * Tự động nhận diện `co_dap_an` (`true/false`): nếu có phần đáp án/hướng dẫn chấm ở cuối → tách riêng `dap_an_markdown`.
2. **Xử lý Lời giải (Rẽ 2 nhánh):**
   * **Nhánh A (`Có đáp án gốc = Có`):** Dùng luôn `dap_an_markdown` đã OCR từ ảnh gốc.
   * **Nhánh B (`Có đáp án gốc = Không`):** Gọi **AI Giải đề (Gemini Pro)** kèm toàn bộ ảnh gốc + `de_markdown` + **`MAU_LOI_GIAI` & `VI_DU_LOI_GIAI` của LGH** → xuất lời giải chi tiết từng câu, gắn cờ `**[CẦN KIỂM TRA]:**` nếu câu nào nghi ngờ sai đề/mờ hình.
3. **AI Kiểm tra chéo (Quality Check):**
   * Đối chiếu nhanh đề OCR & lời giải để tổng hợp:
     * Cột `Câu cần kiểm tra (P)`: Liệt kê các câu bị `[KHÔNG RÕ]`, câu có hình vẽ phức tạp, câu AI chưa chắc chắn.
     * Cột `Ghi chú AI (Q)`: Lưu ý ngắn gọn cho BTV (thiếu trang, ảnh mờ, số câu nhảy cóc...).
4. **Dịch vụ Docker Render (`Python + Pillow + Pandoc + LibreOffice`):**
   * **Cắt hình:** Pillow cắt các `[HÌNH n]` theo tọa độ từ Gemini (nới padding +2–3% để không mất nhãn `A, B, C`), lưu PNG tạm và nhúng trực tiếp vào Markdown.
   * **Dựng file Word (`.docx`):** Pandoc chuyển Markdown + LaTeX + ảnh đã cắt dựa trên file mẫu **`reference.docx`** (chứa header/footer/font/style của LGH) → **Công thức ra Equation Word thật sửa được**.
   * **Xuất PDF:** LibreOffice (`--headless`) chuyển `.docx` → `.pdf` (có khóa `SOFFICE_LOCK` chạy tuần tự tránh lỗi).
   * **Đóng gói ảnh gốc:** Pillow gom toàn bộ ảnh gốc thành 1 file `..._AnhGoc.pdf`.
   * Bộ file xuất ra theo từng trường hợp:
     * *Có đáp án gốc:* `..._De_va_DapAn.docx`, `..._De_va_DapAn.pdf`, `..._AnhGoc.pdf`.
     * *Không có đáp án gốc:* `..._De.docx`, `..._De.pdf`, `..._LoiGiai_ThamKhao.docx`, `..._LoiGiai_ThamKhao.pdf`, `..._AnhGoc.pdf`.
5. **Lưu Google Drive & Cập nhật Sheet:**
   * Tạo thư mục trên Google Drive (`<Mon>_Lop<Khoi>_<DonVi>_<KyThi>_<NamHoc> (dòng X)`), upload toàn bộ file vào đó.
   * Cập nhật Google Sheet các cột `E..R`: `Trạng thái = Chờ duyệt`, link thư mục vào `Thư mục kết quả (O)`, `Câu cần kiểm tra (P)`, `Ghi chú AI (Q)`, `Cập nhật lúc (R)`.

---

## GIAI ĐOẠN 4: Biên tập viên (BTV) duyệt & xuất bản

1. Lọc Google Sheet theo `Trạng thái (E) = Chờ duyệt`.
2. Đọc nhanh cột `Câu cần kiểm tra (P)` và `Ghi chú AI (Q)` để biết chỗ cần soi kỹ.
3. Mở `Thư mục kết quả (O)` trên Drive: đối chiếu file Word với `_AnhGoc.pdf`, chỉnh sửa chỗ `[KHÔNG RÕ]` hoặc tinh chỉnh lại hình cắt nếu cần.
4. Xuất lại PDF nếu có sửa Word, rồi cập nhật Sheet: `Trạng thái = Đã duyệt`, điền `Người duyệt (S)` và `Ghi chú BTV (T)`.
