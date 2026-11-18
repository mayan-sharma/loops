import csv
import io
from datetime import date
from decimal import Decimal

from reports import (
    Customer,
    Order,
    OrderLine,
    export_customers,
    export_order_lines,
    render_customers,
    render_order_lines,
)

CUSTOMER_HEADER_LINE = "customer_id,name,email,country,orders,total,last_order,notes\r\n"
ORDER_HEADER_LINE = "order_id,placed,customer,sku,description,quantity,unit_price,line_total\r\n"


def customer(id=1, name="Ada Lovelace", notes="", total="10", last=date(2024, 3, 1)):
    return Customer(id, name, "ada@example.com", "GB", 1, Decimal(total), last, notes)


def parse(text):
    return list(csv.reader(io.StringIO(text, newline="")))


def test_hidden_issue_example():
    c = Customer(7, "Smith, Jones & Co", "ap@sj.example", "GB", 2, Decimal("99.9"), None,
                 'Ask for "Bob"\nNet 30')
    assert render_customers([c]) == (
        CUSTOMER_HEADER_LINE
        + '7,"Smith, Jones & Co",ap@sj.example,GB,2,99.90,,"Ask for ""Bob""\nNet 30"\r\n'
    )


def test_hidden_plain_rows_use_crlf():
    text = render_customers([customer(), customer(2, "Grace Hopper", "vip", "0", None)])
    assert text == (
        CUSTOMER_HEADER_LINE
        + "1,Ada Lovelace,ada@example.com,GB,1,10.00,2024-03-01,\r\n"
        + "2,Grace Hopper,ada@example.com,GB,1,0.00,,vip\r\n"
    )


def test_hidden_empty_report_is_header_only():
    assert render_customers([]) == CUSTOMER_HEADER_LINE
    assert render_order_lines([]) == ORDER_HEADER_LINE


def test_hidden_comma_in_name():
    text = render_customers([customer(name="Doe, Jane")])
    assert text.endswith('1,"Doe, Jane",ada@example.com,GB,1,10.00,2024-03-01,\r\n')


def test_hidden_quotes_are_doubled():
    text = render_customers([customer(name='The "Best" Shop')])
    assert text.endswith('1,"The ""Best"" Shop",ada@example.com,GB,1,10.00,2024-03-01,\r\n')


def test_hidden_lone_quote_field():
    text = render_customers([customer(name='"')])
    assert text.endswith('1,"""",ada@example.com,GB,1,10.00,2024-03-01,\r\n')


def test_hidden_newlines_in_notes_kept():
    text = render_customers([customer(notes="line one\nline two"), customer(2, notes="a\r\nb")])
    assert text == (
        CUSTOMER_HEADER_LINE
        + '1,Ada Lovelace,ada@example.com,GB,1,10.00,2024-03-01,"line one\nline two"\r\n'
        + '2,Ada Lovelace,ada@example.com,GB,1,10.00,2024-03-01,"a\r\nb"\r\n'
    )


def test_hidden_carriage_return_alone_is_quoted():
    text = render_customers([customer(notes="x\ry")])
    assert text.endswith(',"x\ry"\r\n')


def test_hidden_spaces_and_other_punctuation_not_quoted():
    text = render_customers([customer(name="  O'Brien; Sons & Co  ", notes="50% off: yes")])
    assert text.endswith("1,  O'Brien; Sons & Co  ,ada@example.com,GB,1,10.00,2024-03-01,50% off: yes\r\n")


def test_hidden_order_lines_escaping():
    order = Order(
        "B-7",
        'Smith, "Jo"',
        date(2024, 5, 6),
        [
            OrderLine("CBL-2", "Cable, 2m", Decimal("2"), Decimal("3.5")),
            OrderLine("SCR", 'Screen 24"', Decimal("1.5"), Decimal("100")),
            OrderLine("PLN", "Plain", Decimal("1"), Decimal("1")),
        ],
    )
    assert render_order_lines([order]) == (
        ORDER_HEADER_LINE
        + 'B-7,2024-05-06,"Smith, ""Jo""",CBL-2,"Cable, 2m",2,3.50,7.00\r\n'
        + 'B-7,2024-05-06,"Smith, ""Jo""",SCR,"Screen 24""",1.5,100.00,150.00\r\n'
        + "B-7,2024-05-06,\"Smith, \"\"Jo\"\"\",PLN,Plain,1,1.00,1.00\r\n"
    )


def test_hidden_order_lines_multiple_orders_crlf():
    orders = [
        Order("A-1", "Ada", date(2024, 1, 2), [OrderLine("S1", "Pen", Decimal("3"), Decimal("1.25"))]),
        Order("A-2", "Bob", date(2024, 1, 3), []),
        Order("A-3", "Cy", date(2024, 1, 4), [OrderLine("S2", "Ink\nblack", Decimal("1"), Decimal("2"))]),
    ]
    assert render_order_lines(orders) == (
        ORDER_HEADER_LINE
        + "A-1,2024-01-02,Ada,S1,Pen,3,1.25,3.75\r\n"
        + 'A-3,2024-01-04,Cy,S2,"Ink\nblack",1,2.00,2.00\r\n'
    )


def test_hidden_roundtrip_with_csv_reader():
    nasty = [
        customer(1, 'He said "hi", then left', 'multi\nline, "quoted"\r\nnotes'),
        customer(2, ",", '""'),
        customer(3, "plain", ""),
        customer(4, "trailing comma,", "\n"),
    ]
    rows = parse(render_customers(nasty))
    assert rows[0] == ["customer_id", "name", "email", "country", "orders", "total", "last_order", "notes"]
    assert [(r[1], r[7]) for r in rows[1:]] == [(c.name, c.notes) for c in nasty]
    assert all(len(r) == 8 for r in rows)


def test_hidden_export_customers_bytes(tmp_path):
    path = tmp_path / "customers.csv"
    c = customer(name="Zoë, Ltd", notes="a\nb")
    export_customers([c], path)
    assert path.read_bytes() == render_customers([c]).encode("utf-8")
    assert path.read_bytes().endswith(b',"a\nb"\r\n')
    assert not path.read_bytes().startswith(b"\xef\xbb\xbf")


def test_hidden_export_order_lines_bytes(tmp_path):
    path = tmp_path / "order_lines.csv"
    orders = [Order("A-1", "Ada", date(2024, 1, 2), [OrderLine("S1", "Pen, blue", Decimal("3"), Decimal("1.25"))])]
    export_order_lines(orders, path)
    assert path.read_bytes() == (
        ORDER_HEADER_LINE + 'A-1,2024-01-02,Ada,S1,"Pen, blue",3,1.25,3.75\r\n'
    ).encode("utf-8")
