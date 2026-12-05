"""
LGH DocLayout-YOLO service:
- Phat hien chinh xac cac khoi bo cuc (title, plain text, table, figure) theo thu tu doc
- Xac dinh 2-COL ROW (chu trai - hinh phai / hinh trai - chu phai) va danh so HINH 1, 2, 3...
- Chay tren port 8081
"""
import base64
import io
import json
import os
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
import numpy as np
from doclayout_yolo import YOLOv10
from huggingface_hub import hf_hub_download
from PIL import Image, ImageOps

PORT = int(os.environ.get("PORT", "8081"))
MAX_BODY = 80 * 1024 * 1024
MODEL_LOCK = threading.Lock()

MODEL_PATH = hf_hub_download(
    repo_id="juliozhao/DocLayout-YOLO-DocStructBench",
    filename="doclayout_yolo_docstructbench_imgsz1024.pt",
)
MODEL = YOLOv10(MODEL_PATH)
print("[layout] DocLayout-YOLO loaded:", MODEL_PATH, flush=True)

PP_URL = os.environ.get("PP_URL", "http://lgh-pp:8082/pp_layout")


def _iou(a: list, b: list) -> float:
    ay1, ax1, ay2, ax2 = a
    by1, bx1, by2, bx2 = b
    iy1, ix1 = max(ay1, by1), max(ax1, bx1)
    iy2, ix2 = min(ay2, by2), min(ax2, bx2)
    if iy2 <= iy1 or ix2 <= ix1:
        return 0.0
    inter = (iy2 - iy1) * (ix2 - ix1)
    area_a = max(1, (ay2 - ay1) * (ax2 - ax1))
    area_b = max(1, (by2 - by1) * (bx2 - bx1))
    return inter / float(area_a + area_b - inter)


def _dedup_boxes(items: list, iou_thresh: float = 0.45) -> list:
    items = sorted(items, key=lambda x: x["conf"], reverse=True)
    kept = []
    for it in items:
        if not any(_iou(it["box_2d"], k["box_2d"]) > iou_thresh for k in kept):
            kept.append(it)
    return kept


def _y_overlap_ratio(a: list, b: list) -> float:
    ay1, _, ay2, _ = a
    by1, _, by2, _ = b
    ov = max(0, min(ay2, by2) - max(ay1, by1))
    min_h = max(1, min(ay2 - ay1, by2 - by1))
    return ov / float(min_h)


