function geminiText(resp) {
  const parts = resp?.candidates?.[0]?.content?.parts || [];
  const text = parts.filter((p) => !p.thought && typeof p.text === 'string').map((p) => p.text).join('');
  if (!text) throw new Error('Gemini không trả về nội dung: ' + JSON.stringify(resp).slice(0, 800));
  return text;
}
const geminiJson = (resp) => JSON.parse(geminiText(resp).trim().replace(/^```(?:json)?\s*/i, '').replace(/```\s*$/, ''));

const cfg = $('Cấu hình').first().json;
const src = $('Chọn đề mới').first().json;
const { soAnhLoi } = $('Gom ảnh').first().json;
const info = geminiJson($input.first().json);
const norm = (s) => (s ?? '').toString().normalize('NFC').toLowerCase().replace(/\s+/g, ' ').trim();
const nowIso = () => new Date(Date.now() + 7 * 3600e3).toISOString().slice(0, 19) + '+07:00';

// --- Check trùng ---
let trungVoi = '';
const sameLink = src.existing.find((e) => e.postUrl && e.postUrl === src.postUrl && !e.status.startsWith('lỗi'));
if (sameLink) trungVoi = `Dòng ${sameLink.rowNumber} (cùng link bài)`;
const key = [info.don_vi, info.ky_thi, info.mon, info.khoi, info.nam_hoc].map(norm).join('|');
const keyDuDung = info.don_vi && info.ky_thi && info.mon && info.nam_hoc;
if (!trungVoi && keyDuDung) {
  const hit = src.existing.find((e) => e.key === key && ['đang xử lý', 'chờ duyệt', 'đã duyệt'].includes(e.status));
  if (hit) trungVoi = `Dòng ${hit.rowNumber} (cùng đơn vị, kỳ thi, môn, khối, năm học)`;
}

const nhan = { CHINH_THONG: 'Chính thống', TU_SOAN: 'Tự soạn', NGHI_NGO: 'Nghi ngờ' }[info.phan_loai] || info.phan_loai;
let tiepTuc, trangThai;
if (trungVoi) { tiepTuc = false; trangThai = 'Loại – trùng'; }
else if (info.phan_loai === 'CHINH_THONG' || src.duyetTay) { tiepTuc = true; trangThai = 'Đang xử lý'; }
else if (info.phan_loai === 'TU_SOAN') { tiepTuc = false; trangThai = 'Loại – tự soạn'; }
else { tiepTuc = false; trangThai = 'Cần xem'; }

const ghiChu = [src.duyetTay ? 'BTV đã duyệt tay, bỏ qua kết luận phân loại của AI.' : '',
  soAnhLoi ? `${soAnhLoi} ảnh tải lỗi.` : ''].filter(Boolean).join(' ');

// Ghi E..R nếu dừng tại đây
const rowValues = [trangThai, nhan, info.ly_do, info.don_vi, info.ky_thi, info.mon, info.khoi, info.nam_hoc,
  '', trungVoi, '', '', ghiChu, nowIso()];
const writeBody = { valueInputOption: 'RAW', data: [{ range: `'${cfg.SHEET_TAB}'!E${src.rowNumber}:R${src.rowNumber}`, values: [rowValues] }] };

const { existing, markBody, ...giuLai } = src;
return [{ json: { ...giuLai, info, nhanPhanLoai: nhan, ghiChu, tiepTuc, trangThai, trungVoi, writeBody } }];
