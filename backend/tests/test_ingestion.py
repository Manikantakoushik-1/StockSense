import pandas as pd
import pytest
from app.services.ingestion import analyze_csv, CSVValidationError


def test_aliases_and_row_quality_report(tmp_path):
    csv_path = tmp_path / "retail.csv"
    pd.DataFrame({
        "Order Date": ["2026-01-01", "2026-01-02", "not-a-date", "2026-01-04"],
        "Product Name": ["Mouse", "Keyboard", "Mouse", " "],
        "Units Sold": [2, 1, 3, 1],
        "Selling Price": [100, 200, 100, 100],
        "Unit Cost": [60, 120, 60, 50],
        "Stock": [20, 10, 20, 5],
    }).to_csv(csv_path, index=False)

    result = analyze_csv(csv_path)

    assert result.rows_received == 4
    assert result.accepted_rows == 2
    assert result.rejected_rows == 2
    assert result.records[0]["revenue"] == 200
    assert result.quality_report["row_rejection_reasons"]["invalid_date"] == 1
    assert result.quality_report["row_rejection_reasons"]["blank_product"] == 1


def test_missing_required_columns_fail(tmp_path):
    csv_path = tmp_path / "bad.csv"
    pd.DataFrame({"Date": ["2026-01-01"], "Product": ["Mouse"]}).to_csv(
        csv_path, index=False
    )
    with pytest.raises(CSVValidationError, match="Missing required"):
        analyze_csv(csv_path)


def test_duplicate_looking_rows_are_preserved(tmp_path):
    csv_path = tmp_path / "duplicates.csv"
    row = {
        "Date": "2026-01-01",
        "Product": "Mouse",
        "Quantity": 1,
        "Unit Price": 100,
    }
    pd.DataFrame([row, row]).to_csv(csv_path, index=False)
    result = analyze_csv(csv_path)
    assert result.accepted_rows == 2
    assert result.rejected_rows == 0
