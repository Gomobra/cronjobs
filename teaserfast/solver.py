import io
import re
import os
import cv2
import numpy as np
from PIL import Image, ImageOps, ImageDraw

# ─── OCR ENGINES ──────────────────────────────────────────────
OCR_AVAILABLE = False
OCR_ENGINE    = None
try:
    from rapidocr import RapidOCR
    OCR_ENGINE = RapidOCR()          # pakai model default bawaan, backend ONNX auto
    OCR_AVAILABLE = True
    try:
        import rapidocr as _rc
        _ver = getattr(_rc, "__version__", "?")
        print(f"[solver] ✅ RapidOCR {_ver} aktif (default models)", flush=True)
    except Exception:
        print("[solver] ✅ RapidOCR aktif (default models)", flush=True)
except Exception as e:
    print(f"[solver] ❌ RapidOCR gagal dimuat: {e}", flush=True)

EASY_AVAILABLE = False
EASY_READER    = None
try:
    import easyocr
    EASY_READER = easyocr.Reader(['ru', 'en'], gpu=False)
    EASY_AVAILABLE = True
    print("[solver] ✅ EasyOCR aktif (ru+en)", flush=True)
except Exception as e:
    print(f"[solver] ⚠️ EasyOCR tidak aktif: {e}", flush=True)


# ─── CONFIG ───────────────────────────────────────────────────
DEBUG = True
DEBUG_DIR = "debug_output"
WORK_MIN_WIDTH = 1600
MAX_UPSCALE    = 4.0
RESAMPLE = getattr(getattr(Image, "Resampling", Image), "LANCZOS")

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
    """
    Return list of dicts: {box, text, score}
    Handle rapidocr v2/v3 (object/dict) + legacy rapidocr_onnxruntime (tuple).
    """
    if not OCR_AVAILABLE or OCR_ENGINE is None:
        return []
    try:
        out = OCR_ENGINE(img_np)
    except Exception as e:
        log("rapid_full call err:", e)
        return []

    boxes = txts = scores = None

    # rapidocr v3: objek dengan .boxes/.txts/.scores
    if hasattr(out, "boxes"):
        boxes  = out.boxes
        txts   = out.txts
        scores = out.scores
    # rapidocr v2: dict
    elif isinstance(out, dict):
        boxes  = out.get("boxes", [])
        txts   = out.get("txts", [])
        scores = out.get("scores", [])
    # rapidocr_onnxruntime legacy: (result, elapse)
    elif isinstance(out, tuple):
        result = out[0] if out else []
        parsed = []
        for item in (result or []):
            try:
                parsed.append({
                    "box":   item[0],
                    "text":  str(item[1]),
                    "score": float(item[2]),
                })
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
            parsed.append({
                "box":   box,
                "text":  str(text),
                "score": float(score),
            })
        except Exception:
            continue
    return parsed


def _easy_full(img_np, allowlist=None):
    """Return list of dicts: {box, text, score}"""
    if not EASY_AVAILABLE or EASY_READER is None:
        return []
    try:
        res = EASY_READER.readtext(
            img_np, detail=1, paragraph=False, allowlist=allowlist,
        )
        parsed = []
        for item in res:
            try:
                box   = item[0]
                text  = str(item[1])
                score = float(item[2])
            except Exception:
                continue
            xs = [p[0] for p in box]
            ys = [p[1] for p in box]
            parsed.append({
                "box": [[min(xs), min(ys)], [max(xs), min(ys)],
                        [max(xs), max(ys)], [min(xs), max(ys)]],
                "text": text, "score": score,
            })
        return parsed
    except Exception as e:
        log("easy_full err:", e)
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
        log(f"Header[{frac}] text: '{full_text[:120]}'")

        # Pattern utama: "Найдите число: 15"
        m = re.search(r'число\D*(\d{2})', full_text, re.IGNORECASE)
        if m:
            log(f"Target (число): {m.group(1)}")
            return m.group(1)

        # OCR kadang baca "Найдите" aneh; cari 2-digit setelah titik dua
        m = re.search(r'[:\-]\s*(\d{2})(?!\d)', full_text)
        if m:
            log(f"Target (colon): {m.group(1)}")
            return m.group(1)

        # Fallback: 2-digit terakhir berdiri sendiri
        nums = re.findall(r'(?<!\d)(\d{2})(?!\d)', full_text)
        if nums:
            log(f"Target (fallback): {nums[-1]}")
            return nums[-1]

    log("Header gagal dibaca")
    return None


