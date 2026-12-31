"""Run core data-quality checks on a CSV file and print the findings."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

import numpy as np
import pandas as pd


DEFAULT_DATASET = Path(__file__).parent / "data" / "sample_dataset.csv"
MIN_OUTLIER_SAMPLE_SIZE = 4


class RuleRegistry:
    """A reusable registry of named validation rules."""

    def __init__(self) -> None:
        self._rules: dict[str, dict[str, Any]] = {}

    def register(self, name: str, rule: dict[str, Any] | Callable[..., Any]) -> None:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Rule name must be a non-empty string.")
        if not callable(rule) and not isinstance(rule, dict):
            raise TypeError("Rule must be a callable or a rule configuration dictionary.")
        self._rules[name] = rule if callable(rule) else dict(rule)

    def get(self, name: str) -> dict[str, Any] | Callable[..., Any] | None:
        return self._rules.get(name)

    def unregister(self, name: str) -> None:
        self._rules.pop(name, None)

    def names(self) -> tuple[str, ...]:
        return tuple(self._rules)


RULE_REGISTRY = RuleRegistry()


def register_rule(name: str, rule: dict[str, Any] | Callable[..., Any]) -> None:
    """Register a reusable rule in the global rule registry."""
    RULE_REGISTRY.register(name, rule)


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and np.isnan(value):
        return True
    if pd.isna(value):
        return True
    if isinstance(value, str) and not value.strip():
        return True
    return False


def _finding(
    row: int,
    column: str,
    value: Any,
    rule: str,
    status: str,
    explanation: str,
) -> dict[str, Any]:
    return {
        "row": int(row),
        "column": str(column),
        "value": value,
        "rule": rule,
        "status": status,
        "explanation": explanation,
    }


def _configured_rules(
    rules: Mapping[str, Any] | Iterable[Mapping[str, Any]] | None,
) -> list[dict[str, Any]]:
    if rules is None:
        return []
    if isinstance(rules, Mapping):
        return [
            {"name": str(name), "column": str(name), **(dict(config) if isinstance(config, dict) else {"type": str(config)})}
            if isinstance(config, dict)
            else {"name": str(name), "column": str(name), "type": str(config)}
            for name, config in rules.items()
        ]
    return [dict(rule) for rule in rules]


def analyze_dataframe(
    df: pd.DataFrame,
    *,
    rules: Mapping[str, Any] | Iterable[Mapping[str, Any]] | None = None,
    range_rules: Mapping[str, Any] | Iterable[Mapping[str, Any]] | None = None,
    format_rules: Mapping[str, Any] | Iterable[Mapping[str, Any]] | None = None,
    type_rules: Mapping[str, Any] | Iterable[Mapping[str, Any]] | None = None,
    consistency_rules: Mapping[str, Any] | Iterable[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Analyze a dataframe and return structured, row/column-referenced findings."""
    missing: dict[str, int] = {}
    missing_positions: dict[str, list[int]] = {}
    empty_positions: dict[str, list[int]] = {}
    type_inconsistencies: dict[str, list[tuple[int, Any]]] = {}
    format_violations: dict[str, list[tuple[int, Any]]] = {}
    range_violations: dict[str, list[tuple[int, Any]]] = {}
    consistency_violations: list[dict[str, Any]] = []
    outliers: dict[str, dict[str, Any]] = {}
    findings: list[dict[str, Any]] = []
    classified_cells: dict[str, str] = {}

    duplicate_positions = (
        np.flatnonzero(df.duplicated(keep="first").to_numpy()) + 1
    ).tolist()

    for column in df.columns:
        column_name = str(column)
        values = df[column]

        missing_rows = [
            int(position + 1)
            for position, value in enumerate(values.tolist())
            if _is_missing(value)
        ]
        if missing_rows:
            missing[column_name] = len(missing_rows)
            missing_positions[column_name] = missing_rows

        empty_rows = [
            int(position + 1)
            for position, value in enumerate(values.tolist())
            if isinstance(value, str) and not value.strip()
        ]
        if empty_rows:
            empty_positions[column_name] = empty_rows

        for row in missing_rows:
            value = values.iloc[row - 1]
            findings.append(
                _finding(
                    row,
                    column_name,
                    value,
                    "missing",
                    "Missing",
                    "Value is null or empty.",
                )
            )

        numeric_values = pd.to_numeric(values, errors="coerce")
        observed = values.map(lambda value: not _is_missing(value))
        parsed_numeric = numeric_values.notna()

        if parsed_numeric.any() and (observed & ~parsed_numeric).any():
            positions = np.flatnonzero((observed & ~parsed_numeric).to_numpy())
            type_inconsistencies[column_name] = [
                (int(position + 1), values.iloc[position])
                for position in positions
            ]
            for position in positions:
                row = int(position + 1)
                value = values.iloc[position]
                findings.append(
                    _finding(
                        row,
                        column_name,
                        value,
                        "numeric_type",
                        "Invalid",
                        "Value is not numeric in a column with numeric values.",
                    )
                )

        finite_values = numeric_values[np.isfinite(numeric_values)].to_numpy(
            dtype=float
        )
        if finite_values.size >= MIN_OUTLIER_SAMPLE_SIZE:
            lower_quartile, upper_quartile = np.percentile(
                finite_values, [25, 75]
            )
            interquartile_range = upper_quartile - lower_quartile
            lower_bound = lower_quartile - 1.5 * interquartile_range
            upper_bound = upper_quartile + 1.5 * interquartile_range
            outlier_mask = (
                numeric_values.notna()
                & np.isfinite(numeric_values)
                & ((numeric_values < lower_bound) | (numeric_values > upper_bound))
            )
            positions = np.flatnonzero(outlier_mask.to_numpy())

            if positions.size:
                outliers[column_name] = {
                    "rows": [
                        (int(position + 1), float(numeric_values.iloc[position]))
                        for position in positions
                    ],
                    "lower_bound": float(lower_bound),
                    "upper_bound": float(upper_bound),
                }

    def resolve_rule(rule_name: str) -> dict[str, Any] | Callable[..., Any] | None:
        registered = RULE_REGISTRY.get(rule_name)
        if registered is not None:
            return registered
        if isinstance(rules, Mapping) and rule_name in rules:
            return rules[rule_name]
        return None

    all_rule_configs: list[dict[str, Any]] = []
    all_rule_configs.extend(_configured_rules(rules))
    for config in _configured_rules(range_rules):
        all_rule_configs.append({**config, "rule": "range"})
    for config in _configured_rules(format_rules):
        format_config = dict(config)
        if "pattern" not in format_config and "regex" not in format_config:
            format_config["pattern"] = str(format_config.pop("type", ""))
        all_rule_configs.append({**format_config, "rule": "regex"})
    for config in _configured_rules(type_rules):
        all_rule_configs.append({**config, "rule": str(config.get("type", config.get("rule", "string")))})

    for config in all_rule_configs:
        rule_name = str(config.get("name", config.get("column", "")))
        registered = resolve_rule(rule_name)
        if isinstance(registered, dict):
            config = {**dict(registered), **config}
        column_name = str(config.get("column", config.get("field", rule_name)))
        if column_name not in df.columns:
            continue

        rule_kind = str(config.get("rule", config.get("type", ""))).lower()
        if rule_kind in {"range", "min_max"}:
            minimum = config.get("min", config.get("minimum"))
            maximum = config.get("max", config.get("maximum"))
            for position, value in enumerate(df[column_name].tolist(), start=1):
                if _is_missing(value):
                    continue
                numeric = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
                violation = False
                if pd.isna(numeric):
                    violation = True
                    explanation = "Value is not numeric, so it is outside the configured range."
                elif minimum is not None and float(numeric) < float(minimum):
                    violation = True
                    explanation = f"Value is below minimum {minimum}."
                elif maximum is not None and float(numeric) > float(maximum):
                    violation = True
                    explanation = f"Value is above maximum {maximum}."
                else:
                    explanation = ""
                if violation:
                    range_violations.setdefault(column_name, []).append((position, value))
                    findings.append(
                        _finding(
                            position,
                            column_name,
                            value,
                            rule_name or "range",
                            "Invalid",
                            explanation,
                        )
                    )

        elif rule_kind in {"regex", "pattern", "format"}:
            pattern = str(config.get("pattern", config.get("regex", "")))
            try:
                compiled = re.compile(pattern)
            except re.error as exc:
                raise ValueError(f"Invalid regular expression for rule '{rule_name}': {exc}") from exc
            for position, value in enumerate(df[column_name].tolist(), start=1):
                if _is_missing(value):
                    continue
                if compiled.fullmatch(str(value)) is None:
                    format_violations.setdefault(column_name, []).append((position, value))
                    findings.append(
                        _finding(
                            position,
                            column_name,
                            value,
                            rule_name or "format",
                            "Invalid",
                            f"Value does not match required format: {pattern}.",
                        )
                    )

        elif rule_kind in {"integer", "number", "numeric", "string", "boolean", "date"}:
            for position, value in enumerate(df[column_name].tolist(), start=1):
                if _is_missing(value):
                    continue
                valid = True
                explanation = ""
                if rule_kind in {"integer", "number", "numeric"}:
                    numeric = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
                    valid = not pd.isna(numeric)
                    if rule_kind == "integer" and valid:
                        valid = float(numeric).is_integer()
                    explanation = f"Value is not of the required {rule_kind} type."
                elif rule_kind == "boolean":
                    valid = str(value).strip().lower() in {"true", "false", "yes", "no", "0", "1"}
                    explanation = "Value is not a recognized boolean."
                elif rule_kind == "date":
                    valid = not pd.isna(pd.to_datetime(pd.Series([value]), errors="coerce").iloc[0])
                    explanation = "Value is not a valid date."
                else:
                    valid = isinstance(value, str)
                    explanation = "Value is not a string."
                if not valid:
                    type_inconsistencies.setdefault(column_name, []).append((position, value))
                    findings.append(
                        _finding(
                            position,
                            column_name,
                            value,
                            rule_name or f"{rule_kind}_type",
                            "Invalid",
                            explanation,
                        )
                    )

    if consistency_rules is not None:
        consistency_configs = (
            [{"name": str(name), **(dict(value) if isinstance(value, dict) else {"callable": value})}
             for name, value in consistency_rules.items()]
            if isinstance(consistency_rules, Mapping)
            else [dict(rule) for rule in consistency_rules]
        )
        for config in consistency_configs:
            name = str(config.get("name", "consistency"))
            callable_rule = config.get("callable")
            left = config.get("left")
            right = config.get("right")
            operator = str(config.get("operator", "")).lower()
            for position in range(len(df)):
                row = position + 1
                violation = False
                explanation = str(config.get("explanation", f"Failed consistency rule '{name}'."))
                if callable(callable_rule):
                    try:
                        violation = not bool(callable_rule(df.iloc[position]))
                    except Exception as exc:
                        violation = True
                        explanation = f"Consistency rule could not be evaluated: {exc}"
                elif left and right:
                    left_value = df.iloc[position][left]
                    right_value = df.iloc[position][right]
                    if _is_missing(left_value) or _is_missing(right_value):
                        continue
                    try:
                        left_number = pd.to_numeric(pd.Series([left_value]), errors="coerce").iloc[0]
                        right_number = pd.to_numeric(pd.Series([right_value]), errors="coerce").iloc[0]
                        lv = float(left_number) if not pd.isna(left_number) else left_value
                        rv = float(right_number) if not pd.isna(right_number) else right_value
                        violation = {
                            "<": lv >= rv,
                            "lt": lv >= rv,
                            "<=": lv > rv,
                            "lte": lv > rv,
                            "=": lv != rv,
                            "==": lv != rv,
                            "!=": lv == rv,
                            ">=": lv < rv,
                            "gte": lv < rv,
                            ">": lv <= rv,
                            "gt": lv <= rv,
                        }.get(operator, True)
                    except (TypeError, ValueError):
                        violation = True
                else:
                    registered = RULE_REGISTRY.get(name)
                    if callable(registered):
                        try:
                            violation = not bool(registered(df.iloc[position]))
                        except Exception as exc:
                            violation = True
                            explanation = f"Consistency rule could not be evaluated: {exc}"
                    else:
                        continue
                if violation:
                    columns = [str(left), str(right)] if left and right else [
                        str(column) for column in df.columns
                    ]
                    item = _finding(
                        row,
                        ", ".join(columns),
                        {"left": df.iloc[position].get(left) if left else None,
                         "right": df.iloc[position].get(right) if right else None},
                        name,
                        "Invalid",
                        explanation,
                    )
                    consistency_violations.append(item)
                    findings.append(item)

    duplicate_issues = [
        _finding(
            int(row),
            "*",
            df.iloc[row - 1].to_dict(),
            "duplicate",
            "Invalid",
            "Record duplicates an earlier record.",
        )
        for row in duplicate_positions
    ]
    findings.extend(duplicate_issues)

    invalid_references = {
        (int(item["row"]), str(item["column"]))
        for item in findings
        if item["status"] == "Invalid"
    }

    for row_position, (_, row_values) in enumerate(df.iterrows(), start=1):
        for column in df.columns:
            column_name = str(column)
            value = row_values[column]
            if _is_missing(value):
                classified_cells[f"{row_position}:{column_name}"] = "Missing"
            elif (row_position, column_name) in invalid_references:
                classified_cells[f"{row_position}:{column_name}"] = "Invalid"
            elif any(
                item["row"] == row_position
                and item["status"] == "Invalid"
                and column_name in str(item["column"]).split(", ")
                for item in findings
            ):
                classified_cells[f"{row_position}:{column_name}"] = "Invalid"
            else:
                classified_cells[f"{row_position}:{column_name}"] = "Valid"

    return {
        "missing": missing,
        "missing_positions": missing_positions,
        "empty_positions": empty_positions,
        "duplicate_positions": duplicate_positions,
        "duplicate_records": duplicate_issues,
        "type_inconsistencies": type_inconsistencies,
        "format_violations": format_violations,
        "range_violations": range_violations,
        "consistency_violations": consistency_violations,
        "outliers": outliers,
        "findings": findings,
        "classified_cells": classified_cells,
        "cell_status": classified_cells,
        "cell_classifications": [
            {
                "row": int(reference.split(":", 1)[0]),
                "column": reference.split(":", 1)[1],
                "status": status,
            }
            for reference, status in classified_cells.items()
        ],
    }


