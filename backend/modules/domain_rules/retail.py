from __future__ import annotations

from typing import Any
import numpy as np
import pandas as pd

DEFAULT_ACCEPTED_STATUSES = {
    "pending",
    "paid",
    "processing",
    "shipped",
    "delivered",
    "completed",
    "cancelled",
    "refunded",
}
DEFAULT_SUPPORTED_CURRENCIES = {"INR", "USD", "EUR", "GBP"}


def run_domain_rules(
    df: pd.DataFrame,
    domain: str = "retail",
    column_map: dict[str, str] | None = None,
    accepted_statuses: set[str] | None = None,
    supported_currencies: set[str] | None = None,
    total_tolerance: float = 0.01,
) -> dict[str, Any]:
    if domain.lower() != "retail":
        raise ValueError(f"Unsupported domain '{domain}'. Expected 'retail'.")

    working = df.copy(deep=True)
    mapping = column_map or {}
    statuses = {s.lower() for s in (accepted_statuses or DEFAULT_ACCEPTED_STATUSES)}
    currencies = {c.upper() for c in (supported_currencies or DEFAULT_SUPPORTED_CURRENCIES)}
    findings: list[dict[str, Any]] = []

    def resolve(role: str, fallbacks: list[str]) -> str | None:
        for col, mapped_role in mapping.items():
            if mapped_role == role and col in working.columns:
                return str(col)
        lower_map = {str(c).lower(): str(c) for c in working.columns}
        for name in fallbacks:
            if name in lower_map:
                return lower_map[name]
        return None

    price_col = resolve("price", ["unit_price", "price", "rate"])
    qty_col = resolve("quantity", ["quantity", "qty", "units"])
    status_col = resolve("order_status", ["order_status", "status"])
    curr_col = resolve("currency", ["currency", "currency_code"])
    total_col = resolve("order_total", ["order_total", "total_amount", "total"])

    for idx in working.index:
        row_id = int(idx) if isinstance(idx, (int, np.integer)) else idx

        if price_col and pd.notna(working.at[idx, price_col]):
            raw = working.at[idx, price_col]
            val = pd.to_numeric(raw, errors="coerce")
            if pd.notna(val) and float(val) < 0:
                findings.append(
                    {
                        "rule_id": "RETAIL_PRICE_NEGATIVE",
                        "status": "Invalid",
                        "column": price_col,
                        "row": row_id,
                        "observed_value": float(val),
                        "explanation": f"Price must be non-negative; got {float(val)}.",
                    }
                )

        if qty_col and pd.notna(working.at[idx, qty_col]):
            raw = working.at[idx, qty_col]
            val = pd.to_numeric(raw, errors="coerce")
            if pd.notna(val) and float(val) <= 0:
                findings.append(
                    {
                        "rule_id": "RETAIL_QTY_NON_POSITIVE",
                        "status": "Invalid",
                        "column": qty_col,
                        "row": row_id,
                        "observed_value": float(val),
                        "explanation": f"Quantity must be positive; got {float(val)}.",
                    }
                )

        if status_col and pd.notna(working.at[idx, status_col]):
            raw = working.at[idx, status_col]
            val_str = str(raw).strip().lower()
            if val_str not in statuses:
                findings.append(
                    {
                        "rule_id": "RETAIL_ORDER_STATUS_INVALID",
                        "status": "Invalid",
                        "column": status_col,
                        "row": row_id,
                        "observed_value": str(raw),
                        "explanation": f"Unsupported order status '{raw}'.",
                    }
                )

        if curr_col and pd.notna(working.at[idx, curr_col]):
            raw = working.at[idx, curr_col]
            curr_str = str(raw).strip().upper()
            if curr_str not in currencies:
                findings.append(
                    {
                        "rule_id": "RETAIL_CURRENCY_UNSUPPORTED",
                        "status": "Invalid",
                        "column": curr_col,
                        "row": row_id,
                        "observed_value": str(raw),
                        "explanation": f"Unsupported currency '{raw}'.",
                    }
                )

        if price_col and qty_col and total_col:
            p = pd.to_numeric(working.at[idx, price_col], errors="coerce")
            q = pd.to_numeric(working.at[idx, qty_col], errors="coerce")
            t = pd.to_numeric(working.at[idx, total_col], errors="coerce")
            if pd.notna(p) and pd.notna(q) and pd.notna(t):
                expected = float(p) * float(q)
                if abs(float(t) - expected) > total_tolerance:
                    findings.append(
                        {
                            "rule_id": "RETAIL_ORDER_TOTAL_MISMATCH",
                            "status": "Invalid",
                            "column": total_col,
                            "row": row_id,
                            "observed_value": float(t),
                            "explanation": (
                                f"Order total {float(t)} does not match price*quantity "
                                f"({expected:.4g}) within tolerance {total_tolerance}."
                            ),
                        }
                    )

    return {
        "domain": domain,
        "findings": findings,
        "violation_count": len(findings),
    }
