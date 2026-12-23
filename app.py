import hashlib
import json
import os
import sqlite3
import sys
import tempfile
from datetime import datetime

import cv2
import streamlit as st

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from modules.document_conversion import (
    SUPPORTED_DOCUMENT_EXTENSIONS,
    SUPPORTED_IMAGE_EXTENSIONS,
    convert_document_to_jpeg,
)

DB_PATH = os.path.join(ROOT_DIR, "veriguard_history.db")

DOC_TYPE_OPTIONS = ["Passport", "Visa", "National ID", "Driving License", "Permit"]
DOC_TYPE_DISPLAY = {
    "passport": "Passport",
    "visa": "Visa",
    "national_id": "National ID",
    "driving_license": "Driving License",
    "permit": "Permit",
}

FIELD_SPECS = {
    "passport": [
        ("name", "Full Name"),
        ("passport_number", "Passport Number"),
        ("nationality", "Nationality (3-letter code)"),
        ("gender", "Gender (M/F/X)"),
        ("date_of_birth", "Date of Birth (DD/MM/YYYY)"),
        ("issue_date", "Issue Date (DD/MM/YYYY)"),
        ("expiry_date", "Expiry Date (DD/MM/YYYY)"),
    ],
    "visa": [
        ("name", "Full Name"),
        ("visa_number", "Visa Number"),
        ("visa_type", "Visa Type"),
        ("entry_validation", "Entry Validation (Single/Multiple)"),
        ("stay_duration", "Stay Duration"),
        ("nationality", "Nationality (3-letter code)"),
        ("date_of_birth", "Date of Birth (DD/MM/YYYY)"),
        ("issue_date", "Issue Date (DD/MM/YYYY)"),
        ("expiry_date", "Expiry Date (DD/MM/YYYY)"),
    ],
    "national_id": [
        ("name", "Full Name"),
        ("id_number", "National ID Number"),
        ("nationality", "Nationality (3-letter code)"),
        ("gender", "Gender (M/F/X)"),
        ("date_of_birth", "Date of Birth (DD/MM/YYYY)"),
        ("issue_date", "Issue Date (DD/MM/YYYY)"),
        ("expiry_date", "Expiry Date (DD/MM/YYYY)"),
        ("address", "Address"),
    ],
    "driving_license": [
        ("name", "Full Name"),
        ("license_number", "License Number"),
        ("vehicle_classes", "Vehicle Classes"),
        ("date_of_birth", "Date of Birth (DD/MM/YYYY)"),
        ("issue_date", "Issue Date (DD/MM/YYYY)"),
        ("expiry_date", "Expiry Date (DD/MM/YYYY)"),
        ("address", "Address"),
    ],
    "permit": [
        ("name", "Full Name"),
        ("permit_number", "Permit Number"),
        ("permit_type", "Permit Type"),
        ("nationality", "Nationality (3-letter code)"),
        ("date_of_birth", "Date of Birth (DD/MM/YYYY)"),
        ("issue_date", "Issue Date (DD/MM/YYYY)"),
        ("expiry_date", "Expiry Date (DD/MM/YYYY)"),
    ],
}

st.set_page_config(
    page_title="VeriGuard AI",
    page_icon="🛡️",
    layout="wide",
)


# ==============================================================================
# 1. SQLITE DATABASE (HISTORY + BLACKLIST WATCHLIST)
# ==============================================================================
def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS screenings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                document_type TEXT NOT NULL,
                applicant_name TEXT,
                document_number TEXT,
                risk_score INTEGER,
                risk_level TEXT,
                recommendation TEXT,
                details_json TEXT
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS blacklist (
                doc_number TEXT PRIMARY KEY,
                reason TEXT NOT NULL,
                added_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS app_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )
        seeded = conn.execute(
            "SELECT value FROM app_meta WHERE key = 'blacklist_seeded'"
        ).fetchone()
        if not seeded:
            existing = conn.execute("SELECT COUNT(*) FROM blacklist").fetchone()[0]
            if existing == 0:
                now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                conn.executemany(
                    "INSERT INTO blacklist (doc_number, reason, added_at) VALUES (?, ?, ?)",
                    [
                        ("BLK999999", "Reported stolen passport (demo)", now),
                        ("FAKE12345", "Known forged travel document (demo)", now),
                    ],
                )
            conn.execute(
                "INSERT OR REPLACE INTO app_meta (key, value) VALUES ('blacklist_seeded', '1')"
            )
        conn.commit()


