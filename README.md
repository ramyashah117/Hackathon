# 🛡️ VeriGuard AI — Fake Identity & Document Screening System

An AI-powered identity and travel document screening platform built for border checkpoints. It analyzes **Passports, Visas, National IDs, Driving Licenses, and Permits** across 4 integrated modules and produces a unified **0–100 Risk Score**, forensic visualizations, downloadable PDF/TXT reports, and a persistent SQLite audit trail & security watchlist.

---

## Modules

1. **Module 1: OCR Extraction (`modules/ocr_extraction.py`)**
   - Reads Machine-Readable Zones (MRZ) and printed text via Tesseract OCR.
   - Auto-detects document type and extracts structured fields with MRZ check-digit verification.
2. **Module 2: Document & Watchlist Validation (`modules/validation.py`)**
   - Validates required fields, `DD/MM/YYYY` date formats, issue/expiry chronology, document number formats, nationality/gender codes, MRZ checksums, and checks against a SQLite **Security Watchlist / Blacklist**.
3. **Upload Conversion (`modules/document_conversion.py`)**
   - Converts uploaded photos and documents to JPEG before OCR, tampering analysis, or face verification. Supports common raster formats, HEIC/HEIF, camera RAW formats, SVG, and single-page PDF.
4. **Module 3: Unified Tampering Detection (`modules/tampering.py`)**
   - Combines full-document **Error Level Analysis (ELA)** heatmaps with photo-region and grid-based texture checks, OCR text-line height/layout analysis, MRZ-vs-printed text consistency, metadata inspection, and stamp ink detection. Texture and layout alerts are heuristic indicators for manual review.
5. **Module 4: Face Verification (`modules/face_verification.py` & `person3/`)**
   - Detects the face on the document and compares it against a live/reference photo using **YuNet** face detection and **SFace** cosine similarity.
6. **Frontend & Audit Trail (`app.py`)**
   - 4-page Streamlit dashboard: **Dashboard**, **Upload & Screen** (with webcam support), **Screening Report** (with PDF/TXT export), and **History & Watchlist** (`veriguard_history.db`).

---

## Project Structure

```text
├── app.py                     # Streamlit frontend, risk engine & SQLite DB
├── modules/
│   ├── document_conversion.py # Normalize uploaded documents/photos to JPEG
│   ├── ocr_extraction.py      # Module 1: OCR & MRZ extraction
│   ├── validation.py          # Module 2: Rules & watchlist validation
│   ├── tampering.py           # Module 3: ELA, metadata, stamp & photo forensics
│   └── face_verification.py   # Module 4: YuNet + SFace wrapper
├── person3/                   # Face models, face pipeline, and standalone ELA utility
├── samples/                   # Sample test documents
├── test_validation.py         # Validation unit tests
├── test_tampering.py          # Tampering and upload conversion tests
├── requirements.txt           # Python dependencies
├── AGENTS.md                  # AI coding rules (branching & PR workflow)
└── TEAM_GUIDE.md              # Beginner-friendly Git/GitHub guide for teammates
```

The document uploader accepts JPEG, PNG, WebP, HEIC/HEIF, BMP, TIFF, common RAW
formats, SVG, and single-page PDF. Multi-page PDFs are rejected with an
explanation rather than silently analyzing only one page.

---

## Quick Start

### Windows (PowerShell)
```powershell
git clone https://github.com/ramyashah117/Hackathon.git
cd Hackathon
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
winget install UB-Mannheim.TesseractOCR   # required for Module 1 Auto-OCR
streamlit run app.py
```

### Linux / macOS
```bash
git clone https://github.com/ramyashah117/Hackathon.git
cd Hackathon
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
sudo apt install -y tesseract-ocr         # required for Module 1 Auto-OCR (Ubuntu/Debian)
streamlit run app.py
```

### Run Tests
```bash
python test_validation.py
```

---

## Team Collaboration

New to Git or using an AI coding assistant?
- Read **[TEAM_GUIDE.md](TEAM_GUIDE.md)** for step-by-step setup, branching, and Pull Request instructions.
- AI coding assistants automatically follow **[AGENTS.md](AGENTS.md)** (never push directly to `main`; always use a feature branch and open a Pull Request).
