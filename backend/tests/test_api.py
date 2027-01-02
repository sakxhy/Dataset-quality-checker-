"""API integration tests for Member 4's FastAPI backend.

Mocks Member 1, 2, and 3 modules in-memory so we test Member 4's API wiring,
error handling, semantic confirmation flow, and report downloads without
writing code for any other member.
"""

import importlib.util
import io
import sys
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import main as api_main

client = TestClient(api_main.app)


def _mock_registry(with_domain: bool = True):
    sample_df = pd.DataFrame(
        {
            "order_id": [1, 2, 3, 4],
            "price": [10.0, -5.0, 20.0, 999.0],
        }
    )

    def fake_load(file_path):
        return sample_df.copy(), {
            "filename": "orders.csv",
            "format": "csv",
            "row_count": 4,
            "column_count": 2,
        }

    def fake_universal(df, expected_types=None):
        return {
            "cell_classifications": {
                "order_id": {"valid": 4, "invalid": 0, "missing": 0},
                "price": {"valid": 3, "invalid": 1, "missing": 0},
            },
            "findings": [
                {
                    "rule_id": "UNI-RANGE-001",
                    "status": "invalid",
                    "column": "price",
                    "row": 2,
                    "value": -5.0,
                    "explanation": "Value failed basic range check.",
                }
            ],
            "duplicate_rows": {"duplicate_row_count": 0, "evaluated_rows": 4},
            "consistency_checks": {"passed_rows": 4, "evaluated_rows": 4},
        }

    def fake_profile(df):
        return {
            "columns": {
                "price": {"dtype": "float64", "numeric_count": 4, "missing_count": 0}
            },
            "anomalies": [
                {
                    "rule_id": "PROF-IQR-001",
                    "status": "warning",
                    "column": "price",
                    "row": 4,
                    "value": 999.0,
                    "explanation": "Possible statistical outlier.",
                }
            ],
            "evaluated_observations": 4,
        }

    def fake_semantics(df):
        return {
            "suggestions": [
                {
                    "column": "price",
                    "suggested_type": "unit_price",
                    "confidence": 0.65,
                    "needs_confirmation": True,
                    "status": "uncertain",
                    "reason": "Ambiguous numeric column; confirm meaning.",
                }
            ]
        }

    def fake_domain(df, domain="retail", confirmed_semantics=None):
        return {
            "domain": domain,
            "findings": [
                {
                    "rule_id": "RET-PRICE-001",
                    "status": "invalid",
                    "column": "price",
                    "row": 2,
                    "value": -5.0,
                    "explanation": "Retail price cannot be negative.",
                }
            ],
        }

    mapping = {
        ("modules.data_loader", "load_dataset", "Member 1"): fake_load,
        ("modules.universal_checks", "run_universal_checks", "Member 2"): fake_universal,
        ("modules.profiler", "profile_dataset", "Member 3"): fake_profile,
        ("modules.semantic_engine", "detect_semantics", "Member 3"): fake_semantics,
    }
    if with_domain:
        mapping[("modules.domain_rules.retail", "run_domain_rules", "Member 3")] = fake_domain

    def fake_get_callable(mod_path, fn_name, owner):
        return mapping.get((mod_path, fn_name, owner))

    return fake_get_callable


def test_health_endpoint_reports_member_modules():
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["modules"]["member4_quality_metrics"]["available"] is True
    assert body["modules"]["member4_report_generator"]["available"] is True


def test_analyze_rejects_unsupported_extension():
    response = client.post(
        "/api/analyze",
        files={"file": ("notes.txt", io.BytesIO(b"hello"), "text/plain")},
    )
    assert response.status_code == 400
    assert "Unsupported file format" in response.json()["detail"]


def test_analyze_returns_503_when_teammate_modules_missing():
    with patch.object(api_main, "_get_callable", return_value=None):
        response = client.post(
            "/api/analyze",
            files={"file": ("data.csv", io.BytesIO(b"a,b\n1,2\n"), "text/csv")},
        )
    assert response.status_code == 503
    assert "Member 1 module is not integrated yet" in response.json()["detail"]


