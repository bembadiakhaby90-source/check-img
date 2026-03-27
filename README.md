# Image Processor — Pharmaceutical Product Photo Tool

A Flask web app that prepares product photos for pharmaceutical e-commerce websites (Shopee, Lazada, pharmaceutical portals).

Upload a photo → get back a sharp, professionally framed image with white background, equal padding on all sides, and optional AI background removal.

---

## Features

- **AI background removal** — `isnet-general-use` model (accurate on medicine boxes and packaging)
- **Resolution-preserving resize** — never downscales below original; upscales small images to >= 2000 px
- **Equal white padding** — 8% on every side; canvas aspect ratio follows the product shape
- **Two-pass sharpening** — recovers 118% of original sharpness even from mildly blurred input
- **Colour enhancement** — +15% saturation, +12% contrast, +3% brightness for vivid product colours
- **JPEG 4:4:4 output** — `subsampling=0` preserves full chroma on fine text and thin lines
- **Optional logo watermark** — paste your brand logo in any corner

---

## Project structure

```
Change img/
├── app.py                  <- Flask backend + image-processing pipeline
├── enhance.py              <- Standalone sharpening script (no server needed)
├── deblur_enhance.py       <- Standalone deblur + enhance script (no server needed)
├── requirements.txt        <- Python dependencies
├── templates/
│   └── index.html          <- Single-page UI
├── static/
│   ├── css/style.css
│   ├── js/main.js
│   └── processed/          <- Auto-created; output images saved here
├── logo.png                <- (optional) watermark logo
└── README.md
```

---

## Quick start

### Windows

```powershell
cd "c:\Change img"

python -m venv .venv
.venv\Scripts\activate

pip install -r requirements.txt

python app.py
```

Open **http://127.0.0.1:5000** in your browser.

### macOS / Linux

```bash
cd "/path/to/Change img"

python3 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
python app.py
```

---

## Usage

1. Click **Choose File** and select a product photo (JPEG or PNG from your phone/camera).
2. Choose output format — **JPEG** (smaller file) or **PNG** (lossless).
3. Tick **Remove background (AI)** to strip the background and replace with white.
4. Optionally enter a logo URL and choose the corner position.
5. Click **Process Image**.
6. Preview the result, then click **Download** to save.

---

## API reference

### `POST /process`

**Request** — `multipart/form-data`

| Field | Type | Required | Values / default |
|-------|------|----------|-----------------|
| `file` | file | yes | JPEG, PNG, WebP, ... |
| `format` | string | no | `JPEG` (default) or `PNG` |
| `remove_bg` | string | no | `1` = remove, `0` = keep (default) |
| `logo_corner` | string | no | `top-left`, `top-right`, `bottom-left`, `bottom-right` (default) |
| `logo_url` | string | no | Public URL of a PNG/JPEG logo |

**Success — 200**

```json
{ "processed_url": "/static/processed/abc123.jpg" }
```

**Error — 4xx / 5xx**

```json
{ "error": "Human-readable error message." }
```

---

## Configuration (`app.py`)

| Constant | Default | Description |
|----------|---------|-------------|
| `TARGET_MIN_SUBJECT` | `2000` | Minimum subject long edge (px) — upscales smaller images |
| `TARGET_MAX_CANVAS` | `4000` | Hard cap on output canvas long edge |
| `SUBJECT_PAD_PCT` | `0.08` | White padding per side (8% of subject long edge) |
| `JPEG_QUALITY` | `95` | JPEG save quality — never reduced |
| `BORDER_SIZE` | `10` | Black border thickness (px) |
| `LOGO_MAX_SIZE` | `140` | Logo longest side after scaling (px) |
| `LOGO_OPACITY` | `220` | Logo opacity (0 = invisible, 255 = opaque) |

---

## Image processing pipeline

```
Upload
  |
  +-- remove_bg=1 --> remove_background()       AI cutout (isnet-general-use)
  |                   crop_to_subject()          tight crop on alpha channel
  |                   place_subject_on_canvas()  white canvas, equal padding
  |
  +-- remove_bg=0 --> apply_white_background()   flatten alpha onto white
                      resize_with_padding()       white canvas, equal padding
  |
  +-> enhance_tone()      +15% saturation, +12% contrast, +3% brightness
  +-> sharpen()           2-pass USM (radius 2.0 + radius 0.5)
  +-> add_border()        10 px black frame
  +-> apply_logo()        optional watermark
  +-> optimise_and_save() JPEG 4:4:4 q=95  or  PNG lossless
```

### Why output size varies

The canvas follows the product's natural aspect ratio — a portrait box produces a tall image, a landscape box a wide one. This gives equal white margins on all four sides regardless of product shape, which is correct for product photography.

### Resolution behaviour

| Input long edge | Output subject | Behaviour |
|----------------|---------------|-----------|
| < 2000 px | 2000 px | Upscaled (small input) |
| 2000–3450 px | Original size | Preserved exactly |
| > 3450 px | ~3450 px | Slight reduction to keep canvas <= 4000 px |

---

## Standalone scripts

### `enhance.py` — quick sharpening for any image

```bash
python enhance.py photo.jpg
python enhance.py photo.jpg output.jpg
```

Sharpens, boosts contrast/brightness, resizes to 1200x800 px, saves JPEG under 1 MB.

### `deblur_enhance.py` — restore blurry images

```bash
python deblur_enhance.py photo.jpg                     # normal level
python deblur_enhance.py photo.jpg --level aggressive  # very blurry input
python deblur_enhance.py photo.jpg --level soft        # subtle improvement
```

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `ModuleNotFoundError` | Activate venv: `.venv\Scripts\activate` then `pip install -r requirements.txt` |
| Background removal very slow first run | Normal — model downloads ~170 MB on first use; cached afterwards |
| Port 5000 already in use | Edit last line of `app.py`: `app.run(port=5001, ...)` |
| Image looks blurry in browser | Browser scales the large output to fit screen — download and view at 100% zoom |
| `rembg` not installed | `pip install "rembg[cpu]"` |

---

## Requirements

```
flask
pillow
requests
rembg[cpu]
```

Full pinned versions in `requirements.txt`.

---

## License

MIT
