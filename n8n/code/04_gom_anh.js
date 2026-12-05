// Gom các ảnh đã tải thành base64 để gửi Gemini (bỏ qua ảnh tải lỗi)
const cfg = $('Cấu hình').first().json;
const src = $('Chọn đề mới').first().json;
const items = $input.all();
const images = [];
let loi = 0;
const sniff = (b) => {
  if (b[0] === 0xff && b[1] === 0xd8) return 'image/jpeg';
  if (b[0] === 0x89 && b[1] === 0x50) return 'image/png';
  if (b.slice(0, 4).toString() === 'RIFF' && b.slice(8, 12).toString() === 'WEBP') return 'image/webp';
  return null;
};
for (let i = 0; i < items.length; i++) {
  if (!items[i].binary || !items[i].binary.data) { loi++; continue; }
  const buf = await this.helpers.getBinaryDataBuffer(i, 'data');
  const mime = sniff(buf);
  if (!mime) { loi++; continue; }
  images.push({ mime, data: buf.toString('base64') });
}
// Không tải được ảnh nào (thường do link ảnh Facebook hết hạn) -> đánh dấu để Claude lấy lại link ảnh
const nowIso = new Date(Date.now() + 7 * 3600e3).toISOString().slice(0, 19) + '+07:00';
const writeBody = { valueInputOption: 'RAW', data: [
  { range: `'${cfg.SHEET_TAB}'!E${src.rowNumber}`, values: [['Lấy lại ảnh']] },
  { range: `'${cfg.SHEET_TAB}'!Q${src.rowNumber}:R${src.rowNumber}`, values: [['Không tải được ảnh nào – link ảnh có thể đã hết hạn.', nowIso]] },
] };
return [{ json: { images, soAnhLoi: loi, coAnh: images.length > 0, writeBody } }];
