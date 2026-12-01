from io import BytesIO

import pytest
from openpyxl import Workbook

from app.tools.excel_reader import read_products


def workbook_bytes(rows):
    workbook = Workbook()
    sheet = workbook.active
    for row in rows:
        sheet.append(row)
    result = BytesIO()
    workbook.save(result)
    return result.getvalue()


def test_reads_and_normalizes_product_workbook():
    content = workbook_bytes([
        ["SKU", "Product Description", "FOB Price", "Weight", "Cost", "Stock"],
        ["T-1", "Road tyre 205/55 R16 91V", 75.5, 10.2, 54, 120],
    ])
    mapping, products = read_products(content, max_rows=50)
    assert mapping["fob_price"] == 2
    assert products[0]["code"] == "T-1"
    assert products[0]["size"] == "205/55R16"
    assert products[0]["load_index"] == "91"
    assert products[0]["speed_rating"] == "V"
    assert products[0]["stock_quantity"] == 120


def test_rejects_workbook_without_product_identifier_column():
    with pytest.raises(ValueError, match="product code or description"):
        read_products(workbook_bytes([["Price", "Stock"], [10, 2]]), max_rows=10)


def test_rejects_row_limit_overflow():
    content = workbook_bytes([["SKU"], ["A"], ["B"]])
    with pytest.raises(ValueError, match="exceeds the 1 row limit"):
        read_products(content, max_rows=1)

def test_decimal_comma_and_weight_alias():
    data = workbook_bytes([["SKU", "Desc", "Wt (kg)"], ["X", "road tyre", "10,1"]])
    _, rows = read_products(data, max_rows=5)
    assert rows[0]["weight_kg"] == 10.1
    assert rows[0]["description"] == "ROAD TYRE"


def test_repeated_code_rejects_workbook():
    data = workbook_bytes([["SKU", "Desc"], ["A", "one"], ["a", "two"]])
    with pytest.raises(ValueError, match="Row 3: duplicate"):
        read_products(data, max_rows=5)
