from datetime import date
from decimal import Decimal

from reports import Customer, Order, OrderLine, export_customers, render_customers, render_order_lines


def customers():
    return [
        Customer(1, "Ada Lovelace", "ada@example.com", "GB", 3, Decimal("1234.5"), date(2024, 3, 1)),
        Customer(2, "Grace Hopper", "grace@example.com", "US", 0, Decimal("0"), None, "new"),
    ]


def orders():
    return [
        Order(
            "A-100",
            "Ada Lovelace",
            date(2024, 3, 1),
            [
                OrderLine("SKU-1", "Notebook", Decimal("3"), Decimal("4.5")),
                OrderLine("SKU-2", "Ink", Decimal("2.5"), Decimal("1.99")),
            ],
        )
    ]


def test_hidden_customer_rows():
    lines = render_customers(customers()).splitlines()
    assert lines == [
        "customer_id,name,email,country,orders,total,last_order,notes",
        "1,Ada Lovelace,ada@example.com,GB,3,1234.50,2024-03-01,",
        "2,Grace Hopper,grace@example.com,US,0,0.00,,new",
    ]


def test_hidden_empty_customer_report_has_header():
    lines = render_customers([]).splitlines()
    assert lines == ["customer_id,name,email,country,orders,total,last_order,notes"]


def test_hidden_order_line_rows():
    lines = render_order_lines(orders()).splitlines()
    assert lines == [
        "order_id,placed,customer,sku,description,quantity,unit_price,line_total",
        "A-100,2024-03-01,Ada Lovelace,SKU-1,Notebook,3,4.50,13.50",
        "A-100,2024-03-01,Ada Lovelace,SKU-2,Ink,2.5,1.99,4.98",
    ]


def test_hidden_export_writes_file(tmp_path):
    path = tmp_path / "customers.csv"
    export_customers(customers(), path)
    assert path.read_text(encoding="utf-8").splitlines()[1].startswith("1,Ada Lovelace,")
