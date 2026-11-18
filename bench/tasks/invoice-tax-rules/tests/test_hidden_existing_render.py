from invoicer import Invoice, LineItem, render_text


def test_hidden_render_text():
    inv = Invoice("INV-1001", "DE", [
        LineItem("Widget", 2, 1250),
        LineItem("Field guide", 1, 2400, category="books"),
    ])
    assert render_text(inv) == (
        "Invoice INV-1001\n"
        "Region: DE\n"
        "\n"
        "Description             Qty    Unit price      Amount\n"
        "Widget                    2         12.50       25.00\n"
        "Field guide               1         24.00       24.00\n"
        "\n"
        "                                 Subtotal       49.00\n"
        "                                    Total       49.00\n"
    )


def test_hidden_render_truncates_long_descriptions():
    inv = Invoice("INV-2", "DE", [LineItem("A very long description indeed", 1, 100)])
    assert "A very long descriptio    1" in render_text(inv)


def test_hidden_render_empty_invoice():
    out = render_text(Invoice("INV-3", "DE"))
    assert out.endswith("Subtotal        0.00\n" + " " * 36 + "Total        0.00\n")
