# -*- coding: utf-8 -*-
"""对照不同再平衡规则在长样本上的换手与绩效。"""
import pandas as pd

from aw.backtest import run_backtest
from aw.data import load_prices
from aw.metrics import summarize
import json

with open("config.json", encoding="utf-8") as fh:
    cfg = json.load(fh)
prices = load_prices(cfg)

base = cfg["strategy"]
variants = {
    "A 季度+漂移5%": {"drift_threshold": 0.05},
    "B 纯季度日历": {"drift_threshold": None},
    "C 季度+漂移10%": {"drift_threshold": 0.10},
    "D 月度+漂移8%": {"rebalance": "M", "drift_threshold": 0.08},
}

rows = []
for name, ov in variants.items():
    s = {**base, **ov}
    res = run_backtest(prices, s)
    m = summarize(res["nav"], res["turnover"], rf=0.0241)
    rows.append({"方案": name, **{k: m[k] for k in ["年化收益", "年化波动", "夏普比率", "最大回撤", "卡玛比率", "年化换手"]}})
    print(f"{name}: 年化 {m['年化收益']:.2%} 波动 {m['年化波动']:.2%} 夏普 {m['夏普比率']:.3f} 回撤 {m['最大回撤']:.2%} 换手 {m['年化换手']:.2f}")

df = pd.DataFrame(rows)
print("\n" + df.round(4).to_string(index=False))
