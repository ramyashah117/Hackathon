import cv2
import os


DETECTION_MODEL = "face_detection_yunet_2023mar.onnx"
RECOGNITION_MODEL = "face_recognition_sface_2021dec.onnx"


def extract_face_features(image_path, detector, recognizer):
    image = cv2.imread(image_path)

    if image is None:
        print(f"Error: Could not open {image_path}")
        return None

    height, width = image.shape[:2]
    detector.setInputSize((width, height))

    _, faces = detector.detect(image)

    if faces is None or len(faces) == 0:
        print(f"Error: No face detected in {image_path}")
        return None

    # Choose the largest face
    face = max(
        faces,
        key=lambda item: item[2] * item[3]
    )

    aligned_face = recognizer.alignCrop(image, face)
    features = recognizer.feature(aligned_face)

    return features


def verify_faces(document_path, live_path):
    if not os.path.exists(DETECTION_MODEL):
        print(f"Missing model: {DETECTION_MODEL}")
        return

    if not os.path.exists(RECOGNITION_MODEL):
        print(f"Missing model: {RECOGNITION_MODEL}")
        return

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

    document_features = extract_face_features(
        document_path,
        detector,
        recognizer
    )

    live_features = extract_face_features(
        live_path,
        detector,
        recognizer
    )

    if document_features is None or live_features is None:
        return

    similarity = recognizer.match(
        document_features,
        live_features,
        cv2.FaceRecognizerSF_FR_COSINE
    )

    print(f"Face similarity score: {similarity:.3f}")

    if similarity >= 0.363:
        print("Result: FACE MATCH")
        print("The document photo and live person appear to match.")
    else:
        print("Result: FACE DOES NOT MATCH")
        print("Possible identity mismatch.")


document_path = input(
    "Enter document face image path: "
).strip().strip('"')

live_path = input(
    "Enter live-person image path: "
).strip().strip('"')

verify_faces(document_path, live_path)