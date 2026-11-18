# billkit

Monthly invoicing for our subscription customers: per-seat plans, metered API usage over
the plan allowance, one-off charges, coupons, loyalty tiers and VAT. Invoices are built
from the JSON files in `data/` (or `--data-dir DIR` / `$BILLKIT_DATA_DIR`).

```
python -m billkit invoice c-hartmann --month 2024-02 [--format text|html]
python -m billkit summary --month 2024-02
python -m billkit export --month 2024-02 [--out FILE]
python -m billkit mrr --month 2024-02
python -m billkit statement c-vogel --from 2024-01 --to 2024-03
python -m billkit balance c-vogel --through 2024-02
python -m billkit overdue --as-of 2024-03-10
python -m billkit customers
python -m billkit check
```

Layout: `models/` (records), `repositories/` (JSON access), `billing/` (charge lines:
segments, proration, usage, one-off), `pricing/` (coupon and loyalty pipeline),
`invoicing/` (builder, adjustments, tax, rendering), `services/` (invoices, reports,
balances), `cli/`.

Library entry point: `InvoiceService(AppContext.for_data_dir(path)).build(customer_id, "YYYY-MM")`.

Tests: `python -m pytest`.