def get_blacklist():
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM blacklist ORDER BY added_at DESC").fetchall()
    return [dict(r) for r in rows]


def add_to_blacklist(doc_number, reason):
    cleaned = doc_number.strip().upper()
    if not cleaned:
        return
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO blacklist (doc_number, reason, added_at) VALUES (?, ?, ?)",
            (cleaned, reason.strip() or "Flagged by operator", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        )
        conn.commit()


def remove_from_blacklist(doc_number):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM blacklist WHERE doc_number = ?", (doc_number,))
        conn.commit()


def save_screening_to_db(report):
    fields = report.get("doc_fields", {})
    doc_num = (
        fields.get("passport_number")
        or fields.get("visa_number")
        or fields.get("id_number")
        or fields.get("license_number")
        or fields.get("permit_number")
        or "N/A"
    )
    summary_payload = {
        "doc_type": report.get("doc_type"),
        "doc_fields": fields,
        "validation": report.get("validation"),
        "tampering": report.get("tampering"),
        "face": report.get("face"),
        "reasons": report.get("reasons", []),
        "module_errors": report.get("module_errors", []),
    }
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO screenings (
                timestamp, document_type, applicant_name, document_number,
                risk_score, risk_level, recommendation, details_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                report.get("timestamp", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
                report.get("doc_type", "Passport"),
                fields.get("name") or "Unknown",
                doc_num,
                int(report.get("risk_score", 0)),
                report.get("risk_level", "UNKNOWN"),
                report.get("recommendation", ""),
                json.dumps(summary_payload),
            ),
        )
        conn.commit()


def fetch_history():
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM screenings ORDER BY id DESC").fetchall()
    return [dict(r) for r in rows]


def get_dashboard_counts():
    with sqlite3.connect(DB_PATH) as conn:
        total = conn.execute("SELECT COUNT(*) FROM screenings").fetchone()[0]
        low = conn.execute("SELECT COUNT(*) FROM screenings WHERE risk_level = 'LOW RISK'").fetchone()[0]
        med = conn.execute("SELECT COUNT(*) FROM screenings WHERE risk_level = 'MEDIUM RISK'").fetchone()[0]
        high = conn.execute("SELECT COUNT(*) FROM screenings WHERE risk_level = 'HIGH RISK'").fetchone()[0]
    return total, low, med, high


def clear_history():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM screenings")
        conn.commit()


# ==============================================================================
# 2. MODULE IMPORTS
# ==============================================================================
try:
    from modules.ocr_extraction import extract_document
    OCR_READY, OCR_ERR = True, None
except Exception as exc:
    extract_document = None
    OCR_READY, OCR_ERR = False, str(exc)

try:
    from modules.validation import validate_document
    VAL_READY, VAL_ERR = True, None
except Exception as exc:
    validate_document = None
    VAL_READY, VAL_ERR = False, str(exc)

try:
    from modules.tampering import analyze_tampering
    TAMP_READY, TAMP_ERR = True, None
except Exception as exc:
    analyze_tampering = None
    TAMP_READY, TAMP_ERR = False, str(exc)

try:
    from modules.face_verification import verify_face
    FACE_READY, FACE_ERR = True, None
except Exception as exc:
    verify_face = None
    FACE_READY, FACE_ERR = False, str(exc)


# ==============================================================================
# 3. HELPERS (OCR, RISK SCORE, REPORT EXPORT)
# ==============================================================================
def bgr_to_rgb(img):
    if img is None:
        return None
    return cv2.cvtColor(img, cv2.COLOR_BGR2RGB)


def run_ocr_on_bytes(doc_bytes):
    if not OCR_READY or extract_document is None:
        return None, f"OCR module unavailable: {OCR_ERR}"
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".jpg") as tmp:
            tmp.write(doc_bytes)
            tmp_path = tmp.name
        res = extract_document(tmp_path)
        return res, None
    except Exception as exc:
        msg = str(exc)
        if "tesseract" in msg.lower():
            return None, "Tesseract OCR binary is not installed. Enter fields manually or install `tesseract-ocr`."
        return None, f"OCR error: {msg}"
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)


