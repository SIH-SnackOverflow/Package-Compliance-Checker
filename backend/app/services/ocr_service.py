"""
OCR pipeline: image preprocessing + text/word-box extraction.

Pipeline:
  1. Load image, correct orientation if EXIF says to.
  2. Preprocess with OpenCV (grayscale, denoise, adaptive threshold) to help
     Tesseract on real-world packaging photos (glare, low contrast, curved
     surfaces).
  3. Run Tesseract in "data" mode to get per-word text + bounding boxes +
     confidence, which the rule engine and readability checks both need.

This is deliberately conservative/classic-CV rather than a deep model, so it
runs fast on CPU with zero extra downloads — good fit for a hackathon demo.
Swapping in a fine-tuned detector/recognizer later only touches this file.
"""
from dataclasses import dataclass, field

import cv2
import numpy as np
import pytesseract
from PIL import Image, ImageOps

from app.core.config import settings


@dataclass
class OcrWord:
    text: str
    left: int
    top: int
    width: int
    height: int
    conf: float
    line_num: int
    block_num: int


@dataclass
class OcrResult:
    full_text: str
    words: list[OcrWord] = field(default_factory=list)
    mean_confidence: float = 0.0
    image_width: int = 0
    image_height: int = 0


def _preprocess(image_bgr: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)

    # Upscale small images — Tesseract does much better above ~300dpi-equivalent.
    h, w = gray.shape[:2]
    if max(h, w) < 1600:
        scale = 1600 / max(h, w)
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

    gray = cv2.fastNlMeansDenoising(gray, h=10)

    # Adaptive threshold handles uneven lighting/glare on packaging photos
    # better than a single global threshold.
    thresh = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 11
    )
    return thresh


def load_image(path: str) -> np.ndarray:
    pil_img = Image.open(path)
    pil_img = ImageOps.exif_transpose(pil_img)  # respect camera rotation
    pil_img = pil_img.convert("RGB")
    return cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)


def run_ocr(image_path: str) -> OcrResult:
    image_bgr = load_image(image_path)
    orig_h, orig_w = image_bgr.shape[:2]

    processed = _preprocess(image_bgr)
    proc_h, proc_w = processed.shape[:2]
    scale_x, scale_y = orig_w / proc_w, orig_h / proc_h

    data = pytesseract.image_to_data(
        processed,
        lang=settings.TESSERACT_LANG,
        config="--oem 3 --psm 6",
        output_type=pytesseract.Output.DICT,
    )

    words: list[OcrWord] = []
    confidences: list[float] = []
    texts: list[str] = []

    n = len(data["text"])
    for i in range(n):
        text = data["text"][i].strip()
        conf_raw = data["conf"][i]
        try:
            conf = float(conf_raw)
        except (ValueError, TypeError):
            conf = -1.0
        if not text or conf < 0:
            continue

        # Map coordinates back to the original (un-upscaled) image space.
        left = int(data["left"][i] * scale_x)
        top = int(data["top"][i] * scale_y)
        width = int(data["width"][i] * scale_x)
        height = int(data["height"][i] * scale_y)

        words.append(
            OcrWord(
                text=text,
                left=left,
                top=top,
                width=width,
                height=height,
                conf=conf,
                line_num=data["line_num"][i],
                block_num=data["block_num"][i],
            )
        )
        confidences.append(conf)
        texts.append(text)

    mean_conf = sum(confidences) / len(confidences) if confidences else 0.0

    return OcrResult(
        full_text=" ".join(texts),
        words=words,
        mean_confidence=round(mean_conf, 2),
        image_width=orig_w,
        image_height=orig_h,
    )
