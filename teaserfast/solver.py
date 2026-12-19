import io
import re
import os
import time
import logging
import warnings
import cv2
import numpy as np
from PIL import Image, ImageOps

logging.getLogger("RapidOCR").setLevel(logging.ERROR)
warnings.filterwarnings("ignore", message=".*text detection result is empty.*")

# ─── OCR ENGINES ──────────────────────────────────────────────
OCR_AVAILABLE = False
OCR_ENGINE    = None
try:
    from rapidocr import RapidOCR
    OCR_ENGINE = RapidOCR()
    OCR_AVAILABLE = True
    print("[solver] ✅ RapidOCR aktif", flush=True)
except Exception as e:
    print(f"[solver] ❌ RapidOCR gagal: {e}", flush=True)

EASY_AVAILABLE = False
EASY_READER    = None
try:
    import easyocr
    EASY_READER = easyocr.Reader(['ru', 'en'], gpu=False)
    EASY_AVAILABLE = True
    print("[solver] ✅ EasyOCR aktif", flush=True)
except Exception as e:
    print(f"[solver] ⚠️ EasyOCR tidak aktif: {e}", flush=True)


# ─── CONFIG ───────────────────────────────────────────────────
DEBUG = True
DEBUG_DIR = "debug_output"
WORK_MIN_WIDTH = 1600
MAX_UPSCALE    = 4.0
RESAMPLE = getattr(getattr(Image, "Resampling", Image), "LANCZOS")

DEFAULT_SOLVE_TIMEOUT_S = 75.0
MAX_BOXES_TOTAL         = 120
ANGLES                  = (0, -20, 20)

if DEBUG and not os.path.exists(DEBUG_DIR):
    os.makedirs(DEBUG_DIR)

def log(*args):
    if DEBUG:
        print("[solver]", *args, flush=True)


# ─── IMAGE HELPERS ────────────────────────────────────────────
def load_image(img_bytes):
    try:
        if isinstance(img_bytes, Image.Image):
            img = img_bytes.copy()
        else:
            img = Image.open(io.BytesIO(img_bytes))
        return ImageOps.exif_transpose(img).convert("RGB")
    except Exception as e:
        log("Image loading error:", e)
        return None


def prepare_working_image(img):
    w, h = img.size
    if w < 800:
        scale = min(MAX_UPSCALE, WORK_MIN_WIDTH / max(w, 1))
        scale = max(1.0, scale)
        img = img.resize((int(w * scale), int(h * scale)), RESAMPLE)
    else:
        scale = 1.0
    return img, scale


# ─── OCR WRAPPERS ─────────────────────────────────────────────
def _rapid_full(img_np):
    if not OCR_AVAILABLE or OCR_ENGINE is None:
        return []
    try:
        out = OCR_ENGINE(img_np)
    except Exception:
        return []

    boxes = txts = scores = None
    if hasattr(out, "boxes"):
        boxes, txts, scores = out.boxes, out.txts, out.scores
    elif isinstance(out, dict):
        boxes  = out.get("boxes", [])
        txts   = out.get("txts", [])
        scores = out.get("scores", [])
    elif isinstance(out, tuple):
        result = out[0] if out else []
        parsed = []
        for item in (result or []):
            try:
                parsed.append({"box": item[0], "text": str(item[1]), "score": float(item[2])})
            except Exception:
                continue
        return parsed
    else:
        return []

    if boxes is None or txts is None or scores is None:
        return []

    parsed = []
    for box, text, score in zip(boxes, txts, scores):
        try:
            if hasattr(box, "tolist"):
                box = box.tolist()
            parsed.append({"box": box, "text": str(text), "score": float(score)})
        except Exception:
            continue
    return parsed


def _easy_full(img_np, allowlist=None):
    if not EASY_AVAILABLE or EASY_READER is None:
        return []
    try:
        res = EASY_READER.readtext(img_np, detail=1, paragraph=False, allowlist=allowlist)
        parsed = []
        for item in res:
            try:
                box, text, score = item[0], str(item[1]), float(item[2])
            except Exception:
                continue
            xs = [p[0] for p in box]; ys = [p[1] for p in box]
            parsed.append({
                "box": [[min(xs), min(ys)], [max(xs), min(ys)],
                        [max(xs), max(ys)], [min(xs), max(ys)]],
                "text": text, "score": score,
            })
        return parsed
    except Exception:
        return []


