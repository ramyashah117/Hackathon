"""
MODULE 4: FACE VERIFICATION
Wraps Person 3's YuNet face detector and SFace recognizer.
"""
from person3.person3_pipeline import verify_face as _verify_face_p3


def verify_face(document_bytes, reference_bytes):
    """Compare the face on the identity document against the reference/live photo."""
    return _verify_face_p3(document_bytes, reference_bytes)
