"""
enhance.py — Standalone image enhancer for product/text photos.

Usage:
    python enhance.py input.jpg              → saves enhanced_input.jpg
    python enhance.py input.jpg output.png   → saves to output.png
"""

import sys
import os
import io
from PIL import Image, ImageFilter, ImageEnhance


# ─────────────────────────────────────────────
# Tunable parameters
# ─────────────────────────────────────────────

TARGET_W        = 1200    # output width  (px)
TARGET_H        = 800     # output height (px)
SHARPNESS       = 2.2     # 1.0 = original, 2.0+ = sharper
CONTRAST        = 1.3     # 1.0 = original, 1.3 = +30% contrast
BRIGHTNESS      = 1.05    # 1.0 = original, slight lift for web
USM_RADIUS      = 1.5     # unsharp mask radius
USM_PERCENT     = 200     # unsharp mask strength (%)
USM_THRESHOLD   = 3       # only sharpen edges differing > threshold
JPEG_QUALITY    = 92      # JPEG quality (1–95)
MAX_FILE_BYTES  = 1 * 1024 * 1024   # 1 MB web limit


def enhance_image(src_path: str, dst_path: str) -> None:
    """Load, enhance, resize, and save an image ready for web upload."""

    # ── 1. Load ──────────────────────────────────────────────────────────────
    img = Image.open(src_path)
    img.load()

    # Work in RGB (drops alpha if present; convert back to RGBA later if needed)
    if img.mode in ("RGBA", "LA"):
        bg = Image.new("RGB", img.size, (255, 255, 255))
        bg.paste(img, mask=img.split()[-1])
        img = bg
    else:
        img = img.convert("RGB")

    # ── 2. Enhance sharpness ─────────────────────────────────────────────────
    # Step A: ImageEnhance.Sharpness — global sharpening
    img = ImageEnhance.Sharpness(img).enhance(SHARPNESS)

    # Step B: Unsharp Mask — edge-level fine detail (text, lines)
    #   radius    — how far around each edge pixel to consider
    #   percent   — strength of sharpening
    #   threshold — minimum edge contrast required before sharpening fires
    #               (higher = less noise amplification, more selective)
    img = img.filter(ImageFilter.UnsharpMask(
        radius=USM_RADIUS,
        percent=USM_PERCENT,
        threshold=USM_THRESHOLD,
    ))

    # ── 3. Contrast & brightness ─────────────────────────────────────────────
    img = ImageEnhance.Contrast(img).enhance(CONTRAST)
    img = ImageEnhance.Brightness(img).enhance(BRIGHTNESS)

    # ── 4. Resize (fit inside TARGET_W × TARGET_H, keep aspect ratio) ────────
    img.thumbnail((TARGET_W, TARGET_H), Image.LANCZOS)

    # Centre on exact-size canvas with white fill
    canvas = Image.new("RGB", (TARGET_W, TARGET_H), (255, 255, 255))
    ox = (TARGET_W - img.width)  // 2
    oy = (TARGET_H - img.height) // 2
    canvas.paste(img, (ox, oy))
    img = canvas

    # ── 5. Save / web-optimise ───────────────────────────────────────────────
    ext = os.path.splitext(dst_path)[1].lower()
    fmt = "PNG" if ext == ".png" else "JPEG"

    save_kw: dict = {"format": fmt, "optimize": True}
    if fmt == "JPEG":
        save_kw["quality"]      = JPEG_QUALITY
        save_kw["progressive"]  = True

        # If the first attempt exceeds the size limit, reduce quality
        buf = io.BytesIO()
        img.save(buf, **save_kw)
        if buf.tell() > MAX_FILE_BYTES:
            save_kw["quality"] = 80

    img.save(dst_path, **save_kw)

    size_kb = os.path.getsize(dst_path) / 1024
    print(f"Saved → {dst_path}  ({img.width}×{img.height} px, {size_kb:.0f} KB)")


# ─────────────────────────────────────────────
# CLI entry point
# ─────────────────────────────────────────────

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python enhance.py <input> [output]")
        sys.exit(1)

    src = sys.argv[1]
    if len(sys.argv) >= 3:
        dst = sys.argv[2]
    else:
        name, ext = os.path.splitext(os.path.basename(src))
        dst = os.path.join(os.path.dirname(src) or ".", f"enhanced_{name}{ext}")

    enhance_image(src, dst)
