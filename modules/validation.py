"""
MODULE 2: DOCUMENT VALIDATION
Verifies extracted fields against official document rules for:
passport, visa, national_id, driving_license, and permit.
"""
import re
from datetime import date, datetime

REQUIRED_FIELDS_BY_TYPE = {
    "passport": [
        "name",
        "passport_number",
        "nationality",
        "date_of_birth",
        "expiry_date",
    ],
    "visa": [
        "name",
        "visa_number",
        "visa_type",
        "entry_validation",
        "stay_duration",
        "expiry_date",
    ],
    "national_id": [
        "name",
        "id_number",
        "date_of_birth",
        "gender",
    ],
    "driving_license": [
        "name",
        "license_number",
        "date_of_birth",
        "issue_date",
        "expiry_date",
        "vehicle_classes",
    ],
    "permit": [
        "name",
        "permit_number",
        "permit_type",
        "issue_date",
        "expiry_date",
    ],
}

NUMBER_FIELD_BY_TYPE = {
    "passport": "passport_number",
    "visa": "visa_number",
    "national_id": "id_number",
    "driving_license": "license_number",
    "permit": "permit_number",
}

NUMBER_PATTERNS = {
    "passport": (r"^[A-Z0-9]{6,12}$", "Passport number format is invalid (expected 6-12 alphanumeric chars)."),
    "visa": (r"^[A-Z0-9\-]{6,16}$", "Visa number format is invalid (expected 6-16 alphanumeric/dash chars)."),
    "national_id": (r"^[A-Z0-9\-]{6,16}$", "National ID number format is invalid."),
    "driving_license": (r"^[A-Z0-9\-]{6,18}$", "Driving license number format is invalid."),
    "permit": (r"^[A-Z0-9\-]{6,16}$", "Permit number format is invalid."),
}


def _normalize_type(doc_type):
    if not doc_type:
        return "passport"
    return doc_type.strip().lower().replace(" ", "_")


def validate_required_fields(data, doc_type="passport"):
    """Return list of missing required fields for the given document type."""
    dtype = _normalize_type(doc_type)
    required = REQUIRED_FIELDS_BY_TYPE.get(dtype, REQUIRED_FIELDS_BY_TYPE["passport"])
    return [field for field in required if not data.get(field)]


def validate_dates(data, doc_type="passport"):
    """Validate DD/MM/YYYY date formats and chronological/expiry rules."""
    errors = []
    today = date.today()
    date_fields = ["date_of_birth", "issue_date", "expiry_date"]
    parsed_dates = {}

    for field in date_fields:
        value = data.get(field)
        if not value:
            continue
        try:
            parsed_dates[field] = datetime.strptime(str(value).strip(), "%d/%m/%Y").date()
        except ValueError:
            errors.append(f"{field} has an invalid date format. Use DD/MM/YYYY.")

    dob = parsed_dates.get("date_of_birth")
    if dob and dob > today:
        errors.append("Date of birth cannot be in the future.")

    issue_date = parsed_dates.get("issue_date")
    if issue_date and issue_date > today:
        errors.append("Document issue date cannot be in the future.")

    expiry_date = parsed_dates.get("expiry_date")
    if issue_date and expiry_date and expiry_date <= issue_date:
        errors.append("Expiry date must be after the issue date.")

    if dob and issue_date and issue_date <= dob:
        errors.append("Issue date must be after the date of birth.")

    if expiry_date and expiry_date < today:
        label = _normalize_type(doc_type).replace("_", " ").title()
        errors.append(f"{label} is expired.")

    return errors


def validate_passport_number(data):
    """Validate passport number format (kept for backwards compatibility)."""
    return validate_document_number(data, doc_type="passport")


def validate_document_number(data, doc_type="passport"):
    """Validate the primary document number for the given document type."""
    dtype = _normalize_type(doc_type)
    num_field = NUMBER_FIELD_BY_TYPE.get(dtype, "passport_number")
    number = data.get(num_field) or data.get("passport_number")
    if not number:
        return []

    cleaned = str(number).strip().upper()
    pattern, msg = NUMBER_PATTERNS.get(dtype, NUMBER_PATTERNS["passport"])
    if not re.fullmatch(pattern, cleaned):
        return [msg]
    return []


def validate_nationality(data):
    """Validate 3-letter ISO-style nationality code when provided."""
    nationality = data.get("nationality")
    if not nationality:
        return []
    cleaned = str(nationality).strip().upper()
    if not re.fullmatch(r"^[A-Z]{3}$", cleaned):
        return ["Nationality format is invalid (expected 3-letter code, e.g. IND, USA)."]
    return []


def validate_gender(data):
    """Validate gender code if provided."""
    gender = data.get("gender")
    if not gender:
        return []
    cleaned = str(gender).strip().upper()
    if cleaned not in {"M", "F", "X", "MALE", "FEMALE", "OTHER"}:
        return ["Gender value is invalid (expected M, F, or X)."]
    return []


def validate_blacklist(data, doc_type="passport", blacklist=None):
    """Check whether the document number appears on a watchlist/blacklist."""
    if not blacklist:
        return []
    dtype = _normalize_type(doc_type)
    num_field = NUMBER_FIELD_BY_TYPE.get(dtype, "passport_number")
    number = data.get(num_field) or data.get("passport_number")
    if not number:
        return []
    cleaned = str(number).strip().upper()
    normalized_blacklist = {str(item).strip().upper() for item in blacklist if item}
    if cleaned in normalized_blacklist:
        return [f"BLACKLISTED DOCUMENT: {cleaned} is flagged in the security watchlist."]
    return []


def validate_document(data, doc_type="passport", blacklist=None, mrz_checks=None):
    """Run all validation checks and return a structured report."""
    dtype = _normalize_type(doc_type)

    missing_fields = validate_required_fields(data, doc_type=dtype)
    all_errors = []
    all_errors.extend(validate_dates(data, doc_type=dtype))
    all_errors.extend(validate_document_number(data, doc_type=dtype))
    all_errors.extend(validate_nationality(data))
    all_errors.extend(validate_gender(data))

    blacklist_hits = validate_blacklist(data, doc_type=dtype, blacklist=blacklist)
    all_errors.extend(blacklist_hits)

    if mrz_checks:
        failed_mrz = [k for k, ok in mrz_checks.items() if not ok]
        if failed_mrz:
            all_errors.append(
                f"MRZ checksum failed for: {', '.join(failed_mrz)}."
            )

    status = "NEEDS_REVIEW" if (missing_fields or all_errors) else "VALID_FORMAT"
    return {
        "document_type": dtype,
        "status": status,
        "missing_fields": missing_fields,
        "errors": all_errors,
        "blacklisted": bool(blacklist_hits),
    }