def test_full_analyze_confirm_and_report_flow():
    with patch.object(api_main, "_get_callable", side_effect=_mock_registry(with_domain=True)):
        # 1. Analyze without domain selected (semantic guesses shouldn't trigger retail rules)
        res = client.post(
            "/api/analyze",
            files={"file": ("orders.csv", io.BytesIO(b"order_id,price\n1,10\n"), "text/csv")},
        )
        assert res.status_code == 200
        body = res.json()
        analysis_id = body["analysis_id"]
        assert body["metadata"]["filename"] == "orders.csv"
        assert body["metrics"]["metrics"]["completeness"]["percentage"] == 100.0
        assert body["domain_results"] is None

        # 2. Confirm semantic meanings and enable retail domain rules
        confirm = client.post(
            f"/api/analysis/{analysis_id}/confirm-semantics",
            json={"confirmed_semantics": {"price": "unit_price"}, "domain": "retail"},
        )
        assert confirm.status_code == 200
        updated = confirm.json()
        assert updated["confirmed_semantics"] == {"price": "unit_price"}
        assert updated["domain_results"]["domain"] == "retail"
        assert updated["metrics"]["domain_summary"]["violation_count"] == 1
        # Universal validity stays 87.5% (7 / 8), unaffected by retail rule count.
        assert updated["metrics"]["metrics"]["validity"]["percentage"] == 87.5

    # 3. Download CSV, Excel, and PDF reports
    for fmt, expected_prefix in [
        ("csv", b"Universal Dataset Quality Analyzer"),
        ("excel", b"PK"),
        ("pdf", b"%PDF"),
    ]:
        report = client.get(f"/api/analysis/{analysis_id}/report?format={fmt}")
        assert report.status_code == 200
        assert report.content.startswith(expected_prefix)


