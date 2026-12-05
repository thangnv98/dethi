function geminiText(resp) {
  const parts = resp?.candidates?.[0]?.content?.parts || [];
  const text = parts.filter((p) => !p.thought && typeof p.text === 'string').map((p) => p.text).join('');
  if (!text) throw new Error('Gemini không trả về nội dung: ' + JSON.stringify(resp).slice(0, 800));
  return text;
}
const geminiJson = (resp) => JSON.parse(geminiText(resp).trim().replace(/^```(?:json)?\s*/i, '').replace(/```\s*$/, ''));

const d = $('Yêu cầu OCR').first().json.data;
const ocr = geminiJson($input.first().json);
if (!(ocr.de_markdown || '').trim()) throw new Error('OCR không chép được nội dung đề');
const coDapAnGoc = !!ocr.co_dap_an && (ocr.dap_an_markdown || '').trim().length > 0;
return [{ json: { ...d, ocr, coDapAnGoc } }];
