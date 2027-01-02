"""Quality Metrics Engine (Member 4).

Calculates independent dataset quality metrics from the outputs produced by
Members 1, 2, and 3 without duplicating their validation or profiling logic.

Design rules followed:
- No arbitrary weighted/composite quality score.
- Missing values are kept separate from invalid values.
- Statistical anomalies (outliers) are tracked as warnings, not invalid cells.
- Non-applicable and unevaluated checks are excluded from relevant denominators.
- Domain-specific violations stay separate from universal quality percentages.
"""

from __future__ import annotations

from collections import defaultdict
import re
from typing import Any


_DUPLICATE_RULE_RE = re.compile(r"(?:^|[_\-\s])dup(?:licate)?s?(?:$|[_\-\s])", re.IGNORECASE)


def _is_duplicate_finding(finding: dict[str, Any]) -> bool:
    """Detect duplicate-row findings whether tagged via category or rule_id."""
    category = str(finding.get("category") or "").strip().lower()
    if category in {"duplicate", "duplicates", "uniqueness"}:
        return True
    rule_id = str(finding.get("rule_id") or "")
    return bool(_DUPLICATE_RULE_RE.search(rule_id))


def _anomaly_dedupe_key(item: dict[str, Any]) -> tuple[str, str, Any, str]:
    """Build a canonical key so anomalies aren't double-counted across engines."""
    return (
        str(item.get("rule_id") or ""),
        str(item.get("column") or ""),
        item.get("row"),
        str(item.get("explanation") or ""),
    )


def _safe_percentage(numerator: int | float, denominator: int | float) -> float | None:
    """Return a percentage rounded to 2 decimals, or None if not applicable."""
    if denominator <= 0:
        return None
    return round((numerator / denominator) * 100, 2)


def _normalize_status(status: Any) -> str:
    """Normalize status strings coming from other modules."""
    value = str(status or "").strip().lower()
    if value in {"valid", "pass", "passed", "ok"}:
        return "valid"
    if value in {"invalid", "fail", "failed", "error"}:
        return "invalid"
    if value in {"missing", "empty", "null"}:
        return "missing"
    if value in {"not_applicable", "n/a", "na", "skipped"}:
        return "not_applicable"
    if value in {"unevaluated", "not_evaluated", "pending"}:
        return "unevaluated"
    if value in {"warning", "anomaly", "outlier"}:
        return "warning"
    return value


def _empty_bucket() -> dict[str, int]:
    return {
        "valid": 0,
        "invalid": 0,
        "missing": 0,
        "not_applicable": 0,
        "unevaluated": 0,
    }


def _extract_column_counts(
    universal_results: dict[str, Any],
    metadata: dict[str, Any] | None = None,
) -> dict[str, dict[str, int]]:
    """Build per-column cell status counts from Member 2's output.

    Supports either:
    - per-column summary dicts: {"age": {"valid": 8, "invalid": 1, "missing": 1}}
    - per-cell record lists: [{"column": "age", "row": 1, "status": "valid"}, ...]
    - fallback using findings + dataset dimensions when cell_classifications is absent
    """
    counts: dict[str, dict[str, int]] = defaultdict(_empty_bucket)
    classifications = universal_results.get("cell_classifications")

    if isinstance(classifications, dict) and classifications:
        for column, col_data in classifications.items():
            bucket = counts[str(column)]
            if isinstance(col_data, dict):
                for key, raw_count in col_data.items():
                    status = _normalize_status(key)
                    if status in bucket:
                        bucket[status] += max(0, int(raw_count))
            elif isinstance(col_data, list):
                # Handle {"age": ["valid", "missing", ...]} if Member 2 uses lists.
                for item in col_data:
                    status = _normalize_status(item)
                    if status in bucket:
                        bucket[status] += 1
        return dict(counts)

    if isinstance(classifications, list) and classifications:
        # Deduplicate by (column, row) and make sure missing wins over invalid
        # so missing values are never also counted as type/format errors.
        cell_status: dict[tuple[str, Any], str] = {}
        priority = {
            "missing": 4,
            "invalid": 3,
            "valid": 2,
            "unevaluated": 1,
            "not_applicable": 0,
        }
        for record in classifications:
            if not isinstance(record, dict):
                continue
            column = str(record.get("column", ""))
            row = record.get("row")
            status = _normalize_status(record.get("status"))
            if not column or status not in priority:
                continue
            cell_key = (column, row)
            existing = cell_status.get(cell_key)
            if existing is None or priority[status] > priority[existing]:
                cell_status[cell_key] = status

        for (column, _row), status in cell_status.items():
            counts[column][status] += 1
        return dict(counts)

    # Fallback when only findings + row_count are provided.
    findings = universal_results.get("findings") or []
    row_count = int((metadata or {}).get("row_count") or 0)
    per_cell: dict[tuple[str, Any], str] = {}
    columns_seen: dict[str, None] = {}

    # Seed with known dataset columns so clean columns with zero findings are
    # never dropped from column summaries or dataset-wide denominators.
    for col in (metadata or {}).get("columns") or []:
        if col is not None and str(col):
            columns_seen[str(col)] = None

    for finding in findings:
        if not isinstance(finding, dict):
            continue
        column = finding.get("column")
        row = finding.get("row")
        status = _normalize_status(finding.get("status"))
        if not column or str(column).lower() in {"*", "all", "dataset", "row"}:
            continue
        col_name = str(column)
        columns_seen[col_name] = None
        if row is None:
            continue
        cell_key = (col_name, row)
        if status == "missing":
            # Missing always takes precedence over invalid/type errors.
            per_cell[cell_key] = "missing"
        elif status == "invalid" and per_cell.get(cell_key) != "missing":
            per_cell[cell_key] = "invalid"

    for (col_name, _row), status in per_cell.items():
        counts[col_name][status] += 1

    # Fill remaining cells as valid when total row count is known.
    if row_count > 0:
        for col_name in columns_seen:
            flagged = counts[col_name]["missing"] + counts[col_name]["invalid"]
            counts[col_name]["valid"] = max(0, row_count - flagged)

    return dict(counts)


