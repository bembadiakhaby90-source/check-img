"""
tui.py — Terminal User Interface for the Image Processor.

Run with:
    python tui.py

Controls:
    Tab / Shift+Tab   Move between fields
    Enter             Submit / confirm
    Ctrl+C / q        Quit
"""

import io
import os
import uuid
from pathlib import Path

import requests
from PIL import Image, ImageOps
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical
from textual.reactive import reactive
from textual.widgets import (
    Button,
    Footer,
    Header,
    Input,
    Label,
    Log,
    RadioButton,
    RadioSet,
    Static,
)

# ── Processing constants (mirrors app.py) ───────────────────────────────────
TARGET_W      = 1200
TARGET_H      = 800
BORDER_SIZE   = 10
BORDER_COLOR  = (0, 0, 0)
BACKGROUND    = (255, 255, 255)
MAX_BYTES     = 1 * 1024 * 1024
TIMEOUT       = 15
OUTPUT_DIR    = Path(__file__).parent / "static" / "processed"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Logo watermark — drop logo.png next to this file to enable.
LOGO_PATH     = Path(__file__).parent / "logo.png"
LOGO_MAX_SIZE = 80      # px — longest side after scaling
LOGO_MARGIN   = 16      # px — gap from the edge
LOGO_CORNER   = "bottom-right"   # top-left | top-right | bottom-left | bottom-right
LOGO_OPACITY  = 220     # 0 (invisible) – 255 (fully opaque)


# ── Image processing helpers (same logic as app.py) ─────────────────────────

def download_image(url: str) -> Image.Image:
    headers = {"User-Agent": "Mozilla/5.0 (image-processor-tui/1.0)"}
    resp = requests.get(url, headers=headers, timeout=TIMEOUT, stream=True)
    resp.raise_for_status()
    ct = resp.headers.get("Content-Type", "")
    if not ct.startswith("image/"):
        raise ValueError(f"URL is not an image (Content-Type: {ct})")
    img = Image.open(io.BytesIO(resp.content))
    img.load()
    return img.convert("RGBA")


def apply_white_background(img: Image.Image) -> Image.Image:
    canvas = Image.new("RGBA", img.size, (255, 255, 255, 255))
    canvas.paste(img, mask=img.split()[3])
    return canvas.convert("RGB")


