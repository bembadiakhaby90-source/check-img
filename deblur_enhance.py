"""
deblur_enhance.py — Restore blurry/unclear images for web upload.
Focus: text readability, sharpness, deblurring.

Usage:
    python deblur_enhance.py input.jpg
    python deblur_enhance.py input.jpg output.jpg
    python deblur_enhance.py input.jpg --level aggressive   # soft | normal | aggressive
"""

import sys
import os
import io
import argparse
import numpy as np
from PIL import Image, ImageFilter, ImageEnhance, ImageOps


# ─────────────────────────────────────────────────────────────────────────────
# Presets  (tune once, reuse)
# ─────────────────────────────────────────────────────────────────────────────

PRESETS = {
    "soft": dict(
        usm_passes   = [(1.0, 120, 3)],        # (radius, percent, threshold)
        sharpness    = 1.5,
        contrast     = 1.15,
        brightness   = 1.02,
        denoise      = False,
    ),
    "normal": dict(
        usm_passes   = [(1.2, 180, 3), (0.5, 100, 2)],
        sharpness    = 1.9,
        contrast     = 1.25,
        brightness   = 1.04,
        denoise      = True,
    ),
    "aggressive": dict(
        usm_passes   = [(1.5, 250, 2), (0.6, 130, 1), (0.3, 80, 0)],
        sharpness    = 2.4,
        contrast     = 1.35,
        brightness   = 1.06,
        denoise      = True,
    ),
}

TARGET_W       = 1200
TARGET_H       = 800
JPEG_QUALITY   = 92
MAX_BYTES      = 1 * 1024 * 1024   # 1 MB


# ─────────────────────────────────────────────────────────────────────────────
# Processing steps
# ─────────────────────────────────────────────────────────────────────────────

def flatten_to_rgb(img: Image.Image) -> Image.Image:
    """Merge any alpha channel onto white before processing."""
    if img.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", img.size, (255, 255, 255))
        if img.mode == "P":
            img = img.convert("RGBA")
        if "A" in img.getbands():
            bg.paste(img, mask=img.split()[-1])
        else:
            bg.paste(img)
        return bg
    return img.convert("RGB")


def denoise(img: Image.Image) -> Image.Image:
    """
    Mild median-filter denoising — removes salt-and-pepper noise introduced
    by compression artefacts without softening large edges.
    Uses a 3×3 median filter via numpy for speed.
    """
    arr  = np.array(img, dtype=np.uint8)
    from scipy.ndimage import median_filter           # optional fast path
    arr  = median_filter(arr, size=(2, 2, 1))        # 2×2 window per channel
    return Image.fromarray(arr)


def _denoise_pillow_fallback(img: Image.Image) -> Image.Image:
    """Pure-Pillow fallback: smooth then re-sharpen edges."""
    smooth  = img.filter(ImageFilter.SMOOTH)
    edges   = img.filter(ImageFilter.FIND_EDGES)
    edges   = edges.convert("L")
    result  = Image.composite(img, smooth, edges)
    return result


def deblur_edge_enhance(img: Image.Image) -> Image.Image:
    """
    Two-pass edge enhancement — restores the high-frequency detail lost
    to camera shake, lens softness, or JPEG compression blur.

    Pass 1: EDGE_ENHANCE — moderate haloing along detected edges.
    Pass 2: custom 3×3 sharpening kernel that boosts the centre pixel
            while subtracting the weighted average of its neighbours.
    """
    img = img.filter(ImageFilter.EDGE_ENHANCE)

    # Discrete Laplacian-based sharpening kernel
    kernel = ImageFilter.Kernel(
        size      = 3,
        kernel    = [
             0, -1,  0,
            -1,  5, -1,
             0, -1,  0,
        ],
        scale     = 1,
        offset    = 0,
    )
    return img.filter(kernel)


def apply_usm_passes(img: Image.Image, passes: list) -> Image.Image:
    """
    Apply one or more Unsharp Mask passes.
    Each pass is a tuple (radius, percent, threshold).

    Multi-pass strategy:
      • Large radius  → sharpens coarse edges (box outline, section borders)
      • Small radius  → sharpens fine detail (small text, thin lines)
    """
    for radius, percent, threshold in passes:
        img = img.filter(ImageFilter.UnsharpMask(
            radius    = radius,
            percent   = percent,
            threshold = threshold,
        ))
    return img


