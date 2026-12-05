const files = $input.first().json.files || [];
if (!files.length) throw new Error('Dịch vụ dựng file không trả về file nào: ' + JSON.stringify($input.first().json).slice(0, 500));
const out = [];
for (const f of files) {
  const bin = await this.helpers.prepareBinaryData(Buffer.from(f.data, 'base64'), f.filename, f.mimeType);
  out.push({ json: { filename: f.filename, mimeType: f.mimeType }, binary: { data: bin } });
}
return out;
