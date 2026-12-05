const d = $('Chọn đề mới').first().json;
if (!d.imageUrls.length) throw new Error(`Dòng ${d.rowNumber}: cột D không có link ảnh hợp lệ`);
return d.imageUrls.map((url, index) => ({ json: { url, index } }));
