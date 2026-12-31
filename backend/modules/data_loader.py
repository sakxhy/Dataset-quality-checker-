"""File input and data ingestion module (Member 1).

Validates CSV and Excel uploads, reads them with Pandas and OpenPyXL,
normalizes the resulting DataFrame structure without altering cell values,
and returns both the DataFrame and file metadata.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Union
import zipfile

import pandas as pd

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset({".csv", ".xlsx", ".xls"})
DEFAULT_MAX_FILE_SIZE_BYTES: int = 25 * 1024 * 1024  # 25 MB


def _validate_file_path(
    file_path: Union[str, Path],
    max_file_size_bytes: int,
) -> tuple[Path, str, int]:
    """Validate path existence, extension, and file size constraints."""
    if file_path is None or (isinstance(file_path, str) and not file_path.strip()):
        raise ValueError("File path must not be empty.")

    path = Path(file_path)
    if not path.exists() or not path.is_file():
        raise ValueError(f"File not found: '{path}'.")

    extension = path.suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise ValueError(
            f"Unsupported file extension '{extension or 'none'}'. "
            f"Supported formats: {supported}."
        )

    file_size_bytes = path.stat().st_size
    if file_size_bytes == 0:
        raise ValueError(f"File '{path.name}' is empty (0 bytes).")

    if max_file_size_bytes > 0 and file_size_bytes > max_file_size_bytes:
        limit_mb = max_file_size_bytes / (1024 * 1024)
        raise ValueError(
            f"File '{path.name}' exceeds the maximum allowed size of {limit_mb:.1f} MB."
        )

    return path, extension, file_size_bytes


def _read_csv_file(path: Path) -> pd.DataFrame:
    """Read a CSV file trying UTF-8 (with optional BOM) before Latin-1."""
    last_decode_error: UnicodeDecodeError | None = None
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return pd.read_csv(path, encoding=encoding)
        except UnicodeDecodeError as exc:
            last_decode_error = exc
        except pd.errors.EmptyDataError as exc:
            raise ValueError(f"CSV file '{path.name}' is empty or has no header.") from exc
        except (pd.errors.ParserError, OSError) as exc:
            raise ValueError(f"Malformed CSV file '{path.name}': {exc}") from exc

    raise ValueError(
        f"Unable to decode CSV file '{path.name}': {last_decode_error}"
    )


def _read_excel_file(path: Path, extension: str, sheet_name: Union[str, int]) -> pd.DataFrame:
    """Read an Excel workbook (.xlsx via OpenPyXL, or .xls if xlrd is available)."""
    read_kwargs: dict[str, Any] = {"sheet_name": sheet_name}
    if extension == ".xlsx":
        read_kwargs["engine"] = "openpyxl"

    try:
        result = pd.read_excel(path, **read_kwargs)
    except ImportError as exc:
        if extension == ".xls":
            raise ValueError(
                "Reading legacy '.xls' files requires 'xlrd'. "
                "Please convert the file to '.xlsx' or '.csv'."
            ) from exc
        raise ValueError(f"Missing Excel reader dependency: {exc}") from exc
    except (zipfile.BadZipFile, ValueError, OSError, Exception) as exc:
        raise ValueError(f"Malformed or unreadable Excel file '{path.name}': {exc}") from exc

    if isinstance(result, dict):
        if not result:
            raise ValueError(f"Excel file '{path.name}' contains no sheets.")
        result = next(iter(result.values()))

    return result


def _normalize_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize DataFrame structure (index and column names) without altering values."""
    normalized = df.reset_index(drop=True)

    seen: dict[str, int] = {}
    clean_columns: list[str] = []
    for idx, col in enumerate(normalized.columns):
        label = str(col).strip() if col is not None else ""
        if not label:
            label = f"column_{idx + 1}"
        count = seen.get(label, 0) + 1
        seen[label] = count
        clean_columns.append(label if count == 1 else f"{label}_{count}")

    normalized.columns = clean_columns
    return normalized


def load_dataset(
    file_path: Union[str, Path],
    *,
    sheet_name: Union[str, int] = 0,
    max_file_size_bytes: int = DEFAULT_MAX_FILE_SIZE_BYTES,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Load, validate, and normalize a CSV or Excel dataset without modifying records.

    Args:
        file_path: Path to the local CSV or Excel dataset file.
        sheet_name: Excel worksheet name or 0-based index (default: first sheet).
        max_file_size_bytes: Maximum allowed file size in bytes (default: 25 MB).

    Returns:
        Tuple of ``(df, metadata)`` where ``df`` is the normalized Pandas
        DataFrame with raw cell values preserved, and ``metadata`` contains
        ``filename``, ``format``, ``row_count``, ``column_count``, ``columns``,
        and ``file_size_bytes``.

    Raises:
        ValueError: If the file is missing, empty, oversized, unsupported, or
            malformed.
    """
    path, extension, file_size_bytes = _validate_file_path(
        file_path, max_file_size_bytes
    )

    if extension == ".csv":
        raw_df = _read_csv_file(path)
    else:
        raw_df = _read_excel_file(path, extension, sheet_name)

    if raw_df.columns.empty or raw_df.empty:
        raise ValueError(f"Dataset '{path.name}' contains no data rows.")

    df = _normalize_dataframe(raw_df)
    metadata: dict[str, Any] = {
        "filename": path.name,
        "format": extension.lstrip("."),
        "row_count": int(len(df)),
        "column_count": int(len(df.columns)),
        "columns": [str(col) for col in df.columns],
        "file_size_bytes": int(file_size_bytes),
    }
    return df, metadata
