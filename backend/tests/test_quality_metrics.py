"""Unit tests for Member 4's quality metrics engine."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from modules.quality_metrics import calculate_quality_metrics


def test_metrics_calculation_and_exclusions():
    universal_results = {
        "cell_classifications": {
            "age": {
                "valid": 5,
                "invalid": 1,
                "missing": 1,
                "unevaluated": 1,
                "not_applicable": 2,
            },
            "name": {
                "valid": 8,
                "invalid": 0,
                "missing": 2,
                "unevaluated": 0,
                "not_applicable": 0,
            },
        },
        "findings": [
            {
                "rule_id": "UNI-TYPE-001",
                "status": "invalid",
                "column": "age",
                "row": 3,
                "explanation": "Expected integer value.",
            },
            {
                "rule_id": "UNI-MISS-001",
                "status": "missing",
                "column": "age",
                "row": 4,
                "explanation": "Cell is empty.",
            },
        ],
        "duplicate_rows": {"duplicate_row_count": 1, "evaluated_rows": 10},
        "consistency_checks": {"passed_rows": 9, "evaluated_rows": 10},
    }
    profile_results = {
        "anomalies": [
            {
                "rule_id": "PROF-IQR-001",
                "status": "warning",
                "column": "age",
                "row": 8,
                "explanation": "Possible outlier.",
            }
        ],
        "evaluated_observations": 8,
    }

    result = calculate_quality_metrics(
        universal_results=universal_results,
        profile_results=profile_results,
        metadata={"row_count": 10, "column_count": 2},
    )

    dist = result["cell_distribution"]
    # age eligible = 8 (2 not_applicable excluded), name eligible = 10 -> total 18
    assert dist["eligible_cells"] == 18
    assert dist["not_applicable_cells"] == 2
    assert dist["valid_cells"] == 13
    assert dist["invalid_cells"] == 1
    assert dist["missing_cells"] == 3
    assert dist["unevaluated_cells"] == 1

    metrics = result["metrics"]
    # No arbitrary weighted score should exist.
    assert "overall_score" not in metrics
    assert "weighted_score" not in metrics

    # Completeness = (18 - 3) / 18 = 83.33%
    assert metrics["completeness"]["percentage"] == 83.33
    # Validity = 13 / (13 + 1) = 92.86% (unevaluated cell excluded!)
    assert metrics["validity"]["percentage"] == 92.86
    # Uniqueness = 9 / 10 = 90.0%
    assert metrics["uniqueness"]["percentage"] == 90.0
    # Consistency = 9 / 10 = 90.0%
    assert metrics["consistency"]["percentage"] == 90.0
    # Anomaly rate = 1 / 8 = 12.5% (warning, NOT counted as invalid)
    assert metrics["anomaly_rate"]["percentage"] == 12.5
    # Coverage = (13 + 1 + 3) / 18 = 94.44%
    assert metrics["validation_coverage"]["percentage"] == 94.44


def test_domain_violations_stay_separate_from_universal_metrics():
    universal_results = {
        "cell_classifications": {
            "price": {"valid": 4, "invalid": 0, "missing": 0},
        },
        "findings": [],
        "duplicate_rows": {"duplicate_row_count": 0, "evaluated_rows": 4},
    }
    domain_results = {
        "domain": "retail",
        "findings": [
            {
                "rule_id": "RET-PRICE-001",
                "status": "invalid",
                "column": "price",
                "row": 2,
                "explanation": "Price cannot be negative.",
            }
        ],
    }

    result = calculate_quality_metrics(
        universal_results=universal_results,
        domain_results=domain_results,
        metadata={"row_count": 4, "column_count": 1},
    )

    # Universal validity stays 100% despite the domain violation.
    assert result["metrics"]["validity"]["percentage"] == 100.0
    assert result["cell_distribution"]["invalid_cells"] == 0
    assert result["domain_summary"]["domain"] == "retail"
    assert result["domain_summary"]["violation_count"] == 1


def test_missing_not_double_counted_as_invalid_in_record_list_mode():
    universal_results = {
        "cell_classifications": [
            {"column": "score", "row": 1, "status": "valid"},
            {"column": "score", "row": 2, "status": "missing"},
            {"column": "score", "row": 2, "status": "invalid"},
            {"column": "score", "row": 3, "status": "invalid"},
        ],
        "findings": [],
    }

    result = calculate_quality_metrics(universal_results)
    dist = result["cell_distribution"]
    assert dist["eligible_cells"] == 3
    assert dist["valid_cells"] == 1
    assert dist["missing_cells"] == 1
    assert dist["invalid_cells"] == 1


def test_zero_denominators_return_none():
    result = calculate_quality_metrics({"findings": []})
    assert result["cell_distribution"]["valid_percentage"] is None
    assert result["metrics"]["completeness"]["percentage"] is None
    assert result["metrics"]["validity"]["percentage"] is None
    assert result["metrics"]["consistency"]["percentage"] is None
    assert result["metrics"]["anomaly_rate"]["percentage"] is None


def test_fallback_preserves_clean_columns_and_detects_rule_id_duplicates():
    universal_results = {
        "findings": [
            {
                "rule_id": "UNI-TYPE-001",
                "status": "invalid",
                "column": "price",
                "row": 2,
                "explanation": "Non-numeric price.",
            },
            {
                "rule_id": "UNI_DUPLICATE_ROW",
                "status": "invalid",
                "column": "dataset",
                "row": 4,
                "explanation": "Duplicate record.",
            },
        ]
    }
    metadata = {"row_count": 4, "column_count": 2, "columns": ["order_id", "price"]}
    profile_results = {
        "columns": {
            "order_id": {"row_count": 4, "missing_count": 0, "mean": 2.5, "std": 1.29},
            "price": {"row_count": 4, "missing_count": 1, "mean": 100.0, "std": 10.0},
        },
        "anomalies": [
            {
                "rule_id": "PROF_IQR_OUTLIER",
                "status": "Warning",
                "column": "price",
                "row": 3,
                "observed_value": 9999.0,
                "explanation": "Possible outlier.",
            }
        ],
    }

    result = calculate_quality_metrics(
        universal_results=universal_results,
        profile_results=profile_results,
        metadata=metadata,
    )
    # Clean column order_id must still appear in summaries and denominators.
    cols = {c["column"] for c in result["column_summaries"]}
    assert cols == {"order_id", "price"}
    assert result["cell_distribution"]["eligible_cells"] == 8
    assert result["cell_distribution"]["valid_cells"] == 7
    assert result["cell_distribution"]["invalid_cells"] == 1

    # Duplicate detected from rule_id even without category="duplicate".
    assert result["metrics"]["uniqueness"]["duplicate_records"] == 1
    assert result["metrics"]["uniqueness"]["percentage"] == 75.0

    # Anomaly rate uses numeric non-missing observations (4 + 3 = 7).
    assert result["metrics"]["anomaly_rate"]["denominator"] == 7
