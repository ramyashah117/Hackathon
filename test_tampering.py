import io
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image, ImageDraw

from modules.document_conversion import convert_document_to_jpeg
from modules.ocr_extraction import compare_printed_with_mrz
from modules.tampering import (
    analyze_tampering,
    check_metadata_bytes,
    check_stamp,
    check_text_consistency,
    check_text_layout,
    check_texture_consistency,
    run_ela_visuals,
)
from person3.tampering_detection import _fit_for_display


class TamperingTests(unittest.TestCase):
    def test_supplied_png_samples_are_normalized_before_ela(self):
        samples_dir = Path(__file__).parent / "samples"
        sample_paths = sorted(samples_dir.glob("*.png"))
        self.assertEqual(len(sample_paths), 4)

        for sample_path in sample_paths:
            with self.subTest(sample=sample_path.name):
                doc_type = "permit" if sample_path.stem == "work_permit" else sample_path.stem
                result = analyze_tampering(sample_path.read_bytes(), doc_type=doc_type)
                stats = result["ela"]
                self.assertEqual(stats["source_format"], "JPEG")
                self.assertNotEqual(stats["assessment"], "inconclusive")

    def test_raster_formats_are_converted_to_jpeg(self):
        for image_format in ("PNG", "WEBP", "BMP", "TIFF"):
            with self.subTest(image_format=image_format):
                source = io.BytesIO()
                Image.new("RGB", (48, 32), "white").save(source, format=image_format)

                converted = convert_document_to_jpeg(
                    source.getvalue(), filename=f"document.{image_format.lower()}"
                )

                with Image.open(io.BytesIO(converted)) as result:
                    self.assertEqual(result.format, "JPEG")
                    self.assertEqual(result.size, (48, 32))

    def test_jpeg_upload_is_kept_as_jpeg(self):
        source = io.BytesIO()
        Image.new("RGB", (48, 32), "white").save(source, format="JPEG", quality=90)
        jpeg_bytes = source.getvalue()

        self.assertEqual(convert_document_to_jpeg(jpeg_bytes, "document.jpg"), jpeg_bytes)

    def test_large_photo_is_fully_analyzed_and_only_preview_is_scaled(self):
        image = Image.new("RGB", (1200, 1800), "white")
        ImageDraw.Draw(image).rectangle((900, 1500, 1190, 1790), fill="blue")
        source = io.BytesIO()
        image.save(source, format="PNG")

        _, visuals = run_ela_visuals(source.getvalue(), "large.png")
        full_size = visuals["marked_document"]
        preview = _fit_for_display(full_size)

        self.assertEqual(full_size.shape[:2], (1800, 1200))
        self.assertGreater(int(full_size[1750, 1150][0]), 200)
        self.assertLessEqual(preview.shape[1], 960)
        self.assertLessEqual(preview.shape[0], 640)

    def test_svg_and_single_page_pdf_are_converted_to_jpeg(self):
        svg = (
            b'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="60">'
            b'<rect width="100" height="60" fill="white"/></svg>'
        )
        pdf_buffer = io.BytesIO()
        from reportlab.pdfgen import canvas

        pdf = canvas.Canvas(pdf_buffer, pagesize=(72, 72))
        pdf.drawString(10, 36, "Document")
        pdf.save()

        for source, filename in ((svg, "document.svg"), (pdf_buffer.getvalue(), "document.pdf")):
            with self.subTest(filename=filename):
                converted = convert_document_to_jpeg(source, filename)
                with Image.open(io.BytesIO(converted)) as result:
                    self.assertEqual(result.format, "JPEG")
                    self.assertGreater(result.width, 0)
                    self.assertGreater(result.height, 0)

    def test_heic_is_converted_to_jpeg(self):
        import pillow_heif

        heif = pillow_heif.from_pillow(Image.new("RGB", (32, 24), "white"))
        source = io.BytesIO()
        heif.save(source, format="HEIF")

        converted = convert_document_to_jpeg(source.getvalue(), "document.heic")

        with Image.open(io.BytesIO(converted)) as result:
            self.assertEqual(result.format, "JPEG")
            self.assertEqual(result.size, (32, 24))

    def test_raw_photo_is_developed_and_converted_to_jpeg(self):
        class RawImage:
            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

            def postprocess(self, **_):
                return np.full((24, 32, 3), 255, dtype=np.uint8)

        with patch("rawpy.imread", return_value=RawImage()):
            converted = convert_document_to_jpeg(b"raw image", "camera.dng")

        with Image.open(io.BytesIO(converted)) as result:
            self.assertEqual(result.format, "JPEG")
            self.assertEqual(result.size, (32, 24))

    def test_multi_page_pdf_is_rejected_instead_of_silently_truncated(self):
        from reportlab.pdfgen import canvas

        pdf_buffer = io.BytesIO()
        pdf = canvas.Canvas(pdf_buffer, pagesize=(72, 72))
        pdf.showPage()
        pdf.showPage()
        pdf.save()

        with self.assertRaisesRegex(ValueError, "single-page PDFs"):
            convert_document_to_jpeg(pdf_buffer.getvalue(), "document.pdf")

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

    def test_texture_check_finds_a_connected_smooth_pasted_region(self):
        rng = np.random.default_rng(42)
        gray = rng.normal(128, 8, (512, 512)).clip(0, 255).astype(np.uint8)
        smooth_patch = np.tile(np.linspace(80, 180, 192, dtype=np.uint8), (192, 1))
        gray[160:352, 160:352] = smooth_patch
        image = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)

        score, label, regions = check_texture_consistency(image)

        self.assertGreater(score, 0)
        self.assertIn("texture mismatch", label)
        self.assertTrue(regions)

    def test_analysis_reports_and_marks_texture_mismatch(self):
        rng = np.random.default_rng(42)
        gray = rng.normal(128, 8, (512, 512)).clip(0, 255).astype(np.uint8)
        gray[160:352, 160:352] = np.tile(
            np.linspace(80, 180, 192, dtype=np.uint8), (192, 1)
        )
        source = io.BytesIO()
        Image.fromarray(gray).save(source, format="PNG")

        result = analyze_tampering(source.getvalue(), doc_type="national_id")
        marked = result["images"]["marked_document"]

        self.assertGreater(
            result["signals"]["Texture Consistency"]["score"],
            0,
        )
        self.assertIn("Text Layout", result["signals"])
        self.assertTrue(np.any(np.all(marked == (0, 165, 255), axis=2)))

    def test_text_layout_flags_an_outlier_line_height(self):
        data = {
            "text": ["NAME", "DATE", "NUMBER", "ISSUE", "EXPIRY"],
            "conf": ["90"] * 5,
            "block_num": ["1"] * 5,
            "par_num": ["1"] * 5,
            "line_num": ["1", "2", "3", "4", "5"],
            "left": ["20"] * 5,
            "top": ["20", "60", "100", "140", "180"],
            "width": ["100"] * 5,
            "height": ["20", "20", "20", "20", "40"],
        }
        source = io.BytesIO()
        Image.new("RGB", (240, 240), "white").save(source, format="PNG")
        with patch(
            "modules.ocr_extraction.pytesseract.image_to_data",
            return_value=data,
        ):
            score, label, regions = check_text_layout(source.getvalue())

        self.assertGreater(score, 0)
        self.assertIn("line-height", label)
        self.assertEqual(len(regions), 1)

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
