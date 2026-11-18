# reports

Nightly CSV exports the finance team imports into their ledger.

```python
from reports import Customer, export_customers

export_customers(customers, "out/customers.csv")
export_order_lines(orders, "out/order_lines.csv")
```

- `customers.csv`: `customer_id,name,email,country,orders,total,last_order,notes`
- `order_lines.csv`: `order_id,placed,customer,sku,description,quantity,unit_price,line_total`

Money is written as plain numbers with two decimals (`1234.50`), quantities without
trailing zeros (`3`, `2.5`), dates as ISO 8601 (`2024-03-01`), and missing values as empty
fields. See `reports/formatting.py`.

Run the tests with `python -m pytest tests`.
