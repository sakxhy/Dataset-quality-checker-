import pandas as pd
from backend.modules.semantic_engine import detect_semantics


def test_semantic_list_suggestions_and_confirmation():
    df = pd.DataFrame(
        {
            "col_a": [10.0, 20.0, 30.0],
            "col_b": [2.0, 3.0, 4.0],
            "col_c": [20.0, 60.0, 120.0],
        }
    )
    res = detect_semantics(df)
    assert isinstance(res["suggestions"], list)
    assert res["relationship_hints"].get("col_c") == "order_total"
    confirmed = detect_semantics(df, confirmed_mappings={"col_a": "price", "col_b": "quantity"})
    by_col = {item["column"]: item for item in confirmed["suggestions"]}
    assert by_col["col_a"]["suggested_type"] == "price"
    assert by_col["col_a"]["status"] == "confirmed"
