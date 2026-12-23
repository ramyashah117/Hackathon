"""
MODULE 3: UNIFIED TAMPERING DETECTION
Combines:
1. Full-document Error Level Analysis (ELA) heatmap & suspicious region bounding boxes (Person 3).
2. Forensic checks: Photo Region ELA + Noise, Text/MRZ Consistency,
   Image Metadata/EXIF inspection, and Stamp Presence (Hackathon-new).
"""
import io
import os

import cv2
import numpy as np
from PIL import Image, ImageChops, ImageOps

from modules.document_conversion import convert_document_to_jpeg

EDITING_SOFTWARE = [
    b"photoshop", b"gimp", b"canva", b"pixlr", b"lightroom", b"affinity",
    b"picsart", b"snapseed", b"illustrator", b"coreldraw", b"paint.net",
]

STAMPED_TYPES = {"passport", "visa", "permit"}
TAMPERING_THRESHOLD = 1.0


def _decode_image_bytes(document_bytes):
    arr = np.frombuffer(document_bytes, dtype=np.uint8)
    image = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Could not decode document image bytes.")
    return image


def _decode_analysis_image(document_bytes, filename=None):
    """Decode pixels from the uploaded format where possible, without JPEG recompression."""
    try:
        with Image.open(io.BytesIO(document_bytes)) as source_image:
            source_image.load()
            image = ImageOps.exif_transpose(source_image).convert("RGB")
        image_array = np.asarray(image)
        return cv2.cvtColor(image_array, cv2.COLOR_RGB2BGR), document_bytes
    except (OSError, ValueError):
        normalized_bytes = convert_document_to_jpeg(document_bytes, filename)
        return _decode_image_bytes(normalized_bytes), normalized_bytes


def check_metadata_bytes(document_bytes):
    """Check raw bytes & EXIF metadata for editing software or stripped camera info."""
    raw_lower = document_bytes.lower()
    for name in EDITING_SOFTWARE:
        if name in raw_lower:
            return {
                "score": 1.0,
                "status": "Suspicious",
                "detail": f"Editing software signature detected ({name.decode()})",
            }

    try:
        pil_img = Image.open(io.BytesIO(document_bytes))
        exif = pil_img.getexif()
        exif_ifd = exif.get_ifd(0x8769) if exif else {}
        modified = exif.get(306) if exif else None
        original = exif_ifd.get(36867) if exif_ifd else None

        if modified and original and modified != original:
            return {
                "score": 0.7,
                "status": "Warning",
                "detail": "Image modified after original capture time",
            }
        if not exif or (not exif.get(271) and not exif.get(272) and not original):
            return {
                "score": 0.0,
                "status": "Inconclusive",
                "detail": "No camera EXIF metadata; scans and screenshots commonly omit it",
            }
        return {
            "score": 0.0,
            "status": "Normal",
            "detail": "Consistent camera metadata present",
        }
    except Exception:
        return {
            "score": 0.2,
            "status": "Notice",
            "detail": "Metadata unavailable for this image format",
        }


def check_text_consistency(checks, comparisons):
    """MRZ checksums + MRZ-vs-printed comparisons. Each failure = one signal."""
    check_signals = list((checks or {}).values())
    comparison_signals = list(comparisons or [])
    signals = check_signals + comparison_signals
    if not signals:
        return None, "Not applicable (no MRZ)"
    failed = sum(1 for ok in signals if not ok)
    score = failed / len(signals)
    mrz_all_ok = bool(check_signals) and all(check_signals)
    failed_comparisons = sum(1 for agrees in comparison_signals if not agrees)
    if failed_comparisons > 0:
        if mrz_all_ok and (failed_comparisons == 1 or score < 0.35):
            return score, "Minor OCR/text variance"
        return score, "Review required: printed/MRZ mismatch"
    if score >= 0.5:
        return score, "Suspicious"
    if score > 0:
        return score, "Minor inconsistencies"
    return 0.0, "Normal"


