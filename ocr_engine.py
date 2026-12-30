"""
OCR Engine Module for Automated Expense Tracker with Receipt OCR.
Handles Tesseract binary detection, image preprocessing (grayscale, binarization, denoising),
PDF rendering, and text extraction.
"""

import os
import shutil
import cv2
import numpy as np
import pytesseract
from PIL import Image, ImageOps
import pymupdf  # PyMuPDF


# ---------------------------------------------------------------------------
# Tesseract Path Detection & Setup
# ---------------------------------------------------------------------------
def find_tesseract_binary():
    """
    Search for the Tesseract OCR binary across common local and system paths.
    Returns the executable path if found, otherwise None.
    """
    base_dir = os.path.dirname(os.path.abspath(__file__))

    candidate_paths = [
        # 1. Project-local bundled tesseract
        os.path.join(base_dir, "tesseract", "tesseract.exe"),
        os.path.join(base_dir, "tesseract", "tesseract"),
        # 2. System PATH
        shutil.which("tesseract"),
        shutil.which("tesseract.exe"),
        # 3. Standard Windows locations
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe"),
        # 4. Standard Linux / Unix paths
        "/usr/bin/tesseract",
        "/usr/local/bin/tesseract",
    ]

    for path in candidate_paths:
        if path and os.path.isfile(path) and os.access(path, os.X_OK):
            return os.path.abspath(path)

    return None


# Configure pytesseract with detected binary
TESSERACT_PATH = find_tesseract_binary()
if TESSERACT_PATH:
    pytesseract.pytesseract.tesseract_cmd = TESSERACT_PATH
    tessdata_dir = os.path.join(os.path.dirname(TESSERACT_PATH), "tessdata")
    if os.path.exists(tessdata_dir):
        os.environ["TESSDATA_PREFIX"] = tessdata_dir


def get_tesseract_status():
    """
    Check if Tesseract OCR is installed and available.
    Returns a dict with detection status, executable path, and version string.
    """
    current_path = getattr(pytesseract.pytesseract, "tesseract_cmd", "tesseract")
    if not os.path.isfile(current_path):
        resolved = find_tesseract_binary()
        if resolved:
            pytesseract.pytesseract.tesseract_cmd = resolved
            current_path = resolved

    if os.path.isfile(current_path):
        try:
            version = pytesseract.get_tesseract_version()
            return {
                "available": True,
                "path": current_path,
                "version": str(version),
                "message": f"Tesseract OCR v{version} detected successfully."
            }
        except Exception as e:
            return {
                "available": False,
                "path": current_path,
                "version": "Unknown",
                "message": f"Tesseract found but failed to execute: {e}"
            }

    return {
        "available": False,
        "path": None,
        "version": None,
        "message": "Tesseract binary not found. Please install Tesseract OCR or specify its path."
    }


