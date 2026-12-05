function geminiText(resp) {
  const parts = resp?.candidates?.[0]?.content?.parts || [];
  const text = parts.filter((p) => !p.thought && typeof p.text === 'string').map((p) => p.text).join('');
  if (!text) throw new Error('Gemini không trả về nội dung: ' + JSON.stringify(resp).slice(0, 800));
  return text;
}
const d = $('Yêu cầu giải đề').first().json.data;
const md = geminiText($input.first().json).trim().replace(/^```(?:markdown|md)?\s*/i, '').replace(/```\s*$/, '');
return [{ json: { ...d, loiGiai: { nguon: 'ai', markdown: md } } }];