def find_photo_region(image):
    """Locate the holder photo: face detector first, else a passport layout guess."""
    h, w = image.shape[:2]
    data_dir = getattr(getattr(cv2, "data", None), "haarcascades", None)
    if data_dir:
        path = os.path.join(data_dir, "haarcascade_frontalface_default.xml")
        if os.path.exists(path):
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
            faces = cv2.CascadeClassifier(path).detectMultiScale(
                gray, scaleFactor=1.1, minNeighbors=5
            )
            if len(faces) > 0:
                x, y, fw, fh = max(faces, key=lambda f: f[2] * f[3])
                pad = int(0.2 * fw)
                return (
                    max(x - pad, 0),
                    max(y - pad, 0),
                    min(x + fw + pad, w),
                    min(y + fh + pad, h),
                ), "face detector"
    return (int(w * 0.04), int(h * 0.63), int(w * 0.32), int(h * 0.88)), "layout guess"


def check_photo_bytes(document_bytes, image, doc_type):
    """ELA + noise comparison of the holder photo region vs the rest of the document."""
    dtype = (doc_type or "passport").strip().lower().replace(" ", "_")
    region, source = find_photo_region(image)
    if source == "layout guess" and dtype != "passport":
        return None, "Photo not located"

    with Image.open(io.BytesIO(document_bytes)) as source_image:
        pil = ImageOps.exif_transpose(source_image).convert("RGB")
    buf = io.BytesIO()
    pil.save(buf, "JPEG", quality=90)
    buf.seek(0)
    ela = np.asarray(
        ImageChops.difference(pil, Image.open(buf)).convert("L"), dtype=np.float32
    )

    x1, y1, x2, y2 = region
    if x2 <= x1 or y2 <= y1:
        return None, "Photo region invalid"

    mask = np.ones(ela.shape, bool)
    mask[y1:y2, x1:x2] = False
    if not mask.any():
        return None, "Photo covers entire image"

    ela_ratio = (ela[y1:y2, x1:x2].mean() + 1e-6) / (ela[mask].mean() + 1e-6)
    ela_score = float(np.clip((abs(np.log(ela_ratio)) - 1.2) / 0.8, 0, 1))

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY).astype(np.float32)
    detail = np.abs(gray - cv2.GaussianBlur(gray, (0, 0), 1.2))
    noise_ratio = (detail[y1:y2, x1:x2].mean() + 1e-6) / (detail[mask].mean() + 1e-6)
    if noise_ratio < 0.45:
        noise_score = (0.45 - noise_ratio) / 0.25
    elif noise_ratio > 2.5:
        noise_score = (noise_ratio - 2.5) / 1.5
    else:
        noise_score = 0.0

    score = float(np.clip(max(ela_score, noise_score), 0, 1))
    return score, ("No strong anomaly" if score < 0.25 else "Heuristic anomaly")


