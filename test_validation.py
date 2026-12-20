from modules.validation import validate_document


def run_tests():
    # 1. Valid passport
    valid_passport = {
        "name": "JOHN SMITH",
        "passport_number": "A1234567",
        "nationality": "IND",
        "date_of_birth": "12/05/1998",
        "issue_date": "10/06/2022",
        "expiry_date": "10/06/2032",
    }
    res = validate_document(valid_passport, doc_type="passport")
    assert res["status"] == "VALID_FORMAT", f"Expected VALID_FORMAT, got {res}"

    # 2. Invalid passport number + expired
    bad_passport = {
        "name": "JOHN SMITH",
        "passport_number": "AB@123",
        "nationality": "IND",
        "date_of_birth": "12/05/1998",
        "issue_date": "10/06/2010",
        "expiry_date": "10/06/2020",
    }
    res = validate_document(bad_passport, doc_type="passport")
    assert res["status"] == "NEEDS_REVIEW"
    assert len(res["errors"]) >= 2

    # 3. Blacklisted document
    res = validate_document(valid_passport, doc_type="passport", blacklist=["A1234567"])
    assert res["blacklisted"] is True
    assert res["status"] == "NEEDS_REVIEW"

    # 4. Valid visa
    valid_visa = {
        "name": "JANE DOE",
        "visa_number": "V9876543",
        "visa_type": "TOURIST",
        "entry_validation": "MULTIPLE",
        "stay_duration": "90 DAYS",
        "expiry_date": "15/08/2028",
    }
    res = validate_document(valid_visa, doc_type="visa")
    assert res["status"] == "VALID_FORMAT", f"Expected VALID_FORMAT, got {res}"

    # 5. Valid national ID
    valid_id = {
        "name": "ALEX ROY",
        "id_number": "ID99887766",
        "date_of_birth": "01/01/1995",
        "gender": "M",
    }
    res = validate_document(valid_id, doc_type="national_id")
    assert res["status"] == "VALID_FORMAT", f"Expected VALID_FORMAT, got {res}"

    # 6. Valid driving license
    valid_dl = {
        "name": "SAM LEE",
        "license_number": "DL-2022-4455",
        "date_of_birth": "20/03/1992",
        "issue_date": "01/02/2022",
        "expiry_date": "01/02/2032",
        "vehicle_classes": "LMV",
    }
    res = validate_document(valid_dl, doc_type="driving_license")
    assert res["status"] == "VALID_FORMAT", f"Expected VALID_FORMAT, got {res}"

    # 7. Valid permit
    valid_permit = {
        "name": "MARIA GARCIA",
        "permit_number": "WP-778899",
        "permit_type": "WORK PERMIT",
        "issue_date": "01/01/2024",
        "expiry_date": "01/01/2028",
    }
    res = validate_document(valid_permit, doc_type="permit")
    assert res["status"] == "VALID_FORMAT", f"Expected VALID_FORMAT, got {res}"

    print("All 7 validation tests passed!")


if __name__ == "__main__":
    run_tests()
