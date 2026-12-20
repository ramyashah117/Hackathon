# 🛡️ VeriGuard AI — Fake Identity & Document Screening System

An AI-powered identity and travel document screening platform built for border checkpoints. It analyzes **Passports, Visas, National IDs, Driving Licenses, and Permits** across four integrated modules and produces a unified **0–100 Risk Score**, forensic visualizations, downloadable PDF/TXT reports, and a persistent SQLite audit trail & security watchlist.

---

## Modules

1. **Module 1: OCR Extraction (`modules/ocr_extraction.py`)**
   - Reads Machine-Readable Zones (MRZ) and printed text via Tesseract OCR.
   - Auto-detects document type and extracts structured fields with MRZ check-digit verification.
2. **Module 2: Document & Watchlist Validation (`modules/validation.py`)**
   - Validates required fields, `DD/MM/YYYY` date formats, issue/expiry chronology, document number formats, nationality/gender codes, MRZ checksums, and checks against a SQLite **Security Watchlist / Blacklist**.
3. **Module 3: Unified Tampering Detection (`modules/tampering.py`)**
   - Combines full-document **Error Level Analysis (ELA)** heatmaps and suspicious-region bounding boxes with multi-signal forensics: holder photo ELA/noise comparison, MRZ-vs-printed text consistency, EXIF/editing-software metadata inspection, and stamp ink detection.
4. **Module 4: Face Verification (`modules/face_verification.py` & `person3/`)**
   - Detects the face on the document and compares it against a live/reference photo using **YuNet** face detection and **SFace** cosine similarity.
5. **Frontend & Audit Trail (`app.py`)**
   - 4-page Streamlit dashboard: **Dashboard**, **Upload & Screen** (with webcam support), **Screening Report** (with PDF/TXT export), and **History & Watchlist** (`veriguard_history.db`).

---

## Project Structure

```text
├── app.py                     # Streamlit frontend, risk engine & SQLite DB
├── modules/
│   ├── ocr_extraction.py      # Module 1: OCR & MRZ extraction
│   ├── validation.py          # Module 2: Rules & watchlist validation
│   ├── tampering.py           # Module 3: ELA, metadata, stamp & photo forensics
│   └── face_verification.py   # Module 4: YuNet + SFace wrapper
├── person3/                   # YuNet & SFace ONNX models and face/ELA pipeline
├── samples/                   # Sample test documents
├── test_validation.py         # Validation unit tests
├── requirements.txt           # Python dependencies
├── AGENTS.md                  # AI coding rules (branching & PR workflow)
└── TEAM_GUIDE.md              # Beginner-friendly Git/GitHub guide for teammates
```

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