def _extract_anomalies(
    universal_results: dict[str, Any],
    profile_results: dict[str, Any] | None,
) -> tuple[list[dict[str, Any]], int]:
    """Collect deduplicated anomaly warnings and evaluated observation count."""
    anomalies: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str, Any, str]] = set()
    evaluated_observations = 0

    if profile_results:
        raw_anomalies = profile_results.get("anomalies") or []
        for item in raw_anomalies:
            if not isinstance(item, dict):
                continue
            key = _anomaly_dedupe_key(item)
            if key not in seen_keys:
                seen_keys.add(key)
                anomalies.append(item)

        if profile_results.get("evaluated_observations") is not None:
            evaluated_observations = max(0, int(profile_results["evaluated_observations"]))
        else:
            # Sum numeric/evaluated observations reported in column profiles.
            columns = profile_results.get("columns") or {}
            col_iter = columns.values() if isinstance(columns, dict) else columns
            for col_info in col_iter:
                if not isinstance(col_info, dict):
                    continue
                if col_info.get("evaluated_observations") is not None:
                    evaluated_observations += max(0, int(col_info["evaluated_observations"]))
                elif col_info.get("anomaly_evaluated_count") is not None:
                    evaluated_observations += max(0, int(col_info["anomaly_evaluated_count"]))
                elif col_info.get("numeric_count") is not None:
                    evaluated_observations += max(0, int(col_info["numeric_count"]))
                elif (
                    col_info.get("row_count") is not None
                    and col_info.get("missing_count") is not None
                    and ("mean" in col_info or "std" in col_info)
                ):
                    # Member 3's profiler emits mean/std only for numeric columns;
                    # use its non-missing count rather than counting text columns.
                    non_missing = max(0, int(col_info["row_count"]) - int(col_info["missing_count"]))
                    evaluated_observations += non_missing

    # Also include any warning/anomaly findings forwarded inside universal_results.
    for finding in universal_results.get("findings") or []:
        if not isinstance(finding, dict):
            continue
        status = _normalize_status(finding.get("status"))
        category = str(finding.get("category") or "").strip().lower()
        if status == "warning" or category in {"anomaly", "outlier"}:
            key = _anomaly_dedupe_key(finding)
            if key not in seen_keys:
                seen_keys.add(key)
                anomalies.append(finding)

    return anomalies, evaluated_observations