def test_member3_contract_normalization_column_map_and_non_finite_json():
    """Verify real Member 3 output shapes work seamlessly through FastAPI."""
    captured: dict[str, object] = {}
    sample_df = pd.DataFrame(
        {
            "col_a": [10.0, 20.0, 30.0, 999.0],
            "col_b": [2.0, 3.0, 4.0, 1.0],
            "col_c": [20.0, 60.0, 120.0, 999.0],
            "note": ["ok", "ok", "ok", "ok"],
        }
    )

    def fake_load(_file_path):
        return sample_df.copy(), {
            "filename": "retail_m3.csv",
            "format": "csv",
            "row_count": 4,
            "column_count": 4,
            "columns": ["col_a", "col_b", "col_c", "note"],
        }

    def fake_universal(_df, expected_types=None):
        return {
            "findings": [
                {
                    "rule_id": "UNI-RANGE-001",
                    "status": "invalid",
                    "column": "col_a",
                    "row": 0,
                    "observed_value": 10.0,
                    "explanation": "Check value < 0 and A & B.",
                }
            ]
        }

    def fake_profile(_df):
        return {
            "row_count": 4,
            "column_count": 4,
            "columns": {
                "col_a": {
                    "dtype": "float64",
                    "row_count": 4,
                    "missing_count": 0,
                    "mean": float("inf"),
                    "median": 25.0,
                    "std": float("nan"),
                },
                "note": {
                    "dtype": "object",
                    "row_count": 4,
                    "missing_count": 0,
                },
            },
            "anomalies": [
                {
                    "rule_id": "PROF_IQR_OUTLIER",
                    "status": "Warning",
                    "column": "col_a",
                    "row": 3,
                    "observed_value": 999.0,
                    "explanation": "Potential statistical outlier above Q3 + 1.5*IQR.",
                }
            ],
        }

    def fake_semantics(_df, confirmed_mappings=None):
        captured["confirmed_mappings"] = confirmed_mappings
        if confirmed_mappings and "col_a" in confirmed_mappings:
            return {
                "suggestions": {
                    "col_a": {
                        "concept": confirmed_mappings["col_a"],
                        "confidence": 1.0,
                        "confirmed": True,
                        "source": "user_confirmed",
                        "candidates": [("price", 1.0), ("quantity", 0.0)],
                    }
                },
                "confirmed_mappings": dict(confirmed_mappings),
                "needs_confirmation": [],
                "conflicts": [],
                "relationship_hints": {},
            }
        return {
            "suggestions": {
                "col_a": {
                    "concept": "price",
                    "confidence": 0.5,
                    "confirmed": False,
                    "source": "relationship+name",
                    "candidates": [("price", 0.5), ("quantity", 0.25)],
                }
            },
            "confirmed_mappings": {},
            "needs_confirmation": ["col_a"],
            "conflicts": [
                {
                    "column": "col_a",
                    "candidates": ["price", "quantity"],
                    "explanation": "Ambiguous semantic match.",
                }
            ],
            "relationship_hints": {"col_a": "price"},
        }

    def fake_domain(_df, domain="retail", column_map=None):
        captured["domain"] = domain
        captured["column_map"] = column_map
        if domain != "retail":
            raise ValueError(f"Unsupported domain '{domain}'.")
        return {
            "domain": domain,
            "findings": [
                {
                    "rule_id": "RETAIL_PRICE_NEGATIVE",
                    "status": "Invalid",
                    "column": "col_a",
                    "row": 1,
                    "observed_value": -5.0,
                    "explanation": "Price must be non-negative.",
                }
            ],
            "violation_count": 1,
        }

    mapping = {
        ("modules.data_loader", "load_dataset", "Member 1"): fake_load,
        ("modules.universal_checks", "run_universal_checks", "Member 2"): fake_universal,
        ("modules.profiler", "profile_dataset", "Member 3"): fake_profile,
        ("modules.semantic_engine", "detect_semantics", "Member 3"): fake_semantics,
        ("modules.domain_rules.retail", "run_domain_rules", "Member 3"): fake_domain,
    }

    with patch.object(api_main, "_get_callable", side_effect=lambda m, f, o: mapping.get((m, f, o))):
        res = client.post(
            "/api/analyze",
            files={"file": ("retail_m3.csv", io.BytesIO(b"col_a,col_b\n1,2\n"), "text/csv")},
        )
        assert res.status_code == 200
        body = res.json()
        analysis_id = body["analysis_id"]

        # inf and NaN are sanitized to null for strict JSON compliance.
        assert body["profile"]["columns"]["col_a"]["mean"] is None
        assert body["profile"]["columns"]["col_a"]["std"] is None

        # Member 3's observed_value is normalized to canonical value.
        assert body["profile"]["anomalies"][0]["value"] == 999.0

        # Member 3's dict suggestions are normalized to a list with conflict reason.
        assert isinstance(body["semantics"]["suggestions"], list)
        s0 = body["semantics"]["suggestions"][0]
        assert s0["column"] == "col_a"
        assert s0["suggested_type"] == "price"
        assert s0["needs_confirmation"] is True
        assert s0["reason"] == "Ambiguous semantic match."

        # Confirming WITHOUT domain must NOT auto-enable retail rules.
        confirm_no_domain = client.post(
            f"/api/analysis/{analysis_id}/confirm-semantics",
            json={"confirmed_semantics": {"col_a": "price"}},
        )
        assert confirm_no_domain.status_code == 200
        assert confirm_no_domain.json()["domain_results"] is None
        assert captured["confirmed_mappings"] == {"col_a": "price"}

        # Confirming WITH retail domain passes column_map through cleanly.
        confirm_retail = client.post(
            f"/api/analysis/{analysis_id}/confirm-semantics",
            json={"confirmed_semantics": {"col_a": "price"}, "domain": "retail"},
        )
        assert confirm_retail.status_code == 200
        assert captured["column_map"] == {"col_a": "price"}
        assert confirm_retail.json()["domain_results"]["findings"][0]["value"] == -5.0

        # Unsupported domain returns HTTP 400 rather than 500.
        bad_domain = client.post(
            f"/api/analysis/{analysis_id}/confirm-semantics",
            json={"confirmed_semantics": {"col_a": "price"}, "domain": "healthcare"},
        )
        assert bad_domain.status_code == 400
        assert "Unsupported domain" in bad_domain.json()["detail"]

    # PDF generation must succeed even with '<' and '&' in explanations.
    pdf = client.get(f"/api/analysis/{analysis_id}/report?format=pdf")
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF")


