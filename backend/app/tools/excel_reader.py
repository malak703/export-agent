import csv
from io import TextIOWrapper
from zipfile import BadZipFile
from math import isfinite
from io import BytesIO
from typing import Any

from openpyxl import load_workbook

from app.calculations.normalize import normalize_tyre_size

FIELD_ALIASES = {
    "code": {"code", "sku", "item", "item code", "product code", "reference"},
    "description": {"desc", "description", "product", "product description", "tyre", "tire"},
    "size": {"size", "tyre size", "tire size", "dimension"},
    "hankook_price": {"hankook", "hankook price", "hankook reference"},
    "fob_price": {"price", "fob", "fob price", "selling price", "export price"},
    "weight_kg": {"wt (kg)", "weight (kg)", "weight", "weight kg", "kg", "tyre weight", "tire weight"},
    "product_cost": {"cost", "cogs", "product cost", "unit cost"},
    "stock_quantity": {"stock", "available stock", "quantity", "qty", "available"},
    "currency": {"currency", "price currency"},
    "load_index": {"load index", "load", "li"},
    "speed_rating": {"speed rating", "speed", "sr"},
}


def _key(value: Any) -> str:
    return " ".join(str(value or "").strip().lower().replace("_", " ").split())


def map_headers(headers: tuple[Any, ...]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for index, header in enumerate(headers):
        normalized = _key(header)
        for field, aliases in FIELD_ALIASES.items():
            if normalized in aliases and field not in mapping:
                mapping[field] = index
                break
    return mapping


def read_products(file_bytes: bytes, *, max_rows: int, csv_input: bool = False, issues: list | None = None) -> tuple[dict[str, int], list[dict[str, Any]]]:
    workbook = None
    try:
        if csv_input:
            stream = TextIOWrapper(BytesIO(file_bytes), encoding="utf-8-sig", newline="")
            sample = stream.readline()
            stream.seek(0)
            delimiter = ";" if sample.count(";") > sample.count(",") else ","
            rows = csv.reader(stream, delimiter=delimiter, strict=True)
        else:
            workbook = load_workbook(BytesIO(file_bytes), read_only=True, data_only=True)
            rows = workbook.active.iter_rows(values_only=True)
        headers = next(rows, None)
        if not headers:
            raise ValueError("The workbook has no header row")
        mapping = map_headers(headers)
        if "code" not in mapping and "description" not in mapping:
            raise ValueError("Could not identify a product code or description column")
        products: list[dict[str, Any]] = []
        seen_codes = set()
        for line_no, row in enumerate(rows, start=2):
            if line_no > max_rows + 1:
                raise ValueError(f"Workbook exceeds the {max_rows:,} row limit")
            if not any(value is not None and str(value).strip() for value in row):
                continue
            try:
                values = {field: row[index] if index < len(row) else None for field, index in mapping.items()}
                size_source = str(values.get("size") or values.get("description") or "")
                normalized = normalize_tyre_size(size_source)
                if normalized:
                    values["size"] = normalized.size
                    values["load_index"] = values.get("load_index") or normalized.load_index
                    values["speed_rating"] = values.get("speed_rating") or normalized.speed_rating
                code = str(values.get("code") or "").strip()
                description = str(values.get("description") or "").strip().upper()
                if not code or ("description" in mapping and not description):
                    raise ValueError(f"Row {line_no}: code and description are required")
                if code.casefold() in seen_codes:
                    raise ValueError(f"Row {line_no}: duplicate product code {code}")
                seen_codes.add(code.casefold())
                for field in ("fob_price", "hankook_price", "weight_kg", "product_cost", "stock_quantity"):
                    raw = values.get(field)
                    if raw is None or str(raw).strip() == "":
                        if field in mapping:
                            values[field] = None
                        continue
                    try:
                        number = float(str(raw).strip().replace(",", "."))
                    except ValueError:
                        raise ValueError(f"Row {line_no}: invalid {field}") from None
                    if not isfinite(number) or (number < 0 if field == "stock_quantity" else number <= 0):
                        raise ValueError(f"Row {line_no}: invalid {field}")
                    if field == "stock_quantity" and not number.is_integer():
                        raise ValueError(f"Row {line_no}: stock must be a whole number")
                    values[field] = int(number) if field == "stock_quantity" else number
                values["code"] = code
                values["description"] = description
                values["currency"] = str(values.get("currency") or "USD").upper()[:3]
                products.append(values)
            except ValueError as exc:
                if issues is None:
                    raise
                issues.append({"row": line_no, "status": "Blocked", "reason": str(exc)})
        if "description" not in mapping:
            raise ValueError("A description column is required")
        return mapping, products
    except (BadZipFile, csv.Error, UnicodeError, KeyError) as exc:
        raise ValueError("Cannot read this file. Use an Excel workbook or UTF-8 CSV.") from exc
    finally:
        if workbook is not None:
            workbook.close()