def compute_risk_score(validation_report, tampering_res, face_res, module_errors):
    """Unified risk-scoring engine (0 = low risk, 100 = high risk)."""
    score = 0
    reasons = []

    if validation_report:
        if validation_report.get("blacklisted"):
            score = 100
            reasons.append("BLACKLIST HIT: +100")
            return score, "HIGH RISK", "REJECT / DETAIN — Document number is on the security watchlist.", reasons

        missing = validation_report.get("missing_fields") or []
        errors = validation_report.get("errors") or []
        if missing:
            pts = min(20, len(missing) * 6)
            score += pts
            reasons.append(f"Missing fields ({len(missing)}): +{pts}")
        if errors:
            pts = min(30, len(errors) * 12)
            score += pts
            reasons.append(f"Validation errors ({len(errors)}): +{pts}")
    else:
        score += 10
        reasons.append("Validation skipped/unavailable: +10")

    if tampering_res:
        ela = tampering_res.get("ela", {})
        meta = tampering_res.get("metadata", {})
        tamp_prob = float(tampering_res.get("tampering_probability", 0.0))

        if ela.get("possible_tampering"):
            score += 25
            reasons.append(f"ELA tampering flagged ({ela.get('suspicious_percentage', 0):.2f}%): +25")
        elif float(ela.get("suspicious_percentage", 0)) > 1.0:
            pts = min(15, int(round(float(ela.get("suspicious_percentage", 0)) * 2.5)))
            score += pts
            reasons.append(f"Elevated ELA variance ({ela.get('suspicious_percentage', 0):.2f}%): +{pts}")

        if tamp_prob >= 0.45:
            pts = min(25, int(round(tamp_prob * 30)))
            score += pts
            reasons.append(f"Forensic tampering probability ({round(tamp_prob * 100)}%): +{pts}")

        m_score = float(meta.get("score", 0.0))
        if m_score >= 0.7:
            score += 15
            reasons.append(f"Metadata flag ({meta.get('detail')}): +15")
        elif m_score >= 0.3:
            score += 5
            reasons.append("No camera EXIF metadata: +5")
    else:
        score += 15
        reasons.append("Tampering module unavailable: +15")

    if face_res:
        sim = float(face_res.get("similarity_score", 0.0))
        if not face_res.get("face_match", True):
            score += 35
            reasons.append(f"Face mismatch (similarity {sim:.3f}): +35")
    else:
        score += 15
        reasons.append("Face verification unavailable/no face detected: +15")

    score = max(0, min(100, score))
    if score < 35:
        level = "LOW RISK"
        recommendation = "CLEAR — Low risk signals detected."
    elif score < 65:
        level = "MEDIUM RISK"
        recommendation = "REVIEW — Moderate anomalies or incomplete checks."
    else:
        level = "HIGH RISK"
        recommendation = "MANUAL REVIEW REQUIRED — Significant risk indicators detected."

    if module_errors and level == "LOW RISK":
        recommendation = "PARTIAL CHECK — Low risk on completed modules, but some modules had warnings."

    return score, level, recommendation, reasons


def build_report_file(report):
    lines = [
        "VERIGUARD AI - DOCUMENT SCREENING REPORT",
        "=" * 48,
        f"Timestamp:       {report.get('timestamp')}",
        f"Document Type:   {report.get('doc_type')}",
        f"Risk Score:      {report.get('risk_score')} / 100 ({report.get('risk_level')})",
        f"Recommendation:  {report.get('recommendation')}",
        "",
        "--- EXTRACTED DOCUMENT FIELDS ---",
    ]
    for k, v in (report.get("doc_fields") or {}).items():
        lines.append(f"{k.replace('_', ' ').title()}: {v or 'N/A'}")

    lines.append("")
    lines.append("--- MODULE RESULTS ---")
    val = report.get("validation")
    if val:
        lines.append(f"Validation Status: {val.get('status')}")
        lines.append(f"Missing Fields:    {val.get('missing_fields') or 'None'}")
        lines.append(f"Errors:            {val.get('errors') or 'None'}")

    tamp = report.get("tampering")
    if tamp:
        ela = tamp.get("ela", {})
        meta = tamp.get("metadata", {})
        lines.append(
            f"Tampering Prob:    {round(tamp.get('tampering_probability', 0) * 100)}% | "
            f"ELA Area: {ela.get('suspicious_percentage')}% ({ela.get('suspicious_regions')} regions)"
        )
        lines.append(f"Metadata Check:    {meta.get('status')} - {meta.get('detail')}")

    face = report.get("face")
    if face:
        lines.append(
            f"Face Verification: Similarity {face.get('similarity_score'):.3f} | "
            f"Match: {face.get('face_match')}"
        )

    if report.get("reasons"):
        lines.append("")
        lines.append("--- RISK BREAKDOWN ---")
        for r in report["reasons"]:
            lines.append(f"- {r}")

    text_content = "\n".join(lines)
    try:
        from fpdf import FPDF

        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Helvetica", size=11)
        for line in lines:
            safe_line = line.encode("latin-1", "replace").decode("latin-1")
            pdf.multi_cell(0, 7, safe_line)
        return bytes(pdf.output(dest="S")), "veriguard_report.pdf", "application/pdf"
    except Exception:
        return text_content.encode("utf-8"), "veriguard_report.txt", "text/plain"


