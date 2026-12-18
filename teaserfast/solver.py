import io
import re
import os
import cv2
import numpy as np
from PIL import Image, ImageOps, ImageDraw

# === IMPORT RAPIDOCR ===
try:
    from rapidocr_onnxruntime import RapidOCR
    OCR_ENGINE = RapidOCR()
    OCR_AVAILABLE = True
    print("[solver] ✅ RapidOCR aktif", flush=True)
except Exception as e:
    OCR_AVAILABLE = False
    print(f"[solver] ❌ RapidOCR gagal dimuat: {e}", flush=True)

# ============================================================
# CONFIG
# ============================================================
DEBUG = True
DEBUG_DIR = "debug_output"

WORK_MIN_WIDTH = 1600
MAX_UPSCALE    = 4.0

# Threshold permisif → anti-alias edge angka tidak hilang (tidak menipis)
COLOR_CHROMA   = 10    # was 15
DARK_THRESHOLD = 170   # was 120
WHITE_CUTOFF   = 245   # was 240

RESAMPLE = getattr(getattr(Image, "Resampling", Image), "LANCZOS")

if DEBUG and not os.path.exists(DEBUG_DIR):
    os.makedirs(DEBUG_DIR)

def log(*args):
    if DEBUG:
        print("[solver]", *args, flush=True)

# ============================================================
# IMAGE HELPERS
# ============================================================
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

# ============================================================
# HEADER OCR
# ============================================================
def read_target(img):
    if not OCR_AVAILABLE: return None
    W, H = img.size
    header = img.crop((0, 0, W, int(H * 0.15)))
    try:
        result, _ = OCR_ENGINE(np.array(header))
        if result:
            for item in result:
                nums = re.findall(r'\d{2}', item[1])
                if nums:
                    target = nums[-1]
                    log(f"Target terbaca: {target}")
                    return target
    except Exception as e:
        log(f"Header OCR error: {e}")
    log("Header tidak berhasil dibaca")
    return None

# ============================================================
# MASK & BODY OCR (MEMERTAHANKAN WARNA + EDGE ANTI-ALIAS)
# ============================================================
def clean_image_for_ocr(rgb):
    """
    Menghilangkan latar belakang abu-abu, MEMPERTAHANKAN warna asli angka
    plus anti-aliased edge (tidak menipis).
    """
    mx = rgb.max(axis=2).astype(np.int16)
    mn = rgb.min(axis=2).astype(np.int16)
    chroma     = mx - mn
    brightness = rgb.mean(axis=2)

    colored = (chroma > COLOR_CHROMA) & (brightness < WHITE_CUTOFF)
    dark    = brightness < DARK_THRESHOLD
    mask    = (colored | dark).astype(np.uint8)

    # Dilation 1px (cross) → ambil edge anti-alias yang tadinya hilang
    kernel = cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))
    mask = cv2.dilate(mask, kernel, iterations=1).astype(bool)

    clean_rgb = np.full_like(rgb, 255)
    clean_rgb[mask] = rgb[mask]

    return Image.fromarray(clean_rgb)

def find_target_in_body(rgb, target):
    clean_img = clean_image_for_ocr(rgb)

    if DEBUG:
        clean_img.save(f"{DEBUG_DIR}/01_clean_color_{target}.jpg")

    H, W = rgb.shape[:2]

    try:
        result, _ = OCR_ENGINE(np.array(clean_img))
        if not result: return None
    except Exception as e:
        log(f"Body OCR error: {e}")
        return None

    matches = []
    debug_canvas = clean_img.copy()
    draw = ImageDraw.Draw(debug_canvas)

    for item in result:
        box = item[0]
        text = item[1]
        try: score = float(item[2])
        except: score = 0.0

        x0 = min(p[0] for p in box)
        y0 = min(p[1] for p in box)
        x1 = max(p[0] for p in box)
        y1 = max(p[1] for p in box)

        if y0 < H * 0.20: continue

        digits = "".join(re.findall(r'\d', text))

        if target in digits:
            idx = digits.find(target)
            char_w = (x1 - x0) / len(digits) if len(digits) > 0 else 0

            sub_x0 = x0 + idx * char_w
            sub_x1 = x0 + (idx + len(target)) * char_w

            cx = (sub_x0 + sub_x1) / 2
            cy = (y0 + y1) / 2

            matches.append({
                "center": (cx, cy),
                "confidence": score,
                "bbox": (int(sub_x0), int(y0), int(sub_x1), int(y1)),
                "text": text
            })
            log(f"Match: {target} found in '{text}' at ({cx:.0f},{cy:.0f})")

            draw.rectangle([int(sub_x0), int(y0), int(sub_x1), int(y1)],
                           outline="green", width=4)
            draw.text((int(sub_x0), max(0, int(y0)-15)),
                      f"MATCH: {text}", fill="green")
        else:
            draw.rectangle([x0, y0, x1, y1], outline="blue", width=2)

    if DEBUG:
        debug_canvas.save(f"{DEBUG_DIR}/02_final_color_{target}.jpg")

    if not matches:
        return None

    matches.sort(key=lambda m: m["confidence"], reverse=True)
    return matches[0]

# ============================================================
# MAIN SOLVE
# ============================================================
def solve(img_bytes, target_override=None):
    if not OCR_AVAILABLE:
        raise RuntimeError("RapidOCR belum terinstal")

    original = load_image(img_bytes)
    if original is None: return None

    working, scale = prepare_working_image(original)

    if target_override:
        target = str(target_override)
    else:
        target = read_target(working)

    if target is None: return None

    log(f"Searching target: {target}")
    rgb = np.array(working)

    best = find_target_in_body(rgb, target)
    if best is None:
        log(f"Target {target} tidak ditemukan di body")
        return None

    cx, cy = best["center"]
    result = (int(cx / scale), int(cy / scale))

    log(f"✅ MATCH {target} coordinates={result}")
    return result
