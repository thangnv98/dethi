# Bộ tự động hóa sưu tầm đề thi – Loigiaihay

```
Bước 1 (Claude, 8h30 mỗi ngày)         Bước 2 → 6 (n8n, từ 13h30)
Facebook ──► Google Sheet  ──────────► tải ảnh ─► Gemini phân loại + check trùng
            (link bài + link ảnh,                 ─► Gemini chép đề (OCR, LaTeX)
             trạng thái "Mới")                    ─► có đáp án? dùng đáp án gốc : Gemini giải theo mẫu LGH
                                                  ─► Gemini kiểm tra chéo, gắn cờ câu nghi ngờ
                                                  ─► Pandoc → Word (công thức Word thật) → PDF
                                                  ─► lưu Google Drive, ghi link + trạng thái "Chờ duyệt"
```

## Thành phần

| File | Dùng để |
|---|---|
| `Mau_Google_Sheet_de_thi.xlsx` | Mẫu sheet (tab Đề thi, Nguồn, Hướng dẫn trạng thái) |
| `Buoc1_prompt_Claude.md` | Prompt cho Claude thu thập bài trên Facebook |
| `render/` + `docker-compose.render.yml` | Dịch vụ chuyển Markdown → Word → PDF |
| `n8n/LGH_suu_tam_de_thi.json` | Workflow n8n, import vào là dùng |
| `n8n/code/*.js` | Mã của từng node Code (để tham khảo / sửa) |

Mỗi đề cho ra một thư mục trên Drive gồm:
- Đề có đáp án gốc: `..._De_va_DapAn.docx/.pdf` + `..._AnhGoc.pdf`
- Đề không có đáp án: `..._De.docx/.pdf` + `..._LoiGiai_ThamKhao.docx/.pdf` + `..._AnhGoc.pdf`

---

## Cài đặt (làm 1 lần)

### 1. Google Sheet và Drive
1. Tải `Mau_Google_Sheet_de_thi.xlsx` lên Google Drive → mở bằng Google Sheets → **Tệp > Lưu dưới dạng Google Trang tính**.
2. Điền danh sách nhóm/trang vào tab **Nguồn**.
3. Tạo một thư mục Drive chứa kết quả (ví dụ "Đề sưu tầm – kết quả"), chia sẻ cho nhóm biên tập.
4. Ghi lại: **ID sheet** (đoạn giữa `/d/` và `/edit` trong link) và **ID thư mục** (đoạn sau `/folders/`).

> Không đổi thứ tự cột A–T của tab "Đề thi": workflow đọc/ghi theo vị trí cột.

### 2. Dịch vụ dựng Word/PDF (trên server chạy n8n)
```bash
# chép cả thư mục này lên server, rồi:
docker compose -f docker-compose.render.yml up -d --build
curl http://127.0.0.1:8080/health      # trả về: ok
```
Địa chỉ điền vào `RENDER_URL` (node **Cấu hình**):
- n8n chạy **trực tiếp trên server** (không Docker): `http://127.0.0.1:8080/render`
- n8n chạy **bằng Docker**: mở 3 dòng `networks` trong `docker-compose.render.yml` (đổi `n8n_default` thành network của n8n – xem `docker network ls`), chạy lại lệnh trên, rồi dùng `http://lgh-render:8080/render`
- Hoặc thêm khối `lgh-render` vào chính file docker-compose của n8n → cũng dùng `http://lgh-render:8080/render`

Muốn file Word có header/logo LGH: mở `render/reference.docx` bằng Word, sửa header, font, lề (không xoá các style có sẵn), lưu lại rồi build lại.

### 3. n8n
1. **Tạo credentials** (Overview → Credentials → Create):
   - **Google Sheets OAuth2 API** và **Google Drive OAuth2 API** – đăng nhập bằng tài khoản Google có quyền sửa sheet và thư mục ở trên.
   - **Header Auth** đặt tên "Gemini API": *Name* = `x-goog-api-key`, *Value* = API key lấy ở https://aistudio.google.com/apikey
2. **Import workflow**: Workflows → Import from File → chọn `n8n/LGH_suu_tam_de_thi.json`.
3. **Gắn credential** vào các node HTTP (mở từng node, chọn credential ở ô "Credential"):
   - Google Sheets: *Đọc sheet, Đánh dấu đang xử lý, Ghi kết quả loại, Ghi kết quả*
   - Google Drive: *Tạo thư mục Drive, Tải lên Drive, Đặt tên + chuyển thư mục*
   - Gemini API (Header Auth): *Gemini phân loại, Gemini OCR, Gemini giải đề, Gemini kiểm tra*
