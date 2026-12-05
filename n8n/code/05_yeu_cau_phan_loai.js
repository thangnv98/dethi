const { images } = $('Gom ảnh').first().json;
const prompt = `Bạn là biên tập viên kiểm duyệt đề thi của Loigiaihay. Các ảnh sau là những trang đầu của một đề thi được chia sẻ trên Facebook.

1. Trích thông tin (chỉ ghi những gì thấy trong ảnh, không có thì để chuỗi rỗng):
- don_vi: tên Sở GD&ĐT / Phòng GD&ĐT / Trường ra đề, ghi như trên đề (ví dụ "Trường THPT Chu Văn An – Hà Nội").
- ky_thi: ví dụ "Kiểm tra giữa học kì I", "Kiểm tra cuối học kì II", "Khảo sát chất lượng lần 1", "Thi thử tốt nghiệp THPT", "Tuyển sinh vào lớp 10", "Học sinh giỏi cấp tỉnh".
- mon: tên môn (ví dụ "Toán", "Ngữ văn", "Tiếng Anh", "Vật lí").
- khoi: chỉ ghi số lớp (ví dụ "10"). Thi tốt nghiệp THPT ghi "12"; tuyển sinh lớp 10 ghi "9".
- nam_hoc: dạng "2026-2027".
- ma_de: mã đề nếu có.

2. phan_loai:
- "CHINH_THONG": đề do Sở/Phòng GD&ĐT hoặc nhà trường ra: có tên đơn vị giáo dục ở đầu đề và kỳ thi cụ thể (thường kèm năm học, thời gian làm bài, mã đề, chữ "ĐỀ CHÍNH THỨC").
- "TU_SOAN": đề do cá nhân giáo viên / trung tâm / fanpage tự soạn: ghi tên cá nhân hoặc trung tâm, hoặc các cụm "đề ôn tập", "đề luyện tập", "đề tham khảo", "đề phát triển từ đề minh họa", "đề dự đoán", "đề tự luyện", hoặc không có tên đơn vị giáo dục nào.
- "NGHI_NGO": không đủ thông tin để kết luận, ảnh không phải đề thi, hoặc có dấu hiệu mâu thuẫn.

3. ly_do: 1–2 câu tiếng Việt giải thích kết luận.`;

const schema = {
  type: 'OBJECT',
  properties: {
    don_vi: { type: 'STRING' }, ky_thi: { type: 'STRING' }, mon: { type: 'STRING' },
    khoi: { type: 'STRING' }, nam_hoc: { type: 'STRING' }, ma_de: { type: 'STRING' },
    phan_loai: { type: 'STRING', enum: ['CHINH_THONG', 'TU_SOAN', 'NGHI_NGO'] },
    ly_do: { type: 'STRING' },
  },
  required: ['don_vi', 'ky_thi', 'mon', 'khoi', 'nam_hoc', 'ma_de', 'phan_loai', 'ly_do'],
};

const parts = [{ text: prompt }, ...images.slice(0, 3).map((im) => ({ inline_data: { mime_type: im.mime, data: im.data } }))];
return [{ json: { body: { contents: [{ role: 'user', parts }], generationConfig: { responseMimeType: 'application/json', responseSchema: schema } } } }];
