"""
MODULE 3: UNIFIED TAMPERING DETECTION
Combines:
1. Full-document Error Level Analysis (ELA) heatmap & suspicious region bounding boxes (Person 3).
2. Multi-signal forensic checks: Photo Region ELA + Noise, Text/MRZ Consistency,
   Image Metadata/EXIF inspection, and Stamp Presence (Hackathon-new).
"""
import io
import os

import cv2
import numpy as np
from PIL import Image, ImageChops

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
    if any(not agrees for agrees in comparison_signals):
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

    pil = Image.open(io.BytesIO(document_bytes)).convert("RGB")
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


def check_texture_consistency(image, grid_size=64):
    """Find connected image regions with unusually different local sharpness/noise."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    height, width = gray.shape
    laplacian = cv2.Laplacian(gray, cv2.CV_32F)
    blocks = []

    for y in range(0, height, grid_size):
        for x in range(0, width, grid_size):
            patch = laplacian[y:min(y + grid_size, height), x:min(x + grid_size, width)]
            if min(patch.shape) < 32:
                continue
            blocks.append((y // grid_size, x // grid_size, x, y, patch.shape[1], patch.shape[0], float(np.var(patch))))

    if len(blocks) < 4:
        return None, "Image too small for regional texture comparison", []

    variances = np.array([block[6] for block in blocks], dtype=np.float32)
    log_variances = np.log1p(variances)
    median = float(np.median(log_variances))
    mad = float(np.median(np.abs(log_variances - median)))
    threshold = max(2.5 * 1.4826 * mad, float(np.log(1.5)))
    median_variance = float(np.median(variances))
    grid = np.zeros(
        (int(np.ceil(height / grid_size)), int(np.ceil(width / grid_size))),
        dtype=np.uint8,
    )

    for block, log_variance, variance in zip(blocks, log_variances, variances):
        row, column = block[:2]
        if abs(float(log_variance) - median) > threshold and (
            float(variance) > 5.0 or median_variance > 5.0
        ):
            grid[row, column] = 1

    component_count, _, stats, _ = cv2.connectedComponentsWithStats(
        grid, connectivity=8
    )
    regions = []
    suspicious_blocks = 0
    for component in range(1, component_count):
        block_count = int(stats[component, cv2.CC_STAT_AREA])
        if block_count < 2:
            continue
        x = int(stats[component, cv2.CC_STAT_LEFT] * grid_size)
        y = int(stats[component, cv2.CC_STAT_TOP] * grid_size)
        right = min(
            width,
            int((stats[component, cv2.CC_STAT_LEFT] + stats[component, cv2.CC_STAT_WIDTH]) * grid_size),
        )
        bottom = min(
            height,
            int((stats[component, cv2.CC_STAT_TOP] + stats[component, cv2.CC_STAT_HEIGHT]) * grid_size),
        )
        regions.append((x, y, right - x, bottom - y))
        suspicious_blocks += block_count

    score = float(np.clip(suspicious_blocks / max(1, len(blocks) * 0.08), 0, 1))
    if regions:
        label = f"{len(regions)} regional texture mismatch(es); manual review recommended"
    else:
        label = "No strong regional texture mismatch"
    return score, label, regions


def check_text_layout(document_bytes, min_confidence=40):
    """Flag OCR text lines whose height differs markedly from their text block."""
    try:
        from modules.ocr_extraction import pytesseract
    except ImportError:
        return None, "Text layout check unavailable: pytesseract is not installed", []

    try:
        with Image.open(io.BytesIO(document_bytes)) as source_image:
            image = source_image.convert("RGB")
        data = pytesseract.image_to_data(
            image,
            output_type=pytesseract.Output.DICT,
            config="--psm 6",
        )
    except pytesseract.TesseractNotFoundError:
        return None, "Text layout check unavailable: Tesseract is not installed", []
    except pytesseract.TesseractError as exc:
        return None, f"Text layout check unavailable: {exc}", []
    except (OSError, ValueError) as exc:
        return None, f"Text layout check unavailable: {exc}", []

    lines_by_block = {}
    for index, text in enumerate(data["text"]):
        try:
            confidence = float(data["conf"][index])
        except (TypeError, ValueError):
            continue
        if confidence < min_confidence or not text.strip():
            continue

        block_id = int(data["block_num"][index])
        line_id = (block_id, int(data["par_num"][index]), int(data["line_num"][index]))
        left = int(data["left"][index])
        top = int(data["top"][index])
        right = left + int(data["width"][index])
        bottom = top + int(data["height"][index])
        line = lines_by_block.setdefault(
            line_id,
            {"left": left, "top": top, "right": right, "bottom": bottom},
        )
        line["left"] = min(line["left"], left)
        line["top"] = min(line["top"], top)
        line["right"] = max(line["right"], right)
        line["bottom"] = max(line["bottom"], bottom)

    blocks = {}
    for (block_id, _, _), line in lines_by_block.items():
        blocks.setdefault(block_id, []).append(line)

    analysis_groups = [lines for lines in blocks.values() if len(lines) >= 4]
    if not analysis_groups:
        all_lines = list(lines_by_block.values())
        if len(all_lines) >= 4:
            analysis_groups = [all_lines]

    analyzed_lines = 0
    anomalies = []
    for lines in analysis_groups:
        heights = np.array(
            [line["bottom"] - line["top"] for line in lines], dtype=np.float32
        )
        median_height = float(np.median(heights))
        if median_height <= 0:
            continue
        analyzed_lines += len(lines)
        for line, line_height in zip(lines, heights):
            if abs(float(line_height) - median_height) / median_height > 0.45:
                anomalies.append(
                    (
                        line["left"],
                        line["top"],
                        line["right"] - line["left"],
                        line["bottom"] - line["top"],
                    )
                )

    if not analyzed_lines:
        return None, "Not enough OCR text lines for layout comparison", []
    score = float(np.clip(len(anomalies) / max(1, analyzed_lines * 0.2), 0, 1))
    if anomalies:
        label = f"{len(anomalies)} unusual text line-height(s); manual review recommended"
    else:
        label = "No strong text line-height anomalies"
    return score, label, anomalies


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
    document_bytes = convert_document_to_jpeg(document_bytes, filename)
    image = _decode_image_bytes(document_bytes)
    ela_stats, images = run_ela_visuals(document_bytes)
    meta = check_metadata_bytes(source_bytes)
    texture_score, texture_label, texture_regions = check_texture_consistency(image)
    text_layout_score, text_layout_label, text_layout_regions = check_text_layout(
        document_bytes
    )

    marked_document = images["marked_document"]
    for x, y, width, height in texture_regions:
        cv2.rectangle(marked_document, (x, y), (x + width, y + height), (0, 165, 255), 2)
    for x, y, width, height in text_layout_regions:
        cv2.rectangle(marked_document, (x, y), (x + width, y + height), (255, 0, 255), 2)

    signals = {
        "Photo Region": check_photo_bytes(document_bytes, image, doc_type),
        "Texture Consistency": (texture_score, texture_label),
        "Text Consistency": check_text_consistency(checks, comparisons),
        "Text Layout": (text_layout_score, text_layout_label),
        "Image Metadata": (meta["score"], meta["status"]),
        "Stamp": check_stamp(image, doc_type),
    }
    weights = {
        "Photo Region": 0.20,
        "Texture Consistency": 0.20,
        "Text Consistency": 0.25,
        "Text Layout": 0.15,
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
            "Regional texture and text-layout anomalies are heuristics; natural font, scan, and compression differences can also trigger them.",
            "Stamp color detection indicates presence only; stamp design and issuing authority are not authenticated.",
            "ELA and metadata are forensic indicators, not proof of tampering.",
        ],
    }
