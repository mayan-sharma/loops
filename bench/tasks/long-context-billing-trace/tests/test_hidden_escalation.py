"""The two escalated invoices and the other sample-data invoices they imply."""

import io
import shutil
from pathlib import Path

import pytest

from billkit.cli.main import main
from billkit.context import AppContext
from billkit.services import InvoiceService

SAMPLE = Path(__file__).resolve().parent / "sample_data"

HARTMANN = (
    "INVOICE INV-2024-02-001\n"
    "Nimbus Cloud Services GmbH\n"
    "Bill to: Hartmann Logistik GmbH (c-hartmann)\n"
    "Period: 2024-02-01 to 2024-02-29\n"
    "Currency: EUR\n"
    "\n"
    "Description                                                       Amount\n"
    "------------------------------------------------------------------------\n"
    "Business plan, 4 seats (2024-02-01 to 2024-02-29)                 396.00\n"
    "API calls over plan: 3,000 (3 x 1,000)                              0.90\n"
    "Discount: coupon WELCOME20 (20%)                                  -79.20\n"
    "Discount: loyalty gold (10%)                                      -31.77\n"
    "------------------------------------------------------------------------\n"
    "Subtotal                                                          396.90\n"
    "Discounts                                                        -110.97\n"
    "Tax DE 19%                                                         54.33\n"
    "Total                                                             340.26\n"
)

BRIGHTSIDE = (
    "INVOICE INV-2024-02-002\n"
    "Nimbus Cloud Services GmbH\n"
    "Bill to: Brightside Studio (c-brightside)\n"
    "Period: 2024-02-01 to 2024-02-29\n"
    "Currency: EUR\n"
    "\n"
    "Description                                                       Amount\n"
    "------------------------------------------------------------------------\n"
    "Pro plan, 3 seats (2024-02-01 to 2024-02-14)                       70.97\n"
    "Business plan, 3 seats (2024-02-15 to 2024-02-29)                 153.62\n"
    "------------------------------------------------------------------------\n"
    "Subtotal                                                          224.59\n"
    "Discounts                                                           0.00\n"
    "Tax US 0%                                                           0.00\n"
    "Total                                                             224.59\n"
)


@pytest.fixture
def data_dir(tmp_path):
    target = tmp_path / "data"
    shutil.copytree(SAMPLE, target)
    return target


@pytest.fixture
def cli(data_dir):
    def run(*args):
        out, err = io.StringIO(), io.StringIO()
        code = main(["--data-dir", str(data_dir), *args], out=out, err=err)
        assert code == 0, err.getvalue()
        return out.getvalue()

    return run


def build(data_dir, customer, month):
    return InvoiceService(AppContext.for_data_dir(data_dir)).build(customer, month)


def test_hidden_hartmann_invoice(cli):
    assert cli("invoice", "c-hartmann", "--month", "2024-02") == HARTMANN


def test_hidden_brightside_invoice(cli):
    assert cli("invoice", "c-brightside", "--month", "2024-02") == BRIGHTSIDE


def test_hidden_hartmann_via_api(data_dir):
    inv = build(data_dir, "c-hartmann", "2024-02")
    assert [(d.key, d.amount_cents) for d in inv.discounts] == [("coupon", 7920), ("loyalty", 3177)]
    assert (inv.subtotal_cents, inv.discount_cents, inv.tax_cents, inv.total_cents) == (39690, 11097, 5433, 34026)


def test_hidden_brightside_via_api(data_dir):
    inv = build(data_dir, "c-brightside", "2024-02")
    assert [line.amount_cents for line in inv.lines] == [7097, 15362]
    assert inv.total_cents == 22459


def test_hidden_html_invoice(cli):
    html = cli("invoice", "c-hartmann", "--month", "2024-02", "--format", "html")
    assert '<tr class="discount"><td>Discount: loyalty gold (10%)</td><td class="amount">-31.77</td></tr>' in html
    assert '<tr class="total"><td>Total</td><td class="amount">340.26</td></tr>' in html


