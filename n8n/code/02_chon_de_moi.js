// Chọn 1 dòng trạng thái "Mới" để xử lý; đồng thời đánh "Lỗi" các dòng treo quá lâu.
const cfg = $('Cấu hình').first().json;
const rows = $input.first().json.values || [];
const norm = (s) => (s ?? '').toString().normalize('NFC').toLowerCase().replace(/\s+/g, ' ').trim();
const nowIso = () => new Date(Date.now() + 7 * 3600e3).toISOString().slice(0, 19) + '+07:00';
const q = (col, row) => `'${cfg.SHEET_TAB}'!${col}${row}`;

let target = null;
const stuck = [];
for (let i = 1; i < rows.length; i++) {
  const r = rows[i];
  const st = norm(r[4]);
  if (!target && st.startsWith('mới') && (r[3] || '').trim()) target = { rowNumber: i + 1, r, duyetTay: st.includes('duyệt tay') };
  if (st === 'đang xử lý') {
    const t = Date.parse(r[17] || '');
    if (!isNaN(t) && Date.now() - t > cfg.PHUT_COI_LA_TREO * 60e3) stuck.push(i + 1);
  }
}
if (!target) return [];

const existing = [];
for (let i = 1; i < rows.length; i++) {
  const rowNumber = i + 1;
  if (rowNumber === target.rowNumber) continue;
  const r = rows[i];
  existing.push({
    rowNumber,
    status: norm(r[4]),
    postUrl: (r[2] || '').trim(),
    key: [r[7], r[8], r[9], r[10], r[11]].map(norm).join('|'),
  });
}

const imageUrls = (target.r[3] || '')
  .split(/\s+/).map((s) => s.trim()).filter((u) => /^https?:\/\//i.test(u))
  .slice(0, cfg.MAX_ANH);

const data = [
  { range: q('E', target.rowNumber), values: [['Đang xử lý']] },
  { range: q('R', target.rowNumber), values: [[nowIso()]] },
  ...stuck.map((n) => ({ range: q('E', n), values: [['Lỗi – quá thời gian, xem Executions trong n8n']] })),
];

return [{
  json: {
    rowNumber: target.rowNumber,
    duyetTay: target.duyetTay,
    ngay: target.r[0] || '',
    nhom: target.r[1] || '',
    postUrl: (target.r[2] || '').trim(),
    imageUrls,
    existing,
    markBody: { valueInputOption: 'RAW', data },
  },
}];
