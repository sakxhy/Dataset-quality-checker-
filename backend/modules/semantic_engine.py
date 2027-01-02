from __future__ import annotations

import re
from typing import Any
import pandas as pd

CONCEPT_SYNONYMS: dict[str, set[str]] = {
    "price": {"price", "unit_price", "unitprice", "rate", "cost", "amount"},
    "quantity": {"qty", "quantity", "units", "count", "item_count"},
    "order_status": {"status", "order_status", "state", "fulfillment_status"},
    "currency": {"currency", "curr", "currency_code", "iso_currency"},
    "order_total": {"total", "order_total", "total_amount", "grand_total", "line_total"},
    "salary": {"salary", "wage", "compensation", "pay", "ctc"},
}

CURRENCY_RE = re.compile(r"^[A-Z]{3}$")


def _normalize_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")


def _detect_multiplicative_triples(df: pd.DataFrame, normalized_cols: dict[str, str]) -> dict[str, str]:
    numeric_cols = [
        col for col in df.columns
        if pd.to_numeric(df[col], errors="coerce").notna().mean() >= 0.8
    ]
    inferred: dict[str, str] = {}
    if len(numeric_cols) < 3:
        return inferred

    series_map = {c: pd.to_numeric(df[c], errors="coerce") for c in numeric_cols}
    best_match: tuple[float, str, str, str] | None = None

    for a in numeric_cols:
        for b in numeric_cols:
            if a == b:
                continue
            prod = series_map[a] * series_map[b]
            for c in numeric_cols:
                if c in (a, b):
                    continue
                target = series_map[c]
                valid = prod.notna() & target.notna() & (target.abs() > 0)
                if int(valid.sum()) < 2:
                    continue
                rel_err = (prod[valid] - target[valid]).abs() / target[valid].abs()
                match_ratio = float((rel_err <= 0.02).mean())
                if match_ratio >= 0.75 and (best_match is None or match_ratio > best_match[0]):
                    best_match = (match_ratio, str(a), str(b), str(c))

    if best_match is not None:
        _, a, b, c = best_match
        inferred[c] = "order_total"
        if "qty" in normalized_cols.get(a, "") or "quantity" in normalized_cols.get(a, ""):
            inferred[a], inferred[b] = "quantity", "price"
        else:
            inferred[a], inferred[b] = "price", "quantity"
    return inferred


def detect_semantics(
    df: pd.DataFrame,
    confirmed_mappings: dict[str, str] | None = None,
) -> dict[str, Any]:
    confirmed = confirmed_mappings or {}
    normalized_cols = {str(col): _normalize_name(str(col)) for col in df.columns}
    relationship_roles = _detect_multiplicative_triples(df, normalized_cols)

    suggestions: list[dict[str, Any]] = []
    confirmed_concepts: dict[str, str] = {}
    needs_confirmation: list[str] = []
    conflicts: list[dict[str, Any]] = []

    for col in df.columns:
        col_str = str(col)
        norm = normalized_cols[col_str]
        non_null = df[col].dropna()

        scores: dict[str, float] = {k: 0.0 for k in CONCEPT_SYNONYMS}
        for concept, aliases in CONCEPT_SYNONYMS.items():
            if norm in aliases:
                scores[concept] += 0.75
            elif any(alias in norm for alias in aliases):
                scores[concept] += 0.45

        if len(non_null) > 0:
            str_vals = non_null.astype(str).str.strip()
            mode_val = str_vals.mode()
            if not mode_val.empty and CURRENCY_RE.fullmatch(mode_val.iloc[0].upper()):
                scores["currency"] += 0.25

        rel_role = relationship_roles.get(col_str)
        if rel_role in scores:
            scores[rel_role] += 0.25

        ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
        best_concept, best_score = ranked[0]
        second_concept, second_score = ranked[1]

        if col_str in confirmed:
            concept = confirmed[col_str]
            confirmed_concepts[col_str] = concept
            suggestions.append(
                {
                    "column": col_str,
                    "suggested_type": concept,
                    "confidence": 1.0,
                    "needs_confirmation": False,
                    "status": "confirmed",
                    "reason": "Confirmed by user mapping.",
                }
            )
            continue

        is_conflict = best_score >= 0.45 and (best_score - second_score) < 0.15
        if is_conflict:
            conflicts.append(
                {
                    "column": col_str,
                    "candidates": [best_concept, second_concept],
                    "explanation": (
                        f"Ambiguous semantic match between '{best_concept}' and '{second_concept}'."
                    ),
                }
            )

        confirmed_flag = best_score >= 0.85 and not is_conflict
        suggested_type = best_concept if best_score >= 0.4 else None
        confidence = round(min(best_score, 1.0), 3)
        needs_conf = (not confirmed_flag) and best_score >= 0.4

        if confirmed_flag and suggested_type:
            confirmed_concepts[col_str] = suggested_type
        if needs_conf:
            needs_confirmation.append(col_str)

        if is_conflict:
            status = "conflict"
            reason = f"Ambiguous match between '{best_concept}' and '{second_concept}'."
        elif confirmed_flag:
            status = "confirmed"
            reason = f"High-confidence match for '{suggested_type}'."
        elif needs_conf:
            status = "pending"
            reason = f"Suggested '{suggested_type}' ({confidence}); awaiting confirmation."
        else:
            status = "unmatched"
            reason = "No strong semantic match detected."

        suggestions.append(
            {
                "column": col_str,
                "suggested_type": suggested_type,
                "confidence": confidence,
                "needs_confirmation": needs_conf,
                "status": status,
                "reason": reason,
            }
        )

    return {
        "suggestions": suggestions,
        "confirmed_mappings": confirmed_concepts,
        "needs_confirmation": needs_confirmation,
        "conflicts": conflicts,
        "relationship_hints": relationship_roles,
    }
