# -*- coding: utf-8 -*-
"""风险指数敞口交易成本的最小回归测试。"""
import numpy as np
import pandas as pd
from aw.backtest import run_backtest

idx = pd.date_range("2020-01-01", periods=4, freq="B")
prices = pd.DataFrame({"A": [100.0] * 4, "B": [100.0] * 4}, index=idx)
exposure = pd.Series([1.0, 1.0, 0.8, 0.8], index=idx)
res = run_backtest(
    prices, {"rebalance": "N", "cost_bps": 100, "warmup": 0},
    fixed_weights={"A": 0.5, "B": 0.5}, exposure=exposure,
)
# 首次收益日为 exposure=100%，第二条收益记录降至 80%，需要交易 20% 组合。
assert np.isclose(res["turnover"].iloc[1], 0.2), res["turnover"].tolist()
assert np.isclose(res["cost"].iloc[1], 0.002), res["cost"].tolist()
assert np.isclose(res["ret_net"].iloc[1], -0.002), res["ret_net"].tolist()
assert res["turnover"].iloc[0] == 0.0

unchanged = run_backtest(
    prices, {"rebalance": "N", "cost_bps": 100, "warmup": 0},
    fixed_weights={"A": 0.5, "B": 0.5},
)
assert np.allclose(unchanged["nav"], 1.0)
print("PASS: 敞口 100%->80% 计 20% 换手，单边 100bp 对应 0.2% 成本；无敞口变化路径不受影响。")
