# customer importer

Nightly job that merges the customer exports of the branch systems into one file for
the CRM sync.

```
python -m importer incoming out/customers.json
python -m pytest
```

Every `*.csv` file in the drop zone has the header
`customer_id,name,email,city,country` (header names are matched case-insensitively,
surrounding spaces ignored). Rows with an empty `customer_id` are skipped.
