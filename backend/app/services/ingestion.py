"""CSV parsing, canonical column mapping, and row-level data quality validation."""
from dataclasses import dataclass
from pathlib import Path
import re
import pandas as pd


class CSVValidationError(ValueError):
    """Raised for invalid CSV structure or files with no valid sales records."""


ALIASES = {
    "date": "Date",
    "order date": "Date",
    "transaction date": "Date",
    "sales date": "Date",
    "product": "Product",
    "product name": "Product",
    "item": "Product",
    "item name": "Product",
    "quantity": "Quantity",
    "qty": "Quantity",
    "units sold": "Quantity",
    "selling price": "Unit Price",
    "unit price": "Unit Price",
    "price": "Unit Price",
    "product price": "Unit Price",
    "category": "Category",
    "product category": "Category",
    "unit cost": "Unit Cost",
    "cost": "Unit Cost",
    "purchase cost": "Unit Cost",
    "current stock": "Current Stock",
    "stock": "Current Stock",
    "inventory": "Current Stock",
    "stock quantity": "Current Stock",
    "transaction id": "Transaction ID",
    "order id": "Transaction ID",
    "invoice id": "Transaction ID",
    "product id": "Product ID",
    "sku": "Product ID",
}
REQUIRED = {"Date", "Product", "Quantity", "Unit Price"}
OPTIONAL = {
    "Category", "Unit Cost", "Current Stock", "Transaction ID", "Product ID"
}


@dataclass
class IngestionResult:
    records: list[dict]
    rows_received: int
    accepted_rows: int
    rejected_rows: int
    columns: list[str]
    date_min: object
    date_max: object
    quality_report: dict


def normalize_label(value: object) -> str:
    text = re.sub(r"[^a-z0-9]+", " ", str(value).strip().lower())
    return re.sub(r"\s+", " ", text).strip()


