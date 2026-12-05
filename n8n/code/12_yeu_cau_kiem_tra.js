const d = $input.first().json;
const { images } = $('Gom ảnh').first().json;
const loai = d.loiGiai.nguon === 'goc' ? 'ĐÁP ÁN GỐC (chép từ ảnh)' : 'LỜI GIẢI DO AI VIẾT';
const prompt = `Bạn là người kiểm định chất lượng, rất khắt khe. Ảnh gốc của đề gửi kèm.
Kiểm tra 2 việc:
1. Bản CHÉP ĐỀ dưới đây có khớp ảnh gốc không (sai số, sai dấu, sai công thức, thiếu câu, thiếu phương án)?
2. Tự giải độc lập từng câu rồi so với ${loai}. Liệt kê các câu có kết quả khác, lập luận sai, thiếu câu, hoặc không khớp số câu của đề.

Chỉ liệt kê câu CÓ VẤN ĐỀ. Ghi "cau" dạng "Câu 5" (hoặc "Câu 3b"), "ly_do" ngắn gọn bằng tiếng Việt, ghi rõ là lỗi chép đề hay lỗi đáp án/lời giải.
nhan_xet: 1–2 câu đánh giá chung.

BẢN CHÉP ĐỀ:
${d.ocr.de_markdown}

${loai}:
${d.loiGiai.markdown}`;
const schema = {
  type: 'OBJECT',
  properties: {
    cau_can_kiem_tra: { type: 'ARRAY', items: { type: 'OBJECT', properties: { cau: { type: 'STRING' }, ly_do: { type: 'STRING' } }, required: ['cau', 'ly_do'] } },
    nhan_xet: { type: 'STRING' },
  },
  required: ['cau_can_kiem_tra', 'nhan_xet'],
};
const parts = [{ text: prompt }, ...images.map((im) => ({ inline_data: { mime_type: im.mime, data: im.data } }))];
return [{ json: { data: d, body: { contents: [{ role: 'user', parts }], generationConfig: { responseMimeType: 'application/json', responseSchema: schema } } } }];
