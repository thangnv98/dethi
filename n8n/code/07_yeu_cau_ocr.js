const d = $('Xử lý tiếp?').first().json;
const { images } = $('Gom ảnh').first().json;
let layoutGuide = '';
let annotatedImages = [];
try {
  const layoutPages = $('Phân tích bố cục YOLO').first().json.pages || [];
  layoutGuide = layoutPages.map((p) => p.layout_summary || '').filter(Boolean).join('\n\n');
  annotatedImages = layoutPages.map((p) => p.annotated_b64 || '');
} catch (_) {
  layoutGuide = '';
  annotatedImages = [];
}
const ocrImages = images.map((im, i) => ({
  mime: annotatedImages[i] ? 'image/jpeg' : im.mime,
  data: annotatedImages[i] || im.data,
}));
const layoutSection = layoutGuide
  ? `\n\nBẢN ĐỒ BỐ CỤC ĐÃ ĐO TỰ ĐỘNG & ĐÁNH SỐ KHUNG ĐỎ [1], [2]... TRÊN ẢNH (hãy nhìn số [k] trên khung đỏ để đặt đúng thẻ [HÌNH k] và chép đúng tọa độ):\n${layoutGuide}\n`
  : '';
const prompt = `Các ảnh sau là ảnh chụp một đề thi (có thể kèm đáp án / hướng dẫn chấm), sắp theo thứ tự trang (trang 1 tương ứng anh_so = 1, trang 2 tương ứng anh_so = 2...).${layoutSection}
Nhiệm vụ: CHÉP LẠI NGUYÊN VĂN sang Markdown và TRẢ VỀ TỌA ĐỘ CÁC HÌNH VẼ để hệ thống tự cắt ảnh gốc chèn vào file Word.

Quy tắc bắt buộc:
- Chép đúng từng chữ, từng số, từng dấu. KHÔNG sửa lỗi của đề, KHÔNG thêm, KHÔNG bớt, KHÔNG giải, KHÔNG tóm tắt.
- KHÔNG chép lại phần đầu trang (tên trường/sở, tên kỳ thi, môn, thời gian làm bài, mã đề) vào de_markdown nếu đã tách sang trường header_trai và header_phai; hoặc nếu có phần tiêu đề chung thì giữ gọn dạng in đậm.
- Mỗi câu bắt đầu bằng dòng "**Câu n.**" hoặc "**Bài n.**" (giữ đúng đánh số của đề). Tiêu đề phần (PHẦN I, PHẦN II...) in đậm đúng nguyên văn (ví dụ "**PHẦN I.** *Câu trắc nghiệm...*").
- Các phương án A, B, C, D (và các ý a, b, c, d): ĐẾM ĐÚNG SỐ HÀNG x SỐ CỘT TRONG ẢNH GỐC! Nếu trong ảnh cả 4 phương án A, B, C, D nằm trên CÙNG 1 HÀNG NGANG -> BẮT BUỘC dùng bảng 4 cột ("| | | | |" rồi "|---|---|---|---|" rồi "| **A.** ... | **B.** ... | **C.** ... | **D.** ... |"), KHÔNG tự ý tách thành 2 hàng 2 cột. Nếu ảnh xếp 2 cột x 2 hàng -> dùng bảng 2 cột. Nếu ảnh xếp mỗi ý 1 dòng -> viết mỗi ý 1 dòng riêng bình thường (TUYỆT ĐỐI KHÔNG bọc dấu "|" quanh từng dòng đơn lẻ), chữ cái **A.**, **B.**, **C.**, **D.** in đậm.
- Mọi công thức, ký hiệu toán/lí/hóa viết bằng LaTeX: trong dòng dùng $...$, công thức đứng riêng dùng $$...$$. Ví dụ: $\\frac{1}{2}$, $\\sqrt{x^2+1}$, $\\vec{AB}$, $\\mathrm{H_2SO_4}$, $60^\\circ$, ký hiệu song song viết $DE // BC$.
- Bảng (bảng biến thiên, bảng số liệu, bảng đáp án) viết thành bảng Markdown dạng | ... |, chép ĐẦY ĐỦ tất cả các hàng kể cả hàng tiêu đề đầu tiên.
- Chỗ có hình vẽ / đồ thị / sơ đồ / hình minh họa:
  + Trên mỗi ảnh đã vẽ sẵn KHUNG ĐỎ ĐÁNH SỐ [1], [2], [3]... quanh các hình vẽ. Hãy nhìn đúng số [k] trên khung đỏ để đặt thẻ [HÌNH k] vào đúng câu/ý tương ứng trong de_markdown và chép đúng id=k, anh_so, box=[...] từ BẢN ĐỒ BỐ CỤC. Nếu phát hiện hình vẽ chưa được đóng khung đỏ trên ảnh (ví dụ hình nét đứt mảnh), tự đánh số id tiếp theo (không trùng số đã có trên khung đỏ), đặt [HÌNH id] đúng vị trí và trả về box_2d chính xác cho hình đó.
  + Mỗi [HÌNH k] BẮT BUỘC phải đặt NGAY TẠI ĐOẠN/Ý CÓ NHẮC TỚI "(Hình k)" hoặc "Hình k" (ví dụ: ý 1. có "(Hình 1)" -> đặt [HÌNH 1] ngay cạnh/dưới ý 1.; ý 2. có "(Hình 2)" -> đặt [HÌNH 2] ngay cạnh/dưới ý 2.; Câu 3 có "Hình 4" -> đặt [HÌNH 4] ngay cạnh đề Câu 3). TUYỆT ĐỐI KHÔNG dồn nhiều [HÌNH] xuống cuối câu hay cuối phần.
  + Nếu hình nằm BÊN PHẢI hoặc BÊN TRÁI (cùng hàng ngang với phần đề bài của câu): đặt CHỈ phần đề bài + [HÌNH n] vào bảng 2 cột không tiêu đề ("| | |" rồi "|---|---|" rồi "| <phần đề bài> | [HÌNH n: mô tả ngắn] |"). Nếu bên dưới có các phương án A, B, C, D thì đặt bảng phương án A, B, C, D thành một bảng RIÊNG ở ngay bên dưới đúng theo thứ tự hàng ngang của ảnh (ví dụ 2 cột x 2 hàng thì hàng 1 là "| **A.** ... | **B.** ... |", hàng 2 là "| **C.** ... | **D.** ... |"; TUYỆT ĐỐI KHÔNG gộp A với C, B với D và không xếp A, B, C, D thành 4 hàng dọc bên trong bảng 2 cột của hình, cũng không lồng bảng số liệu nhiều cột vào bên trong bảng 2 cột của hình).
  + Nếu nhiều hình nhỏ (như Hình 1, Hình 2, Hình 3, Hình 4) nằm CHUNG trong 1 khung viền hoặc lưới kẻ liền nhau -> giữ nguyên thành MỘT [HÌNH n: ...] duy nhất bao trọn cả khung đó (KHÔNG tách thành nhiều ảnh rời). Chỉ tách thành nhiều [HÌNH] trong bảng nhiều cột nếu các hình hoàn toàn rời rạc, không chung khung viền.
  + Nếu hình nằm BÊN DƯỚI câu hỏi: ghi đúng một dòng riêng "[HÌNH n: mô tả ngắn hình gì, nằm ở câu nào]" (n đánh số từ 1, 2, 3...) đúng vị trí xuất hiện trong đề (KHÔNG đặt dấu "|" quanh dòng này).
  + Trong MỌI trường hợp, thêm một mục tương ứng vào mảng hinh_anh với tọa độ box_2d chính xác bao trọn hình đó (kể cả chữ chú thích/tên "Hình n" bên dưới). Khi hình đã có HÌNH_YOLO tương ứng trong BẢN ĐỒ BỐ CỤC ở trang nào thì BẮT BUỘC chép đúng anh_so của trang đó và giữ đúng box=[ymin, xmin, ymax, xmax] đó (không tự đoán sang trang khác hay tọa độ khác). Số phần tử trong hinh_anh PHẢI KHỚP ĐỦ với tất cả các tag [HÌNH n] đã viết trong de_markdown (tuyệt đối không để sót id nào).
- Chữ hoặc số thực sự mờ nhòe không thể đọc mới ghi "[KHÔNG RÕ]" (không ghi "[KHÔNG RÕ]" cho cụm tham chiếu như "(Hình 7)" khi có hình bên cạnh).
- Bỏ qua chữ ký, logo, watermark, chữ của người đăng Facebook viết thêm lên ảnh.

Trả về JSON:
- header_trai: nội dung cột trái phần đầu đề (ví dụ tên Sở/Phòng/Trường, mã đề nếu nằm bên trái; phân cách dòng bằng \\n, giữ nguyên định dạng **in đậm** / *in nghiêng* giống ảnh). Chuỗi rỗng nếu đề không chia 2 cột.
- header_phai: nội dung cột phải phần đầu đề (ví dụ tên kỳ thi, môn, lớp, năm học, thời gian làm bài; phân cách dòng bằng \\n, giữ nguyên định dạng **in đậm** / *in nghiêng* giống ảnh). Chuỗi rỗng nếu đề không chia 2 cột.
- de_markdown: toàn bộ phần ĐỀ (bắt đầu từ phần I / Câu 1, hoặc gồm cả tiêu đề nếu không chia 2 cột).
- hinh_anh: mảng các hình vẽ cần cắt từ ảnh gốc. Mỗi phần tử gồm:
  - id: số thứ tự n khớp với [HÌNH n: ...]
  - anh_so: số thứ tự trang ảnh chứa hình đó (1-based: ảnh đầu là 1)
  - box_2d: mảng 4 số nguyên [ymin, xmin, ymax, xmax] theo thang chuẩn hóa 0..1000 của Gemini.
- co_dap_an: true nếu trong ảnh có phần đáp án / hướng dẫn chấm / lời giải.
- dap_an_markdown: toàn bộ phần đáp án / hướng dẫn chấm, chép nguyên văn theo cùng quy tắc (chuỗi rỗng nếu không có).
- so_cau: tổng số câu của đề.
- ghi_chu: những điểm biên tập viên cần lưu ý (ảnh mờ, thiếu trang, thứ tự trang lộn xộn, số câu không liên tục...). Chuỗi rỗng nếu không có.`;

const schema = {
  type: 'OBJECT',
  properties: {
    header_trai: { type: 'STRING' },
    header_phai: { type: 'STRING' },
    de_markdown: { type: 'STRING' },
    hinh_anh: {
      type: 'ARRAY',
      items: {
        type: 'OBJECT',
        properties: {
          id: { type: 'INTEGER' },
          anh_so: { type: 'INTEGER' },
          box_2d: { type: 'ARRAY', items: { type: 'INTEGER' } },
        },
        required: ['id', 'anh_so', 'box_2d'],
      },
    },
    co_dap_an: { type: 'BOOLEAN' },
    dap_an_markdown: { type: 'STRING' },
    so_cau: { type: 'INTEGER' },
    ghi_chu: { type: 'STRING' },
  },
  required: ['header_trai', 'header_phai', 'de_markdown', 'hinh_anh', 'co_dap_an', 'dap_an_markdown', 'so_cau', 'ghi_chu'],
};
const parts = [{ text: prompt }, ...ocrImages.map((im) => ({ inline_data: { mime_type: im.mime, data: im.data } }))];
return [{ json: { data: d, body: { contents: [{ role: 'user', parts }], generationConfig: { temperature: 0, responseMimeType: 'application/json', responseSchema: schema } } } }];