def print_report(df: pd.DataFrame, results: dict[str, Any], dataset: Path) -> None:
    """Print a human-readable summary of the checks."""
    print(f"Dataset: {dataset}")
    print(f"Shape: {len(df)} rows x {len(df.columns)} columns")

    print("\nMissing values:")
    missing_positions = results.get("missing_positions", {})
    empty_positions = results.get("empty_positions", {})
    if results["missing"] or empty_positions:
        for column, count in results["missing"].items():
            rows = missing_positions.get(column, [])
            print(
                f"  {column}: {count} "
                f"(data rows: {', '.join(map(str, rows))})"
            )
        for column, rows in empty_positions.items():
            if column not in results["missing"]:
                print(
                    f"  {column}: {len(rows)} empty value(s) "
                    f"(data rows: {', '.join(map(str, rows))})"
                )
    else:
        print("  None found.")

    print("\nDuplicate records:")
    positions = results["duplicate_positions"]
    if positions:
        print(f"  {len(positions)} duplicate row(s) after the first occurrence.")
        print(f"  Data row positions (1-based): {', '.join(map(str, positions))}")
    else:
        print("  None found.")

    print("\nInconsistent data types:")
    inconsistencies = results["type_inconsistencies"]
    if inconsistencies:
        print("  Non-numeric values in columns that contain numeric values:")
        for column, items in inconsistencies.items():
            details = ", ".join(
                f"row {row}={value!r}" for row, value in items
            )
            print(f"  {column}: {details}")
    else:
        print("  None found.")

    print("\nFormat violations:")
    format_violations = results.get("format_violations", {})
    if format_violations:
        for column, items in format_violations.items():
            details = ", ".join(
                f"row {row}={value!r}" for row, value in items
            )
            print(f"  {column}: {details}")
    else:
        print("  None found.")

    print("\nRange violations:")
    range_violations = results.get("range_violations", {})
    if range_violations:
        for column, items in range_violations.items():
            details = ", ".join(
                f"row {row}={value!r}" for row, value in items
            )
            print(f"  {column}: {details}")
    else:
        print("  None found.")

    print("\nConsistency violations:")
    consistency_violations = results.get("consistency_violations", [])
    if consistency_violations:
        for finding in consistency_violations:
            print(
                f"  row {finding['row']}, column(s) {finding['column']}: "
                f"{finding['explanation']}"
            )
    else:
        print("  None found.")

    print("\nNumerical outliers (IQR method):")
    outliers = results["outliers"]
    if outliers:
        for column, findings in outliers.items():
            details = ", ".join(
                f"row {row}={value:g}" for row, value in findings["rows"]
            )
            print(
                f"  {column}: {details} "
                f"(bounds: {findings['lower_bound']:g} to "
                f"{findings['upper_bound']:g})"
            )
    else:
        print(
            "  None found (columns need at least "
            f"{MIN_OUTLIER_SAMPLE_SIZE} numeric values)."
        )