def adjust_tone(img: Image.Image, sharpness: float,
                contrast: float, brightness: float) -> Image.Image:
    """Apply sharpness / contrast / brightness in the order that gives
    best text readability: sharpness first so contrast doesn't
    amplify sharpening halos."""
    img = ImageEnhance.Sharpness(img).enhance(sharpness)
    img = ImageEnhance.Contrast(img).enhance(contrast)
    img = ImageEnhance.Brightness(img).enhance(brightness)
    return img


def auto_levels(img: Image.Image) -> Image.Image:
    """
    Stretch the histogram to [0, 255] per channel — fixes under-exposed
    or washed-out photos where text has low contrast against background.
    Equivalent to Photoshop 'Auto Levels'.
    """
    return ImageOps.autocontrast(img, cutoff=1)   # 1% clip each end


def resize_for_web(img: Image.Image, target_w: int, target_h: int) -> Image.Image:
    """Scale to fit inside target_w × target_h (LANCZOS), centre on white canvas."""
    img.thumbnail((target_w, target_h), Image.LANCZOS)
    canvas = Image.new("RGB", (target_w, target_h), (255, 255, 255))
    ox = (target_w - img.width)  // 2
    oy = (target_h - img.height) // 2
    canvas.paste(img, (ox, oy))
    return canvas


def save_optimised(img: Image.Image, dst_path: str) -> None:
    """Save as JPEG or PNG, respecting the 1 MB web limit."""
    ext = os.path.splitext(dst_path)[1].lower()
    fmt = "PNG" if ext == ".png" else "JPEG"
    kw  = {"format": fmt, "optimize": True}

    if fmt == "JPEG":
        kw["quality"]     = JPEG_QUALITY
        kw["progressive"] = True
        buf = io.BytesIO()
        img.save(buf, **kw)
        if buf.tell() > MAX_BYTES:
            kw["quality"] = 78      # reduce quality to stay under 1 MB

    img.save(dst_path, **kw)
    size_kb = os.path.getsize(dst_path) / 1024
    print(f"  Saved  → {dst_path}")
    print(f"  Size   → {size_kb:.0f} KB  ({img.width}×{img.height} px)")


# ─────────────────────────────────────────────────────────────────────────────
# Main pipeline
# ─────────────────────────────────────────────────────────────────────────────

def process(src_path: str, dst_path: str, level: str = "normal") -> None:
    cfg = PRESETS.get(level, PRESETS["normal"])

    print(f"\nProcessing: {src_path}  [level={level}]")

    # 1. Load
    img = Image.open(src_path)
    img.load()
    img = flatten_to_rgb(img)
    print(f"  Loaded  → {img.width}×{img.height} px, mode={img.mode}")

    # 2. Auto-levels — fix flat / under-exposed originals
    img = auto_levels(img)

    # 3. Denoise — remove compression noise before sharpening
    #    (sharpening noise makes images look grainier, not sharper)
    if cfg["denoise"]:
        try:
            img = denoise(img)
        except ImportError:
            img = _denoise_pillow_fallback(img)

    # 4. Deblur — restore high-frequency edge detail
    img = deblur_edge_enhance(img)

    # 5. Multi-pass Unsharp Mask
    img = apply_usm_passes(img, cfg["usm_passes"])

    # 6. Sharpness / contrast / brightness
    img = adjust_tone(img, cfg["sharpness"], cfg["contrast"], cfg["brightness"])

    # 7. Resize for web
    img = resize_for_web(img, TARGET_W, TARGET_H)

    # 8. Save
    save_optimised(img, dst_path)
    print("  Done.\n")


# ─────────────────────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Deblur and enhance image for web.")
    parser.add_argument("input",  help="Path to the source image")
    parser.add_argument("output", nargs="?", default=None,
                        help="Path for the output image (optional)")
    parser.add_argument("--level", choices=["soft", "normal", "aggressive"],
                        default="normal",
                        help="Enhancement strength (default: normal)")
    args = parser.parse_args()

    if args.output:
        dst = args.output
    else:
        name, ext = os.path.splitext(os.path.basename(args.input))
        dst = os.path.join(os.path.dirname(args.input) or ".", f"enhanced_{name}{ext}")

    process(args.input, dst, level=args.level)
