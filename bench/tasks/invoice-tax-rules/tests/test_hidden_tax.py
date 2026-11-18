import dataclasses
import json
from decimal import Decimal

import pytest

from invoicer import Invoice, LineItem, render_text

RULES = {
    "regions": {
        "DE": {"rate": "19", "reduced_rate": "7", "reduced": ["books", "food"],
               "exempt": ["medical"]},
        "FR": {"rate": "20", "reduced_rate": "5.5", "reduced": ["books", "food"]},
        "IE": {"rate": "23", "reduced_rate": "13.5", "reduced": ["fuel"],
               "exempt": ["books", "food"]},
        "US-OR": {"rate": "0"},
    }
}


def rules(data=RULES):
    from invoicer.tax import TaxRules

    return TaxRules.from_dict(data)


def compute(invoice, data=RULES):
    from invoicer.tax import compute_tax

    return compute_tax(invoice, rules(data))


def band(rate, net, tax):
    from invoicer.tax import TaxBand

    return TaxBand(Decimal(rate), net, tax)


def rule_error():
    from invoicer.tax import TaxRuleError

    return TaxRuleError


ISSUE_INVOICE = Invoice("INV-1002", "DE", [
    LineItem("Widget", 3, 1999),
    LineItem("Field guide", 1, 2450, category="books"),
    LineItem("Bandages", 2, 395, category="medical"),
    LineItem("Loyalty discount", 1, -500),
])


def test_hidden_error_is_value_error():
    assert issubclass(rule_error(), ValueError)


def test_hidden_dataclass_fields():
    from invoicer.tax import TaxBand, TaxSummary

    assert [f.name for f in dataclasses.fields(TaxSummary)] == ["lines", "bands", "total_tax"]
    assert [f.name for f in dataclasses.fields(TaxBand)] == ["rate", "net", "tax"]


def test_hidden_load_rules_from_file(tmp_path):
    from invoicer.tax import load_rules

    path = tmp_path / "rules.json"
    path.write_text(json.dumps(RULES), encoding="utf-8")
    for arg in (path, str(path)):
        loaded = load_rules(arg)
        assert loaded.rate_for("FR", "books") == Decimal("5.5")


def test_hidden_load_example_config():
    from pathlib import Path

    from invoicer.tax import load_rules

    loaded = load_rules(Path.cwd() / "config" / "tax_rules.example.json")
    assert loaded.rate_for("IE", "fuel") == Decimal("13.5")


def test_hidden_load_rules_invalid_json(tmp_path):
    from invoicer.tax import load_rules

    path = tmp_path / "rules.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(rule_error()):
        load_rules(path)


@pytest.mark.parametrize("region, category, rate", [
    ("DE", "general", "19"), ("DE", "books", "7"), ("DE", "food", "7"), ("DE", "medical", "0"),
    ("DE", "Books", "19"), ("FR", "food", "5.5"), ("FR", "medical", "20"),
    ("IE", "books", "0"), ("IE", "fuel", "13.5"), ("US-OR", "general", "0"),
])
def test_hidden_rate_for(region, category, rate):
    result = rules().rate_for(region, category)
    assert isinstance(result, Decimal)
    assert result == Decimal(rate)


def test_hidden_unknown_region():
    with pytest.raises(rule_error(), match="NL"):
        rules().rate_for("NL", "general")
    with pytest.raises(rule_error(), match="NL"):
        compute(Invoice("X", "NL", [LineItem("a", 1, 100)]))
    with pytest.raises(rule_error(), match="NL"):
        compute(Invoice("X", "NL", []))


@pytest.mark.parametrize("region_rules", [
    {"rate": 19},
    {"rate": 19.0},
    {"rate": "-5"},
    {"rate": "19%"},
    {"rate": ""},
    {"rate": "abc"},
    {},
    {"rate": "19", "reduced": ["books"]},
    {"rate": "19", "reduced_rate": 7, "reduced": ["books"]},
    {"rate": "19", "reduced_rate": "7", "reduced": ["books"], "exempt": ["books"]},
    {"rate": "19", "exempt": "medical"},
])
def test_hidden_invalid_region_rules(region_rules):
    with pytest.raises(rule_error(), match="XY"):
        rules({"regions": {"XY": region_rules}})


@pytest.mark.parametrize("data", [{}, {"regions": []}, [], {"DE": {"rate": "19"}}])
def test_hidden_invalid_top_level(data):
    with pytest.raises(rule_error()):
        rules(data)


def test_hidden_optional_keys():
    r = rules({"regions": {"XY": {"rate": "8.25", "reduced_rate": "2"}}})
    assert r.rate_for("XY", "books") == Decimal("8.25")
    r = rules({"regions": {"XY": {"rate": "10", "exempt": ["kids"]}}})
    assert r.rate_for("XY", "kids") == 0


