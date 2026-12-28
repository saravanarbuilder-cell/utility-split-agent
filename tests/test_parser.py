"""Tests for the deterministic half of the bill parser (build_parsed_bill).

No network and no API key — these exercise validation/normalization only, the
same way test_engine.py exercises the split math. The LLM extraction call
(extract_bill_fields) is a thin SDK wrapper and is not unit-tested here.
"""
from datetime import date
from decimal import Decimal

import pytest

from parser.bill_parser import _MAX_PDF_BYTES, ParsedBill, build_parsed_bill, parse_bill


def test_full_bill_parses_and_feeds_engine():
    r = build_parsed_bill({
        "amount_due": "247.86",
        "service_period_start": "2026-05-01",
        "service_period_end": "2026-05-31",
        "meter_reading": "10432",
        "notes": "",
    })
    assert r.amount == Decimal("247.86")
    assert isinstance(r.amount, Decimal)  # money is Decimal, never float
    assert r.service_period_start == date(2026, 5, 1)
    assert r.service_period_end == date(2026, 5, 31)
    assert r.meter_reading == Decimal("10432")
    assert r.service_days == 31


def test_amount_with_currency_symbol_and_commas():
    r = build_parsed_bill({
        "amount_due": "$1,247.80",
        "service_period_start": None,
        "service_period_end": None,
        "meter_reading": None,
        "notes": "",
    })
    assert r.amount == Decimal("1247.80")


@pytest.mark.parametrize("amount", ["12$3.45", "$12$3.45"])
def test_amount_rejects_embedded_currency_symbols(amount):
    with pytest.raises(ValueError, match="amount_due: unexpected currency symbol"):
        build_parsed_bill({
            "amount_due": amount,
            "service_period_start": None,
            "service_period_end": None,
            "meter_reading": None,
            "notes": "",
        })


def test_amount_rejects_embedded_whitespace():
    with pytest.raises(ValueError, match="amount_due: could not parse"):
        build_parsed_bill({
            "amount_due": "12 3.45",
            "service_period_start": None,
            "service_period_end": None,
            "meter_reading": None,
            "notes": "",
        })


def test_meter_reading_rejects_currency_symbol():
    with pytest.raises(ValueError, match="meter_reading: unexpected currency symbol"):
        build_parsed_bill({
            "amount_due": "10.00",
            "service_period_start": None,
            "service_period_end": None,
            "meter_reading": "$123",
            "notes": "",
        })


@pytest.mark.parametrize("amount", ["12,34.56", "1,2345.67", ",123.45", "123.4,56"])
def test_amount_rejects_malformed_thousands_separators(amount):
    with pytest.raises(ValueError, match="amount_due: malformed thousands separators"):
        build_parsed_bill({
            "amount_due": amount,
            "service_period_start": None,
            "service_period_end": None,
            "meter_reading": None,
            "notes": "",
        })


def test_meter_reading_rejects_malformed_thousands_separators():
    with pytest.raises(ValueError, match="meter_reading: malformed thousands separators"):
        build_parsed_bill({
            "amount_due": "10.00",
            "service_period_start": None,
            "service_period_end": None,
            "meter_reading": "10,00",
            "notes": "",
        })


def test_amount_rounds_to_cents():
    r = build_parsed_bill({"amount_due": "99.135", "service_period_start": None,
                           "service_period_end": None, "meter_reading": None, "notes": ""})
    assert r.amount == Decimal("99.14")  # ROUND_HALF_UP


def test_half_cent_amount_rounds_up_to_one_cent():
    r = build_parsed_bill({"amount_due": "0.005", "service_period_start": None,
                           "service_period_end": None, "meter_reading": None, "notes": ""})
    assert r.amount == Decimal("0.01")  # ROUND_HALF_UP


@pytest.mark.parametrize("amount", ["0.001", "0.0049"])
def test_positive_sub_cent_amount_rounding_to_zero_rejected(amount):
    with pytest.raises(ValueError, match="must be positive after rounding to cents"):
        build_parsed_bill({"amount_due": amount, "service_period_start": None,
                           "service_period_end": None, "meter_reading": None, "notes": ""})


def test_missing_dates_and_meter_are_optional():
    r = build_parsed_bill({
        "amount_due": "50.00",
        "service_period_start": None,
        "service_period_end": None,
        "meter_reading": None,
        "notes": "no meter on this bill",
    })
    assert r.service_period_start is None
    assert r.service_period_end is None
    assert r.meter_reading is None
    assert r.service_days is None
    assert r.notes == "no meter on this bill"


def test_missing_amount_rejected():
    with pytest.raises(ValueError, match="missing an amount"):
        build_parsed_bill({"amount_due": None, "service_period_start": None,
                           "service_period_end": None, "meter_reading": None, "notes": ""})


@pytest.mark.parametrize("fields", [None, [], "not a mapping"])
def test_non_mapping_extraction_rejected(fields):
    with pytest.raises(ValueError, match="fields must be a mapping"):
        build_parsed_bill(fields)


