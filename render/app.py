"""
LGH render service:
- Cat hinh tu anh goc theo toa do Gemini (box_2d) va chen vao Markdown
- Markdown (+ LaTeX + Hinh) -> Word (.docx) chuan bo cuc de thi Viet Nam -> PDF
- Ghep anh goc -> _AnhGoc.pdf
"""
import base64
import io
import json
import os
import re
import subprocess
import tempfile
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import img2pdf
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from PIL import Image, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
REFERENCE_DOCX = os.environ.get("REFERENCE_DOCX", os.path.join(HERE, "reference.docx"))
LAYOUT_URL = os.environ.get("LAYOUT_URL", "http://lgh-layout:8081/analyze")
PORT = int(os.environ.get("PORT", "8080"))
MAX_BODY = 80 * 1024 * 1024
SOFFICE_LOCK = threading.Lock()

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def safe_name(name: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", (name or "").strip())
    name = re.sub(r"\s+", "_", name)
    return name[:150] or "de_thi"


def decode_upright_images(images: list) -> list:
    out = []
    for im in images or []:
        raw = base64.b64decode(im["data"])
        img = Image.open(io.BytesIO(raw))
        img = ImageOps.exif_transpose(img)
        if img.mode != "RGB":
            img = img.convert("RGB")
        out.append(img)
    return out


def _find_main_span(has_ink: list, center_idx: int, max_gap: int) -> tuple:
    n = len(has_ink)
    if n == 0:
        return 0, 0
    bridged = list(has_ink)
    i = 0
    while i < n:
        if bridged[i]:
            j = i + 1
            while j < n and not bridged[j] and (j - i) <= max_gap:
                j += 1
            if j < n and bridged[j]:
                for k in range(i, j):
                    bridged[k] = True
                i = j
            else:
                i += 1
        else:
            i += 1
    c = min(max(0, center_idx), n - 1)
    if not bridged[c]:
        trues = [idx for idx, v in enumerate(bridged) if v]
        if not trues:
            return 0, n
        c = min(trues, key=lambda idx: abs(idx - c))
    lo = c
    while lo > 0 and bridged[lo - 1]:
        lo -= 1
    hi = c
    while hi < n - 1 and bridged[hi + 1]:
        hi += 1
    return lo, hi + 1


def _clean_crop_background(crop_img: Image.Image) -> Image.Image:
    """Lam trang nen giay xam nhe khi chup dien thoai, giu nguyen net muc dam."""
    from PIL import ImageEnhance
    # Tang nhe do tuong phan va day nen xam nhat (>= 220) ve trang tinh 255
    out = crop_img.convert("RGB")
    lut = [255 if i >= 220 else max(0, int(round(i * 220.0 / 219.0))) for i in range(256)]
    # Chi ap dung cho kenh L neu anh gan nhu trang-den/xam de khong lam sai mau bieu do
    gray = out.convert("L")
    px = out.load()
    gpx = gray.load()
    cw, ch = out.size
    for y in range(ch):
        for x in range(cw):
            r, g, b = px[x, y]
            # Neu la nen giay xam nhat (it bao hoa mau va sang >= 210) -> trang tinh
            if gpx[x, y] >= 210 and max(r, g, b) - min(r, g, b) <= 22:
                px[x, y] = (255, 255, 255)
    return out


def _refine_crop_box(img: Image.Image, ymin: float, xmin: float, ymax: float, xmax: float) -> tuple:
    """Bam sat net muc hinh ve & chu thich xung quanh, loai bo dong chu de bai thua."""
    w, h = img.size
    s_left = max(0, int(round((xmin - 6.0) * w / 1000.0)))
    s_top = max(0, int(round((ymin - 10.0) * h / 1000.0)))
    s_right = min(w, int(round((xmax + 12.0) * w / 1000.0)))
    s_bottom = min(h, int(round((ymax + 10.0) * h / 1000.0)))
    if s_right - s_left < 10 or s_bottom - s_top < 10:
        return s_left, s_top, s_right, s_bottom

    patch = img.crop((s_left, s_top, s_right, s_bottom)).convert("L")
    pw, ph = patch.size
    raw = patch.tobytes()

    row_has = [any(raw[y * pw + x] < 210 for x in range(pw)) for y in range(ph)]
    cy = int(round(((ymin + ymax) / 2.0) * h / 1000.0)) - s_top
    r0, r1 = _find_main_span(row_has, cy, max_gap=max(6, int(round(h * 0.005))))

    col_has = [any(raw[y * pw + x] < 210 for y in range(r0, r1)) for x in range(pw)]
    cx = int(round(((xmin + xmax) / 2.0) * w / 1000.0)) - s_left
    c0, c1 = _find_main_span(col_has, cx, max_gap=max(6, int(round(w * 0.006))))

    pad_px = 4
    return (
        max(0, s_left + c0 - pad_px),
        max(0, s_top + r0 - pad_px),
        min(w, s_left + c1 + pad_px),
        min(h, s_top + r1 + pad_px),
    )


def _fetch_yolo_figures(raw_images: list) -> dict:
    """Goi DocLayout-YOLO service de lay toa do figure chuan xac theo tung trang."""
    if not LAYOUT_URL or not raw_images:
        return {}
    try:
        req = urllib.request.Request(
            LAYOUT_URL,
            data=json.dumps({"images": raw_images}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return {
            int(p["anh_so"]): {
                "figures": p.get("figures") or [],
                "tables": p.get("tables") or [],
            }
            for p in data.get("pages", [])
        }
    except Exception as e:
        print(f"[render] Layout service fallback ({e})", flush=True)
        return {}


def _match_yolo_box(box: list, yolo_figs: list, crop_count_on_page: int = 1):
    """Chon box DocLayout-YOLO khop chat voi box Gemini (IoU >= 0.40; tranh gop nhieu hinh nho thanh 1 khung lon)."""
    if not yolo_figs:
        return None
    gy1, gx1, gy2, gx2 = box
    g_area = max(1.0, (gy2 - gy1) * (gx2 - gx1))
    best, best_iou = None, 0.0
    for f in yolo_figs:
        fy1, fx1, fy2, fx2 = f["box_2d"]
        iy1, ix1 = max(gy1, fy1), max(gx1, fx1)
        iy2, ix2 = min(gy2, fy2), min(gx2, fx2)
        inter = max(0.0, iy2 - iy1) * max(0.0, ix2 - ix1)
        f_area = max(1.0, (fy2 - fy1) * (fx2 - fx1))
        iou = inter / (g_area + f_area - inter) if (g_area + f_area - inter) > 0 else 0.0
        contain = inter / g_area
        # Khop neu IoU >= 0.40, hoac box Gemini bi cat hut nam lot >= 70% ben trong box YOLO (vd Hinh 6)
        if (iou >= 0.40 and f_area <= 1.8 * g_area) or (contain >= 0.70 and f_area <= 2.5 * g_area):
            score = max(iou, contain * 0.9)
            if score > best_iou:
                best_iou = score
                best = f["box_2d"]
    return best


def _snap_yolo_box(img: Image.Image, yolo_box: list, max_expand: int = 18, pad_px: int = 8) -> tuple:
    """Mo rong nhẹ mep box YOLO neu co net muc bi cat ngang o bien, tranh cat xén chu thich/ky hieu."""
    w, h = img.size
    left = max(0, int(round(yolo_box[1] * w / 1000.0)))
    top = max(0, int(round(yolo_box[0] * h / 1000.0)))
    right = min(w, int(round(yolo_box[3] * w / 1000.0)))
    bottom = min(h, int(round(yolo_box[2] * h / 1000.0)))

    gray = img.convert("L")
    px = gray.load()

    def row_has_ink(y: int, x0: int, x1: int) -> bool:
        return any(px[x, y] < 210 for x in range(max(0, x0), min(w, x1)))

    def col_has_ink(x: int, y0: int, y1: int) -> bool:
        return any(px[x, y] < 210 for y in range(max(0, y0), min(h, y1)))

    # Chi mo rong neu ngay sat mep trong/ngoai dang co net muc (cat ngang ky tu)
    for _ in range(max_expand):
        if top > 0 and row_has_ink(top - 1, left, right):
            top -= 1
        else:
            break
    for _ in range(max_expand):
        if bottom < h and row_has_ink(bottom, left, right):
            bottom += 1
        else:
            break
    for _ in range(max_expand):
        if left > 0 and col_has_ink(left - 1, top, bottom):
            left -= 1
        else:
            break
    for _ in range(max_expand):
        if right < w and col_has_ink(right, top, bottom):
            right += 1
        else:
            break

    # Chi pad them trong vung nen trang, DUNG NGAY neu cham vao dong chu/hinh khac (tranh chem vao "Hinh 3", "Hinh 5"...)
    for _ in range(pad_px):
        if top > 0 and not row_has_ink(top - 1, left, right):
            top -= 1
        else:
            break
    for _ in range(pad_px):
        if bottom < h and not row_has_ink(bottom, left, right):
            bottom += 1
        else:
            break
    for _ in range(pad_px):
        if left > 0 and not col_has_ink(left - 1, top, bottom):
            left -= 1
        else:
            break
    for _ in range(pad_px):
        if right < w and not col_has_ink(right, top, bottom):
            right += 1
        else:
            break

    return (left, top, right, bottom)


def _looks_like_text_paragraph(crop_img: Image.Image) -> bool:
    """Phat hien vung fallback bi cat nham vao doan chu nhieu dong (khong co net ve dai lien tuc)."""
    gray = crop_img.convert("L")
    cw, ch = gray.size
    if cw < 40 or ch < 40:
        return False
    px = gray.load()
    # Kiem tra xem co duong net ve dai lien tuc (>= 35% chieu rong hoac chieu cao) khong
    min_h_run = max(18, int(cw * 0.35))
    for y in range(ch):
        run = 0
        for x in range(cw):
            if px[x, y] < 190:
                run += 1
                if run >= min_h_run:
                    return False
            else:
                run = 0
    min_v_run = max(18, int(ch * 0.35))
    for x in range(cw):
        run = 0
        for y in range(ch):
            if px[x, y] < 190:
                run += 1
                if run >= min_v_run:
                    return False
            else:
                run = 0
    # Dem so bang chu ngang tach biet
    row_has = [any(px[x, y] < 200 for x in range(cw)) for y in range(ch)]
    bands = sum(1 for i in range(len(row_has)) if row_has[i] and (i == 0 or not row_has[i - 1]))
    return bands >= 3


def prepare_cropped_images(crops: list, upright_images: list, out_dir: str, yolo_pages: dict = None) -> tuple:
    """Cat cac hinh theo DocLayout-YOLO (neu khop) hoac bam net muc thong minh quanh box_2d."""
    saved = {}
    positions = {}
    if not crops or not upright_images:
        return saved, positions

    for item in crops:
        try:
            hid = int(item.get("id"))
            page_no = int(item.get("anh_so", 1))
            page_idx = page_no - 1
            box = item.get("box_2d") or []
            if page_idx < 0 or page_idx >= len(upright_images) or len(box) != 4:
                continue
            ymin, xmin, ymax, xmax = [float(v) for v in box]
            if ymax <= ymin or xmax <= xmin:
                continue

            img = upright_images[page_idx]
            w, h = img.size
            page_layout = (yolo_pages or {}).get(page_no) or {}
            yolo_figs = page_layout.get("figures", []) if isinstance(page_layout, dict) else page_layout
            yolo_tables = page_layout.get("tables", []) if isinstance(page_layout, dict) else []
            yolo_box = _match_yolo_box([ymin, xmin, ymax, xmax], yolo_figs)
            if yolo_box:
                left, top, right, bottom = _snap_yolo_box(img, yolo_box)
                for yf in yolo_figs:
                    if yf["box_2d"] == yolo_box:
                        positions[hid] = yf.get("position", "center")
                        break
                print(f"[render] Crop {hid} snapped via DocLayout-YOLO ({positions.get(hid, 'center')}): {(left, top, right, bottom)}", flush=True)
            else:
                # Neu box fallback trung voi bang so lieu da duoc YOLO nhan dien la table -> bo qua (tranh cat trung bang thanh anh)
                g_area = max(1.0, (ymax - ymin) * (xmax - xmin))
                is_table_overlap = False
                for tb in yolo_tables:
                    ty1, tx1, ty2, tx2 = tb["box_2d"]
                    inter = max(0.0, min(ymax, ty2) - max(ymin, ty1)) * max(0.0, min(xmax, tx2) - max(xmin, tx1))
                    if inter / g_area >= 0.50:
                        is_table_overlap = True
                        break
                if is_table_overlap:
                    print(f"[render] Crop {hid} rejected (overlaps YOLO table)", flush=True)
                    continue
                left, top, right, bottom = _refine_crop_box(img, ymin, xmin, ymax, xmax)
            if right - left < 10 or bottom - top < 10:
                continue

            crop_img = _clean_crop_background(img.crop((left, top, right, bottom)))
            if not yolo_box and _looks_like_text_paragraph(crop_img):
                print(f"[render] Crop {hid} rejected (fallback looks like text paragraph)", flush=True)
                continue
            crop_path = os.path.join(out_dir, f"hinh_{hid}.png")
            # Gan DPI tuong duong kho A4 (~20 cm) de giu dung ty le kich thuoc thuc te khi chen vao Word
            page_dpi = max(72, int(round(w / (20.0 / 2.54))))
            crop_img.save(crop_path, format="PNG", dpi=(page_dpi, page_dpi))
            saved[hid] = crop_path
        except Exception as e:
            print(f"[render] Crop warning for {item}: {e}", flush=True)
    return saved, positions


def _fix_latex_control_chars(text: str) -> str:
    """Khoi phuc ky tu dieu khien bi JSON unescape nham tu LaTeX (\\f, \\b, \\t, \\r) va chuan hoa ky hieu song song."""
    text = text.replace("\x0c", "\\f").replace("\x08", "\\b")
    text = re.sub(r"\t(?=(?:ext|imes|an|heta|riangle|au|frac|o\b))", r"\\t", text)
    text = re.sub(r"\r(?=(?:ight|ho))", r"\\r", text)
    text = text.replace("\\parallel", "//")
    return text


def _relocate_mismatched_figures(markdown: str) -> str:
    """Neu Gemini dat [HÌNH k] o cuoi cau/phan thay vi ngay canh doan co chu '(Hình k)' / 'Hình k', tu dong keo ve dung doan do."""
    pat_only = re.compile(r"^\s*\[H[ÌI]NH\s+(\d+)(?:\s*:[^\]]*)?\]\s*$", re.IGNORECASE)
    pat_any = re.compile(r"\[H[ÌI]NH\s+(\d+)(?:\s*:[^\]]*)?\]", re.IGNORECASE)
    bare_lbl = re.compile(r"^\s*(?:\*{0,2})H[ìi]nh\s+\d+\.?(?:\*{0,2})\s*$", re.IGNORECASE)
    lines = markdown.splitlines()
    # Thu thap cac [HÌNH k] dung doc lap hoac bi goi vao bang rac | Hình k | [HÌNH k] |
    standalone = []
    for idx, ln in enumerate(lines):
        m = pat_only.match(ln)
        if m:
            standalone.append((idx, int(m.group(1)), ln.strip()))
        elif ln.lstrip().startswith("|"):
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if len(cells) == 2:
                m0, m1 = pat_only.match(cells[0]), pat_only.match(cells[1])
                other = cells[0] if m1 else (cells[1] if m0 else None)
                mm = m1 or m0
                if mm and (not other or bare_lbl.match(other)):
                    standalone.append((idx, int(mm.group(1)), mm.group(0)))
    if not standalone:
        return markdown

    to_remove = set()
    inserts = {}
    for idx, hid, raw_tag in standalone:
        # Kiem tra xem dong ngay phia tren (trong 2 dong) co nhac toi Hinh k khong
        near_ok = False
        for k in range(max(0, idx - 2), idx):
            if not lines[k].lstrip().startswith("|") and re.search(rf"\bH[ìi]nh\s*{hid}\b", lines[k], re.IGNORECASE) and not bare_lbl.match(lines[k]):
                near_ok = True
                break
        if near_ok:
            continue
        # Tim dong nao trong bai nhac toi "Hinh k" (va khong nam trong bang 2 cot san)
        target_idx = None
        for j, cand in enumerate(lines):
            if j == idx or j in to_remove:
                continue
            if re.search(rf"\bH[ìi]nh\s*{hid}\b", cand, re.IGNORECASE) and not cand.lstrip().startswith("|") and not bare_lbl.match(cand):
                target_idx = j
                break
        if target_idx is not None:
            to_remove.add(idx)
            inserts.setdefault(target_idx, []).append(raw_tag.strip())

    if not to_remove:
        return markdown

    out = []
    for idx, ln in enumerate(lines):
        if idx in to_remove:
            continue
        out.append(ln)
        if idx in inserts:
            for tag in inserts[idx]:
                out.append("")
                out.append(tag)
                out.append("")

    # Don header bang | | | / |---|---| bi bo vo neu tat ca cac dong ben duoi da bi xoa
    cleaned = []
    i = 0
    while i < len(out):
        if i + 1 < len(out) and out[i].strip() == "| | |" and out[i + 1].strip() == "|---|---|":
            nxt = out[i + 2].strip() if i + 2 < len(out) else ""
            if not nxt.startswith("|"):
                i += 2
                continue
        cleaned.append(out[i])
        i += 1
    return "\n".join(cleaned)


def embed_crops_in_markdown(markdown: str, crop_paths: dict, crop_positions: dict = None) -> str:
    markdown = _fix_latex_control_chars(markdown)
    # Thu nghiem tat _relocate_mismatched_figures khi dung Set-of-Marks (khung do danh so [1], [2]... tren anh)
    pat = re.compile(r"\[H[ÌI]NH\s+(\d+)(?:\s*:[^\]]*)?\]", re.IGNORECASE)
    br_pat = re.compile(r"(?:\s*<br\s*/?>\s*)+", re.IGNORECASE)
    used_hids = set()
    out_lines = []
    for line in markdown.splitlines():
        if line.lstrip().startswith("|"):
            # Neu YOLO xac dinh hinh o giua (position == "center") ma Gemini dat nham vao bang 2 cot | text | [HÌNH n] | -> tach xuong dong rieng
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) == 2 and crop_positions:
                m0 = pat.search(cells[0])
                m1 = pat.search(cells[1])
                if (m1 and not m0 and crop_positions.get(int(m1.group(1))) == "center") or (m0 and not m1 and crop_positions.get(int(m0.group(1))) == "center"):
                    hid = int((m1 or m0).group(1))
                    txt_part = cells[0] if m1 else cells[1]
                    if hid in crop_paths:
                        while out_lines and (out_lines[-1].strip() in ("| | |", "|---|---|", "")):
                            out_lines.pop()
                        out_lines.append("")
                        out_lines.append(br_pat.sub("\n\n", txt_part))
                        if hid not in used_hids:
                            used_hids.add(hid)
                            out_lines.append("")
                            out_lines.append(f"![]({crop_paths[hid]})")
                        out_lines.append("")
                        continue
            line = br_pat.sub("\ue001", line)
            if crop_paths:
                def _sub_tbl_fig(m):
                    h_i = int(m.group(1))
                    if h_i not in crop_paths:
                        return m.group(0)
                    if h_i in used_hids:
                        return f"Hình {h_i}"
                    used_hids.add(h_i)
                    return f"![]({crop_paths[h_i]})"
                line = pat.sub(_sub_tbl_fig, line)
            out_lines.append(line)
        else:
            m_only = pat.fullmatch(line.strip())
            if m_only and crop_paths and crop_positions:
                hid = int(m_only.group(1))
                if hid in used_hids:
                    continue
                pos = crop_positions.get(hid, "center")
                if hid in crop_paths and pos in ("right", "left"):
                    # Xoa dong chu thich tro troi kieu "Hinh 2" / "Hinh 6" ngay phia tren [HÌNH k] (neu co)
                    bare_fig_pat = re.compile(r"^\s*(?:\*{0,2})H[ìi]nh\s+\d+\.?(?:\*{0,2})\s*$", re.IGNORECASE)
                    while out_lines and (not out_lines[-1].strip() or bare_fig_pat.match(out_lines[-1])):
                        out_lines.pop()
                    # Tim doan de bai phia tren (co the co bang A/B/C/D hoac cac dong A. B. C. D. o giua) de ghep thanh hang 2 cot voi hinh
                    opt_line_pat = re.compile(r"^\s*(?:\*\*)?[A-D]\.(?:\*\*)?\s+")
                    idx = len(out_lines) - 1
                    while idx >= 0 and not out_lines[idx].strip():
                        idx -= 1
                    opt_start = idx + 1
                    while idx >= 0 and (out_lines[idx].lstrip().startswith("|") or opt_line_pat.match(out_lines[idx])):
                        idx -= 1
                    has_opt_tbl = (idx + 1 < opt_start) and any(
                        re.search(r"\b[A-D]\.", out_lines[k]) for k in range(idx + 1, opt_start)
                    )
                    stem_scan = idx if has_opt_tbl else (opt_start - 1)
                    while stem_scan >= 0 and not out_lines[stem_scan].strip():
                        stem_scan -= 1
                    if stem_scan >= 0 and not out_lines[stem_scan].lstrip().startswith("|") and not out_lines[stem_scan].lstrip().startswith("#"):
                        stem_txt = out_lines[stem_scan].strip()
                        tbl_row = (
                            f"| {stem_txt} | ![]({crop_paths[hid]}) |"
                            if pos == "right"
                            else f"| ![]({crop_paths[hid]}) | {stem_txt} |"
                        )
                        used_hids.add(hid)
                        out_lines[stem_scan:stem_scan + 1] = ["", "| | |", "|---|---|", tbl_row, ""]
                        continue
            if crop_paths:
                inline_hids = [int(m.group(1)) for m in pat.finditer(line) if int(m.group(1)) in crop_paths]
                if inline_hids:
                    clean_line = pat.sub(lambda m: f"Hình {int(m.group(1))}" if int(m.group(1)) in crop_paths else m.group(0), line).strip()
                    fresh_hids = [h_i for h_i in inline_hids if h_i not in used_hids]
                    if not fresh_hids:
                        out_lines.append(clean_line)
                        continue
                    if len(fresh_hids) == 1 and crop_positions and crop_positions.get(fresh_hids[0]) in ("right", "left"):
                        hid = fresh_hids[0]
                        pos = crop_positions[hid]
                        tbl_row = (
                            f"| {clean_line} | ![]({crop_paths[hid]}) |"
                            if pos == "right"
                            else f"| ![]({crop_paths[hid]}) | {clean_line} |"
                        )
                        used_hids.add(hid)
                        out_lines.extend(["", "| | |", "|---|---|", tbl_row, ""])
                        continue
                    out_lines.append(clean_line)
                    for hid in fresh_hids:
                        used_hids.add(hid)
                        out_lines.extend(["", f"![]({crop_paths[hid]})", ""])
                    continue
            out_lines.append(line)

    # Fallback an toan: neu Gemini tra ve crop id trong hinh_anh nhung quen ghi tag [HÌNH k] trong markdown -> tu tim doan co chu "Hinh k" de chen
    if crop_paths:
        missing_hids = sorted(h_i for h_i in crop_paths if h_i not in used_hids)
        for hid in missing_hids:
            pos = (crop_positions or {}).get(hid, "center")
            for idx, ln in enumerate(out_lines):
                if not ln.lstrip().startswith("|") and re.search(rf"\bH[ìi]nh\s*{hid}\b", ln, re.IGNORECASE):
                    if pos in ("right", "left"):
                        tbl_row = (
                            f"| {ln.strip()} | ![]({crop_paths[hid]}) |"
                            if pos == "right"
                            else f"| ![]({crop_paths[hid]}) | {ln.strip()} |"
                        )
                        out_lines[idx:idx + 1] = ["", "| | |", "|---|---|", tbl_row, ""]
                    else:
                        out_lines[idx:idx + 1] = [ln, "", f"![]({crop_paths[hid]})", ""]
                    used_hids.add(hid)
                    break

    return "\n".join(out_lines)


def md_to_docx(markdown: str, title: str, out_path: str) -> None:
    cmd = [
        "pandoc",
        "-f", "markdown+tex_math_dollars+hard_line_breaks+pipe_tables-fancy_lists-implicit_figures",
        "-t", "docx",
        "-o", out_path,
    ]
    if os.path.exists(REFERENCE_DOCX):
        cmd += ["--reference-doc", REFERENCE_DOCX]
    if title:
        cmd += ["--metadata", f"title={title}"]
    subprocess.run(cmd, input=markdown.encode("utf-8"), check=True,
                   capture_output=True, timeout=120)


def _set_table_no_border(table):
    tblPr = table._tbl.tblPr
    tblBorders = tblPr.find(qn("w:tblBorders"))
    if tblBorders is not None:
        tblPr.remove(tblBorders)
    tblBorders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        b = OxmlElement(f"w:{side}")
        b.set(qn("w:val"), "none")
        tblBorders.append(b)
    tblPr.append(tblBorders)


def _set_table_black_border(table):
    tblPr = table._tbl.tblPr
    tblBorders = tblPr.find(qn("w:tblBorders"))
    if tblBorders is not None:
        tblPr.remove(tblBorders)
    tblBorders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        b = OxmlElement(f"w:{side}")
        b.set(qn("w:val"), "single")
        b.set(qn("w:sz"), "4")
        b.set(qn("w:space"), "0")
        b.set(qn("w:color"), "000000")
        tblBorders.append(b)
    tblPr.append(tblBorders)


def _set_cell_no_border(cell):
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = tcPr.find(qn("w:tcBorders"))
    if tcBorders is not None:
        tcPr.remove(tcBorders)
    tcBorders = OxmlElement("w:tcBorders")
    for side in ("top", "left", "bottom", "right"):
        b = OxmlElement(f"w:{side}")
        b.set(qn("w:val"), "none")
        tcBorders.append(b)
    tcPr.append(tcBorders)


def _set_cell_margins(cell, top=20, bottom=20, left=40, right=40):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = tcPr.find(qn("w:tcMar"))
    if tcMar is not None:
        tcPr.remove(tcMar)
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def _add_formatted_runs(paragraph, text: str, font_size_pt: float, default_bold: bool = False):
    """Parse **bold** and *italic* markers in header lines into Word runs."""
    tokens = re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*)", text)
    for tok in tokens:
        if not tok:
            continue
        is_bold = default_bold
        is_italic = False
        content = tok
        if tok.startswith("**") and tok.endswith("**") and len(tok) > 4:
            content = tok[2:-2]
            is_bold = True
        elif tok.startswith("*") and tok.endswith("*") and len(tok) > 2:
            content = tok[1:-1]
            is_italic = True
        run = paragraph.add_run(content)
        run.bold = is_bold
        run.italic = is_italic
        run.font.name = "Times New Roman"
        run.font.size = Pt(font_size_pt)


def _normalize_exam_markdown(md: str) -> str:
    """Don dau | thua quanh hinh/1-cot va dam bao moi y A/B/C/D, a/b/c/d, Cau, PHAN la doan doc lap."""
    md = _fix_latex_control_chars(md)
    cleaned_lines = []
    for raw_ln in md.splitlines():
        st = raw_ln.strip()
        if st == "|":
            continue
        # Neu dong chi co 1 o dang | ... | (khong phai bang nhieu cot) -> bo dau | o 2 dau
        if st.startswith("|") and st.endswith("|") and st.count("|") == 2:
            inner = st[1:-1].strip()
            if not re.match(r"^:?-{2,}:?$", inner):
                cleaned_lines.append(inner)
                continue
        # Neu dong co [HÌNH ...] va dau | phan tach dung 2 cot nhung thieu dau | dau dong / header bang
        if "|" in st and st.count("|") <= 3 and re.search(r"\[H[ÌI]NH\s+\d+", st, re.IGNORECASE):
            row_ln = st if st.startswith("|") else ("| " + st)
            if not row_ln.endswith("|"):
                row_ln += " |"
            prev_clean = cleaned_lines[-1].strip() if cleaned_lines else ""
            if not prev_clean.startswith("|"):
                cleaned_lines.extend(["", "| | |", "|---|---|"])
            cleaned_lines.append(row_ln)
            continue
        cleaned_lines.append(raw_ln)

    lines = cleaned_lines
    out = []
    pat = re.compile(
        r"^\s*(?:\*\*)?(?:[A-D]\.|[a-d]\)|Câu\s+\d+|Bài\s+\d+|PHẦN\s+[IVXLC0-9]+|---\s*HẾT\s*---|—\s*HẾT\s*—)",
        re.IGNORECASE,
    )

    def _pipe_cols(ln: str) -> int:
        s = ln.strip()
        if not s.startswith("|"):
            return 0
        if s.endswith("|"):
            s = s[1:-1]
        else:
            s = s[1:]
        return len(s.split("|"))

    prev_tbl_cols = 0
    for idx, line in enumerate(lines):
        st = line.strip()
        if st.startswith("|"):
            cur_cols = _pipe_cols(st)
            prev_line = out[-1].strip() if out else ""
            is_sep = bool(re.match(r"^\|[\s:\-|]+$", st)) and "-" in st
            # Neu dang trong bang ma doi so cot (vd 2 cot hinh -> 4 cot A/B/C/D) -> ngat thanh bang moi
            if prev_line.startswith("|") and prev_tbl_cols and cur_cols != prev_tbl_cols:
                out.append("")
                if not is_sep and cur_cols >= 2:
                    out.append("|" + " |".join([""] * cur_cols) + "|")
                    out.append("|" + "|".join(["---"] * cur_cols) + "|")
            elif (not prev_line.startswith("|")) and prev_line:
                out.append("")
                if not is_sep and cur_cols >= 2 and not (idx + 1 < len(lines) and re.match(r"^\|[\s:\-|]+$", lines[idx + 1].strip()) and "-" in lines[idx + 1]):
                    out.append("|" + " |".join([""] * cur_cols) + "|")
                    out.append("|" + "|".join(["---"] * cur_cols) + "|")
            prev_tbl_cols = cur_cols
            out.append(line)
            continue

        prev_tbl_cols = 0
        if idx > 0 and st:
            prev = lines[idx - 1].strip()
            if prev and not prev.startswith("|") and pat.match(line):
                out.append("")
        out.append(line)
    return "\n".join(out)


def _replace_nl_token_with_br(paragraph, token: str = "\ue001"):
    """Doi ky tu danh dau xuong dong trong o bang thanh <w:br/> (va <w:tab/> neu bat dau y con) ma khong mat cong thuc LaTeX."""
    sub_pat = re.compile(r"^(?:[A-D]\.|[a-d]\)|\d+\))\s+")
    for t_el in list(paragraph._p.iter(qn("w:t"))):
        txt = t_el.text or ""
        if token not in txt:
            continue
        parts = txt.split(token)
        parent = t_el.getparent()
        idx = list(parent).index(t_el)
        parent.remove(t_el)
        for pi, part in enumerate(parts):
            if pi > 0:
                br = OxmlElement("w:br")
                parent.insert(idx, br)
                idx += 1
                if sub_pat.match(part.lstrip()):
                    tab = OxmlElement("w:tab")
                    parent.insert(idx, tab)
                    idx += 1
            new_t = OxmlElement("w:t")
            if part.startswith(" ") or part.endswith(" "):
                new_t.set(qn("xml:space"), "preserve")
            new_t.text = part
            parent.insert(idx, new_t)
            idx += 1


def _inline_to_anchor_wrap_square(drawing_el, target_cx_emu: int, v_offset_emu: int = 0, h_align: str = "right"):
    """Chuyen <wp:inline> thanh <wp:anchor> can trai/phai + Wrap Square de chu om quanh anh nhu Word goc."""
    inline = drawing_el.find(qn("wp:inline"))
    if inline is None:
        return
    anchor = OxmlElement("wp:anchor")
    dist_l = "114300" if h_align == "right" else "0"
    dist_r = "0" if h_align == "right" else "114300"
    for k, v in (
        ("distT", "0"), ("distB", "0"), ("distL", dist_l), ("distR", dist_r),
        ("simplePos", "0"), ("relativeHeight", "251658240"), ("behindDoc", "0"),
        ("locked", "0"), ("layoutInCell", "1"), ("allowOverlap", "1"),
    ):
        anchor.set(k, v)

    simple_pos = OxmlElement("wp:simplePos")
    simple_pos.set("x", "0")
    simple_pos.set("y", "0")
    anchor.append(simple_pos)

    pos_h = OxmlElement("wp:positionH")
    pos_h.set("relativeFrom", "margin")
    align_el = OxmlElement("wp:align")
    align_el.text = h_align
    pos_h.append(align_el)
    anchor.append(pos_h)

    pos_v = OxmlElement("wp:positionV")
    pos_v.set("relativeFrom", "paragraph")
    v_off = OxmlElement("wp:posOffset")
    v_off.text = str(v_offset_emu)
    pos_v.append(v_off)
    anchor.append(pos_v)

    extent = inline.find(qn("wp:extent"))
    if extent is not None:
        try:
            cx = int(extent.get("cx", str(target_cx_emu)))
            cy = int(extent.get("cy", "0"))
            # Giu dung kich thuoc thuc theo DPI, chi gioi han trong [2.5 cm, 6.0 cm]
            clamped_cx = min(max(cx, Cm(2.5)), target_cx_emu)
            if cx > 0 and cy > 0 and clamped_cx != cx:
                extent.set("cx", str(int(clamped_cx)))
                extent.set("cy", str(int(cy * (clamped_cx / float(cx)))))
        except Exception:
            pass
        anchor.append(extent)

    for tag in ("wp:effectExtent", "wp:docPr", "wp:cNvGraphicFramePr"):
        el = inline.find(qn(tag))
        if el is not None:
            anchor.append(el)

    wrap_sq = OxmlElement("wp:wrapSquare")
    wrap_sq.set("wrapText", "bothSides")
    anchor.append(wrap_sq)

    graphic = inline.find(qn("a:graphic"))
    if graphic is not None:
        anchor.append(graphic)

    drawing_el.remove(inline)
    drawing_el.append(anchor)


def format_docx_exam(docx_path: str, exam_header: dict = None) -> None:
    """Chinh bo cuc file Word chuan de thi Viet Nam (A4, Times New Roman, header 2 cot, can giua anh)."""
    doc = Document(docx_path)

    # 1. Kho A4 + le chuan de thi Viet Nam (17.5 cm vung in)
    for sec in doc.sections:
        sec.page_width = Cm(21.0)
        sec.page_height = Cm(29.7)
        sec.top_margin = Cm(1.5)
        sec.bottom_margin = Cm(1.5)
        sec.left_margin = Cm(2.0)
        sec.right_margin = Cm(1.5)

    # 2. Font mac dinh Times New Roman 12pt (chuan de thi & van ban Bo GD&DT)
    try:
        normal = doc.styles["Normal"]
        normal.font.name = "Times New Roman"
        normal.font.size = Pt(12)
        rPr = normal.element.get_or_add_rPr()
        rFonts = rPr.find(qn("w:rFonts"))
        if rFonts is None:
            rFonts = OxmlElement("w:rFonts")
            rPr.insert(0, rFonts)
        for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            rFonts.set(qn(attr), "Times New Roman")
    except Exception:
        pass

    # 3. Can chinh bang (xoa hang header rong cua Pandoc, bo vien bang dap an A/B/C/D va bang chu-trai/hinh-phai)
    printable_w = Cm(17.5)
    opt_cell_pat = re.compile(r"^\s*(?:[A-D]\.|[a-d]\)|\(\d+\))")
    for tbl in doc.tables:
        if not tbl.rows:
            continue
        first_row_has_drawing = any(c._tc.findall(".//" + qn("w:drawing")) for c in tbl.rows[0].cells)
        first_row_txt = "".join("".join(c._tc.itertext()) for c in tbl.rows[0].cells).strip()
        if len(tbl.rows) > 1 and not first_row_has_drawing and not first_row_txt:
            tbl._tbl.remove(tbl.rows[0]._tr)
        if not tbl.rows:
            continue

        has_img_tbl = any(
            bool(c._tc.findall(".//" + qn("w:drawing")))
            for r in tbl.rows for c in r.cells
        )
        is_opt_tbl = any(
            opt_cell_pat.match((c.text or "").strip())
            for r in tbl.rows for c in r.cells
        )
        is_layout_tbl = has_img_tbl or is_opt_tbl
        ncols = len(tbl.columns) if tbl.columns else 1

        # Neu la bang 2 cot gom 1 o chu + 1 o anh:
        # - Neu doan chu dai (>= 280 ky tu, nhu Cau IV.1) -> chuyen thanh anh noi Wrap Square de chu om quanh va bung rong duoi day anh
        # - Neu doan chu ngan (< 280 ky tu, nhu Cau 2 bien bao 50) -> giu nguyen bang 2 cot khong vien de khong de len bang A/B/C/D ben duoi
        if has_img_tbl and ncols == 2 and len(tbl.rows) == 1 and len(tbl.rows[0].cells) >= 2:
            c0_draw = tbl.rows[0].cells[0]._tc.findall(".//" + qn("w:drawing"))
            c1_draw = tbl.rows[0].cells[1]._tc.findall(".//" + qn("w:drawing"))
            if bool(c0_draw) != bool(c1_draw):
                img_col_idx = 1 if c1_draw else 0
                txt_col_idx = 1 - img_col_idx
                txt_cell = tbl.rows[0].cells[txt_col_idx]
                txt_len = len("".join(p.text or "" for p in txt_cell.paragraphs).strip())
                if txt_len >= 280:
                    h_align = "right" if img_col_idx == 1 else "left"
                    img_cell = tbl.rows[0].cells[img_col_idx]
                    drawing_els = img_cell._tc.findall(".//" + qn("w:drawing"))
                    if drawing_els and txt_cell.paragraphs:
                        _inline_to_anchor_wrap_square(drawing_els[0], target_cx_emu=int(Cm(5.8)), v_offset_emu=0, h_align=h_align)
                        anchor_run = OxmlElement("w:r")
                        anchor_run.append(drawing_els[0])
                        tbl_parent = tbl._tbl.getparent()
                        tbl_idx = list(tbl_parent).index(tbl._tbl)
                        sub_cell_pat = re.compile(r"^(?:[A-D]\.|[a-d]\)|\d+\))\s+")
                        for pi, cp in enumerate(list(txt_cell.paragraphs)):
                            _replace_nl_token_with_br(cp)
                            cp.alignment = WD_ALIGN_PARAGRAPH.LEFT
                            cp.paragraph_format.space_before = Pt(1)
                            cp.paragraph_format.space_after = Pt(1.5)
                            cp.paragraph_format.line_spacing = 1.15
                            cp.paragraph_format.tab_stops.add_tab_stop(Cm(0.5))
                            if sub_cell_pat.match((cp.text or "").lstrip()):
                                cp.paragraph_format.first_line_indent = Cm(0.5)
                            for r in cp.runs:
                                r.font.name = "Times New Roman"
                                if not r.font.size:
                                    r.font.size = Pt(12)
                            if pi == 0:
                                p_pr = cp._p.find(qn("w:pPr"))
                                insert_pos = (list(cp._p).index(p_pr) + 1) if p_pr is not None else 0
                                cp._p.insert(insert_pos, anchor_run)
                            tbl_parent.insert(tbl_idx + pi, cp._p)
                        tbl_parent.remove(tbl._tbl)
                        continue

        if is_layout_tbl:
            _set_table_no_border(tbl)
        else:
            _set_table_black_border(tbl)
        tbl.alignment = WD_TABLE_ALIGNMENT.LEFT if is_layout_tbl else WD_TABLE_ALIGNMENT.CENTER
        tbl.autofit = False
        ncols = len(tbl.columns) if tbl.columns else 1

        col_widths = [int(printable_w / ncols)] * ncols
        if has_img_tbl and ncols == 2 and len(tbl.rows[0].cells) >= 2:
            img_col_idx = 1 if any(len(r.cells) >= 2 and r.cells[1]._tc.findall(".//" + qn("w:drawing")) for r in tbl.rows) else 0
            img_w_emu = Cm(4.0)
            for ext in tbl.rows[0].cells[img_col_idx]._tc.findall(".//" + qn("wp:extent")):
                try:
                    cx = int(ext.get("cx", str(Cm(4.0))))
                    cy = int(ext.get("cy", "0"))
                    target_cx = min(max(cx, Cm(2.5)), Cm(6.0))
                    if cx > 0 and cy > 0 and target_cx != cx:
                        ext.set("cx", str(int(target_cx)))
                        ext.set("cy", str(int(cy * (target_cx / float(cx)))))
                    img_w_emu = target_cx
                except Exception:
                    pass
            img_col_w = int(img_w_emu + Cm(0.25))
            txt_col_w = int(printable_w - img_col_w)
            col_widths = [txt_col_w, img_col_w] if img_col_idx == 1 else [img_col_w, txt_col_w]

        for row in tbl.rows:
            for ci, cell in enumerate(row.cells):
                cell.width = col_widths[ci] if ci < len(col_widths) else int(printable_w / ncols)
                if is_layout_tbl:
                    _set_cell_no_border(cell)
                    _set_cell_margins(cell, top=15, bottom=15, left=0 if ci == 0 else 30, right=30)
                else:
                    _set_cell_margins(cell, top=40, bottom=40, left=60, right=60)
                cell_has_img = bool(cell._tc.findall(".//" + qn("w:drawing")))
                sub_cell_pat = re.compile(r"^(?:[A-D]\.|[a-d]\)|\d+\))\s+")
                for cp in cell.paragraphs:
                    _replace_nl_token_with_br(cp)
                    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER if cell_has_img else WD_ALIGN_PARAGRAPH.LEFT
                    cp.paragraph_format.left_indent = Cm(0)
                    cp.paragraph_format.first_line_indent = Cm(0)
                    cp.paragraph_format.space_before = Pt(1)
                    cp.paragraph_format.space_after = Pt(1.5)
                    cp.paragraph_format.line_spacing = 1.15
                    if not cell_has_img and has_img_tbl:
                        cp.paragraph_format.tab_stops.add_tab_stop(Cm(0.5))
                        if sub_cell_pat.match((cp.text or "").lstrip()):
                            cp.paragraph_format.first_line_indent = Cm(0.5)
                    for r in cp.runs:
                        r.font.name = "Times New Roman"
                        if not r.font.size:
                            r.font.size = Pt(12 if is_layout_tbl else 11.5)

    # 4. Can chinh cac doan van & hinh anh
    max_img_emu = int(Cm(11.0))
    opt_para_pat = re.compile(r"^(?:[A-D]\.|[a-d]\)|\d+\))\s+")
    center_para_pat = re.compile(r"^(?:ĐÁP ÁN|HƯỚNG DẪN CHẤM|[-–—]+\s*HẾT\s*[-–—]+)$", re.IGNORECASE)
    part_para_pat = re.compile(r"^PHẦN\s+[IVXLC0-9]+\b", re.IGNORECASE)

    for p in doc.paragraphs:
        _replace_nl_token_with_br(p)
        txt = (p.text or "").strip()
        has_drawing = bool(p._p.findall(".//" + qn("wp:inline")))
        has_soft_br = bool(p._p.findall(".//" + qn("w:br")))

        if has_drawing:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(3)
            p.paragraph_format.space_after = Pt(3)
            for extent in p._p.findall(".//" + qn("wp:extent")):
                try:
                    cx = int(extent.get("cx", "0"))
                    cy = int(extent.get("cy", "0"))
                    if cx > max_img_emu and cy > 0:
                        ratio = max_img_emu / float(cx)
                        extent.set("cx", str(max_img_emu))
                        extent.set("cy", str(int(cy * ratio)))
                except Exception:
                    pass
        elif center_para_pat.match(txt):
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after = Pt(4)
        elif part_para_pat.match(txt):
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.line_spacing = 1.15
        elif opt_para_pat.match(txt):
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.left_indent = Cm(0)
            p.paragraph_format.first_line_indent = Cm(0.5)
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(1.5)
            p.paragraph_format.line_spacing = 1.15
        else:
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if has_soft_br else WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.space_before = Pt(1.5)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.line_spacing = 1.15

        for r in p.runs:
            r.font.name = "Times New Roman"
            if not r.font.size:
                r.font.size = Pt(12)

    # 5. Chen header 2 cot giong de thi giay neu co
    if exam_header and (exam_header.get("left") or exam_header.get("right")):
        left_txt = (exam_header.get("left") or "").strip()
        right_txt = (exam_header.get("right") or "").strip()
        table = doc.add_table(rows=1, cols=2)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False

        widths = [Cm(7.0), Cm(10.5)]
        texts = [left_txt, right_txt]
        for idx, cell in enumerate(table.rows[0].cells):
            cell.width = widths[idx]
            _set_cell_no_border(cell)
            _set_cell_margins(cell, top=0, bottom=40, left=20, right=20)
            raw_lines = texts[idx].splitlines()
            has_md_fmt = any("**" in ln or "*" in ln for ln in raw_lines)
            cp = cell.paragraphs[0]
            for li, line in enumerate(raw_lines):
                if li > 0:
                    cp = cell.add_paragraph()
                cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                cp.paragraph_format.space_before = Pt(0)
                cp.paragraph_format.space_after = Pt(1.5)
                cp.paragraph_format.line_spacing = 1.1
                stripped = line.strip()
                if not stripped:
                    run = cp.add_run("")
                    run.font.size = Pt(6)
                elif has_md_fmt:
                    _add_formatted_runs(cp, stripped, 11 if idx == 0 else 11.5, default_bold=False)
                else:
                    _add_formatted_runs(cp, stripped, 11 if idx == 0 else 11.5, default_bold=True)

        # Di chuyen bang len dau tai lieu
        body = doc._body._body
        tbl_el = table._tbl
        body.remove(tbl_el)
        body.insert(0, tbl_el)

    doc.save(docx_path)


def docx_to_pdf(docx_path: str, out_dir: str) -> str:
    profile = tempfile.mkdtemp(prefix="lo-profile-")
    with SOFFICE_LOCK:
        subprocess.run(
            ["soffice", f"-env:UserInstallation=file://{profile}", "--headless",
             "--convert-to", "pdf", "--outdir", out_dir, docx_path],
            check=True, capture_output=True, timeout=180,
        )
    pdf = os.path.join(out_dir, os.path.splitext(os.path.basename(docx_path))[0] + ".pdf")
    if not os.path.exists(pdf):
        raise RuntimeError("LibreOffice khong tao duoc PDF")
    return pdf


def images_to_pdf(raw_images: list, upright_images: list) -> bytes:
    """Nhuong anh goc 100% lossless vao PDF bang img2pdf, giu dung kich thuoc anh + can le chuan 10mm."""
    if not upright_images:
        raise ValueError("Khong co anh")

    img_bytes_list = []
    for idx, im_dict in enumerate(raw_images or []):
        raw = base64.b64decode(im_dict["data"])
        orig = Image.open(io.BytesIO(raw))
        exif = orig.getexif() if hasattr(orig, "getexif") else {}
        orient = exif.get(274, 1) if exif else 1
        # Neu anh khong bi xoay EXIF va la JPEG/PNG chuan -> giu nguyen byte goc 100% khong nen lai
        if orient in (None, 1) and orig.format in ("JPEG", "PNG") and orig.mode in ("RGB", "L"):
            img_bytes_list.append(raw)
        else:
            buf_im = io.BytesIO()
            upright_images[idx].save(buf_im, format="PNG")
            img_bytes_list.append(buf_im.getvalue())

    margin = img2pdf.mm_to_pt(10)
    layout_fun = img2pdf.get_layout_fun(
        pagesize=None,
        fit=img2pdf.FitMode.into,
        border=(margin, margin),
    )
    return img2pdf.convert(img_bytes_list, layout_fun=layout_fun, rotation=img2pdf.Rotation.ifvalid)


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def render(payload: dict) -> dict:
    base = safe_name(payload.get("base_name", "de_thi"))
    files = []
    raw_images = payload.get("images") or []
    upright_images = decode_upright_images(raw_images)
    crops = payload.get("crops") or []
    yolo_pages = _fetch_yolo_figures(raw_images) if crops else {}

    with tempfile.TemporaryDirectory() as tmp:
        crop_paths, crop_positions = prepare_cropped_images(crops, upright_images, tmp, yolo_pages=yolo_pages)

        for doc in payload.get("documents", []):
            md = doc.get("markdown") or ""
            if not md.strip():
                continue
            md = _normalize_exam_markdown(md)
            md = embed_crops_in_markdown(md, crop_paths, crop_positions=crop_positions)
            name = f"{base}_{safe_name(doc.get('suffix', 'tai_lieu'))}"
            docx_path = os.path.join(tmp, name + ".docx")
            md_to_docx(md, doc.get("title", ""), docx_path)
            format_docx_exam(docx_path, doc.get("exam_header"))
            pdf_path = docx_to_pdf(docx_path, tmp)
            with open(docx_path, "rb") as f:
                files.append({"filename": name + ".docx", "mimeType": DOCX_MIME, "data": b64(f.read())})
            with open(pdf_path, "rb") as f:
                files.append({"filename": name + ".pdf", "mimeType": "application/pdf", "data": b64(f.read())})

        if upright_images:
            files.append({
                "filename": f"{base}_AnhGoc.pdf",
                "mimeType": "application/pdf",
                "data": b64(images_to_pdf(payload.get("images") or [], upright_images)),
            })
    return {"files": files}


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
        if self.path != "/render":
            return self._send(404, {"error": "not found"})
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            return self._send(413, {"error": "body rong hoac qua lon"})
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            self._send(200, render(payload))
        except subprocess.CalledProcessError as e:
            msg = (e.stderr or b"").decode("utf-8", "replace")[-2000:]
            self._send(500, {"error": f"{e.cmd[0]} loi: {msg}"})
        except Exception as e:  # noqa: BLE001
            self._send(500, {"error": str(e)})

    def log_message(self, fmt, *args):
        print("[render]", fmt % args, flush=True)


if __name__ == "__main__":
    print(f"LGH render service listening on :{PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