# ─── BODY PREPROCESSING ───────────────────────────────────────
def _remove_lines_and_background(body_rgb):
    """
    Pisahkan piksel 'angka' dari background putih & garis abu-abu tipis.
    Return mask (uint8 0/1) + HSV.
    """
    hsv = cv2.cvtColor(body_rgb, cv2.COLOR_RGB2HSV)
    Hch, S, V = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]

    # Kandidat berwarna (bukan abu-abu)
    colored = (S > 45) & (V > 40) & (V < 252)

    # Kandidat gelap (termasuk angka hitam spt 26/15/50 di contoh 3)
    dark_raw = ((V < 155) & (S <= 45)).astype(np.uint8) * 255

    # Buang garis abu-abu tipis via opening (garis ~1-2px, digit >=3px)
    kernel_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    dark = cv2.morphologyEx(dark_raw, cv2.MORPH_OPEN, kernel_open) > 0

    mask = (colored | dark).astype(np.uint8)
    return mask, hsv


def _color_layers(body_rgb, mask, hsv, max_layers=12):
    """
    Pecah body jadi beberapa layer warna supaya angka tumpuk beda warna
    (mis. 15 biru tua vs 50 biru muda) terpisah.
    """
    Hch = hsv[:, :, 0].astype(np.float32)
    S   = hsv[:, :, 1].astype(np.float32)
    V   = hsv[:, :, 2].astype(np.float32)

    ys, xs = np.where(mask > 0)
    if len(xs) < 30:
        return []

    # Hue circular → (cos, sin) × S + V
    ang = Hch[ys, xs] * (np.pi / 90.0)
    feats = np.column_stack([
        np.cos(ang) * S[ys, xs],
        np.sin(ang) * S[ys, xs],
        V[ys, xs],
    ]).astype(np.float32)

    k = min(max_layers, max(3, len(xs) // 800))
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.5)
    try:
        _, labels, _ = cv2.kmeans(
            feats, k, None, criteria, 3, cv2.KMEANS_PP_CENTERS
        )
    except Exception as e:
        log("kmeans err:", e)
        return [(mask, body_rgb)]

    layers = []
    for c in range(k):
        sel = (labels.flatten() == c)
        if sel.sum() < 60:
            continue
        layer_mask = np.zeros(mask.shape, dtype=np.uint8)
        layer_mask[ys[sel], xs[sel]] = 1

        layer_mask = cv2.morphologyEx(
            layer_mask, cv2.MORPH_OPEN,
            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2, 2))
        )
        if layer_mask.sum() < 60:
            continue

        canvas = np.full_like(body_rgb, 255)
        canvas[layer_mask > 0] = body_rgb[layer_mask > 0]
        layers.append((layer_mask, canvas))

    return layers


def _group_components(mask, y_offset=0):
    """
    Gabungkan connected components berdekatan horizontal supaya dua digit
    satu angka (mis. '5' + '0') masuk satu box.
    """
    dil = cv2.dilate(
        mask,
        cv2.getStructuringElement(cv2.MORPH_RECT, (21, 5)),
        iterations=1,
    )
    num, _, stats, _ = cv2.connectedComponentsWithStats(dil)

    boxes = []
    H, W = mask.shape[:2]
    for i in range(1, num):
        x, y, w, h, area = stats[i]
        if w < 12 or h < 8:
            continue
        if area < 80:
            continue
        x0 = max(0, x - 4)
        y0 = max(0, y - 4 + y_offset)
        x1 = min(W, x + w + 4)
        y1 = min(H, y + h + 4 + y_offset)
        boxes.append((x0, y0, x1, y1))
    return boxes


def _deskew_crop(crop_rgb, crop_mask):
    """Putar crop supaya dua digit horizontal."""
    ys, xs = np.where(crop_mask > 0)
    if len(xs) < 15:
        return crop_rgb

    pts = np.column_stack([xs, ys]).astype(np.float32)
    rect = cv2.minAreaRect(pts)
    (cx, cy), (rw, rh), angle = rect

    if rw < rh:
        rw, rh = rh, rw
        angle += 90
    if angle < -45:
        angle += 90
    if angle > 45:
        angle -= 90

    h, w = crop_rgb.shape[:2]
    M = cv2.getRotationMatrix2D((cx, cy), angle, 1.0)
    cos = abs(M[0, 0]); sin = abs(M[0, 1])
    nW = int(h * sin + w * cos)
    nH = int(h * cos + w * sin)
    M[0, 2] += nW / 2.0 - cx
    M[1, 2] += nH / 2.0 - cy

    return cv2.warpAffine(
        crop_rgb, M, (nW, nH),
        borderValue=(255, 255, 255),
    )


