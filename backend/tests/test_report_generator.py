"""Unit tests for Member 4's report generator."""

import io
import sys
from pathlib import Path

import pytest
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from modules.report_generator import generate_report


SAMPLE_ANALYSIS = {
    "analyzed_at": "2026-12-27 10:30:00 UTC",
    "metadata": {
        "filename": "orders.csv",
        "format": "csv",
        "row_count": 5,
        "column_count": 2,
    },
    "metrics": {
        "cell_distribution": {
            "valid_cells": 8,
            "invalid_cells": 1,
            "missing_cells": 1,
            "not_applicable_cells": 0,
            "unevaluated_cells": 0,
            "valid_percentage": 80.0,
            "invalid_percentage": 10.0,
            "missing_percentage": 10.0,
        },
        "metrics": {
            "completeness": {
                "percentage": 90.0,
                "numerator": 9,
                "denominator": 10,
                "formula": "Populated eligible cells / Eligible cells",
            },
            "validity": {
                "percentage": 88.89,
                "numerator": 8,
                "denominator": 9,
                "formula": "Valid populated cells / Evaluated populated cells",
            },
        },
        "column_summaries": [
            {
                "column": "price",
                "valid_cells": 4,
                "invalid_cells": 1,
                "missing_cells": 0,
                "not_applicable_cells": 0,
                "completeness": 100.0,
                "validity": 80.0,
                "validation_coverage": 100.0,
                "issue_count": 1,
                "anomaly_count": 1,
            }
        ],
    },
    "universal_checks": {
        "findings": [
            {
                "rule_id": "UNI-TYPE-001",
                "status": "invalid",
                "column": "price",
                "row": 3,
                "value": "abc",
                "explanation": "Non-numeric value found.",
            }
        ]
    },
    "profile": {
        "anomalies": [
            {
                "rule_id": "PROF-IQR-001",
                "status": "warning",
                "column": "price",
                "row": 5,
                "value": 9999,
                "explanation": "Possible IQR outlier.",
            }
        ]
    },
    "semantics": {
        "suggestions": [
            {
                "column": "price",
                "suggested_type": "unit_price",
                "confidence": 0.9,
                "needs_confirmation": False,
                "status": "suggested",
                "reason": "Matched column name synonym.",
            }
        ]
    },
    "domain_results": {
        "domain": "retail",
        "findings": [
            {
                "rule_id": "RET-PRICE-001",
                "status": "invalid",
                "column": "price",
                "row": 2,
                "value": -10,
                "explanation": "Price must be non-negative.",
            }
        ],
    },
}


def test_generate_csv_report():
    data = generate_report(SAMPLE_ANALYSIS, "csv")
    text = data.decode("utf-8")
    assert "orders.csv" in text
    assert "UNI-TYPE-001" in text
    assert "PROF-IQR-001" in text
    assert "RET-PRICE-001" in text
    assert "SEPARATE FROM UNIVERSAL METRICS" in text


def test_generate_excel_report():
    data = generate_report(SAMPLE_ANALYSIS, "excel")
    wb = load_workbook(io.BytesIO(data))
    assert set(wb.sheetnames) == {
        "Summary",
        "Columns",
        "Issues",
        "Anomalies",
        "Semantics",
        "Domain Violations",
    }
    assert wb["Issues"]["A2"].value == "UNI-TYPE-001"
    assert wb["Domain Violations"]["A5"].value == "RET-PRICE-001"


def test_generate_pdf_report():
    data = generate_report(SAMPLE_ANALYSIS, "pdf")
    assert data.startswith(b"%PDF")
    assert len(data) > 500


def test_invalid_format_raises():
    with pytest.raises(ValueError):
        generate_report(SAMPLE_ANALYSIS, "docx")


def test_reports_handle_member3_shapes_xml_chars_and_universal_warnings():
    analysis = {
        "analyzed_at": "2026-12-31 12:00:00 UTC",
        "metadata": {"filename": "a&b.csv", "format": "csv", "row_count": 3, "column_count": 2},
        "metrics": {
            "cell_distribution": {"valid_cells": 5, "invalid_cells": 1, "missing_cells": 0},
            "metrics": {},
            "column_summaries": [
                {
                    "column": "price",
                    "valid_cells": 2,
                    "invalid_cells": 1,
                    "missing_cells": 0,
                    "not_applicable_cells": 1,
                    "unevaluated_cells": 1,
                    "completeness": 100.0,
                    "validity": 66.67,
                    "validation_coverage": 80.0,
                    "issue_count": 1,
                    "anomaly_count": 2,
                }
            ],
        },
        "universal_checks": {
            "findings": [
                {
                    "rule_id": "UNI-RANGE",
                    "status": "warning",
                    "column": "price",
                    "row": 2,
                    "observed_value": -10,
                    "explanation": "Value < 0 & violates > 0 check",
                }
            ]
        },
        "profile": {
            "anomalies": [
                {
                    "rule_id": "PROF_IQR_OUTLIER",
                    "status": "Warning",
                    "column": "price",
                    "row": 3,
                    "observed_value": 50000,
                    "explanation": "Outlier > upper bound",
                }
            ]
        },
        "semantics": {
            "suggestions": {
                "price": {
                    "concept": "price",
                    "confidence": 0.75,
                    "confirmed": False,
                    "source": "name+value",
                    "candidates": [("price", 0.75)],
                }
            },
            "needs_confirmation": ["price"],
            "conflicts": [],
        },
        "domain_results": {
            "domain": "retail",
            "findings": [
                {
                    "rule_id": f"RET-{i}",
                    "status": "Invalid",
                    "column": "price",
                    "row": i,
                    "observed_value": -i,
                    "explanation": "Price < 0 & invalid",
                }
                for i in range(105)
            ],
        },
    }

    csv_text = generate_report(analysis, "csv").decode("utf-8")
    assert "-10" in csv_text
    assert "50000" in csv_text
    assert "UNI-RANGE" in csv_text
    assert "Reason" in csv_text
    assert "Unevaluated" in csv_text

    wb = load_workbook(io.BytesIO(generate_report(analysis, "excel")))
    assert wb["Anomalies"].max_row == 3  # header + 1 profile + 1 universal warning
    assert wb["Semantics"]["B2"].value == "price"

    pdf_bytes = generate_report(analysis, "pdf")
    assert pdf_bytes.startswith(b"%PDF")
    assert len(pdf_bytes) > 1000
