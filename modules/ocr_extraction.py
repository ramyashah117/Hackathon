"""
MODULE 1: OCR EXTRACTION
Reads passports, visas, national IDs, driving licenses and permits.

Pipeline:  image -> find MRZ -> OCR text -> detect document type
           -> extract fields (MRZ first, printed labels as fallback)
"""
import os
import re
from datetime import datetime

import cv2
import pytesseract

# On Windows, tell pytesseract where tesseract.exe lives
if os.name == "nt":
    pytesseract.pytesseract.tesseract_cmd = (
        r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    )

MRZ_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789<"

# ---------------------------------------------------------------
# What each document type must contain (from the P8 problem statement
# for passport and visa; sensible choices for the others).
# ---------------------------------------------------------------
REQUIRED_FIELDS = {
    "passport": ["name", "passport_number", "nationality",
                 "date_of_birth", "expiry_date", "gender"],
    "visa": ["name", "visa_number", "visa_type",
             "entry_validation", "stay_duration", "expiry_date"],
    "national_id": ["name", "id_number", "date_of_birth", "gender"],
    "driving_license": ["name", "license_number", "date_of_birth",
                        "issue_date", "expiry_date", "vehicle_classes"],
    "permit": ["name", "permit_number", "permit_type",
               "issue_date", "expiry_date"],
}

# Extra fields we try to read when they are present
OPTIONAL_FIELDS = {
    "passport": ["issue_date"],
    "visa": ["nationality", "date_of_birth", "gender", "issue_date"],
    "national_id": ["nationality", "issue_date", "expiry_date", "address"],
    "driving_license": ["address"],
    "permit": ["nationality", "date_of_birth"],
}

# Which output field holds the document number, per type
NUMBER_FIELD = {
    "passport": "passport_number",
    "visa": "visa_number",
    "national_id": "id_number",
    "driving_license": "license_number",
    "permit": "permit_number",
}

# Words that help recognise the type when there is no MRZ
KEYWORDS = {
    "driving_license": ["driving licen", "driver licen", "driver's licen",
                        "dl no", "class of vehicle", "vehicle class", "cov"],
    "permit": ["permit", "residence", "work authori", "employment authori"],
    "visa": ["visa", "duration of stay", "no. of entries", "number of entries",
             "entries", "port of entry"],
    "national_id": ["identity card", "national id", "id card", "identification",
                    "aadhaar", "citizen", "carte d'identit"],
    "passport": ["passport", "passeport", "pasaporte", "issuing country"],
}
TIE_BREAK_ORDER = ["driving_license", "permit", "visa", "national_id", "passport"]


# ===============================================================
# 1. MRZ: find, read, parse
# ===============================================================
def _ocr_mrz_crop(image, fraction, scale=3):
    h = image.shape[0]
    crop = image[int(h * (1 - fraction)):, :]
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    config = f"--psm 6 -c tessedit_char_whitelist={MRZ_CHARS}"
    text = pytesseract.image_to_string(binary, config=config)
    lines = [l.strip().replace(" ", "") for l in text.splitlines()]
    return [l for l in lines if "<" in l and len(l) >= 28]


def _pick_mrz(lines):
    """Decide whether the candidate lines look like a 3-line (ID) or 2-line MRZ."""
    if len(lines) >= 3:
        last3 = lines[-3:]
        if all(26 <= len(l) <= 34 for l in last3) and last3[0][0] in "IAC":
            return last3
    if len(lines) >= 2:
        last2 = lines[-2:]
        if last2[0][0] in "PVIAC" and all(34 <= len(l) <= 46 for l in last2):
            return last2
    return None


def read_mrz(image):
    """
    Try several crop sizes (ID cards need a bigger crop) and zoom levels.
    OCR sometimes drops a character, so keep the read whose checksums pass;
    if none passes, keep the one that passed the most.
    Returns (lines, doc_type, fields, checks) or None.
    """
    best, best_score = None, -1
    for fraction in (0.15, 0.25, 0.40):
        for scale in (3, 2, 4):
            lines = _pick_mrz(_ocr_mrz_crop(image, fraction, scale))
            if not lines:
                continue
            doc_type, fields, checks = parse_mrz(lines)
            if fields is None:
                continue
            score = sum(checks.values())
            if score == len(checks):
                return lines, doc_type, fields, checks      # perfect read
            if score > best_score:
                best, best_score = (lines, doc_type, fields, checks), score
    return best


