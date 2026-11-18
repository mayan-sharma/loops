# invoicer

Builds and renders customer invoices for the billing service. All money is an `int` number
of **cents**; `invoicer.money` converts to and from text (`parse_amount`, `format_cents`).

```python
from invoicer import Invoice, LineItem, render_text

inv = Invoice("INV-1001", "DE", [
    LineItem("Widget", 2, 1250),
    LineItem("Field guide", 1, 2400, category="books"),
])
print(render_text(inv))
```

```
Invoice INV-1001
Region: DE

Description             Qty    Unit price      Amount
Widget                    2         12.50       25.00
Field guide               1         24.00       24.00

                                 Subtotal       49.00
                                    Total       49.00
```

- `LineItem(description, quantity, unit_price, category="general")`: `net` is
  `quantity * unit_price`. Discounts are lines with a negative `unit_price`.
- `Invoice(number, region, lines)`: `region` is the tax region code (`"DE"`, `"US-OR"`, ...).
- `invoice_from_dict(data)` builds an invoice from the billing service's JSON.

Tax is not applied yet; `config/tax_rules.example.json` is the rules file finance maintains.

Run the tests with `python -m pytest tests`.