def resize_with_padding(img: Image.Image) -> Image.Image:
    img.thumbnail((TARGET_W, TARGET_H), Image.LANCZOS)
    canvas = Image.new("RGB", (TARGET_W, TARGET_H), BACKGROUND)
    canvas.paste(img, ((TARGET_W - img.width) // 2, (TARGET_H - img.height) // 2))
    return canvas


def add_border(img: Image.Image) -> Image.Image:
    return ImageOps.expand(img, border=BORDER_SIZE, fill=BORDER_COLOR)


def apply_logo(img: Image.Image) -> Image.Image:
    """Paste logo.png in a corner. Skipped silently if the file doesn't exist yet."""
    if not LOGO_PATH.is_file():
        return img

    logo = Image.open(LOGO_PATH).convert("RGBA")
    logo.thumbnail((LOGO_MAX_SIZE, LOGO_MAX_SIZE), Image.LANCZOS)

    if LOGO_OPACITY < 255:
        r, g, b, a = logo.split()
        a = a.point(lambda v: int(v * LOGO_OPACITY / 255))
        logo = Image.merge("RGBA", (r, g, b, a))

    base = img.convert("RGBA")
    lw, lh = logo.size
    bw, bh = base.size
    corners = {
        "top-left":     (LOGO_MARGIN,           LOGO_MARGIN),
        "top-right":    (bw - lw - LOGO_MARGIN, LOGO_MARGIN),
        "bottom-left":  (LOGO_MARGIN,            bh - lh - LOGO_MARGIN),
        "bottom-right": (bw - lw - LOGO_MARGIN, bh - lh - LOGO_MARGIN),
    }
    base.paste(logo, corners.get(LOGO_CORNER, corners["bottom-right"]), mask=logo.split()[3])
    return base.convert("RGB")


def save_image(img: Image.Image, fmt: str) -> Path:
    ext  = "jpg" if fmt == "JPEG" else "png"
    path = OUTPUT_DIR / f"{uuid.uuid4().hex}.{ext}"
    kw: dict = {"format": fmt, "optimize": True}
    if fmt == "JPEG":
        kw["quality"]    = 85
        kw["progressive"] = True
        buf = io.BytesIO()
        img.save(buf, **kw)
        if buf.tell() > MAX_BYTES:
            kw["quality"] = 70
    img.save(path, **kw)
    return path


def human_size(path: Path) -> str:
    b = path.stat().st_size
    if b < 1024:       return f"{b} B"
    if b < 1024**2:    return f"{b/1024:.1f} KB"
    return f"{b/1024**2:.2f} MB"


# ── Textual App ──────────────────────────────────────────────────────────────

CSS = """
Screen {
    background: $surface;
}

#layout {
    height: 1fr;
    padding: 1 2;
}

/* ── Left panel ── */
#left {
    width: 50;
    min-width: 44;
    padding-right: 2;
    border-right: solid $primary-darken-2;
}

#left Label {
    margin-top: 1;
    color: $text-muted;
    text-style: bold;
}

#url-input {
    margin-top: 0;
    width: 100%;
}

RadioSet {
    margin-top: 0;
    border: none;
    background: transparent;
    padding: 0;
    height: auto;
}

#btn-row {
    margin-top: 1;
    height: auto;
}

#process-btn {
    width: 1fr;
}

#clear-btn {
    width: 14;
}

/* ── Right panel (log) ── */
#right {
    padding-left: 2;
}

#log-title {
    color: $primary;
    text-style: bold;
    margin-bottom: 1;
}

#activity-log {
    height: 1fr;
    border: solid $primary-darken-2;
    background: $surface-darken-1;
    padding: 0 1;
}

/* ── Result panel ── */
#result-panel {
    height: auto;
    padding: 1 2;
    border-top: solid $primary-darken-2;
    background: $surface-darken-1;
}

#result-panel.hidden {
    display: none;
}

#result-text {
    color: $success;
    text-style: bold;
}

#result-path {
    color: $text-muted;
}
"""


class ImageProcessorTUI(App):
    """Terminal UI for the web image processor."""

    TITLE   = "Image Processor"
    SUB_TITLE = "White bg · Border · 1200×800 · Web-optimised"

    CSS = CSS

    BINDINGS = [
        Binding("ctrl+c", "quit", "Quit"),
        Binding("q",      "quit", "Quit", show=False),
        Binding("ctrl+l", "clear_log", "Clear log", show=True),
    ]

    # Reactive state
    processing: reactive[bool] = reactive(False)
    last_result: reactive[str] = reactive("")

    # ── Layout ────────────────────────────────────────────────────────────────

    def compose(self) -> ComposeResult:
        yield Header()

        with Horizontal(id="layout"):

            # ── Left: inputs ──────────────────────────────────────────────
            with Vertical(id="left"):
                yield Label("Image URL")
                yield Input(
                    placeholder="https://example.com/photo.jpg",
                    id="url-input",
                )

                yield Label("Output format")
                with RadioSet(id="format-set"):
                    yield RadioButton("JPEG  (smaller file)", value=True, id="fmt-jpeg")
                    yield RadioButton("PNG   (lossless)",               id="fmt-png")

                with Horizontal(id="btn-row"):
                    yield Button("Process Image", id="process-btn", variant="primary")
                    yield Button("Clear",         id="clear-btn",   variant="default")

            # ── Right: activity log ───────────────────────────────────────
            with Vertical(id="right"):
                yield Static("Activity Log", id="log-title")
                yield Log(id="activity-log", auto_scroll=True)

        # ── Bottom: result banner ─────────────────────────────────────────
        with Container(id="result-panel", classes="hidden"):
            yield Static("", id="result-text")
            yield Static("", id="result-path")

        yield Footer()

    # ── Event handlers ────────────────────────────────────────────────────────

    @on(Button.Pressed, "#process-btn")
    def handle_process(self) -> None:
        if self.processing:
            return
        url = self.query_one("#url-input", Input).value.strip()
        if not url:
            self._log("Please enter an image URL first.", style="bold red")
            return
        fmt = "PNG" if self.query_one("#fmt-png", RadioButton).value else "JPEG"
        self._start_processing(url, fmt)

    @on(Button.Pressed, "#clear-btn")
    def handle_clear(self) -> None:
        self.query_one("#url-input", Input).value = ""
        self.query_one("#activity-log", Log).clear()
        self._hide_result()

    @on(Input.Submitted, "#url-input")
    def handle_enter(self) -> None:
        self.handle_process()

    def action_clear_log(self) -> None:
        self.query_one("#activity-log", Log).clear()

    # ── Processing (runs in a worker thread) ─────────────────────────────────

    @work(thread=True)
    def _start_processing(self, url: str, fmt: str) -> None:
        self.call_from_thread(self._set_processing, True)
        self._log(f"Starting …  format={fmt}", style="bold cyan")

        try:
            # Step 1 — download
            self._log(f"[1/6] Downloading image from URL …")
            img = download_image(url)
            self._log(f"      Original size: {img.width}×{img.height} px")

            # Step 2 — white background
            self._log("[2/6] Applying white background …")
            img = apply_white_background(img)

            # Step 3 — resize
            self._log(f"[3/6] Resizing to {TARGET_W}×{TARGET_H} px (with padding) …")
            img = resize_with_padding(img)

            # Step 4 — border
            self._log(f"[4/5] Adding {BORDER_SIZE} px black border …")
            img = add_border(img)

            # Step 5 — logo watermark
            logo_status = "found" if LOGO_PATH.is_file() else "not found — will be added later"
            self._log(f"[5/6] Logo watermark ({logo_status}) …")
            img = apply_logo(img)

            # Step 6 — save
            self._log(f"[6/6] Saving as {fmt} …")
            path = save_image(img, fmt)
            size = human_size(path)

            self._log(f"Done!  Saved to: {path}", style="bold green")
            self._log(f"       File size: {size}")
            self.call_from_thread(self._show_result, path, size)

        except requests.exceptions.ConnectionError:
            self._log("Error: Could not connect — check your internet connection.", style="bold red")
        except requests.exceptions.Timeout:
            self._log("Error: Request timed out while downloading the image.", style="bold red")
        except requests.exceptions.HTTPError as exc:
            self._log(f"Error: HTTP {exc.response.status_code} — {exc}", style="bold red")
        except ValueError as exc:
            self._log(f"Error: {exc}", style="bold red")
        except Exception as exc:
            self._log(f"Unexpected error: {exc}", style="bold red")
        finally:
            self.call_from_thread(self._set_processing, False)

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _log(self, message: str, style: str = "") -> None:
        """Thread-safe log write."""
        log = self.query_one("#activity-log", Log)
        self.call_from_thread(log.write_line, message)

    def _set_processing(self, state: bool) -> None:
        self.processing = state
        btn = self.query_one("#process-btn", Button)
        btn.label   = "Processing …" if state else "Process Image"
        btn.disabled = state

    def _show_result(self, path: Path, size: str) -> None:
        panel = self.query_one("#result-panel")
        panel.remove_class("hidden")
        self.query_one("#result-text", Static).update(
            f"✔ Image processed successfully  ({size})"
        )
        self.query_one("#result-path", Static).update(f"Saved → {path}")

    def _hide_result(self) -> None:
        self.query_one("#result-panel").add_class("hidden")


# ── Entry point ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    ImageProcessorTUI().run()
