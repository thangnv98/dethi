const cfg = $('Cấu hình').first().json;
const { data: d, kiemTra } = $('Chuẩn bị dựng file').first().json;
const folderId = $('Tạo thư mục Drive').first().json.id;
const nowIso = () => new Date(Date.now() + 7 * 3600e3).toISOString().slice(0, 19) + '+07:00';
const i = d.info;

const ds = kiemTra.cau_can_kiem_tra || [];
const canKiemTra = ds.length ? `${ds.length} câu:\n` + ds.map((c) => `• ${c.cau}: ${c.ly_do}`).join('\n') : 'Không';
const ghiChu = [d.ghiChu, d.ocr.ghi_chu, kiemTra.nhan_xet, `AI chép được ${d.ocr.so_cau} câu.`,
  ($input.all().length < 3 ? 'Thiếu file đầu ra, kiểm tra thư mục.' : '')].filter(Boolean).join('\n');

const rowValues = ['Chờ duyệt', d.nhanPhanLoai, i.ly_do, i.don_vi, i.ky_thi, i.mon, i.khoi, i.nam_hoc,
  d.loiGiai.nguon === 'goc' ? 'Có' : 'Không (AI giải)', '',
  `https://drive.google.com/drive/folders/${folderId}`, canKiemTra, ghiChu, nowIso()];
return [{ json: { writeBody: { valueInputOption: 'RAW', data: [{ range: `'${cfg.SHEET_TAB}'!E${d.rowNumber}:R${d.rowNumber}`, values: [rowValues] }] } } }];
