from ledgerlite import Money
from ledgerlite.importers import import_bank_csv

CSV = """date,description,amount
2024-03-10,  github   inc  sub ,-21.00
2024-03-11,Stripe payout,"1,480.25"
2024-03-12,Mystery charge,-3.99
2024-03-12,Bad row,twelve
"""

RULES = {"github": "expenses:software", "stripe": "assets:receivable"}


def test_import_from_string(ledger):
    result = import_bank_csv(ledger, CSV, "assets:bank", rules=RULES)
    assert result.imported == 3
    assert result.to_suspense == 1
    assert [line for line, _ in result.skipped] == [5]
    assert ledger.balance("expenses:software") == Money(2100)
    assert ledger.balance("equity:suspense") == Money(399)
    assert ledger.balance("assets:bank") == Money(25000 - 2100 + 148025 - 399)


def test_descriptions_are_normalised(ledger):
    import_bank_csv(ledger, CSV, "assets:bank", rules=RULES)
    descriptions = [t.description for t in ledger.transactions()][-3:]
    assert descriptions == ["GITHUB INC SUB", "STRIPE PAYOUT", "MYSTERY CHARGE"]


def test_import_from_file(ledger, tmp_path):
    path = tmp_path / "march.csv"
    path.write_text(CSV, encoding="utf-8")
    result = import_bank_csv(ledger, path, "assets:bank")
    assert result.imported == 3
    assert result.to_suspense == 3