def _ocr_digits_from_crop(crop_rgb):
    """
    Coba baca 2 digit dari crop, baik pakai RapidOCR maupun EasyOCR.
    Return list of (text_digits, score).
    """
    results = []

    h, w = crop_rgb.shape[:2]
    if w < 120:
        s = 120.0 / max(w, 1)
        crop_rgb = cv2.resize(
            crop_rgb, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC
        )

    crop_rgb = cv2.copyMakeBorder(
        crop_rgb, 12, 12, 12, 12,
        cv2.BORDER_CONSTANT, value=(255, 255, 255)
    )

    for ang in (0, -15, 15, -30, 30):
        img = crop_rgb
        if ang != 0:
            hh, ww = img.shape[:2]
            M = cv2.getRotationMatrix2D((ww / 2, hh / 2), ang, 1.0)
            img = cv2.warpAffine(
                img, M, (ww, hh),
                borderValue=(255, 255, 255)
            )

        if EASY_AVAILABLE:
            for it in _easy_full(img, allowlist='0123456789'):
                digits = "".join(re.findall(r'\d', it["text"]))
                if len(digits) >= 2:
                    results.append((digits, it["score"]))

        if OCR_AVAILABLE:
            for it in _rapid_full(img):
                digits = "".join(re.findall(r'\d', it["text"]))
                if len(digits) >= 2:
                    results.append((digits, it["score"]))

        if results:
            break

    return results


# ─── BODY SEARCH ──────────────────────────────────────────────
def find_target_in_body(working_img, target):
    rgb = np.array(working_img)
    H, W = rgb.shape[:2]

    y_body_start = int(H * 0.16)
    body_rgb = rgb[y_body_start:, :, :]

    mask, hsv = _remove_lines_and_background(body_rgb)

    if DEBUG:
        dbg = np.full_like(body_rgb, 255)
        dbg[mask > 0] = body_rgb[mask > 0]
        Image.fromarray(dbg).save(f"{DEBUG_DIR}/01_mask_{target}.jpg")

    layers = _color_layers(body_rgb, mask, hsv)
    best_match = None

    for layer_idx, (layer_mask, layer_canvas) in enumerate(layers):
        boxes = _group_components(layer_mask)

        for (x0, y0, x1, y1) in boxes:
            crop_rgb  = layer_canvas[y0:y1, x0:x1]
            crop_mask = layer_mask[y0:y1, x0:x1]

            deskewed = _deskew_crop(crop_rgb, crop_mask)
            ocr_res  = _ocr_digits_from_crop(deskewed)
            if not ocr_res:
                continue

            ocr_res.sort(key=lambda x: x[1], reverse=True)
            digits, score = ocr_res[0]

            log(f"[layer {layer_idx}] box=({x0},{y0},{x1},{y1}) "
                f"digits='{digits}' score={score:.2f}")

            if target in digits:
                cx = (x0 + x1) / 2.0
                cy = (y0 + y1) / 2.0 + y_body_start
                cand = {
                    "center": (cx, cy),
                    "confidence": score,
                    "method": f"color_layer_{layer_idx}",
                }
                if best_match is None or score > best_match["confidence"]:
                    best_match = cand

    # ── Fallback: whole-body OCR bersih ──
    if best_match is None and OCR_AVAILABLE:
        log("Fallback: whole-body OCR")
        clean_rgb = np.full_like(body_rgb, 255)
        clean_rgb[mask > 0] = body_rgb[mask > 0]
        clean_img = Image.fromarray(clean_rgb)

        for it in _rapid_full(np.array(clean_img)):
            box    = it["box"]
            text   = it["text"]
            digits = "".join(re.findall(r'\d', text))
            if target not in digits:
                continue
            xs = [p[0] for p in box]
            ys = [p[1] for p in box]
            cx = (min(xs) + max(xs)) / 2.0
            cy = (min(ys) + max(ys)) / 2.0 + y_body_start
            cand = {
                "center": (cx, cy),
                "confidence": it["score"],
                "method": "whole_fallback",
            }
            if best_match is None or it["score"] > best_match["confidence"]:
                best_match = cand

    if best_match is None:
        log(f"Target {target} tidak ditemukan")
        return None
    return best_match


# ─── MAIN SOLVE ───────────────────────────────────────────────
def solve(img_bytes, target_override=None):
    if not OCR_AVAILABLE and not EASY_AVAILABLE:
        raise RuntimeError("Tidak ada OCR engine yang aktif")

    original = load_image(img_bytes)
    if original is None:
        return None

    working, scale = prepare_working_image(original)

    if target_override:
        target = str(target_override)
    else:
        target = read_target(working)

    if target is None:
        log("❌ Target tidak terbaca dari header")
        return None

    log(f"Searching target: {target}")
    best = find_target_in_body(working, target)
    if best is None:
        log(f"❌ Target {target} tidak ditemukan di body")
        return None

    cx, cy = best["center"]
    result = (int(round(cx / scale)), int(round(cy / scale)))

    log(f"✅ MATCH {target} coords={result} method={best['method']}")
    return result
