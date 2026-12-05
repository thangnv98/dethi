import base64
import io
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
import numpy as np
from PIL import Image, ImageOps

os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
from paddleocr import LayoutDetection

MODEL = LayoutDetection(model_name="PP-DocLayout_plus-L")
LOCK = threading.Lock()
print("[pp-layout] PP-DocLayout_plus-L ready on 8082", flush=True)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"ok")

    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(n).decode("utf-8"))
        raw = base64.b64decode(body["image"])
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")
        bgr = cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)
        with LOCK:
            res = MODEL.predict(bgr, batch_size=1, layout_nms=True)[0]
        boxes = [
            {
                "label": str(b.get("label", "")),
                "score": float(b.get("score", 0.0)),
                "coordinate": [float(v) for v in (b.get("coordinate") or [])],
            }
            for b in res.get("boxes", [])
        ]
        out = json.dumps({"boxes": boxes}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8082), Handler).serve_forever()
