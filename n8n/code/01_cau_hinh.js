// ================== CẤU HÌNH – SỬA CÁC GIÁ TRỊ DƯỚI ĐÂY ==================
return [{
  json: {
    // ID Google Sheet: phần giữa /d/ và /edit trong link sheet
    SHEET_ID: 'DAN_ID_GOOGLE_SHEET_VAO_DAY',
    // Tên tab chứa danh sách đề (dòng 1 là tiêu đề, cột A..T theo hướng dẫn)
    SHEET_TAB: 'Đề thi',
    // ID thư mục Google Drive chứa kết quả: phần cuối link thư mục .../folders/<ID>
    OUTPUT_FOLDER_ID: 'DAN_ID_THU_MUC_DRIVE_VAO_DAY',
    // Địa chỉ dịch vụ dựng Word/PDF (xem README)
    RENDER_URL: 'http://lgh-render:8080/render',

    // Model Gemini (đổi tên model tại đây khi Google ra bản mới)
    MODEL_PHAN_LOAI: 'gemini-3.8-flash',
    MODEL_OCR: 'gemini-3.8-flash',
    MODEL_GIAI_DE: 'gemini-4-argon',

    MAX_ANH: 15,              // số ảnh tối đa mỗi đề
    PHUT_COI_LA_TREO: 30,     // dòng "Đang xử lý" quá số phút này sẽ bị đánh "Lỗi"

    // MẪU LỜI GIẢI CỦA LGH – dán mẫu thật của nhóm vào giữa hai dấu ` `
    MAU_LOI_GIAI: `Với MỖI câu, trình bày đúng theo khung sau:

**Câu {số câu}.**
**Phương pháp giải:**
{kiến thức, công thức, hướng làm cần dùng – ngắn gọn}
**Lời giải chi tiết:**
{các bước giải đầy đủ, rõ ràng}
**Đáp án:** {trắc nghiệm: chữ cái đáp án đúng; đúng/sai: Đ/S từng ý; trả lời ngắn và tự luận: kết quả cuối}`,

    // (Tuỳ chọn) dán 1–2 lời giải mẫu đạt chuẩn của LGH để AI bắt chước văn phong
    VI_DU_LOI_GIAI: ``,
  },
}];
