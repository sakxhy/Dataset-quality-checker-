"""Report Generator (Member 4).

Exports analysis results (dataset metadata, independent quality metrics,
column-wise summaries, detected issues, anomalies, semantic suggestions, and
separate domain violations) as CSV, Excel (.xlsx), or PDF bytes.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


SUPPORTED_FORMATS = {"csv", "excel", "xlsx", "pdf"}


def _fmt_pct(value: Any) -> str:
    if value is None:
        return "N/A"
    return f"{float(value):.2f}%"


def _fmt_val(value: Any) -> str:
    if value is None or value == "":
        return "-"
    return str(value)


def _pdf_text(value: Any) -> str:
    """Escape dynamic text before passing it to ReportLab XML Paragraphs."""
    return escape(_fmt_val(value))


def _get_observed_value(item: dict[str, Any]) -> Any:
    """Read canonical ``value`` or Member 3's ``observed_value`` field."""
    if "value" in item:
        return item.get("value")
    return item.get("observed_value")


def _normalize_semantics(raw_semantics: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Support both normalized list and Member 3 dict semantic suggestions."""
    if not isinstance(raw_semantics, dict):
        return []
    raw_suggestions = raw_semantics.get("suggestions")
    if isinstance(raw_suggestions, list):
        return [item for item in raw_suggestions if isinstance(item, dict)]
    if isinstance(raw_suggestions, dict):
        needs_review = {str(col) for col in (raw_semantics.get("needs_confirmation") or [])}
        conflicts_by_col: dict[str, str] = {}
        for conflict in raw_semantics.get("conflicts") or []:
            if isinstance(conflict, dict) and conflict.get("column") is not None:
                conflicts_by_col[str(conflict["column"])] = str(
                    conflict.get("explanation") or "Ambiguous column meaning."
                )
        items: list[dict[str, Any]] = []
        for col, info in raw_suggestions.items():
            if not isinstance(info, dict):
                continue
            col_name = str(col)
            concept = info.get("concept")
            source = str(info.get("source") or "")
            is_user_confirmed = source == "user_confirmed"
            flagged = (
                col_name in needs_review
                or col_name in conflicts_by_col
                or (bool(concept) and not is_user_confirmed and not info.get("confirmed"))
            )
            status = (
                "confirmed"
                if is_user_confirmed
                else "uncertain"
                if flagged
                else "suggested"
                if concept
                else "unmatched"
            )
            items.append(
                {
                    "column": col_name,
                    "suggested_type": concept,
                    "confidence": info.get("confidence"),
                    "needs_confirmation": False if is_user_confirmed else flagged,
                    "status": status,
                    "reason": conflicts_by_col.get(col_name) or source or "-",
                }
            )
        return items
    return []


def _collect_anomalies(
    profile_anomalies: list[Any],
    universal_findings: list[Any],
) -> list[dict[str, Any]]:
    """Combine profile anomalies and universal warnings without duplicates."""
    merged: list[dict[str, Any]] = []
    seen: set[tuple[str, str, Any, str]] = set()
    for item in profile_anomalies:
        if not isinstance(item, dict):
            continue
        key = (
            str(item.get("rule_id") or ""),
            str(item.get("column") or ""),
            item.get("row"),
            str(item.get("explanation") or ""),
        )
        if key not in seen:
            seen.add(key)
            merged.append(item)
    for item in universal_findings:
        if not isinstance(item, dict):
            continue
        status = str(item.get("status") or "").strip().lower()
        category = str(item.get("category") or "").strip().lower()
        if status == "warning" or category in {"anomaly", "outlier"}:
            key = (
                str(item.get("rule_id") or ""),
                str(item.get("column") or ""),
                item.get("row"),
                str(item.get("explanation") or ""),
            )
            if key not in seen:
                seen.add(key)
                merged.append(item)
    return merged


def _normalize_format(report_format: str) -> str:
    fmt = report_format.strip().lower()
    if fmt == "xlsx":
        return "excel"
    if fmt not in {"csv", "excel", "pdf"}:
        raise ValueError(
            f"Unsupported report format '{report_format}'. Use one of: csv, excel, pdf."
        )
    return fmt


def _extract_sections(analysis_result: dict[str, Any]) -> dict[str, Any]:
    """Pull standardized sections out of the combined API response."""
    metadata = analysis_result.get("metadata") or {}
    metrics_block = analysis_result.get("metrics") or {}
    distribution = metrics_block.get("cell_distribution") or {}
    metrics = metrics_block.get("metrics") or {}
    column_summaries = metrics_block.get("column_summaries") or []
    domain_summary = metrics_block.get("domain_summary")

    universal_findings = (
        (analysis_result.get("universal_checks") or {}).get("findings")
        or analysis_result.get("findings")
        or []
    )
    profile_anomalies = (analysis_result.get("profile") or {}).get("anomalies") or []
    anomalies = _collect_anomalies(profile_anomalies, universal_findings)
    semantics = _normalize_semantics(analysis_result.get("semantics"))
    domain_findings = (analysis_result.get("domain_results") or {}).get("findings") or []

    return {
        "metadata": metadata,
        "distribution": distribution,
        "metrics": metrics,
        "column_summaries": column_summaries,
        "domain_summary": domain_summary,
        "universal_findings": universal_findings,
        "anomalies": anomalies,
        "semantics": semantics,
        "domain_findings": domain_findings,
        "domain_name": (analysis_result.get("domain_results") or {}).get("domain"),
        "generated_at": analysis_result.get("analyzed_at")
        or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
    }


def _generate_csv(sections: dict[str, Any]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)

    meta = sections["metadata"]
    dist = sections["distribution"]
    metrics = sections["metrics"]

    writer.writerow(["Universal Dataset Quality Analyzer Report"])
    writer.writerow(["Generated At", sections["generated_at"]])
    writer.writerow([])

    writer.writerow(["DATASET SUMMARY"])
    writer.writerow(["Filename", _fmt_val(meta.get("filename"))])
    writer.writerow(["Format", _fmt_val(meta.get("format"))])
    writer.writerow(["Rows", _fmt_val(meta.get("row_count"))])
    writer.writerow(["Columns", _fmt_val(meta.get("column_count"))])
    writer.writerow([])

    writer.writerow(["CELL DISTRIBUTION"])
    writer.writerow(["Category", "Count", "Percentage"])
    writer.writerow(["Valid", dist.get("valid_cells", 0), _fmt_pct(dist.get("valid_percentage"))])
    writer.writerow(["Invalid", dist.get("invalid_cells", 0), _fmt_pct(dist.get("invalid_percentage"))])
    writer.writerow(["Missing", dist.get("missing_cells", 0), _fmt_pct(dist.get("missing_percentage"))])
    writer.writerow(["Not Applicable", dist.get("not_applicable_cells", 0), "Excluded"])
    writer.writerow(["Unevaluated", dist.get("unevaluated_cells", 0), "Excluded"])
    writer.writerow([])

    writer.writerow(["QUALITY METRICS (NO ARBITRARY WEIGHTED SCORE)"])
    writer.writerow(["Metric", "Percentage", "Numerator", "Denominator", "Formula"])
    for name, info in metrics.items():
        if not isinstance(info, dict):
            continue
        writer.writerow([
            name.replace("_", " ").title(),
            _fmt_pct(info.get("percentage")),
            _fmt_val(info.get("numerator")),
            _fmt_val(info.get("denominator")),
            _fmt_val(info.get("formula")),
        ])
    writer.writerow([])

    writer.writerow(["COLUMN-WISE SUMMARY"])
    writer.writerow([
        "Column",
        "Valid",
        "Invalid",
        "Missing",
        "Not Applicable",
        "Unevaluated",
        "Completeness",
        "Validity",
        "Coverage",
        "Issues",
        "Anomalies",
    ])
    for col in sections["column_summaries"]:
        writer.writerow([
            col.get("column"),
            col.get("valid_cells", 0),
            col.get("invalid_cells", 0),
            col.get("missing_cells", 0),
            col.get("not_applicable_cells", 0),
            col.get("unevaluated_cells", 0),
            _fmt_pct(col.get("completeness")),
            _fmt_pct(col.get("validity")),
            _fmt_pct(col.get("validation_coverage")),
            col.get("issue_count", 0),
            col.get("anomaly_count", 0),
        ])
    writer.writerow([])

    writer.writerow(["UNIVERSAL FINDINGS"])
    writer.writerow(["Rule ID", "Status", "Column", "Row", "Observed Value", "Explanation"])
    for finding in sections["universal_findings"]:
        writer.writerow([
            _fmt_val(finding.get("rule_id")),
            _fmt_val(finding.get("status")),
            _fmt_val(finding.get("column")),
            _fmt_val(finding.get("row")),
            _fmt_val(_get_observed_value(finding)),
            _fmt_val(finding.get("explanation")),
        ])
    writer.writerow([])

    writer.writerow(["ANOMALY WARNINGS"])
    writer.writerow(["Rule ID", "Status", "Column", "Row", "Observed Value", "Explanation"])
    for anomaly in sections["anomalies"]:
        writer.writerow([
            _fmt_val(anomaly.get("rule_id")),
            _fmt_val(anomaly.get("status", "warning")),
            _fmt_val(anomaly.get("column")),
            _fmt_val(anomaly.get("row")),
            _fmt_val(_get_observed_value(anomaly)),
            _fmt_val(anomaly.get("explanation")),
        ])
    writer.writerow([])

    writer.writerow(["SEMANTIC SUGGESTIONS"])
    writer.writerow(["Column", "Suggested Meaning", "Confidence", "Needs Confirmation", "Status", "Reason"])
    for item in sections["semantics"]:
        writer.writerow([
            _fmt_val(item.get("column")),
            _fmt_val(item.get("suggested_type")),
            _fmt_val(item.get("confidence")),
            _fmt_val(item.get("needs_confirmation")),
            _fmt_val(item.get("status")),
            _fmt_val(item.get("reason")),
        ])
    writer.writerow([])

    writer.writerow(["DOMAIN VIOLATIONS (SEPARATE FROM UNIVERSAL METRICS)"])
    writer.writerow(["Domain", _fmt_val(sections.get("domain_name"))])
    writer.writerow(["Rule ID", "Status", "Column", "Row", "Observed Value", "Explanation"])
    for finding in sections["domain_findings"]:
        writer.writerow([
            _fmt_val(finding.get("rule_id")),
            _fmt_val(finding.get("status")),
            _fmt_val(finding.get("column")),
            _fmt_val(finding.get("row")),
            _fmt_val(_get_observed_value(finding)),
            _fmt_val(finding.get("explanation")),
        ])

    return buffer.getvalue().encode("utf-8")


def _style_header_row(ws: Any, row_idx: int, num_cols: int) -> None:
    fill = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
    font = Font(color="FFFFFF", bold=True)
    for col_idx in range(1, num_cols + 1):
        cell = ws.cell(row=row_idx, column=col_idx)
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(vertical="center")


def _auto_fit_columns(ws: Any, max_width: int = 50) -> None:
    for col in ws.columns:
        length = 10
        col_letter = col[0].column_letter
        for cell in col:
            if cell.value is not None:
                length = max(length, len(str(cell.value)) + 2)
        ws.column_dimensions[col_letter].width = min(length, max_width)


def _generate_excel(sections: dict[str, Any]) -> bytes:
    wb = Workbook()

    # Sheet 1: Summary
    ws_summary = wb.active
    ws_summary.title = "Summary"
    ws_summary.append(["Universal Dataset Quality Analyzer Report"])
    ws_summary["A1"].font = Font(size=14, bold=True)
    ws_summary.append(["Generated At", sections["generated_at"]])
    ws_summary.append([])

    meta = sections["metadata"]
    ws_summary.append(["Dataset Metadata", "Value"])
    _style_header_row(ws_summary, ws_summary.max_row, 2)
    ws_summary.append(["Filename", _fmt_val(meta.get("filename"))])
    ws_summary.append(["Format", _fmt_val(meta.get("format"))])
    ws_summary.append(["Rows", _fmt_val(meta.get("row_count"))])
    ws_summary.append(["Columns", _fmt_val(meta.get("column_count"))])
    ws_summary.append([])

    dist = sections["distribution"]
    ws_summary.append(["Cell Classification", "Count", "Percentage"])
    _style_header_row(ws_summary, ws_summary.max_row, 3)
    ws_summary.append(["Valid", dist.get("valid_cells", 0), _fmt_pct(dist.get("valid_percentage"))])
    ws_summary.append(["Invalid", dist.get("invalid_cells", 0), _fmt_pct(dist.get("invalid_percentage"))])
    ws_summary.append(["Missing", dist.get("missing_cells", 0), _fmt_pct(dist.get("missing_percentage"))])
    ws_summary.append(["Not Applicable", dist.get("not_applicable_cells", 0), "Excluded"])
    ws_summary.append(["Unevaluated", dist.get("unevaluated_cells", 0), "Excluded"])
    ws_summary.append([])

    ws_summary.append(["Quality Metric", "Percentage", "Numerator", "Denominator", "Formula"])
    _style_header_row(ws_summary, ws_summary.max_row, 5)
    for name, info in sections["metrics"].items():
        if not isinstance(info, dict):
            continue
        ws_summary.append([
            name.replace("_", " ").title(),
            _fmt_pct(info.get("percentage")),
            _fmt_val(info.get("numerator")),
            _fmt_val(info.get("denominator")),
            _fmt_val(info.get("formula")),
        ])
    _auto_fit_columns(ws_summary)

    # Sheet 2: Columns
    ws_cols = wb.create_sheet("Columns")
    col_headers = [
        "Column",
        "Valid",
        "Invalid",
        "Missing",
        "Not Applicable",
        "Unevaluated",
        "Completeness",
        "Validity",
        "Coverage",
        "Issues",
        "Anomalies",
    ]
    ws_cols.append(col_headers)
    _style_header_row(ws_cols, 1, len(col_headers))
    for col in sections["column_summaries"]:
        ws_cols.append([
            col.get("column"),
            col.get("valid_cells", 0),
            col.get("invalid_cells", 0),
            col.get("missing_cells", 0),
            col.get("not_applicable_cells", 0),
            col.get("unevaluated_cells", 0),
            _fmt_pct(col.get("completeness")),
            _fmt_pct(col.get("validity")),
            _fmt_pct(col.get("validation_coverage")),
            col.get("issue_count", 0),
            col.get("anomaly_count", 0),
        ])
    _auto_fit_columns(ws_cols)

    # Sheet 3: Issues
    ws_issues = wb.create_sheet("Issues")
    issue_headers = ["Rule ID", "Status", "Column", "Row", "Observed Value", "Explanation"]
    ws_issues.append(issue_headers)
    _style_header_row(ws_issues, 1, len(issue_headers))
    for finding in sections["universal_findings"]:
        ws_issues.append([
            _fmt_val(finding.get("rule_id")),
            _fmt_val(finding.get("status")),
            _fmt_val(finding.get("column")),
            _fmt_val(finding.get("row")),
            _fmt_val(_get_observed_value(finding)),
            _fmt_val(finding.get("explanation")),
        ])
    _auto_fit_columns(ws_issues)

    # Sheet 4: Anomalies
    ws_anom = wb.create_sheet("Anomalies")
    ws_anom.append(issue_headers)
    _style_header_row(ws_anom, 1, len(issue_headers))
    for anomaly in sections["anomalies"]:
        ws_anom.append([
            _fmt_val(anomaly.get("rule_id")),
            _fmt_val(anomaly.get("status", "warning")),
            _fmt_val(anomaly.get("column")),
            _fmt_val(anomaly.get("row")),
            _fmt_val(_get_observed_value(anomaly)),
            _fmt_val(anomaly.get("explanation")),
        ])
    _auto_fit_columns(ws_anom)

    # Sheet 5: Semantics
    ws_sem = wb.create_sheet("Semantics")
    sem_headers = ["Column", "Suggested Meaning", "Confidence", "Needs Confirmation", "Status", "Reason"]
    ws_sem.append(sem_headers)
    _style_header_row(ws_sem, 1, len(sem_headers))
    for item in sections["semantics"]:
        ws_sem.append([
            _fmt_val(item.get("column")),
            _fmt_val(item.get("suggested_type")),
            _fmt_val(item.get("confidence")),
            _fmt_val(item.get("needs_confirmation")),
            _fmt_val(item.get("status")),
            _fmt_val(item.get("reason")),
        ])
    _auto_fit_columns(ws_sem)

    # Sheet 6: Domain Violations (separate from universal percentages)
    ws_dom = wb.create_sheet("Domain Violations")
    ws_dom.append(["Note: Domain violations are kept separate from universal quality metrics."])
    ws_dom.append(["Domain", _fmt_val(sections.get("domain_name"))])
    ws_dom.append([])
    ws_dom.append(issue_headers)
    _style_header_row(ws_dom, 4, len(issue_headers))
    for finding in sections["domain_findings"]:
        ws_dom.append([
            _fmt_val(finding.get("rule_id")),
            _fmt_val(finding.get("status")),
            _fmt_val(finding.get("column")),
            _fmt_val(finding.get("row")),
            _fmt_val(_get_observed_value(finding)),
            _fmt_val(finding.get("explanation")),
        ])
    _auto_fit_columns(ws_dom)

    output = io.BytesIO()
    wb.save(output)
    return output.getvalue()


def _make_pdf_table(rows: list[list[str]], col_widths: list[float] | None = None) -> Table:
    table = Table(rows, colWidths=col_widths, repeatRows=1)
    table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 9),
            ("FONTSIZE", (0, 1), (-1, -1), 8),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ])
    )
    return table


def _generate_pdf(sections: dict[str, Any]) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=0.5 * inch,
        rightMargin=0.5 * inch,
        topMargin=0.5 * inch,
        bottomMargin=0.5 * inch,
    )
    styles = getSampleStyleSheet()
    note_style = ParagraphStyle(
        "NoteStyle",
        parent=styles["Normal"],
        fontSize=8.5,
        textColor=colors.HexColor("#475569"),
    )
    cell_style = ParagraphStyle(
        "CellStyle",
        parent=styles["Normal"],
        fontSize=7.5,
        leading=9,
    )

    elements: list[Any] = [
        Paragraph("Universal Dataset Quality Analyzer — Report", styles["Title"]),
        Paragraph(f"Generated at: {_pdf_text(sections['generated_at'])}", note_style),
        Spacer(1, 12),
    ]

    meta = sections["metadata"]
    elements.append(Paragraph("Dataset Summary", styles["Heading2"]))
    elements.append(
        _make_pdf_table([
            ["Filename", "Format", "Rows", "Columns"],
            [
                _fmt_val(meta.get("filename")),
                _fmt_val(meta.get("format")),
                _fmt_val(meta.get("row_count")),
                _fmt_val(meta.get("column_count")),
            ],
        ])
    )
    elements.append(Spacer(1, 12))

    # Quality metrics (independent — no weighted score)
    elements.append(Paragraph("Quality Metrics (Reported Separately)", styles["Heading2"]))
    metric_rows = [["Metric", "Percentage", "Numerator", "Denominator", "Formula"]]
    for name, info in sections["metrics"].items():
        if not isinstance(info, dict):
            continue
        metric_rows.append([
            name.replace("_", " ").title(),
            _fmt_pct(info.get("percentage")),
            _fmt_val(info.get("numerator")),
            _fmt_val(info.get("denominator")),
            _fmt_val(info.get("formula")),
        ])
    elements.append(_make_pdf_table(metric_rows))
    elements.append(Spacer(1, 12))

    # Cell distribution
    dist = sections["distribution"]
    elements.append(Paragraph("Cell Classification Breakdown", styles["Heading2"]))
    elements.append(
        _make_pdf_table([
            ["Valid", "Invalid", "Missing", "Not Applicable", "Unevaluated"],
            [
                f"{dist.get('valid_cells', 0)} ({_fmt_pct(dist.get('valid_percentage'))})",
                f"{dist.get('invalid_cells', 0)} ({_fmt_pct(dist.get('invalid_percentage'))})",
                f"{dist.get('missing_cells', 0)} ({_fmt_pct(dist.get('missing_percentage'))})",
                f"{dist.get('not_applicable_cells', 0)} (excluded)",
                f"{dist.get('unevaluated_cells', 0)} (excluded)",
            ],
        ])
    )
    elements.append(Spacer(1, 12))

    # Column-wise summary
    if sections["column_summaries"]:
        elements.append(Paragraph("Column-Wise Quality Summary", styles["Heading2"]))
        col_rows = [[
            "Column",
            "Valid",
            "Invalid",
            "Missing",
            "N/A",
            "Uneval.",
            "Completeness",
            "Validity",
            "Coverage",
            "Anomalies",
        ]]
        for col in sections["column_summaries"]:
            col_rows.append([
                _fmt_val(col.get("column")),
                str(col.get("valid_cells", 0)),
                str(col.get("invalid_cells", 0)),
                str(col.get("missing_cells", 0)),
                str(col.get("not_applicable_cells", 0)),
                str(col.get("unevaluated_cells", 0)),
                _fmt_pct(col.get("completeness")),
                _fmt_pct(col.get("validity")),
                _fmt_pct(col.get("validation_coverage")),
                str(col.get("anomaly_count", 0)),
            ])
        elements.append(_make_pdf_table(col_rows))
        elements.append(Spacer(1, 12))

    # Universal issues (cap rows rendered so very large reports stay readable)
    elements.append(Paragraph("Detected Universal Issues", styles["Heading2"]))
    findings = sections["universal_findings"]
    if findings:
        issue_rows = [["Rule ID", "Status", "Column", "Row", "Value", "Explanation"]]
        for finding in findings[:150]:
            issue_rows.append([
                Paragraph(_pdf_text(finding.get("rule_id")), cell_style),
                Paragraph(_pdf_text(finding.get("status")), cell_style),
                Paragraph(_pdf_text(finding.get("column")), cell_style),
                _fmt_val(finding.get("row")),
                Paragraph(_pdf_text(_get_observed_value(finding)), cell_style),
                Paragraph(_pdf_text(finding.get("explanation")), cell_style),
            ])
        elements.append(_make_pdf_table(issue_rows, [1.2 * inch, 0.8 * inch, 1.3 * inch, 0.6 * inch, 1.2 * inch, 4.9 * inch]))
        if len(findings) > 150:
            elements.append(Paragraph(f"Showing first 150 of {len(findings)} universal findings. Export CSV/Excel for the complete list.", note_style))
    else:
        elements.append(Paragraph("No universal issues detected.", note_style))
    elements.append(Spacer(1, 12))

    # Statistical anomalies (warnings only)
    elements.append(Paragraph("Statistical Anomaly Warnings", styles["Heading2"]))
    anomalies = sections["anomalies"]
    if anomalies:
        anom_rows = [["Rule ID", "Status", "Column", "Row", "Value", "Explanation"]]
        for anomaly in anomalies[:100]:
            anom_rows.append([
                Paragraph(_pdf_text(anomaly.get("rule_id")), cell_style),
                Paragraph(_pdf_text(anomaly.get("status", "warning")), cell_style),
                Paragraph(_pdf_text(anomaly.get("column")), cell_style),
                _fmt_val(anomaly.get("row")),
                Paragraph(_pdf_text(_get_observed_value(anomaly)), cell_style),
                Paragraph(_pdf_text(anomaly.get("explanation")), cell_style),
            ])
        elements.append(_make_pdf_table(anom_rows, [1.2 * inch, 0.8 * inch, 1.3 * inch, 0.6 * inch, 1.2 * inch, 4.9 * inch]))
        if len(anomalies) > 100:
            elements.append(Paragraph(f"Showing first 100 of {len(anomalies)} anomaly warnings. Export CSV/Excel for the complete list.", note_style))
    else:
        elements.append(Paragraph("No statistical anomalies flagged.", note_style))
    elements.append(Spacer(1, 12))

    # Semantic suggestions
    elements.append(Paragraph("Semantic Suggestions", styles["Heading2"]))
    semantics = sections["semantics"]
    if semantics:
        sem_rows = [["Column", "Suggested Meaning", "Confidence", "Needs Review", "Status", "Reason"]]
        for item in semantics:
            sem_rows.append([
                Paragraph(_pdf_text(item.get("column")), cell_style),
                Paragraph(_pdf_text(item.get("suggested_type")), cell_style),
                _fmt_val(item.get("confidence")),
                _fmt_val(item.get("needs_confirmation")),
                Paragraph(_pdf_text(item.get("status")), cell_style),
                Paragraph(_pdf_text(item.get("reason")), cell_style),
            ])
        elements.append(_make_pdf_table(sem_rows, [1.5 * inch, 1.5 * inch, 0.9 * inch, 1.0 * inch, 1.0 * inch, 4.1 * inch]))
    else:
        elements.append(Paragraph("No semantic suggestions available.", note_style))
    elements.append(Spacer(1, 12))

    # Separate domain violations
    elements.append(Paragraph("Domain Violations (Separate from Universal Metrics)", styles["Heading2"]))
    dom_findings = sections["domain_findings"]
    if dom_findings:
        if sections.get("domain_name"):
            elements.append(Paragraph(f"Domain: {_pdf_text(sections.get('domain_name'))}", note_style))
        dom_rows = [["Rule ID", "Status", "Column", "Row", "Value", "Explanation"]]
        for finding in dom_findings[:100]:
            dom_rows.append([
                Paragraph(_pdf_text(finding.get("rule_id")), cell_style),
                Paragraph(_pdf_text(finding.get("status")), cell_style),
                Paragraph(_pdf_text(finding.get("column")), cell_style),
                _fmt_val(finding.get("row")),
                Paragraph(_pdf_text(_get_observed_value(finding)), cell_style),
                Paragraph(_pdf_text(finding.get("explanation")), cell_style),
            ])
        elements.append(_make_pdf_table(dom_rows, [1.2 * inch, 0.8 * inch, 1.3 * inch, 0.6 * inch, 1.2 * inch, 4.9 * inch]))
        if len(dom_findings) > 100:
            elements.append(Paragraph(f"Showing first 100 of {len(dom_findings)} domain violations. Export CSV/Excel for the complete list.", note_style))
    else:
        elements.append(Paragraph("No domain-specific violations reported.", note_style))

    doc.build(elements)
    return buffer.getvalue()


def generate_report(
    analysis_result: dict[str, Any],
    report_format: str = "csv",
    output_path: str | Path | None = None,
) -> bytes:
    """Generate a downloadable CSV, Excel, or PDF report.

    Args:
        analysis_result: Combined analysis dictionary from the FastAPI pipeline.
        report_format: One of ``"csv"``, ``"excel"`` (or ``"xlsx"``), ``"pdf"``.
        output_path: Optional file path to save a copy of the generated report.

    Returns:
        Raw bytes of the generated report.
    """
    fmt = _normalize_format(report_format)
    sections = _extract_sections(analysis_result)

    if fmt == "csv":
        content = _generate_csv(sections)
    elif fmt == "excel":
        content = _generate_excel(sections)
    else:
        content = _generate_pdf(sections)

    if output_path is not None:
        Path(output_path).write_bytes(content)

    return content
