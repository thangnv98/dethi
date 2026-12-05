const d = $input.first().json;
const cfg = $('Cấu hình').first().json;
const { images } = $('Gom ảnh').first().json;
const viDu = (cfg.VI_DU_LOI_GIAI || '').trim();
const prompt = `Bạn là giáo viên giỏi môn ${d.info.mon || ''} ${d.info.khoi ? 'lớp ' + d.info.khoi : ''}, đang viết lời giải chi tiết cho Loigiaihay.
Hãy giải TẤT CẢ các câu trong đề dưới đây (đề đã được chép từ ảnh; ảnh gốc gửi kèm để xem hình vẽ và đối chiếu).

YÊU CẦU TRÌNH BÀY (bắt buộc theo mẫu của Loigiaihay):
${cfg.MAU_LOI_GIAI}
${viDu ? '\nVÍ DỤ LỜI GIẢI ĐẠT CHUẨN (bắt chước văn phong, độ chi tiết):\n' + viDu + '\n' : ''}
Quy tắc:
- Giải đúng chương trình, kiến thức của lớp ${d.info.khoi || 'tương ứng'}; dùng cách giải học sinh lớp đó hiểu được.
- Công thức viết LaTeX: trong dòng $...$, đứng riêng $$...$$. Mỗi bước một dòng.
- Giải theo đúng thứ tự và số câu của đề, không bỏ câu nào.
- Câu nào không chắc chắn kết quả, hoặc đề có chỗ [KHÔNG RÕ] / sai đề, thêm dòng "**[CẦN KIỂM TRA]:** lý do" ngay dưới câu đó.
- Chỉ trả về phần lời giải dạng Markdown, không viết lời mở đầu hay kết luận.

ĐỀ BÀI:
${d.ocr.de_markdown}`;
const parts = [{ text: prompt }, ...images.map((im) => ({ inline_data: { mime_type: im.mime, data: im.data } }))];
return [{ json: { data: d, body: { contents: [{ role: 'user', parts }], generationConfig: { responseMimeType: 'text/plain' } } } }];