def check_stamp(image, doc_type):
    """Detect possible red/purple stamp ink; this does not authenticate a stamp."""
    dtype = (doc_type or "passport").strip().lower().replace(" ", "_")
    if dtype not in STAMPED_TYPES:
        return None, "Not applicable"
    h, w = image.shape[:2]
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
    purple = cv2.inRange(hsv, (125, 60, 60), (170, 255, 255))
    red = cv2.inRange(hsv, (0, 120, 80), (8, 255, 255)) | cv2.inRange(
        hsv, (172, 120, 80), (180, 255, 255)
    )
    mask = cv2.morphologyEx(purple | red, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if any(cv2.contourArea(c) > 0.002 * h * w for c in contours):
        return 0.0, "Presence detected; authenticity not verified"
    return 0.0, "No stamp detected; requirement not verified"


def run_ela_visuals(document_bytes, filename=None):
    """Normalize input to JPEG, then return ELA indicators and visualizations."""
    document_bytes = convert_document_to_jpeg(document_bytes, filename)
    original = _decode_image_bytes(document_bytes)
    with Image.open(io.BytesIO(document_bytes)) as source_image:
        original_pil = source_image.convert("RGB")

    compressed_buffer = io.BytesIO()
    original_pil.save(compressed_buffer, format="JPEG", quality=90)
    compressed = _decode_image_bytes(compressed_buffer.getvalue())
    compressed = cv2.resize(compressed, (original.shape[1], original.shape[0]))

    difference = cv2.absdiff(original, compressed)
    ela_image = cv2.convertScaleAbs(difference, alpha=15)
    gray = cv2.cvtColor(ela_image, cv2.COLOR_BGR2GRAY)
    residual = gray.astype(np.float32)
    median = float(np.median(residual))
    mad = float(np.median(np.abs(residual - median)))
    threshold_level = max(30, int(np.ceil(median + 4.0 * max(mad, 1.0))))
    _, threshold_image = cv2.threshold(
        gray, threshold_level, 255, cv2.THRESH_BINARY
    )

    suspicious_pixels = cv2.countNonZero(threshold_image)
    total_pixels = threshold_image.shape[0] * threshold_image.shape[1]
    suspicious_percentage = (suspicious_pixels / total_pixels) * 100

    marked_document = original.copy()
    contours, _ = cv2.findContours(
        threshold_image, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    minimum_area = max(8, original.shape[0] * original.shape[1] * 0.00002)
    suspicious_regions = 0

    for contour in contours:
        if cv2.contourArea(contour) > minimum_area:
            x, y, width, height = cv2.boundingRect(contour)
            cv2.rectangle(
                marked_document, (x, y), (x + width, y + height), (0, 0, 255), 2
            )
            suspicious_regions += 1

    possible_tampering = (
        suspicious_percentage > TAMPERING_THRESHOLD and suspicious_regions > 0
    )
    if possible_tampering:
        assessment = "suspicious-indicator"
    elif suspicious_regions:
        assessment = "localized-indicator"
    else:
        assessment = "no-strong-anomaly"

    ela_stats = {
        "suspicious_percentage": round(float(suspicious_percentage), 2),
        "suspicious_regions": suspicious_regions,
        "possible_tampering": bool(possible_tampering),
        "assessment": assessment,
        "source_format": "JPEG",
        "detail": "ELA is a heuristic indicator, not proof of document tampering",
    }
    images = {
        "ela_image": ela_image,
        "threshold_image": threshold_image,
        "marked_document": marked_document,
    }
    return ela_stats, images


def analyze_tampering(
    document_bytes,
    doc_type="passport",
    checks=None,
    comparisons=None,
    source_document_bytes=None,
    filename=None,
):
    """Run unified tampering detection and return metrics, breakdown, and visual images."""
    source_bytes = source_document_bytes if source_document_bytes is not None else document_bytes
    meta = check_metadata_bytes(source_bytes)
    image, analysis_bytes = _decode_analysis_image(source_bytes, filename)
    photo_signal = check_photo_bytes(analysis_bytes, image, doc_type)
    stamp_signal = check_stamp(image, doc_type)

    signals = {
        "Photo Region": photo_signal,
        "Text Consistency": check_text_consistency(checks, comparisons),
        "Image Metadata": (meta["score"], meta["status"]),
        "Stamp": stamp_signal,
    }
    ela_stats, images = run_ela_visuals(analysis_bytes, filename)

    weights = {
        "Photo Region": 0.20,
        "Text Consistency": 0.25,
        "Image Metadata": 0.10,
        "Stamp": 0.10,
    }
    used = {k: v for k, v in signals.items() if v[0] is not None}
    total_weight = sum(weights[k] for k in used) or 1.0
    probability = sum(weights[k] * used[k][0] for k in used) / total_weight

    return {
        "ela": ela_stats,
        "metadata": meta,
        "signals": {
            k: {"score": (round(float(v[0]), 3) if v[0] is not None else None), "label": v[1]}
            for k, v in signals.items()
        },
        "tampering_probability": round(float(probability), 3),
        "images": images,
        "limitations": [
            "Photo-region anomalies cannot establish portrait replacement without a trusted original or template.",
            "Stamp color detection indicates presence only; stamp design and issuing authority are not authenticated.",
            "ELA and metadata are forensic indicators, not proof of tampering.",
        ],
    }