# ==============================================================================
# 4. INITIALIZE APP & SIDEBAR
# ==============================================================================
init_db()

for key, default in {
    "page": "dashboard",
    "last_report": None,
    "selected_doc_type": "Passport",
    "last_uploaded_file_id": None,
    "normalized_document_id": None,
    "normalized_document_bytes": None,
    "original_document_bytes": None,
    "document_conversion_error": None,
    "normalized_face_id": None,
    "normalized_face_bytes": None,
    "face_conversion_error": None,
    "ocr_fields": {},
    "ocr_mrz_checks": {},
    "ocr_comparisons": [],
    "ocr_status_msg": "",
}.items():
    if key not in st.session_state:
        st.session_state[key] = default


def reset_ocr_state():
    """Clear previous OCR results and widget values for a fresh screening."""
    st.session_state.ocr_fields = {}
    st.session_state.ocr_mrz_checks = {}
    st.session_state.ocr_comparisons = []
    st.session_state.ocr_status_msg = ""
    for k in list(st.session_state.keys()):
        if k.startswith("field_"):
            del st.session_state[k]

st.sidebar.title("🛡️ VeriGuard AI")
st.sidebar.caption("Border Checkpoint Document Screening")
st.sidebar.divider()

if st.sidebar.button("1. Dashboard", use_container_width=True):
    st.session_state.page = "dashboard"
    st.rerun()
if st.sidebar.button("2. Upload & Screen", use_container_width=True):
    st.session_state.page = "upload"
    st.rerun()
if st.sidebar.button("3. Screening Report", use_container_width=True):
    st.session_state.page = "report"
    st.rerun()
if st.sidebar.button("4. History & Watchlist", use_container_width=True):
    st.session_state.page = "history"
    st.rerun()

st.sidebar.divider()
st.sidebar.write("**Backend Module Status:**")
st.sidebar.write(f"- Module 1 (OCR): {'✅ Ready' if OCR_READY else '⚠️ Error'}")
st.sidebar.write(f"- Module 2 (Validation): {'✅ Ready' if VAL_READY else '⚠️ Error'}")
st.sidebar.write(f"- Module 3 (Tampering): {'✅ Ready' if TAMP_READY else '⚠️ Error'}")
st.sidebar.write(f"- Module 4 (Face AI): {'✅ Ready' if FACE_READY else '⚠️ Error'}")


# ==============================================================================
# PAGE 1: DASHBOARD
# ==============================================================================
def show_dashboard():
    st.title("🛡️ VeriGuard AI")
    st.subheader("AI-Based Fake Identity & Document Screening System")
    st.write(
        "Screen passports, visas, national IDs, driving licenses, and permits using "
        "automated OCR extraction, rule & watchlist validation, multi-signal tampering detection "
        "(ELA, photo noise, metadata, stamp, MRZ consistency), and YuNet/SFace face verification."
    )
    st.divider()

    total, low, med, high = get_dashboard_counts()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Documents Screened", total)
    c2.metric("🟢 Low Risk", low)
    c3.metric("🟡 Medium Risk", med)
    c4.metric("🔴 High Risk", high)

    st.divider()
    st.markdown("### Integrated 4-Module Pipeline")
    st.write(
        "**1. OCR Extraction** → **2. Document & Watchlist Validation** → "
        "**3. Tampering & Forensics** → **4. Face Verification** → **5. Risk Score & Audit Trail**"
    )
    st.write("")

    b1, b2 = st.columns(2)
    if b1.button("🚀 Start New Screening", type="primary", use_container_width=True):
        reset_ocr_state()
        st.session_state.last_uploaded_file_id = None
        st.session_state.page = "upload"
        st.rerun()
    if b2.button("📜 View History & Watchlist", use_container_width=True):
        st.session_state.page = "history"
        st.rerun()


