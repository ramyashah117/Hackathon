"""Convert supported document uploads into a normalized JPEG image."""
import io
import os

from PIL import Image, ImageOps

SUPPORTED_IMAGE_EXTENSIONS = [
    "jpg", "jpeg", "png", "webp", "heic", "heif", "heics", "heifs", "bmp",
    "tif", "tiff", "raw", "cr2", "cr3", "crw", "nef", "nrw", "arw", "dng",
    "orf", "rw2", "pef", "raf", "sr2", "srf", "srw", "3fr", "ari", "bay",
    "cap", "dcs", "dcr", "drf", "eip", "erf", "fff", "gpr", "iiq", "k25",
    "kdc", "mdc", "mef", "mos", "mrw", "obm", "ptx", "pxn", "r3d", "rdc",
    "rwl", "rwz", "x3f", "svg", "gif", "ico", "jp2", "j2k", "pcx", "pbm",
    "pgm", "ppm", "pnm", "tga",
]
SUPPORTED_DOCUMENT_EXTENSIONS = [*SUPPORTED_IMAGE_EXTENSIONS, "pdf"]

_HEIF_EXTENSIONS = {".heic", ".heif", ".heics", ".heifs"}
_RAW_EXTENSIONS = {
    ".3fr", ".ari", ".arw", ".bay", ".cap", ".cr2", ".cr3", ".crw", ".dcs",
    ".dcr", ".dng", ".drf", ".eip", ".erf", ".fff", ".gpr", ".iiq", ".k25",
    ".kdc", ".mdc", ".mef", ".mos", ".mrw", ".nef", ".nrw", ".obm", ".orf",
    ".pef", ".ptx", ".pxn", ".r3d", ".raw", ".raf", ".rdc", ".rw2", ".rwl",
    ".rwz", ".sr2", ".srf", ".srw", ".x3f",
}
_JPEG_QUALITY = 95
_PDF_DPI = 250
_EXIF_ORIENTATION_TAG = 274


def _convert_pdf(document_bytes):
    try:
        import pymupdf
    except ImportError as exc:
        raise RuntimeError("PDF conversion requires PyMuPDF. Install it with `pip install PyMuPDF`.") from exc

    with pymupdf.open(stream=document_bytes, filetype="pdf") as pdf:
        if pdf.is_encrypted:
            raise ValueError("Password-protected PDF files are not supported.")
        if len(pdf) != 1:
            raise ValueError("Only single-page PDFs are supported; export the required page and upload it again.")
        page = pdf.load_page(0)
        scale = _PDF_DPI / 72
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    return _encode_jpeg(image)


def _convert_svg(document_bytes):
    try:
        from reportlab.graphics import renderPDF
        from reportlab.pdfgen import canvas
        from svglib.svglib import svg2rlg
    except ImportError as exc:
        raise RuntimeError("SVG conversion requires svglib and reportlab. Install the project requirements.") from exc

    drawing = svg2rlg(io.BytesIO(document_bytes))
    if drawing is None or not drawing.width or not drawing.height:
        raise ValueError("The SVG file could not be rendered as a document image.")

    pdf_buffer = io.BytesIO()
    pdf_canvas = canvas.Canvas(pdf_buffer, pagesize=(drawing.width, drawing.height))
    renderPDF.draw(drawing, pdf_canvas, 0, 0)
    pdf_canvas.showPage()
    pdf_canvas.save()
    return _convert_pdf(pdf_buffer.getvalue())


def _convert_raw(document_bytes):
    try:
        import rawpy
    except ImportError as exc:
        raise RuntimeError("RAW photo conversion requires rawpy. Install it with `pip install rawpy`.") from exc

    with rawpy.imread(io.BytesIO(document_bytes)) as raw:
        rgb = raw.postprocess(
            output_bps=8,
            use_camera_wb=True,
            no_auto_bright=True,
            output_color=rawpy.ColorSpace.sRGB,
        )
    return _encode_jpeg(Image.fromarray(rgb))


def _encode_jpeg(image):
    image = ImageOps.exif_transpose(image)
    if "A" in image.getbands() or "transparency" in image.info:
        rgba = image.convert("RGBA")
        flattened = Image.new("RGB", rgba.size, "white")
        flattened.paste(rgba, mask=rgba.getchannel("A"))
        image = flattened
    else:
        image = image.convert("RGB")

    output = io.BytesIO()
    image.save(output, format="JPEG", quality=_JPEG_QUALITY)
    return output.getvalue()


def convert_document_to_jpeg(document_bytes, filename=None):
    """Convert an uploaded image, single-page PDF, or SVG to JPEG bytes."""
    if not document_bytes:
        raise ValueError("The uploaded file is empty.")

    extension = os.path.splitext(filename or "")[1].lower()
    lower_prefix = document_bytes[:4096].lstrip().lower()

    if extension == ".pdf" or document_bytes.startswith(b"%PDF-"):
        return _convert_pdf(document_bytes)
    if extension == ".svg" or b"<svg" in lower_prefix:
        return _convert_svg(document_bytes)
    if extension in _RAW_EXTENSIONS:
        return _convert_raw(document_bytes)
    if extension in _HEIF_EXTENSIONS:
        try:
            import pillow_heif
        except ImportError as exc:
            raise RuntimeError("HEIC/HEIF conversion requires pillow-heif. Install it with `pip install pillow-heif`.") from exc
        pillow_heif.register_heif_opener()

    try:
        with Image.open(io.BytesIO(document_bytes)) as image:
            image.load()
            if (
                image.format == "JPEG"
                and image.mode == "RGB"
                and image.getexif().get(_EXIF_ORIENTATION_TAG, 1) == 1
            ):
                return document_bytes
            return _encode_jpeg(image)
    except (OSError, ValueError) as exc:
        file_type = extension.lstrip(".") or "unknown"
        raise ValueError(f"Could not decode this {file_type} file as an image.") from exc