def test_import_error_surfaces_instead_of_missing_module():
    with patch.object(
        api_main,
        "_import_callable",
        return_value=(None, "error", "Missing dependency 'scipy'"),
    ):
        status = api_main.get_module_status()
        assert status["member3_profiler"]["available"] is False
        assert "scipy" in status["member3_profiler"]["error"]

    with patch.object(api_main, "_get_callable", return_value=None), patch.object(
        api_main,
        "_import_callable",
        return_value=(None, "error", "Missing dependency 'scipy'"),
    ):
        res = client.post(
            "/api/analyze",
            files={"file": ("data.csv", io.BytesIO(b"a,b\n1,2\n"), "text/csv")},
        )
        assert res.status_code == 500
        assert "scipy" in res.json()["detail"]


def test_real_member1_loader_integration_with_sample_datasets():
    """Verify Member 1's merged load_dataset integrates cleanly with FastAPI."""
    repo_root = Path(__file__).resolve().parents[2]
    from modules.data_loader import load_dataset

    def fake_universal(df, expected_types=None):
        return {"findings": [], "duplicate_rows": {"duplicate_row_count": 0, "evaluated_rows": len(df)}}

    def fake_profile(df):
        return {"columns": {c: {"dtype": str(df[c].dtype)} for c in df.columns}, "anomalies": []}

    def fake_semantics(df, confirmed_mappings=None):
        return {"suggestions": {}}

    mapping = {
        ("modules.data_loader", "load_dataset", "Member 1"): load_dataset,
        ("modules.universal_checks", "run_universal_checks", "Member 2"): fake_universal,
        ("modules.profiler", "profile_dataset", "Member 3"): fake_profile,
        ("modules.semantic_engine", "detect_semantics", "Member 3"): fake_semantics,
    }

    with patch.object(api_main, "_get_callable", side_effect=lambda m, f, o: mapping.get((m, f, o))):
        for sample_name, content_type in [
            ("sample_dataset.csv", "text/csv"),
            (
                "sample_dataset.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ),
        ]:
            sample_bytes = (repo_root / "data" / sample_name).read_bytes()
            res = client.post(
                "/api/analyze",
                files={"file": (sample_name, io.BytesIO(sample_bytes), content_type)},
            )
            assert res.status_code == 200
            body = res.json()
            assert body["metadata"]["filename"] == sample_name
            assert body["metadata"]["row_count"] == 50
            assert body["metadata"]["column_count"] == 8
            # All 8 columns appear in column summaries even with zero universal findings.
            assert len(body["metrics"]["column_summaries"]) == 8


SAMPLE_DATASETS = [
    ("sample_dataset.csv", "text/csv"),
    (
        "sample_dataset.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ),
]


def _assert_e2e_sample_flow(sample_name: str, content_type: str) -> None:
    repo_root = Path(__file__).resolve().parents[2]
    sample_bytes = (repo_root / "data" / sample_name).read_bytes()

    analyze = client.post(
        "/api/analyze",
        files={"file": (sample_name, io.BytesIO(sample_bytes), content_type)},
    )
    assert analyze.status_code == 200, analyze.text
    body = analyze.json()
    analysis_id = body["analysis_id"]
    assert body["metadata"]["filename"] == sample_name
    assert body["metadata"]["row_count"] == 50
    assert body["metadata"]["column_count"] == 8
    assert len(body["metrics"]["column_summaries"]) == 8
    assert isinstance(body["semantics"]["suggestions"], list)
    assert body["domain_results"] is None
    assert body["metrics"]["metrics"]["anomaly_rate"]["denominator"] > 0

    for anomaly in body["profile"]["anomalies"]:
        assert "value" in anomaly

    # Confirming without domain keeps domain rules off.
    confirm_plain = client.post(
        f"/api/analysis/{analysis_id}/confirm-semantics",
        json={"confirmed_semantics": {"unit_price": "price", "quantity": "quantity"}},
    )
    assert confirm_plain.status_code == 200, confirm_plain.text
    assert confirm_plain.json()["domain_results"] is None

    # Confirming with domain="retail" forwards column_map into Member 3's retail rules.
    confirm_retail = client.post(
        f"/api/analysis/{analysis_id}/confirm-semantics",
        json={
            "confirmed_semantics": {
                "unit_price": "price",
                "quantity": "quantity",
                "currency": "currency",
                "order_status": "order_status",
                "order_total": "order_total",
            },
            "domain": "retail",
        },
    )
    assert confirm_retail.status_code == 200, confirm_retail.text
    retail_body = confirm_retail.json()
    assert retail_body["domain_results"]["domain"] == "retail"
    assert retail_body["domain_results"]["violation_count"] > 0
    for finding in retail_body["domain_results"]["findings"]:
        assert "value" in finding

    for fmt, prefix in [
        ("csv", b"Universal Dataset Quality Analyzer Report"),
        ("excel", b"PK"),
        ("pdf", b"%PDF"),
    ]:
        report = client.get(f"/api/analysis/{analysis_id}/report?format={fmt}")
        assert report.status_code == 200, f"{sample_name} {fmt}: {report.text}"
        assert report.content.startswith(prefix)


def test_unmocked_health_reports_integrated_modules():
    """Verify real module discovery with no mocks applied."""
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    modules = body["modules"]
    for key in [
        "member1_data_loader",
        "member3_profiler",
        "member3_semantic_engine",
        "member3_retail_rules",
        "member4_quality_metrics",
        "member4_report_generator",
    ]:
        assert modules[key]["available"] is True, f"{key} unavailable: {modules[key]}"
        assert "error" not in modules[key]

    if importlib.util.find_spec("modules.universal_checks") is None:
        assert "modules.universal_checks.run_universal_checks" in body["missing_modules"]
        sample_path = Path(__file__).resolve().parents[2] / "data" / "sample_dataset.csv"
        analyze = client.post(
            "/api/analyze",
            files={"file": ("sample_dataset.csv", io.BytesIO(sample_path.read_bytes()), "text/csv")},
        )
        assert analyze.status_code == 503
        assert "Member 2" in analyze.json()["detail"]


def test_real_members_1_3_4_pipeline_on_sample_datasets():
    """Run real Members 1, 3, and 4 end-to-end on CSV and Excel sample datasets.

    Uses Member 2's real module when available; otherwise substitutes an empty
    stub solely for the missing ``modules.universal_checks`` adapter.
    """
    if importlib.util.find_spec("modules.universal_checks") is not None:
        for sample_name, content_type in SAMPLE_DATASETS:
            _assert_e2e_sample_flow(sample_name, content_type)
        return

    real_get_callable = api_main._get_callable

    def stub_only_member2(mod_path: str, fn_name: str, owner: str):
        if mod_path == "modules.universal_checks" and fn_name == "run_universal_checks":
            return lambda df, expected_types=None: {
                "findings": [],
                "duplicate_rows": {"duplicate_row_count": 0, "evaluated_rows": len(df)},
            }
        return real_get_callable(mod_path, fn_name, owner)

    with patch.object(api_main, "_get_callable", side_effect=stub_only_member2):
        for sample_name, content_type in SAMPLE_DATASETS:
            _assert_e2e_sample_flow(sample_name, content_type)


def test_unmocked_full_pipeline_sample_datasets():
    """Fully unmocked E2E test across Members 1-4 on CSV and Excel samples."""
    if importlib.util.find_spec("modules.universal_checks") is None:
        pytest.skip(
            "Member 2 blocker: backend/modules/universal_checks.py is not integrated yet."
        )

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["missing_modules"] == []

    for sample_name, content_type in SAMPLE_DATASETS:
        _assert_e2e_sample_flow(sample_name, content_type)
