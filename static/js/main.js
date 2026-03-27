/**
 * main.js — Image Processor frontend
 *
 * Input methods: Ctrl+V paste · drag & drop · file picker click
 * Options: format (JPEG/PNG) · logo corner · remove background (AI)
 */

"use strict";

// ── DOM ──────────────────────────────────────────────────────────────────────
const dropZone    = document.getElementById("drop-zone");
const fileInput   = document.getElementById("file-input");
const dropLabel   = document.getElementById("drop-label");
const dropIcon    = document.getElementById("drop-icon");
const previewImg  = document.getElementById("preview-img");
const previewName = document.getElementById("preview-name");

const formatSel    = document.getElementById("format");
const logoCornerSel = document.getElementById("logo-corner");
const logoUrlInput = document.getElementById("logo-url");
const removeBgChk  = document.getElementById("remove-bg");

const form        = document.getElementById("process-form");
const submitBtn   = document.getElementById("submit-btn");

const errorBanner = document.getElementById("error-banner");
const errorMsg    = document.getElementById("error-message");

const resultCard  = document.getElementById("result-card");
const resultMeta  = document.getElementById("result-meta");
const resultImg   = document.getElementById("result-img");
const linkInput   = document.getElementById("link-input");
const copyBtn     = document.getElementById("copy-btn");
const downloadBtn = document.getElementById("download-btn");
const resetBtn    = document.getElementById("reset-btn");

// ── State ────────────────────────────────────────────────────────────────────
let selectedFile = null;

// ── Helpers ──────────────────────────────────────────────────────────────────

function showError(msg) {
  errorMsg.textContent = msg;
  errorBanner.hidden   = false;
  errorBanner.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function hideError() {
  errorBanner.hidden   = true;
  errorMsg.textContent = "";
}

function setLoading(on) {
  submitBtn.disabled = on;
  submitBtn.classList.toggle("loading", on);
  if (on) {
    submitBtn.querySelector(".btn-text").textContent =
      removeBgChk.checked ? "Removing background…" : "Processing…";
  } else {
    submitBtn.querySelector(".btn-text").textContent = "Process Image";
  }
}

function formatBytes(b) {
  if (b < 1024)        return `${b} B`;
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`;
  return `${(b / 1024 ** 2).toFixed(2)} MB`;
}

function setFile(file) {
  if (!file || !file.type.startsWith("image/")) {
    showError("Please provide a valid image file (JPEG, PNG, GIF, WebP, …).");
    return;
  }
  selectedFile = file;

  const reader = new FileReader();
  reader.onload = (e) => {
    previewImg.src    = e.target.result;
    previewImg.hidden = false;
  };
  reader.readAsDataURL(file);

  dropIcon.textContent  = "✔";
  dropLabel.textContent = "Image ready — click Process to continue";
  previewName.textContent =
    `${file.name || "pasted-image"}  (${formatBytes(file.size)})`;
  dropZone.classList.add("has-file");

  submitBtn.disabled = false;
  hideError();
}

// ── Input: click ─────────────────────────────────────────────────────────────
dropZone.addEventListener("click", () => fileInput.click());
dropZone.addEventListener("keydown", (e) => {
  if (e.key === "Enter" || e.key === " ") fileInput.click();
});
fileInput.addEventListener("change", () => {
  if (fileInput.files[0]) setFile(fileInput.files[0]);
});

// ── Input: drag & drop ───────────────────────────────────────────────────────
dropZone.addEventListener("dragover",  (e) => { e.preventDefault(); dropZone.classList.add("drag-over"); });
dropZone.addEventListener("dragleave", ()  => dropZone.classList.remove("drag-over"));
dropZone.addEventListener("drop", (e) => {
  e.preventDefault();
  dropZone.classList.remove("drag-over");
  const file = e.dataTransfer.files[0];
  if (file) setFile(file);
});

// ── Input: Ctrl+V paste ───────────────────────────────────────────────────────
document.addEventListener("paste", (e) => {
  if (["INPUT", "TEXTAREA"].includes(document.activeElement.tagName)) return;
  const imageItem = Array.from(e.clipboardData?.items ?? [])
    .find((i) => i.type.startsWith("image/"));
  if (imageItem) {
    e.preventDefault();
    const file = imageItem.getAsFile();
    if (file) setFile(file);
  }
});

// ── Form submit ───────────────────────────────────────────────────────────────
form.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!selectedFile) { showError("Please select or paste an image first."); return; }

  hideError();
  setLoading(true);
  resultCard.hidden = true;

  try {
    const fd = new FormData();
    fd.append("file",         selectedFile, selectedFile.name || "paste.png");
    fd.append("format",       formatSel.value);
    fd.append("remove_bg",    removeBgChk.checked ? "1" : "0");
    fd.append("logo_corner",  logoCornerSel.value);
    fd.append("logo_url",     logoUrlInput.value.trim());

    const resp = await fetch("/process", { method: "POST", body: fd });
    const data = await resp.json();

    if (!resp.ok) throw new Error(data.error || `Server error ${resp.status}`);

    const processedUrl = data.processed_url;

    // Size from HEAD (best-effort)
    let sizeText = "";
    try {
      const h  = await fetch(processedUrl, { method: "HEAD" });
      const cl = h.headers.get("Content-Length");
      if (cl) sizeText = ` · ${formatBytes(Number(cl))}`;
    } catch { /* optional */ }

    const bgNote = removeBgChk.checked ? " · Background removed (AI)" : "";
    resultMeta.textContent =
      `Format: ${formatSel.value} · 2020 × 2020 px (with 10 px border)${sizeText}${bgNote}`;

    resultImg.src        = processedUrl;
    downloadBtn.href     = processedUrl;
    downloadBtn.download = `processed.${formatSel.value === "JPEG" ? "jpg" : "png"}`;

    const absoluteUrl = `${location.origin}${processedUrl}`;
    linkInput.value   = absoluteUrl;

    resultCard.hidden = false;
    resultCard.scrollIntoView({ behavior: "smooth", block: "start" });

  } catch (err) {
    showError(err.message || "An unexpected error occurred.");
  } finally {
    setLoading(false);
  }
});

// ── Copy link ─────────────────────────────────────────────────────────────────
copyBtn.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(linkInput.value);
    copyBtn.textContent = "Copied!";
    copyBtn.classList.add("copied");
    setTimeout(() => {
      copyBtn.textContent = "Copy Link";
      copyBtn.classList.remove("copied");
    }, 2000);
  } catch {
    linkInput.select();
    document.execCommand("copy");
  }
});
linkInput.addEventListener("click", () => linkInput.select());

// ── Reset ─────────────────────────────────────────────────────────────────────
resetBtn.addEventListener("click", () => {
  selectedFile          = null;
  fileInput.value       = "";
  previewImg.hidden     = true;
  previewImg.src        = "";
  previewName.textContent = "";
  dropIcon.textContent  = "🖼";
  dropLabel.textContent = "Click, drag & drop, or paste an image here";
  dropZone.classList.remove("has-file");
  submitBtn.disabled    = true;
  resultCard.hidden     = true;
  removeBgChk.checked   = false;
  logoUrlInput.value    = "";
  hideError();
  window.scrollTo({ top: 0, behavior: "smooth" });
});
