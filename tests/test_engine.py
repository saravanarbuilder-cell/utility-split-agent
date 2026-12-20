from decimal import Decimal

import pytest

from splitter.engine import split_bill


def test_equal_split_reconciles_to_total():
    cfg = {"method": "equal", "units": [
        {"unit": "A", "tenant": "T1"},
        {"unit": "B", "tenant": "T2"},
        {"unit": "C", "tenant": "T3"},
    ]}
    r = split_bill("100.00", cfg)
    assert sum(c.amount for c in r.charges) == Decimal("100.00")
    # 100/3 = 33.33 each, one unit absorbs the extra penny
    amounts = sorted(str(c.amount) for c in r.charges)
    assert amounts == ["33.33", "33.33", "33.34"]


def test_rounding_remainder_goes_to_largest_weight_when_all_shares_round_to_zero():
    cfg = {"method": "fixed_share", "units": [
        {"unit": "A", "tenant": "T1", "share": 1},
        {"unit": "B", "tenant": "T2", "share": 2},
        {"unit": "C", "tenant": "T3", "share": 2},
    ]}

    result = split_bill("0.01", cfg)

    assert [charge.amount for charge in result.charges] == [
        Decimal("0.00"),
        Decimal("0.01"),
        Decimal("0.00"),
    ]
    assert result.remainder_applied_to == "B"


def test_fixed_percent_exact():
    cfg = {"method": "fixed_percent", "units": [
        {"unit": "A", "tenant": "T1", "percent": 40},
        {"unit": "B", "tenant": "T2", "percent": 35},
        {"unit": "C", "tenant": "T3", "percent": 25},
    ]}
    r = split_bill("200.00", cfg)
    by_unit = {c.unit: c.amount for c in r.charges}
    assert by_unit["A"] == Decimal("80.00")
    assert by_unit["B"] == Decimal("70.00")
    assert by_unit["C"] == Decimal("50.00")
    assert sum(r.charges[i].amount for i in range(3)) == Decimal("200.00")


def test_fixed_percent_rejects_bad_sum():
    cfg = {"method": "fixed_percent", "units": [
        {"unit": "A", "tenant": "T1", "percent": 40},
        {"unit": "B", "tenant": "T2", "percent": 40},
    ]}
    with pytest.raises(ValueError, match="sum to 100"):
        split_bill("100.00", cfg)


@pytest.mark.parametrize("total", ["0", "-10.00"])
def test_rejects_non_positive_total(total):
    cfg = {"method": "equal", "units": [{"unit": "A", "tenant": "T1"}]}

    with pytest.raises(ValueError, match="Bill total must be positive"):
        split_bill(total, cfg)


@pytest.mark.parametrize("total", ["not-money", "NaN", "Infinity"])
def test_rejects_invalid_total_values(total):
    cfg = {"method": "equal", "units": [{"unit": "A", "tenant": "T1"}]}

    with pytest.raises(ValueError, match="Bill total must be .*number"):
        split_bill(total, cfg)


def test_rejects_total_too_large_to_round_to_cents():
    cfg = {"method": "equal", "units": [{"unit": "A", "tenant": "T1"}]}

    with pytest.raises(ValueError, match="valid cents amount"):
        split_bill("1e100", cfg)


def test_weighted_method_rejects_missing_weight():
    cfg = {"method": "occupancy", "units": [
        {"unit": "A", "tenant": "T1", "occupants": 2},
        {"unit": "B", "tenant": "T2"},
    ]}

    with pytest.raises(ValueError, match="missing 'occupants'"):
        split_bill("100.00", cfg)


def test_rejects_non_mapping_unit_entries():
    cfg = {"method": "equal", "units": ["A"]}

    with pytest.raises(ValueError, match="Each config unit must be a mapping"):
        split_bill("100.00", cfg)


@pytest.mark.parametrize("config", [None, [], "method: equal"])
def test_rejects_config_that_is_not_a_mapping(config):
    with pytest.raises(ValueError, match="Config must be a mapping"):
        split_bill("100.00", config)


@pytest.mark.parametrize("units", ["A", {"unit": "A", "tenant": "T1"}])
def test_rejects_units_that_are_not_a_list(units):
    cfg = {"method": "equal", "units": units}

    with pytest.raises(ValueError, match="Config units must be a list"):
        split_bill("100.00", cfg)


def test_rejects_empty_string_units_as_not_a_list():
    cfg = {"method": "equal", "units": ""}

    with pytest.raises(ValueError, match="Config units must be a list"):
        split_bill("100.00", cfg)


def test_rejects_duplicate_unit_identifiers():
    cfg = {"method": "equal", "units": [
        {"unit": "A", "tenant": "T1"},
        {"unit": "A", "tenant": "T2"},
    ]}

    with pytest.raises(ValueError, match="Duplicate unit identifiers"):
        split_bill("100.00", cfg)


def test_rejects_duplicate_unit_identifiers_after_trimming():
    cfg = {"method": "equal", "units": [
        {"unit": "A", "tenant": "T1"},
        {"unit": " A ", "tenant": "T2"},
    ]}

    with pytest.raises(ValueError, match="Duplicate unit identifiers"):
        split_bill("100.00", cfg)