def test_unexpected_extraction_fields_rejected():
    fields = {
        "amount_due": "50.00",
        "service_period_start": None,
        "service_period_end": None,
        "meter_reading": None,
        "notes": "",
        "account_number": "123456",
        "currency": "USD",
    }

    with pytest.raises(ValueError) as exc_info:
        build_parsed_bill(fields)

    assert str(exc_info.value) == (
        "Extracted bill has unexpected fields: 'account_number', 'currency'."
    )


def test_zero_and_negative_amount_rejected():
    for bad in ("0.00", "-5.00"):
        with pytest.raises(ValueError, match="must be positive"):
            build_parsed_bill({"amount_due": bad, "service_period_start": None,
                               "service_period_end": None, "meter_reading": None, "notes": ""})


def test_unparseable_amount_rejected():
    with pytest.raises(ValueError, match="could not parse"):
        build_parsed_bill({"amount_due": "pay online", "service_period_start": None,
                           "service_period_end": None, "meter_reading": None, "notes": ""})


def test_non_finite_amount_rejected():
    for bad in ("NaN", "Infinity", "-Infinity"):
        with pytest.raises(ValueError, match="finite number"):
            build_parsed_bill({"amount_due": bad, "service_period_start": None,
                               "service_period_end": None, "meter_reading": None, "notes": ""})


def test_amount_too_large_to_round_to_cents_rejected():
    with pytest.raises(ValueError, match="could not round"):
        build_parsed_bill({"amount_due": "1e100", "service_period_start": None,
                           "service_period_end": None, "meter_reading": None, "notes": ""})


def test_end_before_start_rejected():
    with pytest.raises(ValueError, match="before it starts"):
        build_parsed_bill({
            "amount_due": "10.00",
            "service_period_start": "2026-05-31",
            "service_period_end": "2026-05-01",
            "meter_reading": None,
            "notes": "",
        })


@pytest.mark.parametrize("bad_date", ["05/01/2026", "20260501", "2026-W18-5"])
def test_bad_date_format_rejected(bad_date):
    with pytest.raises(ValueError, match="not an ISO"):
        build_parsed_bill({
            "amount_due": "10.00",
            "service_period_start": bad_date,
            "service_period_end": None,
            "meter_reading": None,
            "notes": "",
        })


def test_negative_meter_reading_rejected():
    with pytest.raises(ValueError, match="cannot be negative"):
        build_parsed_bill({
            "amount_due": "10.00",
            "service_period_start": None,
            "service_period_end": None,
            "meter_reading": "-3",
            "notes": "",
        })


def test_non_finite_meter_reading_rejected():
    with pytest.raises(ValueError, match="meter_reading must be finite"):
        build_parsed_bill({
            "amount_due": "10.00",
            "service_period_start": None,
            "service_period_end": None,
            "meter_reading": "NaN",
            "notes": "",
        })


def test_parsed_bill_amount_flows_into_split_bill():
    """The parser's amount is exactly what the split engine consumes as `total`."""
    from splitter.engine import split_bill

    bill = build_parsed_bill({"amount_due": "200.00", "service_period_start": None,
                              "service_period_end": None, "meter_reading": None, "notes": ""})
    cfg = {"method": "equal", "units": [
        {"unit": "A", "tenant": "T1"}, {"unit": "B", "tenant": "T2"},
    ]}
    result = split_bill(bill.amount, cfg)
    assert sum(c.amount for c in result.charges) == Decimal("200.00")


def test_parse_bill_rejects_non_pdf_before_extraction(tmp_path, monkeypatch):
    bill_path = tmp_path / "bill.pdf"
    bill_path.write_text("This is not actually a PDF.")

    def fail_if_called(*args, **kwargs):
        pytest.fail("invalid files must not be sent for extraction")

    monkeypatch.setattr("parser.bill_parser.extract_bill_fields", fail_if_called)

    with pytest.raises(ValueError, match="not a PDF"):
        parse_bill(bill_path)


def test_parse_bill_rejects_non_file_before_read_or_extraction(tmp_path, monkeypatch):
    def fail_if_called(*args, **kwargs):
        pytest.fail("non-file paths must not be read or sent for extraction")

    monkeypatch.setattr("pathlib.Path.read_bytes", fail_if_called)
    monkeypatch.setattr("parser.bill_parser.extract_bill_fields", fail_if_called)

    with pytest.raises(ValueError, match="Bill path is not a file"):
        parse_bill(tmp_path)


def test_parse_bill_rejects_oversized_pdf_before_read_or_extraction(tmp_path, monkeypatch):
    bill_path = tmp_path / "bill.pdf"
    bill_path.write_bytes(b"%PDF-1.4\n")
    with bill_path.open("r+b") as pdf_file:
        pdf_file.truncate(_MAX_PDF_BYTES + 1)

    def fail_if_called(*args, **kwargs):
        pytest.fail("oversized files must not be read or sent for extraction")

    monkeypatch.setattr("pathlib.Path.read_bytes", fail_if_called)
    monkeypatch.setattr("parser.bill_parser.extract_bill_fields", fail_if_called)

    with pytest.raises(ValueError, match="Bill PDF is too large"):
        parse_bill(bill_path)
