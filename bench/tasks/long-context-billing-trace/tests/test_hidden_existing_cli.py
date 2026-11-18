"""Copied from tests/test_cli.py in the repository."""

def setup(billing):
    billing.customer("c-north", "NL", name="North Wind B.V.").subscription("s1", "c-north", "pro", seats=2)
    billing.customer("c-gold", "DE", "gold", name="Goldmann KG").subscription("s2", "c-gold", "starter", seats=3)
    return billing


def test_hidden_invoice_text(billing):
    code, out, err = setup(billing).cli("invoice", "c-north", "--month", "2024-03")
    assert code == 0, err
    assert out == (
        "INVOICE INV-2024-03-001\n"
        "Nimbus Cloud Services GmbH\n"
        "Bill to: North Wind B.V. (c-north)\n"
        "Period: 2024-03-01 to 2024-03-31\n"
        "Currency: EUR\n"
        "\n"
        "Description                                                       Amount\n"
        "------------------------------------------------------------------------\n"
        "Pro plan, 2 seats (2024-03-01 to 2024-03-31)                       98.00\n"
        "------------------------------------------------------------------------\n"
        "Subtotal                                                           98.00\n"
        "Discounts                                                           0.00\n"
        "Tax NL 21%                                                         20.58\n"
        "Total                                                             118.58\n"
    )


def test_hidden_summary(billing):
    code, out, _ = setup(billing).cli("summary", "--month", "2024-03")
    assert code == 0
    assert out.splitlines() == [
        "Invoices for 2024-03 (EUR)",
        "",
        "Invoice          Customer         Subtotal  Discounts    Tax   Total",
        "---------------  ---------------  --------  ---------  -----  ------",
        "INV-2024-03-001  North Wind B.V.     98.00       0.00  20.58  118.58",
        "INV-2024-03-002  Goldmann KG         57.00      -5.70   9.75   61.05",
        "",
        "2 invoices, total 179.63",
    ]


def test_hidden_export(billing):
    code, out, _ = setup(billing).cli("export", "--month", "2024-03")
    assert code == 0
    assert out.splitlines() == [
        "number,customer,country,subtotal,discounts,written_off,tax,total",
        "INV-2024-03-001,c-north,NL,98.00,0.00,0.00,20.58,118.58",
        "INV-2024-03-002,c-gold,DE,57.00,5.70,0.00,9.75,61.05",
    ]


def test_hidden_errors(billing):
    setup(billing)
    assert billing.cli("invoice", "c-nobody", "--month", "2024-03") == (1, "", "error: no customer 'c-nobody'\n")
    assert billing.cli("invoice", "c-north", "--month", "2024-3")[2] == \
        "error: invalid month '2024-3' (expected YYYY-MM)\n"
    assert billing.cli("invoice", "c-north", "--month", "2020-01")[2] == \
        "error: nothing to bill for c-north in 2020-01\n"


def test_hidden_mrr_and_statement_and_check(billing):
    setup(billing)
    code, out, _ = billing.cli("mrr", "--month", "2024-03")
    assert code == 0 and out.splitlines()[-1] == "MRR 155.00"
    code, out, _ = billing.cli("statement", "c-gold", "--from", "2024-01", "--to", "2024-03")
    assert code == 0 and out.splitlines()[-1] == "Total 183.15"
    assert billing.cli("check") == (0, "ok\n", "")