def test_strips_unit_and_tenant_labels_in_results():
    cfg = {"method": "equal", "units": [
        {"unit": " A ", "tenant": " Tenant One "},
    ]}

    result = split_bill("10.00", cfg)

    assert result.charges[0].unit == "A"
    assert result.charges[0].tenant == "Tenant One"


@pytest.mark.parametrize(
    ("unit", "message"),
    [
        ({"tenant": "T1"}, "non-empty unit"),
        ({"unit": "   ", "tenant": "T1"}, "non-empty unit"),
        ({"unit": "A"}, "non-empty tenant"),
        ({"unit": "A", "tenant": ""}, "non-empty tenant"),
    ],
)
def test_rejects_missing_unit_labels(unit, message):
    cfg = {"method": "equal", "units": [unit]}

    with pytest.raises(ValueError, match=message):
        split_bill("100.00", cfg)


@pytest.mark.parametrize("bad_weight", ["many", "NaN", "Infinity"])
def test_weighted_method_rejects_invalid_weight_values(bad_weight):
    cfg = {"method": "occupancy", "units": [
        {"unit": "A", "tenant": "T1", "occupants": bad_weight},
        {"unit": "B", "tenant": "T2", "occupants": 2},
    ]}

    with pytest.raises(ValueError, match="Unit 'A' has invalid occupants"):
        split_bill("100.00", cfg)


def test_weighted_method_rejects_zero_total_weight():
    cfg = {"method": "square_footage", "units": [
        {"unit": "A", "tenant": "T1", "sqft": 0},
        {"unit": "B", "tenant": "T2", "sqft": 0},
    ]}

    with pytest.raises(ValueError, match="Weights sum to zero"):
        split_bill("100.00", cfg)


def test_fixed_share_normalizes():
    cfg = {"method": "fixed_share", "units": [
        {"unit": "A", "tenant": "T1", "share": 2},
        {"unit": "B", "tenant": "T2", "share": 1},
        {"unit": "C", "tenant": "T3", "share": 1},
    ]}
    r = split_bill("100.00", cfg)
    by_unit = {c.unit: c.amount for c in r.charges}
    assert by_unit["A"] == Decimal("50.00")
    assert by_unit["B"] == Decimal("25.00")
    assert by_unit["C"] == Decimal("25.00")


def test_occupancy_weighting():
    cfg = {"method": "occupancy", "units": [
        {"unit": "A", "tenant": "T1", "occupants": 3},
        {"unit": "B", "tenant": "T2", "occupants": 1},
    ]}
    r = split_bill("120.00", cfg)
    by_unit = {c.unit: c.amount for c in r.charges}
    assert by_unit["A"] == Decimal("90.00")
    assert by_unit["B"] == Decimal("30.00")


def test_square_footage_weighting_reconciles():
    cfg = {"method": "square_footage", "units": [
        {"unit": "A", "tenant": "T1", "sqft": 900},
        {"unit": "B", "tenant": "T2", "sqft": 600},
        {"unit": "C", "tenant": "T3", "sqft": 500},
    ]}
    r = split_bill("87.53", cfg)
    assert sum(c.amount for c in r.charges) == Decimal("87.53")


def test_unknown_method_rejected():
    with pytest.raises(ValueError, match="Unknown method"):
        split_bill("10.00", {"method": "vibes", "units": [{"unit": "A"}]})


def test_rejects_unsupported_top_level_config_keys():
    cfg = {
        "method": "equal",
        "units": [{"unit": "A", "tenant": "T1"}],
        "currency": "USD",
        "rounding": "up",
    }

    with pytest.raises(ValueError) as exc_info:
        split_bill("10.00", cfg)

    assert str(exc_info.value) == (
        "Unsupported top-level config keys: 'currency', 'rounding'. "
        "Supported keys: 'method', 'units'."
    )


def test_rejects_unsupported_per_unit_keys():
    cfg = {"method": "equal", "units": [
        {"unit": "A", "tenant": "T1", "notes": "corner unit"},
    ]}

    with pytest.raises(ValueError) as exc_info:
        split_bill("10.00", cfg)

    assert str(exc_info.value) == (
        "Unit 'A' has unsupported keys for method 'equal': 'notes'. "
        "Supported keys: 'tenant', 'unit'."
    )


@pytest.mark.parametrize(
    ("method", "wrong_field", "right_field"),
    [
        ("equal", "percent", None),
        ("fixed_percent", "share", "percent"),
        ("fixed_share", "occupants", "share"),
        ("occupancy", "sqft", "occupants"),
        ("square_footage", "percent", "sqft"),
    ],
)
def test_rejects_weight_fields_for_other_methods(method, wrong_field, right_field):
    unit = {"unit": "A", "tenant": "T1", wrong_field: 100}
    if right_field is not None:
        unit[right_field] = 100
    cfg = {"method": method, "units": [unit]}

    with pytest.raises(ValueError, match=rf"unsupported keys.*{wrong_field}"):
        split_bill("10.00", cfg)