def canonicalize_columns(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        raise CSVValidationError("The CSV contains a header but no data rows.")

    rename_map = {}
    claimed = {}
    for column in frame.columns:
        normalized = normalize_label(column)
        canonical = ALIASES.get(normalized)
        if canonical:
            if canonical in claimed:
                raise CSVValidationError(
                    f"Multiple columns map to '{canonical}'. Keep only one source column for it."
                )
            rename_map[column] = canonical
            claimed[canonical] = column

    result = frame.rename(columns=rename_map).copy()
    missing = sorted(REQUIRED - set(result.columns))
    if missing:
        raise CSVValidationError(
            "Missing required column(s): " + ", ".join(missing)
            + ". Required fields: Date, Product, Quantity, Unit Price."
        )
    return result


def read_csv_safely(path: Path) -> pd.DataFrame:
    errors = []
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return pd.read_csv(path, encoding=encoding)
        except UnicodeDecodeError as exc:
            errors.append(str(exc))
        except pd.errors.EmptyDataError as exc:
            raise CSVValidationError("The uploaded CSV is empty.") from exc
        except pd.errors.ParserError as exc:
            raise CSVValidationError(f"CSV format error: {exc}") from exc
    raise CSVValidationError(
        "Could not decode the CSV. Save it as UTF-8 CSV and upload it again."
    )


def analyze_csv(path: Path) -> IngestionResult:
    """Read a CSV, normalize its headers, reject invalid rows, and create DB-ready records."""
    raw = read_csv_safely(path)
    rows_received = int(len(raw))
    frame = canonicalize_columns(raw)

    date_values = pd.to_datetime(frame["Date"], errors="coerce")
    products = frame["Product"].astype("string").str.strip()
    quantities = pd.to_numeric(frame["Quantity"], errors="coerce")
    prices = pd.to_numeric(frame["Unit Price"], errors="coerce")

    invalid_dates = date_values.isna()
    blank_products = products.isna() | products.eq("")
    invalid_quantities = quantities.isna() | quantities.le(0)
    invalid_prices = prices.isna() | prices.lt(0)

    valid_mask = ~(
        invalid_dates | blank_products | invalid_quantities | invalid_prices
    )
    rejected_rows = int((~valid_mask).sum())

    frame["Date"] = date_values
    frame["Product"] = products
    frame["Quantity"] = quantities
    frame["Unit Price"] = prices

    optional_issue_counts = {}
    for optional in ("Unit Cost", "Current Stock"):
        if optional in frame.columns:
            numeric = pd.to_numeric(frame[optional], errors="coerce")
            invalid_optional = numeric.isna() | numeric.lt(0)
            optional_issue_counts[optional] = int(invalid_optional.sum())
            frame[optional] = numeric.mask(numeric.lt(0), pd.NA)
        else:
            optional_issue_counts[optional] = 0

    accepted = frame.loc[valid_mask].copy()
    if accepted.empty:
        raise CSVValidationError(
            "No valid sales rows were found. Check dates, product names, quantities, and prices."
        )

    if "Category" not in accepted.columns:
        accepted["Category"] = "Uncategorized"
    accepted["Category"] = (
        accepted["Category"].fillna("Uncategorized").astype(str).str.strip()
    )
    accepted.loc[accepted["Category"].eq(""), "Category"] = "Uncategorized"

    for optional in ("Transaction ID", "Product ID"):
        if optional not in accepted.columns:
            accepted[optional] = None
        else:
            accepted[optional] = accepted[optional].where(
                accepted[optional].notna(), None
            )

    if "Current Stock" not in accepted.columns:
        accepted["Current Stock"] = pd.NA
    if "Unit Cost" not in accepted.columns:
        accepted["Unit Cost"] = pd.NA

    accepted["Revenue"] = accepted["Quantity"] * accepted["Unit Price"]

    # Preserve source row numbering (CSV header is line 1; first data row is line 2).
    accepted["_source_row_number"] = accepted.index + 2

    records = []
    # Use row dictionaries: itertuples() rewrites column names containing spaces.
    for values in accepted.to_dict(orient="records"):
        date_value = values["Date"].date()
        records.append({
            "source_row_number": int(values["_source_row_number"]),
            "transaction_date": date_value,
            "transaction_id": _nullable_string(values["Transaction ID"]),
            "product_id": _nullable_string(values["Product ID"]),
            "product": str(values["Product"]),
            "category": str(values["Category"]),
            "quantity": float(values["Quantity"]),
            "unit_price": float(values["Unit Price"]),
            "unit_cost": _nullable_float(values["Unit Cost"]),
            "current_stock": _nullable_float(values["Current Stock"]),
            "revenue": float(values["Revenue"]),
        })

    dates = accepted["Date"]
    normalized_columns = sorted(
        set(REQUIRED) | (set(accepted.columns) & OPTIONAL)
    )
    quality_report = {
        "schema_version": "1.0",
        "required_columns": sorted(REQUIRED),
        "optional_columns_present": sorted(set(accepted.columns) & OPTIONAL),
        "optional_columns_missing": sorted(OPTIONAL - set(accepted.columns)),
        "row_rejection_reasons": {
            "invalid_date": int(invalid_dates.sum()),
            "blank_product": int(blank_products.sum()),
            "invalid_quantity": int(invalid_quantities.sum()),
            "invalid_unit_price": int(invalid_prices.sum()),
        },
        "optional_value_warnings": optional_issue_counts,
        "duplicate_looking_rows_policy": "Preserved; identical rows may be separate valid transactions.",
    }

    return IngestionResult(
        records=records,
        rows_received=rows_received,
        accepted_rows=len(records),
        rejected_rows=rejected_rows,
        columns=normalized_columns,
        date_min=dates.min().date(),
        date_max=dates.max().date(),
        quality_report=quality_report,
    )


def _nullable_string(value):
    if value is None or pd.isna(value):
        return None
    return str(value).strip() or None


def _nullable_float(value):
    if value is None or pd.isna(value):
        return None
    return float(value)