def mrz_check_digit(field):
    """ICAO 9303 check digit: weights 7-3-1, modulo 10."""
    weights = [7, 3, 1]
    total = 0
    for i, ch in enumerate(field):
        if ch.isdigit():
            val = int(ch)
        elif ch.isalpha():
            val = ord(ch) - 55
        else:
            val = 0
        total += val * weights[i % 3]
    return str(total % 10)


def mrz_date(yymmdd, is_birth):
    """YYMMDD -> DD/MM/YYYY, or None if it is not a real date."""
    try:
        yy = int(yymmdd[0:2])
        current_yy = datetime.now().year % 100
        if is_birth:
            year = 1900 + yy if yy > current_yy else 2000 + yy
        else:
            year = 2000 + yy
        return datetime(year, int(yymmdd[2:4]), int(yymmdd[4:6])).strftime("%d/%m/%Y")
    except ValueError:
        return None


def _split_names(name_field):
    parts = name_field.split("<<", 1)
    surname = parts[0].replace("<", " ").strip()
    given = parts[1].replace("<", " ").strip() if len(parts) > 1 else ""
    return f"{given} {surname}".strip()


# OCR confuses these pairs in MRZ text, so we repair them by field type
_TO_DIGIT = str.maketrans("OQDIBSZG", "00018526")   # inside a number field
_TO_LETTER = str.maketrans("015826", "OISBZG")      # inside a country-code field
_DIGITISH = "0-9OQDIBSZG"


def parse_mrz(lines):
    """Returns (document_type, fields, checks) or (None, None, None)."""
    first = lines[0][0]
    doc_type = {"P": "passport", "V": "visa"}.get(first, "national_id")

    if len(lines) == 3:                                   # TD1 (ID cards)
        l1, l2, l3 = (l.ljust(30, "<")[:30] for l in lines)
        m = re.search(
            rf"([{_DIGITISH}]{{6}})([{_DIGITISH}])([MFX<])"
            rf"([{_DIGITISH}]{{6}})([{_DIGITISH}])([A-Z0-9]{{3}})", l2)
        if not m:
            return None, None, None
        dob, dob_chk, sex, exp, exp_chk, nationality = m.groups()
        # Line 1: anchor on  <COUNTRY NUMBER(9) CHECK  so one extra or missing
        # character at the start doesn't shift everything
        m1 = re.search(r"<([A-Z0-9]{3})([A-Z0-9<]{9})([0-9OQDIBSZG])", lines[0])
        if m1:
            number, number_chk = m1.group(2).replace("<", ""), m1.group(3)
        else:
            number, number_chk = l1[5:14].replace("<", ""), l1[14]
        name = _split_names(l3)
    else:                                                 # passports, visas, TD2
        l1, l2 = lines
        l1 = l1.ljust(44, "<")
        m = re.search(
            rf"([A-Z0-9]{{3}})([{_DIGITISH}]{{6}})([{_DIGITISH}])([MFX<])"
            rf"([{_DIGITISH}]{{6}})([{_DIGITISH}])", l2)
        if not m:
            return None, None, None
        nationality, dob, dob_chk, sex, exp, exp_chk = m.groups()
        before = l2[:m.start()]
        number, number_chk = before[:-1].replace("<", ""), before[-1]
        name = _split_names(l1[5:])

    # Repair letter/digit confusions
    nationality = nationality.translate(_TO_LETTER)
    dob, dob_chk, exp, exp_chk, number_chk = (
        s.translate(_TO_DIGIT) for s in (dob, dob_chk, exp, exp_chk, number_chk)
    )

    fields = {
        "name": name,
        NUMBER_FIELD[doc_type]: number,
        "nationality": nationality,
        "date_of_birth": mrz_date(dob, is_birth=True),
        "gender": sex if sex in "MFX" else None,
        "expiry_date": mrz_date(exp, is_birth=False),
    }
    checks = {
        "document_number": mrz_check_digit(number) == number_chk,
        "date_of_birth": mrz_check_digit(dob) == dob_chk,
        "expiry_date": mrz_check_digit(exp) == exp_chk,
    }
    return doc_type, fields, checks


