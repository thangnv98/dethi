const d = $input.first().json;
return [{ json: { ...d, loiGiai: { nguon: 'goc', markdown: d.ocr.dap_an_markdown } } }];
