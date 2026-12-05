function geminiText(resp) {
  const parts = resp?.candidates?.[0]?.content?.parts || [];
  const text = parts.filter((p) => !p.thought && typeof p.text === 'string').map((p) => p.text).join('');
  if (!text) throw new Error('Gemini không trả về nội dung: ' + JSON.stringify(resp).slice(0, 800));
  return text;
}
const geminiJson = (resp) => JSON.parse(geminiText(resp).trim().replace(/^```(?:json)?\s*/i, '').replace(/```\s*$/, ''));

const d = $('Yêu cầu kiểm tra').first().json.data;
const { images } = $('Gom ảnh').first().json;
let kiemTra;
try { kiemTra = geminiJson($input.first().json); }
catch (e) { kiemTra = { cau_can_kiem_tra: [], nhan_xet: 'Bước kiểm tra tự động lỗi: ' + e.message }; }

const i = d.info;
const baseName = [i.mon, i.khoi ? 'Lop' + i.khoi : '', i.don_vi, i.ky_thi, i.nam_hoc, i.ma_de ? 'Ma' + i.ma_de : '']
  .filter(Boolean).join('_') || `De_dong_${d.rowNumber}`;
const tieuDe = [i.ky_thi, i.mon ? 'môn ' + i.mon : '', i.khoi ? 'lớp ' + i.khoi : '', i.nam_hoc ? 'năm học ' + i.nam_hoc : '']
  .filter(Boolean).join(' ') + (i.don_vi ? ' – ' + i.don_vi : '');

const examHeader = {
  left: (d.ocr.header_trai || i.don_vi || '').trim(),
  right: (d.ocr.header_phai || [i.ky_thi, i.mon ? `Môn: ${i.mon}${i.khoi ? ' ' + i.khoi : ''}` : '', i.nam_hoc ? `Năm học: ${i.nam_hoc}` : ''].filter(Boolean).join('\n')).trim(),
};
const crops = Array.isArray(d.ocr.hinh_anh) ? d.ocr.hinh_anh : [];
let yoloPages = [];
try {
  yoloPages = ($('Phân tích bố cục YOLO').first().json.pages || []).map((p) => ({
    anh_so: p.anh_so,
    figures: p.figures || [],
    tables: p.tables || [],
  }));
} catch (_) {
  yoloPages = [];
}

const documents = [];
if (d.loiGiai.nguon === 'goc') {
  const da = d.loiGiai.markdown.trim();
  documents.push({
    suffix: 'De_va_DapAn',
    title: '',
    exam_header: examHeader,
    markdown: d.ocr.de_markdown.trim() + '\n\n' + (/^#/.test(da) ? '' : '## ĐÁP ÁN\n\n') + da + '\n',
  });
} else {
  documents.push({
    suffix: 'De',
    title: '',
    exam_header: examHeader,
    markdown: d.ocr.de_markdown.trim() + '\n',
  });
  documents.push({
    suffix: 'LoiGiai_ThamKhao',
    title: 'Lời giải tham khảo – ' + tieuDe,
    markdown: '*Lời giải tham khảo do Loigiaihay biên soạn.*\n\n' + d.loiGiai.markdown.trim() + '\n',
  });
}

return [{
  json: {
    data: d, kiemTra,
    folderName: `${baseName} (dòng ${d.rowNumber})`,
    renderBody: { base_name: baseName, documents, images, crops, yolo_pages: yoloPages },
  },
}];
