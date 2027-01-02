import pandas as pd
from backend.modules.profiler import profile_dataset


def test_profiler_stats_anomalies_and_non_mutation():
    df = pd.DataFrame(
        {
            "price": [10.0, 12.0, 11.0, 13.0, 12.0, 500.0],
            "note": ["a", None, "b", "c", "d", "e"],
        }
    )
    snapshot = df.copy(deep=True)
    result = profile_dataset(df)
    pd.testing.assert_frame_equal(df, snapshot)
    assert result["columns"]["price"]["missing_count"] == 0
    assert result["columns"]["note"]["missing_count"] == 1
    assert any(
        a["row"] == 5 and a["status"] == "Warning" and "observed_value" in a
        for a in result["anomalies"]
    )