def test_hidden_issue_example_summary():
    s = compute(ISSUE_INVOICE)
    assert s.lines == [1139, 172, 0, -95]
    assert s.bands == [band("19", 5497, 1044), band("7", 2450, 172), band("0", 790, 0)]
    assert s.total_tax == 1216


def test_hidden_per_line_rounding_not_per_band():
    inv = Invoice("X", "DE", [LineItem("a", 1, 250), LineItem("b", 1, 250), LineItem("c", 1, 250)])
    s = compute(inv)
    assert s.lines == [48, 48, 48]
    assert s.bands == [band("19", 750, 144)]
    assert s.total_tax == 144


def test_hidden_quantity_applies_before_rounding():
    s = compute(Invoice("X", "DE", [LineItem("a", 3, 250)]))
    assert s.lines == [143]


@pytest.mark.parametrize("net, rate, tax", [
    (300, "5.5", 17),      # 16.5 rounds up, not to even
    (50, "5", 3),          # 2.5
    (-250, "19", -48),     # -47.5 rounds away from zero
    (-300, "5.5", -17),
    (101, "19", 19),       # 19.19
    (149, "13.5", 20),     # 20.115
    (1, "0.5", 0),         # 0.005
    (100, "0.5", 1),       # 0.5
    (0, "19", 0),
])
def test_hidden_rounding(net, rate, tax):
    data = {"regions": {"XY": {"rate": rate}}}
    s = compute(Invoice("X", "XY", [LineItem("a", 1, net)]), data)
    assert s.lines == [tax]


def test_hidden_rate_precision_is_exact():
    # 0.7% of 500 cents is exactly 3.5 -> 4; with floats 500 * (0.7 / 100) is 3.4999999999999996
    s = compute(Invoice("X", "XY", [LineItem("a", 1, 500), LineItem("b", 1, 1500),
                                    LineItem("c", 1, -2500)]),
                {"regions": {"XY": {"rate": "0.7"}}})
    assert s.lines == [4, 11, -18]
    s = compute(Invoice("X", "XY", [LineItem("a", 1, 50), LineItem("b", 1, 1950)]),
                {"regions": {"XY": {"rate": "7.7"}}})
    assert s.lines == [4, 150]


def test_hidden_band_order_highest_rate_first():
    inv = Invoice("X", "FR", [
        LineItem("Cookbook", 1, 1800, "books"),
        LineItem("Widget", 1, 1000),
        LineItem("Bread", 2, 300, "food"),
    ])
    s = compute(inv)
    assert s.bands == [band("20", 1000, 200), band("5.5", 2400, 132)]
    assert s.lines == [99, 200, 33]


def test_hidden_equal_rates_share_a_band():
    data = {"regions": {"XY": {"rate": "7", "reduced_rate": "7.0", "reduced": ["books"]}}}
    s = compute(Invoice("X", "XY", [LineItem("a", 1, 1000), LineItem("b", 1, 2000, "books")]),
                data)
    assert len(s.bands) == 1
    assert s.bands[0].rate == Decimal(7)
    assert (s.bands[0].net, s.bands[0].tax) == (3000, 210)


def test_hidden_no_lines():
    s = compute(Invoice("X", "DE", []))
    assert s.lines == [] and s.bands == [] and s.total_tax == 0


@pytest.mark.parametrize("rate, text", [
    ("19", "19%"), ("5.5", "5.5%"), ("0", "0%"), ("10", "10%"), ("10.00", "10%"),
    ("13.50", "13.5%"), ("100", "100%"), ("0.25", "0.25%"),
])
def test_hidden_format_rate(rate, text):
    from invoicer.tax import format_rate

    assert format_rate(Decimal(rate)) == text


def test_hidden_render_issue_example():
    assert render_text(ISSUE_INVOICE, rules()) == (
        "Invoice INV-1002\n"
        "Region: DE\n"
        "\n"
        "Description             Qty    Unit price      Amount\n"
        "Widget                    3         19.99       59.97\n"
        "Field guide               1         24.50       24.50\n"
        "Bandages                  2          3.95        7.90\n"
        "Loyalty discount          1         -5.00       -5.00\n"
        "\n"
        "                                 Subtotal       87.37\n"
        "                         Tax 19% on 54.97       10.44\n"
        "                          Tax 7% on 24.50        1.72\n"
        "                           Tax 0% on 7.90        0.00\n"
        "                                    Total       99.53\n"
    )


def test_hidden_render_fractional_rate_and_thousands():
    inv = Invoice("INV-7", "FR", [LineItem("Encyclopedia", 40, 3125, "books")])
    out = render_text(inv, rules())
    assert out.endswith(
        "                                 Subtotal    1,250.00\n"
        "                     Tax 5.5% on 1,250.00       68.75\n"
        "                                    Total    1,318.75\n"
    )


def test_hidden_render_without_rules_unchanged():
    out = render_text(ISSUE_INVOICE)
    assert "Tax" not in out
    assert out.endswith("Subtotal       87.37\n" + " " * 36 + "Total       87.37\n")