def _extract_row_metrics(
    universal_results: dict[str, Any],
    metadata: dict[str, Any] | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Compute uniqueness and consistency metrics from Member 2's row checks."""
    default_rows = int((metadata or {}).get("row_count") or 0)

    # Uniqueness (duplicate records)
    dup_info = universal_results.get("duplicate_rows")
    if isinstance(dup_info, dict):
        dup_count = max(0, int(dup_info.get("duplicate_row_count", 0)))
        eval_dup_rows = int(dup_info.get("evaluated_rows", default_rows))
    else:
        dup_findings = [
            f
            for f in (universal_results.get("findings") or [])
            if isinstance(f, dict) and _is_duplicate_finding(f)
        ]
        dup_count = len(dup_findings)
        eval_dup_rows = default_rows if dup_info is not False else 0

    non_dup_rows = max(0, eval_dup_rows - dup_count)
    uniqueness = {
        "percentage": _safe_percentage(non_dup_rows, eval_dup_rows),
        "non_duplicate_records": non_dup_rows,
        "duplicate_records": dup_count,
        "evaluated_records": eval_dup_rows,
    }

    # Consistency (cross-column logical checks)
    cons_info = universal_results.get("consistency_checks")
    if isinstance(cons_info, dict):
        eval_cons_rows = max(0, int(cons_info.get("evaluated_rows", 0)))
        if "passed_rows" in cons_info:
            passed_rows = max(0, min(eval_cons_rows, int(cons_info["passed_rows"])))
        else:
            failed_rows = len(cons_info.get("failed_rows") or [])
            passed_rows = max(0, eval_cons_rows - failed_rows)
    else:
        # Consistency checks are excluded (None) if none were evaluated.
        eval_cons_rows = 0
        passed_rows = 0

    consistency = {
        "percentage": _safe_percentage(passed_rows, eval_cons_rows),
        "passed_records": passed_rows,
        "failed_records": max(0, eval_cons_rows - passed_rows),
        "evaluated_records": eval_cons_rows,
    }

    return uniqueness, consistency


def _build_domain_summary(domain_results: dict[str, Any] | None) -> dict[str, Any] | None:
    """Summarize domain-specific violations separately from universal metrics."""
    if not domain_results:
        return None

    findings = [f for f in (domain_results.get("findings") or []) if isinstance(f, dict)]
    by_rule: dict[str, int] = defaultdict(int)
    by_column: dict[str, int] = defaultdict(int)
    violation_count = 0
    warning_count = 0

    for finding in findings:
        status = _normalize_status(finding.get("status"))
        if status == "invalid":
            violation_count += 1
        elif status == "warning":
            warning_count += 1
        rule_id = str(finding.get("rule_id") or "UNKNOWN")
        column = str(finding.get("column") or "dataset")
        by_rule[rule_id] += 1
        by_column[column] += 1

    return {
        "domain": domain_results.get("domain", "retail"),
        "total_findings": len(findings),
        "violation_count": violation_count,
        "warning_count": warning_count,
        "by_rule": dict(by_rule),
        "by_column": dict(by_column),
        "note": "Domain violations are reported separately and excluded from universal quality percentages.",
    }


def calculate_quality_metrics(
    universal_results: dict[str, Any],
    profile_results: dict[str, Any] | None = None,
    domain_results: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Calculate separate overall, column-wise, and domain quality summaries.

    Args:
        universal_results: Output from Member 2's ``run_universal_checks``.
        profile_results: Optional output from Member 3's ``profile_dataset``.
        domain_results: Optional output from Member 3's ``run_domain_rules``.
        metadata: Optional file metadata from Member 1's ``load_dataset``.

    Returns:
        Dictionary with cell distribution, independent quality metrics (no
        arbitrary weighted score), column-wise summaries, finding counts, and
        a separate domain summary.
    """
    column_counts = _extract_column_counts(universal_results, metadata)
    anomalies, anomaly_eval_count = _extract_anomalies(universal_results, profile_results)
    uniqueness, consistency = _extract_row_metrics(universal_results, metadata)

    findings = [f for f in (universal_results.get("findings") or []) if isinstance(f, dict)]

    # Count issues and anomalies per column for column-wise summary.
    issues_by_col: dict[str, int] = defaultdict(int)
    anomalies_by_col: dict[str, int] = defaultdict(int)
    invalid_finding_count = 0
    missing_finding_count = 0

    for finding in findings:
        status = _normalize_status(finding.get("status"))
        col = str(finding.get("column") or "")
        if status == "invalid":
            invalid_finding_count += 1
            if col:
                issues_by_col[col] += 1
        elif status == "missing":
            missing_finding_count += 1
            if col:
                issues_by_col[col] += 1

    for anomaly in anomalies:
        col = str(anomaly.get("column") or "")
        if col:
            anomalies_by_col[col] += 1

    # Aggregate totals across columns while excluding not_applicable cells.
    total_valid = 0
    total_invalid = 0
    total_missing = 0
    total_not_applicable = 0
    total_unevaluated = 0

    column_summaries: list[dict[str, Any]] = []
    for col_name, bucket in column_counts.items():
        valid = bucket["valid"]
        invalid = bucket["invalid"]
        missing = bucket["missing"]
        not_applicable = bucket["not_applicable"]
        unevaluated = bucket["unevaluated"]

        total_valid += valid
        total_invalid += invalid
        total_missing += missing
        total_not_applicable += not_applicable
        total_unevaluated += unevaluated

        eligible = valid + invalid + missing + unevaluated
        evaluated_eligible = valid + invalid + missing
        populated_eligible = valid + invalid + unevaluated
        evaluated_populated = valid + invalid

        column_summaries.append(
            {
                "column": col_name,
                "valid_cells": valid,
                "invalid_cells": invalid,
                "missing_cells": missing,
                "not_applicable_cells": not_applicable,
                "unevaluated_cells": unevaluated,
                "eligible_cells": eligible,
                "valid_percentage": _safe_percentage(valid, eligible),
                "invalid_percentage": _safe_percentage(invalid, eligible),
                "missing_percentage": _safe_percentage(missing, eligible),
                "completeness": _safe_percentage(populated_eligible, eligible),
                "validity": _safe_percentage(valid, evaluated_populated),
                "validation_coverage": _safe_percentage(evaluated_eligible, eligible),
                "issue_count": issues_by_col.get(col_name, 0),
                "anomaly_count": anomalies_by_col.get(col_name, 0),
            }
        )

    eligible_cells = total_valid + total_invalid + total_missing + total_unevaluated
    evaluated_eligible_cells = total_valid + total_invalid + total_missing
    populated_eligible_cells = total_valid + total_invalid + total_unevaluated
    evaluated_populated_cells = total_valid + total_invalid

    # If Member 3 didn't explicitly supply evaluated_observations, fall back to
    # evaluated populated cells only when anomalies were actually scanned.
    if anomaly_eval_count == 0 and anomalies:
        anomaly_eval_count = max(evaluated_populated_cells, len(anomalies))

    # Validation coverage can also honor explicit check counts from Member 2.
    explicit_applicable = universal_results.get("applicable_checks")
    explicit_evaluated = universal_results.get("evaluated_checks")
    if explicit_applicable is not None and explicit_evaluated is not None:
        coverage_pct = _safe_percentage(int(explicit_evaluated), int(explicit_applicable))
    else:
        coverage_pct = _safe_percentage(evaluated_eligible_cells, eligible_cells)

    domain_summary = _build_domain_summary(domain_results)

    return {
        "cell_distribution": {
            "eligible_cells": eligible_cells,
            "populated_eligible_cells": populated_eligible_cells,
            "evaluated_populated_cells": evaluated_populated_cells,
            "evaluated_eligible_cells": evaluated_eligible_cells,
            "valid_cells": total_valid,
            "invalid_cells": total_invalid,
            "missing_cells": total_missing,
            "not_applicable_cells": total_not_applicable,
            "unevaluated_cells": total_unevaluated,
            "valid_percentage": _safe_percentage(total_valid, eligible_cells),
            "invalid_percentage": _safe_percentage(total_invalid, eligible_cells),
            "missing_percentage": _safe_percentage(total_missing, eligible_cells),
        },
        "metrics": {
            "completeness": {
                "percentage": _safe_percentage(populated_eligible_cells, eligible_cells),
                "numerator": populated_eligible_cells,
                "denominator": eligible_cells,
                "formula": "Populated eligible cells / Eligible cells",
            },
            "validity": {
                "percentage": _safe_percentage(total_valid, evaluated_populated_cells),
                "numerator": total_valid,
                "denominator": evaluated_populated_cells,
                "formula": "Valid populated cells / Evaluated populated cells",
            },
            "uniqueness": {
                "percentage": uniqueness["percentage"],
                "numerator": uniqueness["non_duplicate_records"],
                "denominator": uniqueness["evaluated_records"],
                "duplicate_records": uniqueness["duplicate_records"],
                "formula": "Non-duplicate records / Evaluated records",
            },
            "consistency": {
                "percentage": consistency["percentage"],
                "numerator": consistency["passed_records"],
                "denominator": consistency["evaluated_records"],
                "failed_records": consistency["failed_records"],
                "formula": "Records passing logical checks / Evaluated records",
            },
            "anomaly_rate": {
                "percentage": _safe_percentage(len(anomalies), anomaly_eval_count),
                "numerator": len(anomalies),
                "denominator": anomaly_eval_count,
                "formula": "Flagged anomalies / Evaluated observations",
            },
            "validation_coverage": {
                "percentage": coverage_pct,
                "numerator": (
                    int(explicit_evaluated)
                    if explicit_evaluated is not None and explicit_applicable is not None
                    else evaluated_eligible_cells
                ),
                "denominator": (
                    int(explicit_applicable)
                    if explicit_applicable is not None and explicit_evaluated is not None
                    else eligible_cells
                ),
                "formula": "Evaluated eligible checks / Applicable checks",
            },
        },
        "column_summaries": column_summaries,
        "counts": {
            "total_universal_findings": len(findings),
            "invalid_findings": invalid_finding_count,
            "missing_findings": missing_finding_count,
            "anomaly_warnings": len(anomalies),
            "duplicate_row_count": uniqueness["duplicate_records"],
            "domain_violation_count": domain_summary["violation_count"] if domain_summary else 0,
        },
        "domain_summary": domain_summary,
    }
