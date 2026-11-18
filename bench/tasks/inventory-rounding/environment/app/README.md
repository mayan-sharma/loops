# inventory

Small inventory and invoicing helpers used by the shop's back office scripts.

```python
from inventory import Invoice, Product, render_invoice

widget = Product("W-100", "Widget", "19.99")
inv = Invoice("INV-0042", "Acme Ltd", tax_rate_pct="8.25")
inv.add(widget, 3, discount_pct="10")
print(render_invoice(inv))
```

- `inventory/models.py`: `Product`, `LineItem`, `Invoice`. Amounts are stored as `Decimal`.
- `inventory/pricing.py`: line totals, subtotal, tax and invoice total.
- `inventory/report.py`: plain-text invoice and a CSV export of the lines.

Run the tests with `python -m pytest tests`.