# ===============================================================
# 2. Printed text: OCR + label-based extraction
# ===============================================================
def ocr_text(image):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    scale = 2 if image.shape[1] < 1400 else 1
    if scale != 1:
        gray = cv2.resize(gray, None, fx=scale, fy=scale,
                          interpolation=cv2.INTER_CUBIC)
    # Two layout modes; a field found in either one is good enough
    t3 = pytesseract.image_to_string(gray, config="--psm 3")
    t6 = pytesseract.image_to_string(gray, config="--psm 6")
    return t3 + "\n" + t6


MONTHS = {m: i for i, m in enumerate(
    ["JAN", "FEB", "MAR", "APR", "MAY", "JUN",
     "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], start=1)}

DATE_RE = (r"\d{1,2}[/\-. ](?:\d{1,2}|[A-Za-z]{3,9})[/\-. ,]*\d{4}"
           r"|\d{4}-\d{2}-\d{2}")


def to_ddmmyyyy(text):
    """Turn many date styles into DD/MM/YYYY, or None."""
    t = text.strip()
    try:
        m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", t)
        if m:
            return datetime(int(m[1]), int(m[2]), int(m[3])).strftime("%d/%m/%Y")
        m = re.fullmatch(r"(\d{1,2})[/\-. ](\d{1,2})[/\-. ,]*(\d{4})", t)
        if m:
            return datetime(int(m[3]), int(m[2]), int(m[1])).strftime("%d/%m/%Y")
        m = re.fullmatch(r"(\d{1,2})[/\-. ]([A-Za-z]{3,9})[/\-. ,]*(\d{4})", t)
        if m and m[2][:3].upper() in MONTHS:
            return datetime(int(m[3]), MONTHS[m[2][:3].upper()],
                            int(m[1])).strftime("%d/%m/%Y")
    except ValueError:
        pass
    return None


# Words that show we grabbed another label instead of a value
LABEL_WORDS = ("date", "birth", "nationality", "sex", "gender", "name", "number",
               "passport", "expiry", "issue", "place", "authority", "type",
               "valid", "signature", "address", "class", "entries", "duration")

TEXT_RE = r"[A-Za-z][A-Za-z .'\-]{2,50}"
NUMBER_RE = r"[A-Z0-9][A-Z0-9\-/ ]{4,19}"

# field -> (label patterns, value pattern, kind)
RULES = {
    "date_of_birth": ([r"date\s*of\s*birth", r"d\.?o\.?b\.?", r"birth\s*date"],
                      DATE_RE, "date"),
    "issue_date": ([r"date\s*of\s*issu(?:e|ance)", r"issue\s*date",
                    r"issued(?:\s*on)?", r"valid\s*from"], DATE_RE, "date"),
    "expiry_date": ([r"date\s*of\s*expiry", r"expiry\s*date", r"expires?",
                     r"valid\s*(?:until|till|upto|to|thru)", r"validity",
                     r"exp\.?\s*date"], DATE_RE, "date"),
    "gender": ([r"sex", r"gender"], r"(?:male|female|[MFX])\b", "gender"),
    "nationality": ([r"nationality"], TEXT_RE, "text"),
    "address": ([r"address"], r".{6,80}", "text"),
    "passport_number": ([r"passport\s*(?:no|number|num)\.?", r"passport\s*#"],
                        NUMBER_RE, "number"),
    "visa_number": ([r"visa\s*(?:no|number|num)\.?", r"visa\s*#",
                     r"control\s*(?:no|number)\.?"], NUMBER_RE, "number"),
    "visa_type": ([r"visa\s*type", r"type\s*of\s*visa", r"visa\s*category",
                   r"category"], r"[A-Za-z0-9][A-Za-z0-9 \-/]{1,30}", "text"),
    "entry_validation": ([r"entry\s*validation", r"no\.?\s*of\s*entries",
                          r"number\s*of\s*entries", r"entries", r"entry"],
                         r"(?:single|double|multiple|multi|\d{1,2}\s*(?:entries|entry)?"
                         + "|" + DATE_RE + r")", "text"),
    "stay_duration": ([r"duration\s*of\s*stay", r"stay\s*duration",
                       r"length\s*of\s*stay", r"period\s*of\s*stay",
                       r"max(?:imum)?\s*stay"],
                      r"\d{1,4}[ \t]*(?:days?|months?|years?)?", "text"),
    "id_number": ([r"(?:national\s*)?id\s*(?:no|number|card\s*no)\.?",
                   r"national\s*id", r"identity\s*(?:no|number)\.?",
                   r"personal\s*(?:id|no|number)\.?", r"nid", r"cnic",
                   r"aadhaar(?:\s*(?:no|number))?"], NUMBER_RE, "number"),
    "license_number": ([r"driving\s*licen[sc]e\s*(?:no|number)\.?",
                        r"d\.?l\.?\s*(?:no|number)\.?",
                        r"licen[sc]e\s*(?:no|number|#)\.?"], NUMBER_RE, "number"),
    "vehicle_classes": ([r"class(?:es)?\s*of\s*vehicles?", r"vehicle\s*class(?:es)?",
                         r"cov", r"categor(?:y|ies)", r"class(?:es)?"],
                        r"[A-Za-z0-9][A-Za-z0-9, /+\-]{0,40}", "text"),
    "permit_number": ([r"permit\s*(?:no|number|#)\.?",
                       r"(?:file|reference)\s*(?:no|number)\.?"],
                      NUMBER_RE, "number"),
    "permit_type": ([r"permit\s*type", r"type\s*of\s*permit",
                     r"permit\s*category", r"category"],
                    r"[A-Za-z0-9][A-Za-z0-9 \-/]{1,40}", "text"),
}


def _clean(value):
    return re.sub(r"\s+", " ", value).strip(" :-.,")


def _acceptable(value, kind, from_next_line):
    if not value:
        return None
    if kind == "date":
        return to_ddmmyyyy(value)
    if kind == "gender":
        return value[0].upper()
    if kind == "number":
        return value.replace(" ", "") if any(c.isdigit() for c in value) else None
    # free text: a value taken from the NEXT line might really be another label
    if from_next_line and any(w in value.lower() for w in LABEL_WORDS):
        return None
    return value


def find_field(text, labels, value_re, kind):
    label = r"\b(?:%s)\b" % "|".join(labels)
    # Layout A:  LABEL : VALUE          Layout B:  LABEL ...\n VALUE
    # (OCR often puts a blank line between a label and its value, hence \s*)
    layouts = [(rf"{label}[ \t]*[:\-.#]*[ \t]*({value_re})", False),
               (rf"{label}[^\n]*\n\s*({value_re})", True)]
    for pattern, from_next in layouts:
        for m in re.finditer(pattern, text, flags=re.I):
            value = _acceptable(_clean(m.group(1)), kind, from_next)
            if value:
                return value.upper() if kind == "text" else value
    return None


def extract_name(text):
    full = find_field(text, [r"full\s*name", r"name\s*of\s*(?:the\s*)?(?:holder|bearer)",
                             r"holder'?s?\s*name", r"name"], TEXT_RE, "text")
    if full:
        return full
    surname = find_field(text, [r"surname", r"family\s*name"], TEXT_RE, "text")
    given = find_field(text, [r"given\s*names?", r"first\s*name"], TEXT_RE, "text")
    if surname or given:
        return f"{given or ''} {surname or ''}".strip()
    return None


def extract_printed(text, doc_type):
    wanted = REQUIRED_FIELDS[doc_type] + OPTIONAL_FIELDS[doc_type]
    result = {}
    for field in wanted:
        if field == "name":
            result[field] = extract_name(text)
        else:
            labels, value_re, kind = RULES[field]
            result[field] = find_field(text, labels, value_re, kind)
    return result


def _comparison_value(field, value):
    if field == "name":
        return sorted(re.findall(r"[A-Z0-9]+", value.upper()))
    normalized = re.sub(r"[^A-Z0-9]", "", value.upper())
    if field in ("date_of_birth", "expiry_date"):
        return to_ddmmyyyy(value) or normalized
    if field == "gender":
        return {"MALE": "M", "FEMALE": "F"}.get(normalized, normalized)
    return normalized


def compare_printed_with_mrz(mrz_fields, printed, doc_type):
    """Compare printed values only where the MRZ encodes the same field."""
    if not mrz_fields:
        return []

    fields = [
        "name",
        NUMBER_FIELD[doc_type],
        "date_of_birth",
        "expiry_date",
        "gender",
    ]
    printed_nationality = printed.get("nationality")
    if printed_nationality and re.fullmatch(r"[A-Za-z]{3}", printed_nationality):
        fields.append("nationality")

    comparisons = []
    for field in fields:
        printed_value = printed.get(field)
        mrz_value = mrz_fields.get(field)
        if printed_value and mrz_value:
            comparisons.append(
                _comparison_value(field, printed_value)
                == _comparison_value(field, mrz_value)
            )
    return comparisons


def ordered_dates(text):
    """Every date in the text, in reading order (used for passports only)."""
    return [d for d in (to_ddmmyyyy(m.group(0)) for m in
                        re.finditer(DATE_RE, text)) if d]


# ===============================================================
# 3. Document type detection
# ===============================================================
def detect_type_from_text(text):
    low = text.lower()
    scores = {t: sum(1 for w in words if w in low) for t, words in KEYWORDS.items()}
    best = max(scores.values())
    if best == 0:
        return None
    return next(t for t in TIE_BREAK_ORDER if scores[t] == best)


# ===============================================================
# 4. Main entry point
# ===============================================================
def extract_document(path):
    image = cv2.imread(path)
    if image is None:
        raise FileNotFoundError(f"Could not open image: {path}")

    mrz_lines = mrz_type = mrz_fields = mrz_checks = None
    mrz_read = read_mrz(image)
    if mrz_read:
        mrz_lines, mrz_type, mrz_fields, mrz_checks = mrz_read

    text = ocr_text(image)
    text_type = detect_type_from_text(text)

    # MRZ decides the type. A card that says "permit" is a permit even if
    # its MRZ starts with I (many residence permits use the ID-card format).
    doc_type = mrz_type or text_type
    if mrz_type == "national_id" and text_type == "permit":
        doc_type = "permit"
        if mrz_fields and "id_number" in mrz_fields:
            mrz_fields["permit_number"] = mrz_fields.pop("id_number")
    if doc_type is None:
        return {"document_type": "unknown", "fields": {}, "sources": {},
                "missing": [], "mrz": None, "comparisons": [], "raw_text": text}

    printed = extract_printed(text, doc_type)

    # Passports: if labels were unreadable, fall back to date reading order
    if doc_type == "passport":
        dates = ordered_dates(text)
        if len(dates) >= 3:
            printed["date_of_birth"] = printed["date_of_birth"] or dates[0]
            printed["issue_date"] = printed["issue_date"] or dates[1]
            printed["expiry_date"] = printed["expiry_date"] or dates[2]

    # Merge: MRZ value wins, printed text fills the gaps
    fields, sources = {}, {}
    for key in REQUIRED_FIELDS[doc_type] + OPTIONAL_FIELDS[doc_type]:
        if mrz_fields and mrz_fields.get(key):
            fields[key], sources[key] = mrz_fields[key], "MRZ"
        elif printed.get(key):
            fields[key], sources[key] = printed[key], "printed"
        else:
            fields[key], sources[key] = None, None

    comparisons = compare_printed_with_mrz(mrz_fields, printed, doc_type)

    return {
        "document_type": doc_type,
        "fields": fields,
        "sources": sources,
        "missing": [k for k in REQUIRED_FIELDS[doc_type] if not fields.get(k)],
        "mrz": {"lines": mrz_lines, "checks": mrz_checks} if mrz_fields else None,
        "mrz_fields": mrz_fields,
        "printed_fields": printed,
        "comparisons": comparisons,
        "raw_text": text,
    }
