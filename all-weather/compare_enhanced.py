# -*- coding: utf-8 -*-
"""增强层对照：基线 / 趋势过滤 / 杠杆 / 趋势+杠杆，全样本 2006 起。"""
import json
import pandas as pd

from aw.backtest import run_backtest, buy_and_hold
from aw.data import load_prices
from aw.metrics import summarize

with open("config.json", encoding="utf-8") as fh:
    cfg = json.load(fh)
prices = load_prices(cfg)
rf = 0.0241
base = cfg["strategy"]

variants = {
    "A 基线 ERC·无杠杆": {},
    "B 趋势MA120·权益半仓": {"trend_enable": True, "trend_lookback": 120, "trend_haircut": 0.5},
    "C 趋势MA120·权益三成": {"trend_enable": True, "trend_lookback": 120, "trend_haircut": 0.3},
    "D 趋势MA200·权益半仓": {"trend_enable": True, "trend_lookback": 200, "trend_haircut": 0.5},
    "E 纯杠杆1.2·无趋势": {"max_leverage": 1.2},
    "F 趋势MA120·杠杆1.2": {"trend_enable": True, "trend_lookback": 120, "trend_haircut": 0.5, "max_leverage": 1.2},
}

rows = []
for name, ov in variants.items():
    s = {**base, **ov}
    res = run_backtest(prices, s)
    m = summarize(res["nav"], res["turnover"], rf=rf)
    rows.append({"方案": name, **{k: m[k] for k in ["年化收益", "年化波动", "夏普比率", "最大回撤", "卡玛比率", "年化换手"]}})
    print(f"{name}: 年化 {m['年化收益']:.2%} 波动 {m['年化波动']:.2%} 夏普 {m['夏普比率']:.3f} "
          f"回撤 {m['最大回撤']:.2%} 卡玛 {m['卡玛比率']:.3f} 换手 {m['年化换手']:.2f}")

bench = buy_and_hold(prices, cfg["benchmark"], base.get("cost_bps", 20))
mb = summarize(bench["nav"], bench["turnover"], rf=rf)
print(f"\n60/40 基准: 年化 {mb['年化收益']:.2%} 波动 {mb['年化波动']:.2%} 夏普 {mb['夏普比率']:.3f} 回撤 {mb['最大回撤']:.2%}")

df = pd.DataFrame(rows)
df.to_csv("output_v2/enhanced_compare.csv", encoding="utf-8-sig", index=False, float_format="%.4f")
print("\n已存 output_v2/enhanced_compare.csv")
