import pandas as pd

from corecheck import RULE_REGISTRY, analyze_dataframe, register_rule


def test_detects_missing_empty_types_formats_ranges_and_consistency():
    df = pd.DataFrame(
        {
            "code": ["A1", " ", "bad", "A1"],
            "age": [20, 150, None, 20],
            "start": [1, 5, 3, 2],
            "end": [2, 4, 4, 5],
        }
    )

    results = analyze_dataframe(
        df,
        range_rules={"age": {"min": 0, "max": 120}},
        format_rules={"code": {"pattern": r"[A-Z]\d"}},
        type_rules={"age": "integer", "code": "string"},
        consistency_rules={
            "start_before_end": {
                "left": "start",
                "right": "end",
                "operator": "<",
            }
        },
    )

    assert results["empty_positions"]["code"] == [2]
    assert results["missing_positions"]["age"] == [3]
    assert results["range_violations"]["age"] == [(2, 150)]
    assert results["format_violations"]["code"] == [(3, "bad")]
    assert results["consistency_violations"][0]["row"] == 2
    assert results["duplicate_positions"] == []
    assert results["classified_cells"]["1:code"] == "Valid"
    assert results["classified_cells"]["2:code"] == "Missing"
    assert results["classified_cells"]["3:age"] == "Missing"


def test_duplicate_records_and_finding_references():
    df = pd.DataFrame({"id": [1, 1, 2], "name": ["A", "A", "B"]})

    results = analyze_dataframe(df)

    assert results["duplicate_positions"] == [2]
    duplicate = results["duplicate_records"][0]
    assert duplicate["row"] == 2
    assert duplicate["column"] == "*"
    assert "duplicates" in duplicate["explanation"]


def test_rule_registry_supports_reusable_callable_rules():
    RULE_REGISTRY.unregister("test_even")

    def even_rule(row):
        return int(row["number"]) % 2 == 0

    register_rule("test_even", even_rule)

    df = pd.DataFrame({"number": [2, 3]})
    results = analyze_dataframe(
        df,
        consistency_rules={"test_even": {"callable": even_rule}},
    )

    assert len(results["consistency_violations"]) == 1
    assert results["consistency_violations"][0]["row"] == 2
    assert results["findings"][0]["rule"] == "test_even"