# ─── HEADER PARSER ────────────────────────────────────────────
def read_target(img):
    W, H = img.size
    for frac in (0.20, 0.28, 0.36):
        header = img.crop((0, 0, W, int(H * frac)))
        header_np = np.array(header)

        texts = []
        if EASY_AVAILABLE:
            for it in _easy_full(header_np):
                texts.append(it["text"])
        if OCR_AVAILABLE:
            for it in _rapid_full(header_np):
                texts.append(it["text"])
        if not texts:
            continue

        full_text = " ".join(texts)
        log(f"Header[{frac}]: '{full_text[:120]}'")

        m = re.search(r'число\D*(\d{2})', full_text, re.IGNORECASE)
        if m: return m.group(1)
        m = re.search(r'[:\-]\s*(\d{2})(?!\d)', full_text)
        if m: return m.group(1)
        nums = re.findall(r'(?<!\d)(\d{2})(?!\d)', full_text)
        if nums: return nums[-1]
    return None


# ─── BODY PREPROCESSING (TIDAK MENIPISKAN ANGKA) ──────────────
def _build_body_mask(body_rgb):
    """
    Pertahankan semua piksel angka:
    - Berwarna (S > 15) dengan V < 252
    - Gelap (V < 190) — longgar, supaya angka abu-abu/hitam tipis tetap masuk
    Garis abu-abu tipis panjang dibuang terpisah tanpa MORPH_OPEN pada angka.
    """
    hsv = cv2.cvtColor(body_rgb, cv2.COLOR_RGB2HSV)
    S, V = hsv[:, :, 1], hsv[:, :, 2]

    colored = (S > 15) & (V < 252)
    dark    = (V < 190)
    raw_mask = (colored | dark).astype(np.uint8)

    # Buang background putih murni
    white = (S <= 10) & (V >= 245)
    raw_mask[white] = 0

    # Buang garis tipis panjang TANPA mengikis angka:
    # deteksi komponen memanjang tipis pada low-sat mid-bright, atau garis lurus via Hough
    line_mask = np.zeros_like(raw_mask)
    gray = cv2.cvtColor(body_rgb, cv2.COLOR_RGB2GRAY)
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=80,
                            minLineLength=max(40, body_rgb.shape[1] // 8),
                            maxLineGap=8)
    if lines is not None:
        for l in lines:
            x1, y1, x2, y2 = l[0]
            # hanya garis yang tipis (piksel di sekitar garis low saturation)
            cv2.line(line_mask, (x1, y1), (x2, y2), 1, thickness=3)

    # hapus garis hanya jika piksel garis tersebut low saturation (bukan angka berwarna)
    low_sat = (S < 35) & (V > 120)
    line_to_remove = (line_mask > 0) & low_sat
    raw_mask[line_to_remove] = 0

    # Bersihkan noise terisolasi dengan median kecil? Jangan erosikan angka.
    # Cukup buang komponen area sangat kecil (<12 px)
    num, labels, stats, _ = cv2.connectedComponentsWithStats(raw_mask)
    clean = np.zeros_like(raw_mask)
    for i in range(1, num):
        if stats[i, cv2.CC_STAT_AREA] >= 12:
            clean[labels == i] = 1

    return clean, hsv


def _color_layers(body_rgb, mask, hsv, max_layers=16):
    """
    Layer warna berbasis piksel, tapi gambar ulang menggunakan RGB asli
    dan mask yang di-dilasi 1px supaya tepi anti-alias angka tidak terpotong.
    """
    Hch = hsv[:, :, 0].astype(np.float32)
    S   = hsv[:, :, 1].astype(np.float32)
    V   = hsv[:, :, 2].astype(np.float32)

    ys, xs = np.where(mask > 0)
    if len(xs) < 30:
        return []

    ang = Hch[ys, xs] * (np.pi / 90.0)
    feats = np.column_stack([
        np.cos(ang) * S[ys, xs],
        np.sin(ang) * S[ys, xs],
        V[ys, xs],
    ]).astype(np.float32)

    k = min(max_layers, max(4, len(xs) // 500))
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5)
    try:
        _, labels, _ = cv2.kmeans(feats, k, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
    except Exception:
        return [(mask, body_rgb)]

    layers = []
    kernel_dil = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))

    for c in range(k):
        sel = (labels.flatten() == c)
        if sel.sum() < 40:
            continue

        layer_mask = np.zeros(mask.shape, dtype=np.uint8)
        layer_mask[ys[sel], xs[sel]] = 1

        # Dilasi 1px lalu interseksi dengan mask asli supaya tepi tetap utuh
        layer_mask = cv2.dilate(layer_mask, kernel_dil, iterations=1)
        layer_mask = layer_mask & mask

        if layer_mask.sum() < 40:
            continue

        # Canvas putih dengan piksel RGB asli (termasuk anti-alias)
        canvas = np.full_like(body_rgb, 255)
        canvas[layer_mask > 0] = body_rgb[layer_mask > 0]
        layers.append((layer_mask, canvas))

    return layers


