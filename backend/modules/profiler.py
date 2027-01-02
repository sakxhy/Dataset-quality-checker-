from __future__ import annotations

from typing import Any
import numpy as np
import pandas as pd

try:
    from scipy.stats import zscore as _scipy_zscore
except Exception:  # pragma: no cover
    _scipy_zscore = None


def _compute_zscores(values: pd.Series) -> np.ndarray | None:
    arr = values.to_numpy(dtype=float)
    if arr.size < 3:
        return None
    std = float(np.std(arr, ddof=0))
    if std == 0.0:
        return None
    if _scipy_zscore is not None:
        return np.asarray(_scipy_zscore(arr, nan_policy="omit"), dtype=float)
    mean = float(np.mean(arr))
    return (arr - mean) / std


def _to_row_number(idx: Any) -> Any:
    if isinstance(idx, (int, np.integer)):
        return int(idx) + 1
    return idx


def profile_dataset(
    df: pd.DataFrame,
    iqr_multiplier: float = 1.5,
    zscore_threshold: float = 3.0,
) -> dict[str, Any]:
    working = df.copy(deep=True)
    total_rows = int(len(working))
    columns_profile: dict[str, dict[str, Any]] = {}
    anomalies: list[dict[str, Any]] = []
    evaluated_observations = 0

    for col in working.columns:
        col_name = str(col)
        series = working[col]
        missing_mask = series.isna()
        missing_count = int(missing_mask.sum())
        non_null = series[~missing_mask]
        unique_count = int(non_null.nunique(dropna=True))

        top_counts = non_null.astype(str).value_counts().head(5)
        profile: dict[str, Any] = {
            "dtype": str(series.dtype),
            "row_count": total_rows,
            "missing_count": missing_count,
            "missing_ratio": float(missing_count / total_rows) if total_rows else 0.0,
            "unique_count": unique_count,
            "numeric_count": 0,
            "top_values": {str(k): int(v) for k, v in top_counts.items()},
        }

        numeric_candidate = pd.to_numeric(non_null, errors="coerce").dropna()
        is_numeric_col = pd.api.types.is_numeric_dtype(series) or (
            len(non_null) > 0 and (len(numeric_candidate) / len(non_null)) >= 0.8
        )

        if is_numeric_col and len(numeric_candidate) > 0:
            vals = numeric_candidate.astype(float)
            numeric_count = int(len(vals))
            evaluated_observations += numeric_count
            profile.update(
                {
                    "numeric_count": numeric_count,
                    "mean": float(vals.mean()),
                    "median": float(vals.median()),
                    "std": float(vals.std(ddof=1)) if len(vals) > 1 else 0.0,
                    "min": float(vals.min()),
                    "max": float(vals.max()),
                }
            )

            flagged_rows: set[int | Any] = set()

            if len(vals) >= 4:
                q1 = float(vals.quantile(0.25))
                q3 = float(vals.quantile(0.75))
                iqr = q3 - q1
                if iqr > 0:
                    lower = q1 - iqr_multiplier * iqr
                    upper = q3 + iqr_multiplier * iqr
                    for idx, val in vals.items():
                        if val < lower or val > upper:
                            direction = "below Q1 - 1.5*IQR" if val < lower else "above Q3 + 1.5*IQR"
                            flagged_rows.add(idx)
                            row_id = _to_row_number(idx)
                            val_f = float(val)
                            anomalies.append(
                                {
                                    "rule_id": "PROF_IQR_OUTLIER",
                                    "status": "Warning",
                                    "category": "anomaly",
                                    "column": col_name,
                                    "row": row_id,
                                    "value": val_f,
                                    "observed_value": val_f,
                                    "explanation": (
                                        f"Potential statistical outlier ({val_f}) {direction} "
                                        f"[{lower:.4g}, {upper:.4g}]."
                                    ),
                                }
                            )

            z_scores = _compute_zscores(vals)
            if z_scores is not None:
                for idx, z_val in zip(vals.index, z_scores):
                    if np.isfinite(z_val) and abs(float(z_val)) >= zscore_threshold and idx not in flagged_rows:
                        row_id = _to_row_number(idx)
                        val_f = float(vals.loc[idx])
                        anomalies.append(
                            {
                                "rule_id": "PROF_ZSCORE_OUTLIER",
                                "status": "Warning",
                                "category": "anomaly",
                                "column": col_name,
                                "row": row_id,
                                "value": val_f,
                                "observed_value": val_f,
                                "explanation": (
                                    f"Potential Z-score anomaly (|z|={abs(float(z_val)):.2f} >= "
                                    f"{zscore_threshold})."
                                ),
                            }
                        )

        columns_profile[col_name] = profile

    return {
        "row_count": total_rows,
        "column_count": int(working.shape[1]),
        "evaluated_observations": evaluated_observations,
        "columns": columns_profile,
        "anomalies": anomalies,
    }
