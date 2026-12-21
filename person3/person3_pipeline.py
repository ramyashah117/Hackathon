
import cv2
import json
import os
import sys
import numpy as np

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from modules.tampering import run_ela_visuals


# ---------------- CONFIGURATION ----------------

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE_DIR, "models")

DETECTION_MODEL = os.path.join(
    MODEL_DIR,
    "face_detection_yunet_2023mar.onnx"
)

RECOGNITION_MODEL = os.path.join(
    MODEL_DIR,
    "face_recognition_sface_2021dec.onnx"
)

FACE_MATCH_THRESHOLD = 0.363


# ---------------- IMAGE READING ----------------

def read_image(image_bytes):

    image_array = np.frombuffer(
        image_bytes,
        dtype=np.uint8
    )

    image = cv2.imdecode(
        image_array,
        cv2.IMREAD_COLOR
    )

    if image is None:
        raise ValueError("Could not read uploaded image.")

    return image


# ---------------- TAMPERING DETECTION ----------------

def check_tampering(document_bytes):
    return run_ela_visuals(document_bytes)


# ---------------- FACE DETECTION ----------------

def extract_face(image, detector, recognizer):

    height, width = image.shape[:2]

    detector.setInputSize((width, height))

    _, faces = detector.detect(image)

    if faces is None or len(faces) == 0:
        raise ValueError("No face detected in an image.")

    # Select largest face
    largest_face = max(
        faces,
        key=lambda face: face[2] * face[3]
    )

    # Align and crop face
    aligned_face = recognizer.alignCrop(
        image,
        largest_face
    )

    # Extract face features
    features = recognizer.feature(
        aligned_face
    )

    # Mark detected face on original image
    marked_image = image.copy()

    x, y, w, h = largest_face[:4].astype(int)

    cv2.rectangle(
        marked_image,
        (x, y),
        (x + w, y + h),
        (0, 255, 0),
        3
    )

    return features, aligned_face, marked_image


# ---------------- FACE VERIFICATION ----------------

def verify_face(document_bytes, reference_bytes):

    if not os.path.exists(DETECTION_MODEL):
        raise FileNotFoundError(
            f"Missing model: {DETECTION_MODEL}"
        )

    if not os.path.exists(RECOGNITION_MODEL):
        raise FileNotFoundError(
            f"Missing model: {RECOGNITION_MODEL}"
        )

    detector = cv2.FaceDetectorYN.create(
        DETECTION_MODEL,
        "",
        (320, 320),
        0.7,
        0.3,
        5000
    )

    recognizer = cv2.FaceRecognizerSF.create(
        RECOGNITION_MODEL,
        ""
    )

    document_image = read_image(document_bytes)
    reference_image = read_image(reference_bytes)

    # Automatically extract document face
    document_features, document_face, marked_document = (
        extract_face(
            document_image,
            detector,
            recognizer
        )
    )

    # Extract reference face
    reference_features, reference_face, marked_reference = (
        extract_face(
            reference_image,
            detector,
            recognizer
        )
    )

    similarity = recognizer.match(
        document_features,
        reference_features,
        cv2.FaceRecognizerSF_FR_COSINE
    )

    result = {
        "similarity_score": round(
            float(similarity), 3
        ),

        "face_match": bool(
            similarity >= FACE_MATCH_THRESHOLD
        )
    }

    images = {
        "document_face": document_face,
        "reference_face": reference_face,
        "document_face_marked": marked_document,
        "reference_face_marked": marked_reference
    }

    return result, images


# ---------------- COMPLETE PIPELINE ----------------

def run_pipeline(document_bytes, reference_bytes):

    # 1. Tampering analysis
    tampering_result, tampering_images = check_tampering(
        document_bytes
    )

    # 2. Face verification
    face_result, face_images = verify_face(
        document_bytes,
        reference_bytes
    )

    # 3. Combined JSON-compatible result
    result = {
        "module": "Person 3 Security Analysis",

        "tampering_analysis": tampering_result,

        "face_verification": face_result
    }

    # Return results and visual outputs
    return {
        "results": result,
        "tampering_images": tampering_images,
        "face_images": face_images
    }


# ---------------- SAVE JSON REPORT ----------------

def save_results(result, output_path):

    with open(
        output_path,
        "w",
        encoding="utf-8"
    ) as result_file:

        json.dump(
            result,
            result_file,
            indent=4
        )
