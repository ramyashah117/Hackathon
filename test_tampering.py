import io
import unittest
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from modules.ocr_extraction import compare_printed_with_mrz
from modules.tampering import (
    analyze_tampering,
    check_metadata_bytes,
    check_stamp,
    check_text_consistency,
    run_ela_visuals,
)


class TamperingTests(unittest.TestCase):
    def test_supplied_png_samples_are_inconclusive_for_ela(self):
        samples_dir = Path(__file__).parent / "samples"
        sample_paths = sorted(samples_dir.glob("*.png"))
        self.assertEqual(len(sample_paths), 4)

        for sample_path in sample_paths:
            with self.subTest(sample=sample_path.name):
                doc_type = "permit" if sample_path.stem == "work_permit" else sample_path.stem
                result = analyze_tampering(sample_path.read_bytes(), doc_type=doc_type)
                stats = result["ela"]
                self.assertEqual(stats["assessment"], "inconclusive")
                self.assertEqual(stats["suspicious_percentage"], 0.0)
                self.assertFalse(stats["possible_tampering"])

    def test_missing_exif_is_not_tampering_evidence(self):
        buffer = io.BytesIO()
        Image.new("RGB", (32, 32), "white").save(buffer, format="PNG")

        result = check_metadata_bytes(buffer.getvalue())

        self.assertEqual(result["score"], 0.0)
        self.assertEqual(result["status"], "Inconclusive")

    def test_small_jpeg_edit_is_reported_as_a_region(self):
        image = Image.new("RGB", (800, 500), (245, 245, 245))
        ImageDraw.Draw(image).text((100, 150), "egg", fill=(0, 0, 0))
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=95)

        stats, _ = run_ela_visuals(buffer.getvalue())

        self.assertGreater(stats["suspicious_regions"], 0)
        self.assertLess(stats["suspicious_percentage"], 1.0)
        self.assertFalse(stats["possible_tampering"])
        self.assertEqual(stats["assessment"], "localized-indicator")

    def test_stamp_color_detection_does_not_claim_authenticity(self):
        image = np.full((300, 300, 3), 255, dtype=np.uint8)
        cv2.circle(image, (150, 150), 70, (0, 0, 255), thickness=8)

        score, label = check_stamp(image, "visa")

        self.assertEqual(score, 0.0)
        self.assertIn("authenticity not verified", label)

    def test_printed_name_and_number_are_compared_with_mrz(self):
        mrz = {
            "name": "JANE DOE",
            "passport_number": "A12345678",
            "date_of_birth": "01/02/1990",
            "expiry_date": "01/02/2030",
            "gender": "F",
        }
        printed = {
            "name": "Jane Doe",
            "passport_number": "A12345678",
            "date_of_birth": "01/02/1990",
            "expiry_date": "01/02/2030",
            "gender": "F",
        }
        self.assertEqual(
            compare_printed_with_mrz(mrz, printed, "passport"),
            [True, True, True, True, True],
        )

        printed["name"] = "Jane Smith"
        comparisons = compare_printed_with_mrz(mrz, printed, "passport")
        self.assertFalse(comparisons[0])
        self.assertEqual(
            check_text_consistency({}, comparisons)[1],
            "Review required: printed/MRZ mismatch",
        )


if __name__ == "__main__":
    unittest.main()