def analyze_images(images: list) -> dict:
    pages = []
    next_fig_id = 1

    for idx, im_dict in enumerate(images or [], start=1):
        raw = base64.b64decode(im_dict["data"])
        pil_im = ImageOps.exif_transpose(Image.open(io.BytesIO(raw)))
        if pil_im.mode != "RGB":
            pil_im = pil_im.convert("RGB")
        w, h = pil_im.size
        bgr = cv2.cvtColor(np.array(pil_im), cv2.COLOR_RGB2BGR)

        with MODEL_LOCK:
            det = MODEL.predict(bgr, imgsz=1024, conf=0.15, device="cpu", verbose=False)[0]

        figs = []
        texts = []
        tables = []
        yolo_captions = []
        for b in det.boxes:
            cls_name = det.names[int(b.cls[0])].lower()
            conf = float(b.conf[0])
            min_conf = 0.15 if cls_name in ("figure", "figure_caption") else 0.30
            if conf < min_conf:
                continue
            x1, y1, x2, y2 = b.xyxy[0].tolist()
            box_1000 = [
                max(0, int(round(y1 * 1000.0 / h))),
                max(0, int(round(x1 * 1000.0 / w))),
                min(1000, int(round(y2 * 1000.0 / h))),
                min(1000, int(round(x2 * 1000.0 / w))),
            ]
            item = {"cls": cls_name, "box_2d": box_1000, "conf": round(conf, 3)}
            if cls_name == "figure":
                figs.append(item)
            elif cls_name == "figure_caption":
                yolo_captions.append(box_1000)
            elif cls_name == "table":
                tables.append(item)
            elif cls_name in ("plain text", "title"):
                texts.append(item)

        figs = _dedup_boxes(figs, 0.45)
        tables = _dedup_boxes(tables, 0.45)
        texts = _dedup_boxes(texts, 0.55)

        # Bo sung PP-DocLayout_plus-L qua service lgh-pp: bat hinh manh bi YOLO sot (vd Hinh 7) va tach figure_title ("Hinh 1/3/5/8")
        if PP_URL:
            try:
                req_pp = urllib.request.Request(
                    PP_URL,
                    data=json.dumps({"image": im_dict["data"]}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req_pp, timeout=30) as resp_pp:
                    pp_data = json.loads(resp_pp.read().decode("utf-8"))
                pp_figs = []
                pp_fig_titles = []
                for box in pp_data.get("boxes", []):
                    lbl = str(box.get("label", "")).lower()
                    score = float(box.get("score", 0.0))
                    coords = box.get("coordinate") or []
                    if len(coords) != 4 or score < 0.25:
                        continue
                    px1, py1, px2, py2 = [float(v) for v in coords]
                    b1000 = [
                        max(0, int(round(py1 * 1000.0 / h))),
                        max(0, int(round(px1 * 1000.0 / w))),
                        min(1000, int(round(py2 * 1000.0 / h))),
                        min(1000, int(round(px2 * 1000.0 / w))),
                    ]
                    if lbl in ("image", "chart", "flowchart", "figure"):
                        pp_figs.append({"cls": "figure", "box_2d": b1000, "conf": round(score, 3)})
                    elif lbl == "figure_title":
                        pp_fig_titles.append(b1000)

                for pf in pp_figs:
                    pb = pf["box_2d"]
                    p_h = pb[2] - pb[0]
                    p_w = pb[3] - pb[1]
                    p_area = max(1, p_h * p_w)
                    if p_h < 25 or p_w < 30:
                        continue
                    contains_multi = sum(1 for yf in figs if _iou(pb, yf["box_2d"]) > 0.15) >= 2
                    overlaps_yolo = any(_iou(pb, yf["box_2d"]) >= 0.25 for yf in figs)
                    if not contains_multi and not overlaps_yolo and p_area < 250000:
                        figs.append(pf)

                # Bao tron ca dong chu thich figure_title / figure_caption ("Hinh 1/3/5/6/8") nam ngay duoi hinh
                all_fig_titles = yolo_captions + pp_fig_titles
                for f in figs:
                    fy1, fx1, fy2, fx2 = f["box_2d"]
                    fh = max(1, fy2 - fy1)
                    for ft in all_fig_titles:
                        ty1, tx1, ty2, tx2 = ft
                        x_ov = max(0, min(fx2, tx2) - max(fx1, tx1))
                        if x_ov >= 0.25 * max(1, min(fx2 - fx1, tx2 - tx1)):
                            if ty1 >= fy1 + 0.50 * fh and ty1 <= fy2 + 30:
                                f["box_2d"][2] = max(fy2, min(1000, ty2 + 3))
                                f["box_2d"][1] = min(fx1, max(0, tx1 - 4))
                                f["box_2d"][3] = max(fx2, min(1000, tx2 + 4))
            except Exception as _e:
                print(f"[layout] PP-DocLayout warning: {_e}", flush=True)
        else:
            for f in figs:
                fy1, fx1, fy2, fx2 = f["box_2d"]
                fh = max(1, fy2 - fy1)
                for ft in yolo_captions:
                    ty1, tx1, ty2, tx2 = ft
                    x_ov = max(0, min(fx2, tx2) - max(fx1, tx1))
                    if x_ov >= 0.25 * max(1, min(fx2 - fx1, tx2 - tx1)):
                        if ty1 >= fy1 + 0.50 * fh and ty1 <= fy2 + 30:
                            f["box_2d"][2] = max(fy2, min(1000, ty2 + 3))
                            f["box_2d"][1] = min(fx1, max(0, tx1 - 4))
                            f["box_2d"][3] = max(fx2, min(1000, tx2 + 4))

        # Bo qua figure nho o goc header (thuong la logo truong o top < 18% va width < 22% khi ben canh header)
        # Nhung van giu tat ca figure tu y >= 150 hoac lon hon logo; sap xep theo y1 -> x1
        figs.sort(key=lambda f: (f["box_2d"][0], f["box_2d"][1]))

        for f in figs:
            fy1, fx1, fy2, fx2 = f["box_2d"]
            pos = "center"
            for t in texts:
                ty1, tx1, ty2, tx2 = t["box_2d"]
                if _y_overlap_ratio(f["box_2d"], t["box_2d"]) >= 0.25:
                    if tx2 <= fx1 + 40 and (fx1 - tx1) >= 120:
                        pos = "right"
                        break
                    if fx2 <= tx1 + 40 and (tx1 - fx1) >= 120:
                        pos = "left"
                        break
            f["position"] = pos
            # Chi loc logo trang tri o mep tren TRANG 1 (idx == 1); trang >= 2 giu tat ca hinh (tranh mat Hinh 7 o dau trang 3)
            if idx > 1 or fy1 >= 150 or (fx2 - fx1) >= 250:
                f["id"] = next_fig_id
                next_fig_id += 1
            else:
                f["id"] = None

        # Xay dung ban do thu tu doc (blocks)
        all_blocks = []
        for f in figs:
            if f["id"] is not None:
                all_blocks.append(f)
        for t in tables:
            all_blocks.append(t)
        for t in texts:
            all_blocks.append(t)
        all_blocks.sort(key=lambda b: (b["box_2d"][0], b["box_2d"][1]))

        # Nhom cac khoi cung hang ngang (2-COL ROW)
        used = set()
        rows_desc = []
        for i, b in enumerate(all_blocks):
            if i in used:
                continue
            row = [b]
            used.add(i)
            for j in range(i + 1, len(all_blocks)):
                if j in used:
                    continue
                if _y_overlap_ratio(b["box_2d"], all_blocks[j]["box_2d"]) >= 0.35:
                    row.append(all_blocks[j])
                    used.add(j)
            row.sort(key=lambda x: x["box_2d"][1])
            if len(row) >= 2 and any(x["cls"] == "figure" for x in row):
                parts = []
                for x in row:
                    if x["cls"] == "figure":
                        parts.append(f"HÌNH [{x['id']}] (box={x['box_2d']})")
                    else:
                        parts.append(f"{x['cls']} (box={x['box_2d']})")
                rows_desc.append("  - [2-COL ROW] " + " | ".join(parts))
            else:
                for x in row:
                    if x["cls"] == "figure":
                        rows_desc.append(f"  - [HÌNH [{x['id']}]] ({x['position']}, box={x['box_2d']})")
                    else:
                        rows_desc.append(f"  - [{x['cls']}] (box={x['box_2d']})")

        # Ve khung do danh so [1], [2], ... (Set-of-Marks) len ban sao anh de gui Gemini nhan dien vi tri chinh xac
        ann = bgr.copy()
        active_figs = [f for f in figs if f["id"] is not None]
        for f in active_figs:
            fy1, fx1, fy2, fx2 = f["box_2d"]
            x1, y1 = int(round(fx1 * w / 1000.0)), int(round(fy1 * h / 1000.0))
            x2, y2 = int(round(fx2 * w / 1000.0)), int(round(fy2 * h / 1000.0))
            cv2.rectangle(ann, (x1, y1), (x2, y2), (0, 0, 220), 2)
            label_txt = f"[{f['id']}]"
            (tw, th), _ = cv2.getTextSize(label_txt, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 2)
            bx2 = min(w, x1 + tw + 8)
            by1 = max(0, y1 - th - 8)
            by2 = by1 + th + 8
            cv2.rectangle(ann, (x1, by1), (bx2, by2), (0, 0, 220), -1)
            cv2.putText(ann, label_txt, (x1 + 4, by2 - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2, cv2.LINE_AA)
        _, buf = cv2.imencode(".jpg", ann, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
        ann_b64 = base64.b64encode(buf.tobytes()).decode("ascii")

        summary = f"Trang {idx} ({w}x{h}):\n" + "\n".join(rows_desc)
        pages.append({
            "anh_so": idx,
            "width": w,
            "height": h,
            "figures": active_figs,
            "tables": tables,
            "layout_summary": summary,
            "annotated_b64": ann_b64,
        })

    return {"pages": pages}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, obj) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8") if not isinstance(obj, bytes) else obj
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8" if not isinstance(obj, bytes) else "text/plain")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, b"ok")
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/analyze":
            return self._send(404, {"error": "not found"})
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            return self._send(413, {"error": "body rong hoac qua lon"})
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            self._send(200, analyze_images(payload.get("images") or []))
        except Exception as e:
            self._send(500, {"error": str(e)})


if __name__ == "__main__":
    print(f"[layout] listening on 0.0.0.0:{PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