# ==============================================================================
# PAGE 2: UPLOAD & SCREEN
# ==============================================================================
def show_upload():
    st.title("📤 Upload & Screen Document")
    doc_type = st.selectbox(
        "Document Type",
        DOC_TYPE_OPTIONS,
        index=DOC_TYPE_OPTIONS.index(st.session_state.selected_doc_type),
    )
    st.session_state.selected_doc_type = doc_type
    dtype_key = doc_type.lower().replace(" ", "_")
    st.divider()

    col1, col2 = st.columns(2)
    with col1:
        st.subheader(f"1. Upload {doc_type}")
        doc_file = st.file_uploader(
            f"Upload {doc_type} image or PDF",
            type=SUPPORTED_DOCUMENT_EXTENSIONS,
            key="doc_upload",
        )
        if doc_file:
            original_doc_bytes = doc_file.getvalue()
            file_sig = hashlib.sha256(
                doc_file.name.encode("utf-8") + b"\0" + original_doc_bytes
            ).hexdigest()
            if st.session_state.last_uploaded_file_id != file_sig:
                reset_ocr_state()
                st.session_state.last_uploaded_file_id = file_sig
                st.session_state.normalized_document_id = file_sig
                st.session_state.original_document_bytes = original_doc_bytes
                try:
                    st.session_state.normalized_document_bytes = convert_document_to_jpeg(
                        original_doc_bytes, doc_file.name
                    )
                    st.session_state.document_conversion_error = None
                except Exception as exc:
                    st.session_state.normalized_document_bytes = None
                    st.session_state.document_conversion_error = str(exc)

            doc_bytes = (
                st.session_state.normalized_document_bytes
                if st.session_state.normalized_document_id == file_sig
                else None
            )
            if doc_bytes is not None:
                st.image(
                    doc_bytes,
                    caption=f"Uploaded {doc_type} (converted to JPG)",
                    use_container_width=True,
                )
            else:
                st.error(
                    "This upload could not be converted to JPG: "
                    f"{st.session_state.document_conversion_error or 'unknown conversion error'}"
                )

            if st.button("🔎 Auto-Extract Fields with OCR", use_container_width=True):
                if doc_bytes is None:
                    st.warning("OCR cannot run until the uploaded file can be converted to JPG.")
                else:
                    with st.spinner("Running Module 1 OCR extraction..."):
                        ocr_out, err = run_ocr_on_bytes(doc_bytes)
                    if ocr_out and ocr_out.get("document_type") != "unknown":
                        detected = ocr_out["document_type"]
                        if detected in DOC_TYPE_DISPLAY:
                            st.session_state.selected_doc_type = DOC_TYPE_DISPLAY[detected]
                        extracted_map = {
                            k: (str(v) if v is not None else "")
                            for k, v in ocr_out.get("fields", {}).items()
                        }
                        st.session_state.ocr_fields = extracted_map
                        # Update Streamlit widget keys directly so fields populate on the first click
                        for field_key, _ in FIELD_SPECS.get(detected, FIELD_SPECS.get(dtype_key, [])):
                            st.session_state[f"field_{detected}_{field_key}"] = extracted_map.get(field_key, "")
                        mrz = ocr_out.get("mrz") or {}
                        st.session_state.ocr_mrz_checks = mrz.get("checks", {})
                        st.session_state.ocr_comparisons = ocr_out.get("comparisons", [])
                        st.session_state.ocr_status_msg = (
                            f"Detected **{DOC_TYPE_DISPLAY.get(detected, detected)}**. Review extracted fields below."
                        )
                        st.rerun()
                    elif err:
                        st.session_state.ocr_status_msg = err
                        st.warning(err)
                    else:
                        st.session_state.ocr_status_msg = "Could not auto-detect document type. Enter fields manually."
                        st.warning(st.session_state.ocr_status_msg)

    with col2:
        st.subheader("2. Reference / Live Face Photo")
        face_mode = st.radio(
            "Face input method",
            ["Upload Image", "Capture with Camera"],
            horizontal=True,
        )
        if face_mode == "Upload Image":
            face_file = st.file_uploader(
                "Upload reference face photo",
                type=SUPPORTED_IMAGE_EXTENSIONS,
                key="face_upload",
            )
        else:
            face_file = st.camera_input("Take a live photo")

        if face_file:
            face_upload_bytes = face_file.getvalue()
            face_name = getattr(face_file, "name", "camera-photo.jpg")
            face_sig = hashlib.sha256(
                face_name.encode("utf-8") + b"\0" + face_upload_bytes
            ).hexdigest()
            if st.session_state.normalized_face_id != face_sig:
                st.session_state.normalized_face_id = face_sig
                try:
                    st.session_state.normalized_face_bytes = convert_document_to_jpeg(
                        face_upload_bytes, face_name
                    )
                    st.session_state.face_conversion_error = None
                except Exception as exc:
                    st.session_state.normalized_face_bytes = None
                    st.session_state.face_conversion_error = str(exc)

            if st.session_state.normalized_face_bytes is not None:
                st.image(
                    st.session_state.normalized_face_bytes,
                    caption="Reference / Live Face (converted to JPG)",
                    use_container_width=True,
                )
            else:
                st.error(
                    "The reference photo could not be converted to JPG: "
                    f"{st.session_state.face_conversion_error or 'unknown conversion error'}"
                )

    st.divider()
    st.subheader("3. Document Information")
    if st.session_state.ocr_status_msg:
        st.info(st.session_state.ocr_status_msg)
    st.caption("Auto-populated by OCR or editable manually. Use DD/MM/YYYY for dates.")

    specs = FIELD_SPECS.get(dtype_key, FIELD_SPECS["passport"])
    cols = st.columns(3)
    edited_fields = {}
    for idx, (field_key, label) in enumerate(specs):
        with cols[idx % 3]:
            val = st.text_input(
                label,
                value=st.session_state.ocr_fields.get(field_key, ""),
                key=f"field_{dtype_key}_{field_key}",
            )
            edited_fields[field_key] = val.strip() or None

    st.write("")
    missing_inputs = []
    if not doc_file:
        missing_inputs.append("identity document")
    if not face_file:
        missing_inputs.append("reference/live face photo")
    if missing_inputs:
        st.warning(f"Please upload/capture both an identity document and a face photo to continue (missing: {', '.join(missing_inputs)}).")

    can_run = bool(
        doc_file
        and face_file
        and st.session_state.normalized_document_bytes is not None
        and st.session_state.normalized_face_bytes is not None
    )
    if st.button("🔍 Run Full Screening Pipeline", type="primary", disabled=not can_run):
        if not doc_file or not face_file:
            st.error("Please provide both an identity document and a reference/live face photo.")
            return

        doc_bytes = st.session_state.normalized_document_bytes
        if doc_bytes is None:
            st.error("Screening cannot start until the uploaded document can be converted to JPG.")
            return
        original_doc_bytes = st.session_state.original_document_bytes
        face_bytes = st.session_state.normalized_face_bytes
        if face_bytes is None:
            st.error("Screening cannot start until the face photo can be converted to JPG.")
            return
        blacklist_nums = [row["doc_number"] for row in get_blacklist()]

        validation_report = None
        tampering_res = None
        face_res = None
        face_images = {}
        module_errors = []

        with st.status("Running VeriGuard AI screening...", expanded=True) as status:
            if VAL_READY:
                st.write("✓ Running Module 2: Document & watchlist validation...")
                try:
                    validation_report = validate_document(
                        edited_fields,
                        doc_type=dtype_key,
                        blacklist=blacklist_nums,
                        mrz_checks=st.session_state.ocr_mrz_checks or None,
                    )
                except Exception as exc:
                    module_errors.append(f"Validation error: {exc}")
            else:
                module_errors.append(f"Validation unavailable: {VAL_ERR}")

            if TAMP_READY:
                st.write("✓ Running Module 3: Forensic tampering & metadata analysis...")
                try:
                    tampering_res = analyze_tampering(
                        original_doc_bytes,
                        doc_type=dtype_key,
                        checks=st.session_state.ocr_mrz_checks or None,
                        comparisons=st.session_state.ocr_comparisons or None,
                        filename=doc_file.name,
                    )
                except Exception as exc:
                    module_errors.append(f"Tampering analysis error: {exc}")
            else:
                module_errors.append(f"Tampering unavailable: {TAMP_ERR}")

            if face_bytes and FACE_READY:
                st.write("✓ Running Module 4: YuNet/SFace face verification...")
                try:
                    face_res, face_images = verify_face(doc_bytes, face_bytes)
                except Exception as exc:
                    module_errors.append(f"Face verification notice: {exc}")
            elif not face_bytes:
                if face_file:
                    module_errors.append(
                        "Face verification skipped: reference photo conversion failed "
                        f"({st.session_state.face_conversion_error or 'unknown conversion error'})."
                    )
                else:
                    module_errors.append("Face verification skipped (no reference face provided).")
            else:
                module_errors.append(f"Face verification unavailable: {FACE_ERR}")

            status.update(
                label="Screening complete!" if not module_errors else "Completed with notices",
                state="complete",
                expanded=False,
            )

        score, level, recommendation, reasons = compute_risk_score(
            validation_report, tampering_res, face_res, module_errors
        )

        # Strip raw OpenCV arrays before saving summary, keep in session for report view
        tamp_summary = None
        tamp_images = {}
        if tampering_res:
            tamp_images = tampering_res.get("images", {})
            tamp_summary = {k: v for k, v in tampering_res.items() if k != "images"}

        report = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "doc_type": doc_type,
            "doc_bytes": doc_bytes,
            "doc_fields": edited_fields,
            "mrz_checks": st.session_state.ocr_mrz_checks,
            "validation": validation_report,
            "tampering": tamp_summary,
            "face": face_res,
            "tampering_images": tamp_images,
            "face_images": face_images,
            "risk_score": score,
            "risk_level": level,
            "recommendation": recommendation,
            "reasons": reasons,
            "module_errors": module_errors,
        }

        save_screening_to_db(report)
        st.session_state.last_report = report
        st.session_state.page = "report"
        st.rerun()


