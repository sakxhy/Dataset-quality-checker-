import pytest
import pandas as pd
from backend.modules.domain_rules.retail import run_domain_rules


def test_retail_confirmed_semantics_and_value_key():
    df = pd.DataFrame(
        {
            "custom_amt": [100.0, -5.0, 50.0],
            "custom_qty": [2, 1, 0],
            "order_status": ["paid", "shipped", "bad_status"],
            "currency": ["INR", "INR", "INVALID"],
            "order_total": [200.0, -5.0, 999.0],
        }
    )
    result = run_domain_rules(
        df,
        domain="retail",
        confirmed_semantics={"custom_amt": "price", "custom_qty": "quantity"},
    )
    rule_ids = {f["rule_id"] for f in result["findings"]}
    assert {
        "RETAIL_PRICE_NEGATIVE",
        "RETAIL_QTY_NON_POSITIVE",
        "RETAIL_ORDER_STATUS_INVALID",
        "RETAIL_CURRENCY_UNSUPPORTED",
        "RETAIL_ORDER_TOTAL_MISMATCH",
    }.issubset(rule_ids)
    assert all("value" in f for f in result["findings"])
    with pytest.raises(ValueError):
        run_domain_rules(df, domain="healthcare")