def _group_components(mask, kernel_size=(21, 5)):
    dil = cv2.dilate(
        mask,
        cv2.getStructuringElement(cv2.MORPH_RECT, kernel_size),
        iterations=1,
    )
    num, _, stats, _ = cv2.connectedComponentsWithStats(dil)
    boxes = []
    H, W = mask.shape[:2]
    for i in range(1, num):
        x, y, w, h, area = stats[i]
        if w < 10 or h < 8: continue
        if area < 50: continue
        x0 = max(0, x - 4); y0 = max(0, y - 4)
        x1 = min(W, x + w + 4); y1 = min(H, y + h + 4)
        boxes.append((x0, y0, x1, y1))
    return boxes


def _iou(a, b):
    ax0, ay0, ax1, ay1 = a; bx0, by0, bx1, by1 = b
    ix0 = max(ax0, bx0); iy0 = max(ay0, by0)
    ix1 = min(ax1, bx1); iy1 = min(ay1, by1)
    if ix1 <= ix0 or iy1 <= iy0: return 0.0
    inter = (ix1 - ix0) * (iy1 - iy0)
    area_a = (ax1 - ax0) * (ay1 - ay0)
    area_b = (bx1 - bx0) * (by1 - by0)
    return inter / (area_a + area_b - inter + 1e-9)


def _dedupe_boxes(boxes, thresh=0.5):
    result = []
    for b in boxes:
        if any(_iou(b, r) > thresh for r in result):
            continue
        result.append(b)
    return result


