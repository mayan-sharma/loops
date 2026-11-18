"""Invoice numbers: ``INV-<YYYY>-<MM>-<NNN>``, NNN counting the month's invoices from 001
in customer order."""


def invoice_number(year, month, sequence):
    return f"INV-{year:04d}-{month:02d}-{sequence:03d}"