def test_hidden_february_summary(cli):
    assert cli("summary", "--month", "2024-02").splitlines() == [
        "Invoices for 2024-02 (EUR)",
        "",
        "Invoice          Customer                Subtotal  Discounts    Tax     Total",
        "---------------  ----------------------  --------  ---------  -----  --------",
        "INV-2024-02-001  Hartmann Logistik GmbH    396.90    -110.97  54.33    340.26",
        "INV-2024-02-002  Brightside Studio         224.59       0.00   0.00    224.59",
        "INV-2024-02-003  Oakridge Dental           175.09     -10.75  32.87    197.21",
        "INV-2024-02-004  Lumen Labs B.V.            34.59       0.00   7.26     41.85",
        "INV-2024-02-005  Vogel Brothers AG       1,188.00    -178.20  81.79  1,091.59",
        "INV-2024-02-006  Open Fields Foundation     95.00     -47.50   0.00     47.50",
        "INV-2024-02-007  Quill & Ink Publishing     98.00      -4.90  18.62    111.72",
        "",
        "7 invoices, total 2,054.72",
    ]


def test_hidden_january_summary(cli):
    lines = cli("summary", "--month", "2024-01").splitlines()
    assert lines[4] == "INV-2024-01-001  Hartmann Logistik GmbH    396.00    -110.88   54.17    339.29"
    assert lines[-1] == "6 invoices, total 2,282.84"


def test_hidden_february_export(cli):
    assert cli("export", "--month", "2024-02").splitlines() == [
        "number,customer,country,subtotal,discounts,written_off,tax,total",
        "INV-2024-02-001,c-hartmann,DE,396.90,110.97,0.00,54.33,340.26",
        "INV-2024-02-002,c-brightside,US,224.59,0.00,0.00,0.00,224.59",
        "INV-2024-02-003,c-oakridge,GB,175.09,10.75,0.00,32.87,197.21",
        "INV-2024-02-004,c-lumen,NL,34.59,0.00,0.00,7.26,41.85",
        "INV-2024-02-005,c-vogel,CH,1188.00,178.20,0.00,81.79,1091.59",
        "INV-2024-02-006,c-openfields,FR,95.00,47.50,0.00,0.00,47.50",
        "INV-2024-02-007,c-quill,GB,98.00,4.90,0.00,18.62,111.72",
    ]


def test_hidden_oakridge_start_with_coupon_and_tier(data_dir):
    # Starts 2024-02-12 (18 of 29 days), FLAT10, silver, plus an onboarding fee.
    inv = build(data_dir, "c-oakridge", "2024-02")
    assert [(l.kind, l.amount_cents) for l in inv.lines] == [("subscription", 2359), ("usage", 150),
                                                             ("one_off", 15000)]
    assert [(d.key, d.description, d.amount_cents) for d in inv.discounts] == [
        ("coupon", "coupon FLAT10 (10.00 off)", 1000), ("loyalty", "loyalty silver (5%)", 75)]
    assert inv.total_cents == 19721


def test_hidden_lumen_cancellation(data_dir):
    # Ends 2024-02-20: 20 of 29 days.
    inv = build(data_dir, "c-lumen", "2024-02")
    assert inv.lines[0].description == "Pro plan, 1 seat (2024-02-01 to 2024-02-20)"
    assert inv.lines[0].amount_cents == 3379
    assert inv.total_cents == 4185


def test_hidden_statement_and_balance(cli):
    out = cli("statement", "c-oakridge", "--from", "2024-01", "--to", "2024-04")
    assert out.splitlines()[2] == "2024-02  INV-2024-02-003  197.21"
    assert out.splitlines()[-1] == "Total 261.05"
    out = cli("balance", "c-hartmann", "--through", "2024-02")
    assert out.splitlines()[-3] == "INV-2024-02-001  2024-03-01  2024-03-31  340.26  340.26"
    assert out.splitlines()[-1] == "Balance 3,770.86"


def test_hidden_overdue_uses_corrected_totals(cli):
    out = cli("overdue", "--as-of", "2024-03-10").splitlines()
    assert "c-hartmann    INV-2024-01-001    339.29     8  reminder" in out
    assert "c-brightside  INV-2024-01-002    147.00     8  reminder" in out