def main(argv: list[str] | None = None) -> int:
    """Load a CSV file, run the checks, and display their results."""
    parser = argparse.ArgumentParser(
        description="Check a CSV dataset for common data-quality issues."
    )
    parser.add_argument(
        "dataset",
        nargs="?",
        type=Path,
        default=DEFAULT_DATASET,
        help=f"CSV file to check (default: {DEFAULT_DATASET})",
    )
    parser.add_argument(
        "--rules",
        type=Path,
        help="Optional JSON file containing range_rules, format_rules, type_rules, and consistency_rules.",
    )
    args = parser.parse_args(argv)

    try:
        df = pd.read_csv(args.dataset, low_memory=False)
    except (OSError, UnicodeDecodeError, pd.errors.ParserError) as exc:
        print(f"Error reading {args.dataset}: {exc}", file=sys.stderr)
        return 1

    rule_config: dict[str, Any] = {}
    if args.rules:
        try:
            rule_config = json.loads(args.rules.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            print(f"Error reading rule configuration {args.rules}: {exc}", file=sys.stderr)
            return 1
        if not isinstance(rule_config, dict):
            print(
                f"Error reading rule configuration {args.rules}: "
                "top-level JSON value must be an object.",
                file=sys.stderr,
            )
            return 1

    try:
        results = analyze_dataframe(
            df,
            rules=rule_config.get("rules"),
            range_rules=rule_config.get("range_rules"),
            format_rules=rule_config.get("format_rules"),
            type_rules=rule_config.get("type_rules"),
            consistency_rules=rule_config.get("consistency_rules"),
        )
    except ValueError as exc:
        print(f"Error validating rule configuration: {exc}", file=sys.stderr)
        return 1
    print_report(df, results, args.dataset)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())