4. Mở node **Cấu hình**, điền `SHEET_ID`, `OUTPUT_FOLDER_ID`, `RENDER_URL`, và **dán mẫu lời giải của LGH** vào `MAU_LOI_GIAI` (nên thêm 1–2 lời giải mẫu vào `VI_DU_LOI_GIAI`).
5. **Chạy thử**: thêm tay 1 dòng vào sheet (cột A–D + E = `Mới`), bấm *Test workflow*, xem kết quả từng node. Ổn thì bật **Active**.

### 4. Bước 1 – Claude thu thập
Xem `Buoc1_prompt_Claude.md`. Dùng một tài khoản Facebook chỉ để sưu tầm, đăng nhập sẵn trong trình duyệt tích hợp của app Claude.
Tạo tác vụ định kỳ của Claude chạy **8h30 mỗi ngày** với prompt đó.

## Lịch chạy hằng ngày
| Giờ | Việc |
|---|---|
| 8h30 → trước 13h00 | Claude quét các nhóm/trang, lấy mọi bài mới kể từ lần quét gần nhất (lần đầu: 3 tháng gần đây, tối đa 150 bài/buổi), ghi vào sheet với trạng thái `Mới` |
| 13h30 → 24h00 | n8n cứ 2 phút lấy 1 dòng `Mới` (dòng trên cùng trước) và xử lý, đến khi hết. Dòng chưa kịp xử lý sẽ được làm tiếp vào 13h30 hôm sau |
| Chiều/sáng hôm sau | Biên tập viên soát các dòng `Chờ duyệt` |

- n8n xử lý được khoảng **100–200 đề/buổi chiều** (mỗi đề 2–6 phút, các lần chạy có thể chồng nhau). Muốn đổi khung giờ, sửa node đầu tiên của workflow.
- **Link ảnh Facebook hết hạn sau vài ngày** (dễ gặp khi tồn đọng nhiều sau đợt quét lùi 3 tháng). Khi đó n8n tự đổi dòng sang `Lấy lại ảnh`; sáng hôm sau Claude mở lại bài, lấy link ảnh mới và trả dòng về `Mới`.

---

## Quy trình của biên tập viên
1. Lọc sheet theo **Trạng thái = Chờ duyệt** → mở **Thư mục kết quả**.
2. Đọc cột **Câu cần kiểm tra** và **Ghi chú AI** trước – đó là chỗ AI tự thấy nghi ngờ.
3. Mở file **Word**, đối chiếu với `_AnhGoc.pdf`: sửa chỗ chép sai, chèn hình vào các dòng `[HÌNH n: …]` (cắt từ ảnh gốc), xử lý các chỗ `[KHÔNG RÕ]` và `[CẦN KIỂM TRA]`.
4. Word → *Lưu dưới dạng PDF* (ghi đè file PDF cũ).
5. Đổi trạng thái thành **Đã duyệt**, điền **Người duyệt**.
- Dòng **Cần xem**: xem ảnh gốc, đổi thành `Mới - duyệt tay` (để n8n xử lý tiếp) hoặc `Loại – tự soạn`.
- Dòng **Lỗi …**: báo người quản trị n8n; sửa xong đổi lại `Mới`.

## Lưu ý vận hành
- **Chạy thử 10–20 đề thật** trước khi dùng rộng: đo tỷ lệ phân loại đúng, chất lượng chép công thức, độ đúng của lời giải. Có thể đổi model trong node Cấu hình (`MODEL_OCR`, `MODEL_GIAI_DE`) để so sánh.
- Check trùng dựa vào: cùng link bài, hoặc cùng (đơn vị + kỳ thi + môn + khối + năm học). Hai mã đề khác nhau của cùng một kỳ thi sẽ bị coi là trùng – nếu muốn giữ cả hai, đổi trạng thái dòng bị loại thành `Mới - duyệt tay`.
- Lời giải AI luôn phải được người có chuyên môn soát trước khi đăng; file lời giải đã ghi sẵn dòng "Lời giải tham khảo do Loigiaihay biên soạn".
- Model Gemini mặc định: `gemini-3.8-flash` (phân loại, OCR) và `gemini-4-argon` (giải đề, kiểm tra). Khi Google đổi tên model, chỉ cần sửa trong node Cấu hình.