# ==============================================================================
# PAGE 3: SCREENING REPORT
# ==============================================================================
def show_report():
    report = st.session_state.last_report
    st.title("📊 VeriGuard AI — Screening Report")

    if not report:
        st.info("No active screening report. Upload a document to begin.")
        if st.button("Go to Upload & Screen", type="primary"):
            st.session_state.page = "upload"
            st.rerun()
        return

    score = report["risk_score"]
    level = report["risk_level"]

    m1, m2 = st.columns([1, 2])
    with m1:
        st.metric("Screening Risk Score", f"{score} / 100")
    with m2:
        if level == "LOW RISK":
            st.success(f"🟢 **{level}** — {report['recommendation']}")
        elif level == "MEDIUM RISK":
            st.warning(f"🟡 **{level}** — {report['recommendation']}")
        else:
            st.error(f"🔴 **{level}** — {report['recommendation']}")

    st.progress(score / 100)
    if report["reasons"]:
        st.caption("Risk breakdown: " + " | ".join(report["reasons"]))
    if report["module_errors"]:
        with st.expander("⚠️ Module Notices / Partial Results"):
            for err in report["module_errors"]:
                st.write(f"- {err}")

    file_bytes, file_name, mime_type = build_report_file(report)
    st.download_button(
        label=f"⬇️ Download Report ({file_name})",
        data=file_bytes,
        file_name=file_name,
        mime=mime_type,
    )

    st.divider()
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("1. Extracted Information (OCR)")
        st.write(f"**Document Type:** `{report['doc_type']}`")
        for k, v in report["doc_fields"].items():
            st.write(f"**{k.replace('_', ' ').title()}:** `{v or 'Not provided'}`")
        if report.get("mrz_checks"):
            st.write("**MRZ Checksums:**")
            for k, ok in report["mrz_checks"].items():
                st.write(f"- {k}: {'✅ Valid' if ok else '❌ Failed'}")

    with c2:
        st.subheader("2. Document Validation & Watchlist")
        val = report.get("validation")
        if val:
            st.write(f"**Validation Status:** `{val.get('status')}`")
            st.write(f"**Missing Fields:** `{val.get('missing_fields') or 'None'}`")
            st.write(f"**Errors:** `{val.get('errors') or 'None'}`")

    st.divider()
    st.subheader("3. Unified Tampering Detection")
    tamp = report.get("tampering")
    if tamp:
        if tamp.get("metadata"):
            meta = tamp["metadata"]
            st.write(f"**Metadata Status:** `{meta.get('status')}` — {meta.get('detail')}")

        ela = tamp.get("ela", {})
        t1, t2, t3, t4 = st.columns(4)
        t1.metric("Tampering Probability", f"{round(tamp.get('tampering_probability', 0) * 100)}%")
        t2.metric("ELA Suspicious Area", f"{ela.get('suspicious_percentage', 0)}%")
        t3.metric("Suspicious Regions", ela.get("suspicious_regions", 0))
        t4.metric("ELA Flagged", "Yes ⚠️" if ela.get("possible_tampering") else "No ✅")

        signals = tamp.get("signals", {})
        if signals:
            st.write("**Forensic Signal Breakdown:**")
            scols = st.columns(len(signals))
            for idx, (sig_name, sig_info) in enumerate(signals.items()):
                with scols[idx]:
                    s_val = sig_info.get("score")
                    icon = "➖" if s_val is None else ("✅" if s_val < 0.25 else "⚠️")
                    st.write(f"**{sig_name}**")
                    st.write(f"{icon} {sig_info.get('label')}")

        t_imgs = report.get("tampering_images", {})
        vi1, vi2, vi3 = st.columns(3)
        vi1.image(report["doc_bytes"], caption="Original Document", use_container_width=True)
        if t_imgs.get("marked_document") is not None:
            vi2.image(bgr_to_rgb(t_imgs["marked_document"]), caption="Marked Suspicious Regions", use_container_width=True)
        if t_imgs.get("ela_image") is not None:
            vi3.image(bgr_to_rgb(t_imgs["ela_image"]), caption="ELA Heatmap", use_container_width=True)
    else:
        st.warning("Tampering analysis was unavailable for this run.")

    st.divider()
    st.subheader("4. Face Verification")
    face = report.get("face")
    if face:
        f1, f2 = st.columns(2)
        f1.metric("Cosine Similarity Score", f"{face['similarity_score']:.3f}")
        f2.metric("Face Match", "Matched ✅" if face["face_match"] else "Mismatch ❌")

        f_imgs = report.get("face_images", {})
        fi1, fi2 = st.columns(2)
        if f_imgs.get("document_face_marked") is not None:
            fi1.image(bgr_to_rgb(f_imgs["document_face_marked"]), caption="Document Face", use_container_width=True)
        if f_imgs.get("reference_face_marked") is not None:
            fi2.image(bgr_to_rgb(f_imgs["reference_face_marked"]), caption="Reference / Live Face", use_container_width=True)
    else:
        st.warning("Face verification was not completed (ensure both images contain a clear face).")

    st.divider()
    b1, b2 = st.columns(2)
    if b1.button("⬅️ Screen Another Document", use_container_width=True):
        reset_ocr_state()
        st.session_state.last_uploaded_file_id = None
        st.session_state.page = "upload"
        st.rerun()
    if b2.button("📜 View History & Watchlist", use_container_width=True):
        st.session_state.page = "history"
        st.rerun()


