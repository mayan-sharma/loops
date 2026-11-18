**Escalation SUP-4471 (Customer Support → Billing Engineering), repo `billkit` in `/app`**

Two customers disputed their February 2024 invoices and Finance confirmed both are too
low. Finance suspects more invoices are affected, so please find and fix the causes in
the code, not in the data. Both customers are in the sample data in `/app/data` (don't
edit the data files).

### 1. Hartmann Logistik GmbH (`c-hartmann`), INV-2024-02-001: EUR 302.56, should be EUR 340.26

Business plan, 4 seats, the whole month; 3,000 API calls over the allowance; coupon
`WELCOME20` (20% off); loyalty tier gold. The invoice shows `Discount: loyalty gold (10%)
-63.45`. Per the billing policy the loyalty discount is 10% of the recurring charges after
the coupon, once: 10% of (396.00 + 0.90 − 79.20) = 31.77. The correct invoice
(`python -m billkit invoice c-hartmann --month 2024-02`):

```
INVOICE INV-2024-02-001
Nimbus Cloud Services GmbH
Bill to: Hartmann Logistik GmbH (c-hartmann)
Period: 2024-02-01 to 2024-02-29
Currency: EUR

Description                                                       Amount
------------------------------------------------------------------------
Business plan, 4 seats (2024-02-01 to 2024-02-29)                 396.00
API calls over plan: 3,000 (3 x 1,000)                              0.90
Discount: coupon WELCOME20 (20%)                                  -79.20
Discount: loyalty gold (10%)                                      -31.77
------------------------------------------------------------------------
Subtotal                                                          396.90
Discounts                                                        -110.97
Tax DE 19%                                                         54.33
Total                                                             340.26
```

### 2. Brightside Studio (`c-brightside`), INV-2024-02-002: EUR 217.10, should be EUR 224.59

3 seats, upgraded from Pro to Business on 2024-02-15. We charged 68.60 + 148.50. February
2024 has 29 days, so it should be Pro for 14 days, 147.00 × 14/29 = 70.97, and Business
for 15 days, 297.00 × 15/29 = 153.62:

```
INVOICE INV-2024-02-002
Nimbus Cloud Services GmbH
Bill to: Brightside Studio (c-brightside)
Period: 2024-02-01 to 2024-02-29
Currency: EUR

Description                                                       Amount
------------------------------------------------------------------------
Pro plan, 3 seats (2024-02-01 to 2024-02-14)                       70.97
Business plan, 3 seats (2024-02-15 to 2024-02-29)                 153.62
------------------------------------------------------------------------
Subtotal                                                          224.59
Discounts                                                           0.00
Tax US 0%                                                           0.00
Total                                                             224.59
```

### Billing policy (what the code must implement)

- **Partial months.** When a subscription starts, ends, or changes plan or seats during
  the billing month, each service segment (a run of days with the same plan and seats) is
  charged monthly fee (plan price × seats) × days in the segment / **days in that
  calendar month** (28, 29, 30 or 31), rounded to the nearest cent (halves up), segment
  by segment. A segment covering the whole month is charged the full monthly fee. This
  applies in every month and to every kind of partial segment.
- **Discounts.** The coupon applies first, to the subscription fees only. Then a customer
  with a loyalty tier (silver 5%, gold 10%, platinum 15%) gets that percentage of
  subscription fees plus API usage, minus the coupon discount, rounded to the cent and
  applied **exactly once**, whether or not there is a coupon. It appears as the single
  line `Discount: loyalty <tier> (<rate>%)` after the coupon line. One-off charges are
  never discounted.
- Everything else is right today and must not change: which segments exist, usage
  billing, one-off charges, tax, the small-balance write-off, invoice numbers, the invoice
  layout, MRR (full monthly fees), statements, balances and the 30-day payment terms.

The fix has to show up everywhere invoices are used: `invoice` (text and HTML),
`summary`, `export`, `statement`, `balance`, `overdue`, and the library API
`billkit.services.InvoiceService(billkit.context.AppContext.for_data_dir(path)).build(customer_id, "YYYY-MM")`.
Keep the existing tests in `/app/tests` passing.