# ---------------------------------------------------------------------------
# Image Preprocessing Pipeline
# ---------------------------------------------------------------------------
def preprocess_image(cv_image, method="adaptive"):
    """
    Apply computer vision filters to clean up receipt images for higher OCR accuracy.

    Methods:
        - 'adaptive': Grayscale -> Gaussian Blur -> Adaptive Gaussian Thresholding (Best for shadows/uneven light)
        - 'otsu': Grayscale -> Bilateral Filter -> Otsu's Binarization (Best for clean scans)
        - 'contrast': Grayscale -> CLAHE contrast boost -> Unsharp Mask (Best for faded thermal receipts)
        - 'grayscale': Grayscale only (No thresholding)
    """
    if cv_image is None or cv_image.size == 0:
        raise ValueError("Invalid image input provided for preprocessing.")

    # Convert to grayscale if image has color channels
    if len(cv_image.shape) == 3:
        gray = cv2.cvtColor(cv_image, cv2.COLOR_BGR2GRAY)
    else:
        gray = cv_image.copy()

    # Preprocessing pipelines
    if method == "adaptive":
        # Denoise with slight median blur, then adaptive thresholding
        blurred = cv2.medianBlur(gray, 3)
        processed = cv2.adaptiveThreshold(
            blurred, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 21, 11
        )
    elif method == "otsu":
        # Bilateral filter preserves sharp edges while smoothing paper grain
        filtered = cv2.bilateralFilter(gray, 9, 75, 75)
        _, processed = cv2.threshold(filtered, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    elif method == "contrast":
        # Contrast Limited Adaptive Histogram Equalization (CLAHE)
        clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
        contrast_boost = clahe.apply(gray)
        # Sharpening kernel
        kernel = np.array([[-1, -1, -1], [-1, 9, -1], [-1, -1, -1]])
        processed = cv2.filter2D(contrast_boost, -1, kernel)
    else:
        # Default fallback: Grayscale only
        processed = gray

    return processed


# ---------------------------------------------------------------------------
# File Loading (Images & PDFs)
# ---------------------------------------------------------------------------
def load_image_from_file(file_obj_or_path):
    """
    Convert a file path, file-like buffer, or PDF into an OpenCV BGR image and PIL Image.
    Returns (cv_image, pil_image).
    """
    # 1. Check if input is a PDF
    is_pdf = False
    if isinstance(file_obj_or_path, str):
        if file_obj_or_path.lower().endswith(".pdf"):
            is_pdf = True
    elif hasattr(file_obj_or_path, "name") and file_obj_or_path.name.lower().endswith(".pdf"):
        is_pdf = True

    if is_pdf:
        # Render first page of PDF using PyMuPDF at 300 DPI
        if isinstance(file_obj_or_path, str):
            doc = pymupdf.open(file_obj_or_path)
        else:
            file_bytes = file_obj_or_path.read()
            # Reset pointer in case it's reused
            if hasattr(file_obj_or_path, "seek"):
                file_obj_or_path.seek(0)
            doc = pymupdf.open(stream=file_bytes, filetype="pdf")

        if len(doc) == 0:
            raise ValueError("The provided PDF contains no pages.")

        page = doc.load_page(0)
        # Zoom factor 2.0 or 3.0 gives ~300 DPI for standard resolution
        zoom = 2.0
        mat = pymupdf.Matrix(zoom, zoom)
        pix = page.get_pixmap(matrix=mat)
        pil_img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        cv_img = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
        return cv_img, pil_img

    # 2. Handle standard image file or stream
    if isinstance(file_obj_or_path, str):
        pil_img = ImageOps.exif_transpose(Image.open(file_obj_or_path)).convert("RGB")
    else:
        pil_img = ImageOps.exif_transpose(Image.open(file_obj_or_path)).convert("RGB")
        if hasattr(file_obj_or_path, "seek"):
            file_obj_or_path.seek(0)

    cv_img = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
    return cv_img, pil_img


# ---------------------------------------------------------------------------
# Text Extraction (OCR Pipeline)
# ---------------------------------------------------------------------------
def extract_text_from_image(file_obj_or_path, method="adaptive"):
    """
    Full OCR pipeline:
    1. Loads receipt image or PDF
    2. Applies selected preprocessing method
    3. Runs Tesseract OCR
    4. Returns dict with raw text, preprocessed image, and execution status.
    """
    status = get_tesseract_status()
    if not status["available"]:
        return {
            "success": False,
            "raw_text": "",
            "preprocessed_image": None,
            "original_image": None,
            "error": status["message"]
        }

    try:
        cv_original, pil_original = load_image_from_file(file_obj_or_path)
        cv_processed = preprocess_image(cv_original, method=method)
        pil_processed = Image.fromarray(cv_processed)

        # Run Tesseract with page segmentation mode 6 (Assume a single uniform block of text)
        custom_config = r"--oem 3 --psm 6"
        raw_text = pytesseract.image_to_string(pil_processed, config=custom_config)

        # If PSM 6 yielded empty text, fallback to default PSM 3 (Fully automatic page segmentation)
        if not raw_text.strip():
            raw_text = pytesseract.image_to_string(pil_processed, config=r"--oem 3 --psm 3")

        # Fallback: if binarization removed faint text, try directly on grayscale
        if not raw_text.strip() and method != "grayscale":
            raw_text = pytesseract.image_to_string(pil_original, config=r"--oem 3 --psm 6")

        return {
            "success": True,
            "raw_text": raw_text.strip(),
            "preprocessed_image": pil_processed,
            "original_image": pil_original,
            "error": None
        }

    except Exception as e:
        return {
            "success": False,
            "raw_text": "",
            "preprocessed_image": None,
            "original_image": None,
            "error": f"OCR processing failed: {str(e)}"
        }