# ==============================================================================
# PAGE 4: HISTORY & WATCHLIST
# ==============================================================================
def show_history():
    st.title("📜 Screening History & Security Watchlist")
    tab1, tab2 = st.tabs(["Screening History", "Blacklisted Documents"])

    with tab1:
        rows = fetch_history()
        if not rows:
            st.info("No screenings recorded yet.")
        else:
            filter_level = st.selectbox("Filter by Risk Level", ["All", "LOW RISK", "MEDIUM RISK", "HIGH RISK"])
            filtered = [r for r in rows if filter_level == "All" or r["risk_level"] == filter_level]
            table_data = [
                {
                    "ID": r["id"],
                    "Timestamp": r["timestamp"],
                    "Doc Type": r["document_type"],
                    "Name": r["applicant_name"],
                    "Doc Number": r["document_number"],
                    "Risk Score": f"{r['risk_score']}/100",
                    "Risk Level": r["risk_level"],
                }
                for r in filtered
            ]
            st.dataframe(table_data, use_container_width=True, hide_index=True)

            if filtered:
                selected_id = st.selectbox("Inspect Screening ID", [r["id"] for r in filtered])
                selected_row = next((r for r in filtered if r["id"] == selected_id), None)
                if selected_row:
                    st.write(f"**Recommendation:** {selected_row['recommendation']}")
                    with st.expander("View Saved JSON Details"):
                        st.json(json.loads(selected_row["details_json"]))

            if st.button("🗑️ Clear All History"):
                clear_history()
                st.success("History cleared.")
                st.rerun()

    with tab2:
        st.subheader("Security Watchlist / Blacklist")
        bl_rows = get_blacklist()
        if bl_rows:
            st.dataframe(bl_rows, use_container_width=True, hide_index=True)
        with st.form("add_blacklist_form"):
            c1, c2 = st.columns(2)
            new_num = c1.text_input("Document Number to Blacklist")
            new_reason = c2.text_input("Reason", value="Reported stolen / forged")
            if st.form_submit_button("Add to Watchlist"):
                if new_num.strip():
                    add_to_blacklist(new_num, new_reason)
                    st.success(f"Added {new_num.strip().upper()} to watchlist.")
                    st.rerun()
        if bl_rows:
            rem_num = st.selectbox("Remove Document Number", [r["doc_number"] for r in bl_rows])
            if st.button("Remove Selected"):
                remove_from_blacklist(rem_num)
                st.success(f"Removed {rem_num} from watchlist.")
                st.rerun()


# ==============================================================================
# ROUTER
# ==============================================================================
if st.session_state.page == "dashboard":
    show_dashboard()
elif st.session_state.page == "upload":
    show_upload()
elif st.session_state.page == "report":
    show_report()
else:
    show_history()
