"""Unit tests for Member 1's file input and data ingestion module."""

from pathlib import Path
import sys

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from modules.data_loader import SUPPORTED_EXTENSIONS, load_dataset


def test_load_valid_csv_returns_dataframe_and_metadata(tmp_path: Path):
    csv_file = tmp_path / "orders.csv"
    csv_file.write_text(
        "order_id,customer_id,quantity,unit_price\n"
        "1001,C001,2,250\n"
        "1002,,1,500\n"
        "1003,C003,-2,150\n",
        encoding="utf-8",
    )

    df, metadata = load_dataset(csv_file)

    assert isinstance(df, pd.DataFrame)
    assert list(df.columns) == ["order_id", "customer_id", "quantity", "unit_price"]
    assert len(df) == 3
    assert metadata == {
        "filename": "orders.csv",
        "format": "csv",
        "row_count": 3,
        "column_count": 4,
        "columns": ["order_id", "customer_id", "quantity", "unit_price"],
        "file_size_bytes": csv_file.stat().st_size,
    }


def test_load_valid_excel_uses_openpyxl_and_returns_metadata(tmp_path: Path):
    xlsx_file = tmp_path / "retail.xlsx"
    source_df = pd.DataFrame(
        {
            "order_id": [1001, 1002],
            "amount": [199.5, 450.0],
            "status": ["Delivered", "Pending"],
        }
    )
    source_df.to_excel(xlsx_file, index=False, engine="openpyxl")

    df, metadata = load_dataset(str(xlsx_file))

    assert len(df) == 2
    assert list(df.columns) == ["order_id", "amount", "status"]
    assert metadata["filename"] == "retail.xlsx"
    assert metadata["format"] == "xlsx"
    assert metadata["row_count"] == 2
    assert metadata["column_count"] == 3
    assert metadata["file_size_bytes"] == xlsx_file.stat().st_size


def test_normalizes_headers_without_modifying_cell_values(tmp_path: Path):
    csv_file = tmp_path / "preserve.csv"
    original_text = (
        " Student , Age , ,Age\n"
        "Rahul,20,IT,21\n"
        "Neha,Twenty,HR,22\n"
        "Sneha,   ,Finance,23\n"
    )
    csv_file.write_text(original_text, encoding="utf-8")

    df, metadata = load_dataset(csv_file)

    assert list(df.columns) == ["Student", "Age", "column_3", "Age_2"]
    assert list(df.index) == [0, 1, 2]
    assert df.loc[1, "Age"] == "Twenty"
    assert df.loc[2, "Age"] == "   "
    assert metadata["columns"] == ["Student", "Age", "column_3", "Age_2"]
    assert csv_file.read_text(encoding="utf-8") == original_text


def test_supports_utf8_bom_and_latin1_csv(tmp_path: Path):
    bom_file = tmp_path / "bom.csv"
    bom_file.write_bytes("name,city\nAna,São Paulo\n".encode("utf-8-sig"))
    df_bom, _ = load_dataset(bom_file)
    assert list(df_bom.columns) == ["name", "city"]

    latin_file = tmp_path / "latin.csv"
    latin_file.write_bytes("name,city\nJosé,Málaga\n".encode("latin-1"))
    df_latin, _ = load_dataset(latin_file)
    assert df_latin.loc[0, "name"] == "José"


def test_rejects_missing_and_empty_paths(tmp_path: Path):
    with pytest.raises(ValueError, match="must not be empty"):
        load_dataset("")

    with pytest.raises(ValueError, match="File not found"):
        load_dataset(tmp_path / "does_not_exist.csv")

    with pytest.raises(ValueError, match="File not found"):
        load_dataset(tmp_path)


def test_rejects_unsupported_extensions(tmp_path: Path):
    txt_file = tmp_path / "notes.txt"
    txt_file.write_text("a,b\n1,2\n", encoding="utf-8")

    assert ".csv" in SUPPORTED_EXTENSIONS
    assert ".xlsx" in SUPPORTED_EXTENSIONS

    with pytest.raises(ValueError, match="Unsupported file extension"):
        load_dataset(txt_file)


def test_rejects_empty_and_header_only_files(tmp_path: Path):
    empty_csv = tmp_path / "empty.csv"
    empty_csv.write_bytes(b"")
    with pytest.raises(ValueError, match="empty"):
        load_dataset(empty_csv)

    header_only = tmp_path / "headers_only.csv"
    header_only.write_text("col1,col2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="no data rows"):
        load_dataset(header_only)

    empty_xlsx = tmp_path / "headers_only.xlsx"
    pd.DataFrame(columns=["col1", "col2"]).to_excel(
        empty_xlsx, index=False, engine="openpyxl"
    )
    with pytest.raises(ValueError, match="no data rows"):
        load_dataset(empty_xlsx)


def test_rejects_oversized_file(tmp_path: Path):
    large_csv = tmp_path / "large.csv"
    large_csv.write_text("a,b\n1,2\n3,4\n", encoding="utf-8")

    with pytest.raises(ValueError, match="exceeds the maximum allowed size"):
        load_dataset(large_csv, max_file_size_bytes=5)


def test_rejects_malformed_csv_and_corrupted_excel(tmp_path: Path):
    bad_csv = tmp_path / "malformed.csv"
    bad_csv.write_text('a,b\n"unclosed quote,2\n3,4,5,6\n', encoding="utf-8")
    with pytest.raises(ValueError, match="Malformed CSV"):
        load_dataset(bad_csv)

    bad_xlsx = tmp_path / "corrupt.xlsx"
    bad_xlsx.write_bytes(b"not a valid zip or xlsx payload")
    with pytest.raises(ValueError, match="Malformed or unreadable Excel"):
        load_dataset(bad_xlsx)