def _split_region_digits(bin_region, n_expected):
    if bin_region.ndim > 2:
        bin_region = (bin_region.any(axis=2)).astype(np.uint8)
    proj = bin_region.sum(axis=0).astype(np.float32)
    if proj.sum() == 0:
        return None
    proj_norm = proj / proj.max()
    is_gap = proj_norm < 0.10

    segments = []
    start = None
    for i, g in enumerate(is_gap):
        if not g and start is None: start = i
        elif g and start is not None:
            segments.append((start, i)); start = None
    if start is not None:
        segments.append((start, len(is_gap)))

    W = bin_region.shape[1]
    min_w = max(2, W // max(n_expected * 4, 1))
    segments = [(s, e) for s, e in segments if (e - s) >= min_w]

    if len(segments) == n_expected:
        return segments

    if len(segments) > n_expected:
        while len(segments) > n_expected:
            best_gap = float('inf'); best_i = 0
            for i in range(len(segments) - 1):
                gap = segments[i+1][0] - segments[i][1]
                if gap < best_gap:
                    best_gap = gap; best_i = i
            segments[best_i] = (segments[best_i][0], segments[best_i+1][1])
            segments.pop(best_i + 1)
        return segments

    if len(segments) < n_expected:
        x0 = segments[0][0] if segments else 0
        x1 = segments[-1][1] if segments else W
        total = x1 - x0
        if total < n_expected * 2: return None
        step = total / n_expected
        return [(int(x0 + i*step), int(x0 + (i+1)*step)) for i in range(n_expected)]

    return None


def _deskew_crop(crop_rgb, crop_mask):
    ys, xs = np.where(crop_mask > 0)
    if len(xs) < 15:
        return crop_rgb
    pts = np.column_stack([xs, ys]).astype(np.float32)
    rect = cv2.minAreaRect(pts)
    (cx, cy), (rw, rh), angle = rect
    if rw < rh: rw, rh = rh, rw; angle += 90
    if angle < -45: angle += 90
    if angle > 45: angle -= 90

    h, w = crop_rgb.shape[:2]
    M = cv2.getRotationMatrix2D((cx, cy), angle, 1.0)
    cos = abs(M[0, 0]); sin = abs(M[0, 1])
    nW = int(h * sin + w * cos); nH = int(h * cos + w * sin)
    M[0, 2] += nW / 2.0 - cx; M[1, 2] += nH / 2.0 - cy
    return cv2.warpAffine(crop_rgb, M, (nW, nH), borderValue=(255, 255, 255))


def _ocr_digits_from_crop(crop_rgb, deadline=None):
    results = []
    h, w = crop_rgb.shape[:2]
    if w < 120:
        s = 120.0 / max(w, 1)
        crop_rgb = cv2.resize(crop_rgb, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)

    crop_rgb = cv2.copyMakeBorder(crop_rgb, 12, 12, 12, 12,
                                  cv2.BORDER_CONSTANT, value=(255, 255, 255))

    for ang in ANGLES:
        if deadline and time.time() > deadline:
            break
        img = crop_rgb
        if ang != 0:
            hh, ww = img.shape[:2]
            M = cv2.getRotationMatrix2D((ww / 2, hh / 2), ang, 1.0)
            img = cv2.warpAffine(img, M, (ww, hh), borderValue=(255, 255, 255))

        if OCR_AVAILABLE:
            for it in _rapid_full(img):
                digits = "".join(re.findall(r'\d', it["text"]))
                if digits:  # terima 1 digit juga untuk box kecil
                    results.append((digits, it["score"]))

        if EASY_AVAILABLE and ang == 0:
            for it in _easy_full(img, allowlist='0123456789'):
                digits = "".join(re.findall(r'\d', it["text"]))
                if digits:
                    results.append((digits, it["score"]))

        if results:
            break

    return results


# ─── BODY SEARCH ──────────────────────────────────────────────
def find_target_in_body(working_img, target, deadline):
    rgb = np.array(working_img)
    H, W = rgb.shape[:2]
    y_body_start = int(H * 0.16)
    body_rgb = rgb[y_body_start:, :, :]

    mask, hsv = _build_body_mask(body_rgb)

    if DEBUG:
        dbg = np.full_like(body_rgb, 255)
        dbg[mask > 0] = body_rgb[mask > 0]
        Image.fromarray(dbg).save(f"{DEBUG_DIR}/01_mask_{target}.jpg")

    best_match = None
    boxes_tried = 0
    boxes_hit = 0

    # 1) Coba whole-body OCR dulu (paling cepat & tidak memecah angka)
    if OCR_AVAILABLE and time.time() < deadline:
        clean_rgb = np.full_like(body_rgb, 255)
        clean_rgb[mask > 0] = body_rgb[mask > 0]
        clean_img = Image.fromarray(clean_rgb)
        for it in _rapid_full(np.array(clean_img)):
            box = it["box"]; text = it["text"]
            digits = "".join(re.findall(r'\d', text))
            if target not in digits: continue
            xs = [p[0] for p in box]; ys = [p[1] for p in box]
            idx = digits.find(target)
            char_w = (max(xs) - min(xs)) / max(len(digits), 1)
            cx = min(xs) + (idx + len(target) / 2.0) * char_w
            cy = (min(ys) + max(ys)) / 2.0 + y_body_start
            cand = {"center": (cx, cy), "confidence": it["score"], "method": "whole_first"}
            if best_match is None or it["score"] > best_match["confidence"]:
                best_match = cand
                log(f"✓ whole_first {target} @ ({cx:.0f},{cy:.0f}) score={it['score']:.2f}")

    # 2) Layer warna + per-box OCR
    layers = _color_layers(body_rgb, mask, hsv)
    for layer_idx, (layer_mask, layer_canvas) in enumerate(layers):
        if time.time() > deadline or boxes_tried >= MAX_BOXES_TOTAL:
            break

        # OCR whole layer dulu (angka yang warna sama semua langsung ketemu utuh)
        if OCR_AVAILABLE:
            for it in _rapid_full(np.array(layer_canvas)):
                text = it["text"]; digits = "".join(re.findall(r'\d', text))
                if target not in digits: continue
                box = it["box"]
                xs = [p[0] for p in box]; ys = [p[1] for p in box]
                idx = digits.find(target)
                char_w = (max(xs) - min(xs)) / max(len(digits), 1)
                cx = min(xs) + (idx + len(target) / 2.0) * char_w
                cy = (min(ys) + max(ys)) / 2.0 + y_body_start
                cand = {"center": (cx, cy), "confidence": it["score"], "method": f"layer{layer_idx}_whole"}
                if best_match is None or it["score"] > best_match["confidence"]:
                    best_match = cand
                    log(f"✓ layer{layer_idx}_whole {target} @ ({cx:.0f},{cy:.0f})")

        boxes = _group_components(layer_mask, (21, 5)) + \
                _group_components(layer_mask, (15, 15))
        boxes = _dedupe_boxes(boxes, thresh=0.5)

        # Simpan hasil per box untuk menggabungkan box 1 digit tetangga
        box_digits = []

        for (x0, y0, x1, y1) in boxes:
            if time.time() > deadline: break
            if boxes_tried >= MAX_BOXES_TOTAL: break
            boxes_tried += 1

            crop_rgb  = layer_canvas[y0:y1, x0:x1]
            crop_mask = layer_mask[y0:y1, x0:x1]
            deskewed = _deskew_crop(crop_rgb, crop_mask)
            ocr_res  = _ocr_digits_from_crop(deskewed, deadline)
            if not ocr_res: continue

            ocr_res.sort(key=lambda x: x[1], reverse=True)
            digits, score = ocr_res[0]
            boxes_hit += 1
            box_digits.append((x0, y0, x1, y1, digits, score))
            log(f"[layer {layer_idx}] box=({x0},{y0},{x1},{y1}) digits='{digits}' score={score:.2f}")

            if target in digits:
                crop_np = np.array(layer_canvas[y0:y1, x0:x1])
                bin_crop = (crop_np.min(axis=2) < 230).astype(np.uint8)
                sub_boxes = _split_region_digits(bin_crop, len(digits))
                idx = digits.find(target)
                if sub_boxes and len(sub_boxes) == len(digits):
                    cx = x0 + (sub_boxes[idx][0] + sub_boxes[idx + len(target) - 1][1]) / 2.0
                    split_m = "proj"
                else:
                    char_w = (x1 - x0) / max(len(digits), 1)
                    cx = x0 + (idx + len(target) / 2.0) * char_w
                    split_m = "unif"
                cy = (y0 + y1) / 2.0 + y_body_start
                cand = {"center": (cx, cy), "confidence": score, "method": f"layer{layer_idx}/{split_m}"}
                if best_match is None or score > best_match["confidence"]:
                    best_match = cand
                    log(f"  ✓ candidate {target} @ ({cx:.0f},{cy:.0f}) split={split_m}")

        # Gabungkan box 1 digit yang bertetangga (misal '4' + '1' => '41')
        if best_match is None and len(box_digits) >= 2:
            box_digits_sorted = sorted(box_digits, key=lambda b: (b[0], b[1]))
            for i in range(len(box_digits_sorted) - 1):
                a = box_digits_sorted[i]; b = box_digits_sorted[i + 1]
                # bertetangga secara horizontal & y overlap
                if b[0] - a[2] < 80 and abs(((a[1] + a[3]) / 2) - ((b[1] + b[3]) / 2)) < 60:
                    combined = a[4] + b[4]
                    if target in combined:
                        cx = ((a[0] + a[2]) / 2 + (b[0] + b[2]) / 2) / 2
                        cy = ((a[1] + a[3]) / 2 + (b[1] + b[3]) / 2) / 2 + y_body_start
                        score = min(a[5], b[5])
                        cand = {"center": (cx, cy), "confidence": score, "method": f"layer{layer_idx}/merge"}
                        if best_match is None or score > best_match["confidence"]:
                            best_match = cand
                            log(f"  ✓ merged {a[4]}+{b[4]} => {combined} @ ({cx:.0f},{cy:.0f})")

    elapsed = DEFAULT_SOLVE_TIMEOUT_S - (deadline - time.time())
    log(f"Summary: boxes_tried={boxes_tried}, boxes_hit={boxes_hit}, elapsed={elapsed:.1f}s")

    if best_match is None:
        log(f"Target {target} not found")
        return None
    return best_match


# ─── MAIN SOLVE ───────────────────────────────────────────────
def solve(img_bytes, target_override=None, deadline=None):
    if not OCR_AVAILABLE and not EASY_AVAILABLE:
        raise RuntimeError("Tidak ada OCR engine yang aktif")

    if deadline is None:
        deadline = time.time() + DEFAULT_SOLVE_TIMEOUT_S

    original = load_image(img_bytes)
    if original is None: return None

    working, scale = prepare_working_image(original)

    if target_override:
        target = str(target_override)
    else:
        target = read_target(working)

    if target is None:
        log("❌ Target tidak terbaca dari header")
        return None

    log(f"Searching target: {target} (budget {deadline - time.time():.0f}s)")
    best = find_target_in_body(working, target, deadline)
    if best is None:
        log(f"❌ Target {target} tidak ditemukan")
        return None

    cx, cy = best["center"]
    result = (int(round(cx / scale)), int(round(cy / scale)))
    log(f"✅ MATCH {target} coords={result} method={best['method']}")
    return result