# -*- coding: utf-8 -*-
"""宏观层对照：更新后的 macro.csv 下，资产 ERC vs 四象限动态倾斜（2008-02 因子齐全后样本）。"""
import json
import pandas as pd

from aw.backtest import run_backtest, buy_and_hold
from aw.data import load_prices
from aw.metrics import summarize
from aw.regime import build_budgets

with open("config.json", encoding="utf-8") as fh:
    cfg = json.load(fh)
prices = load_prices(cfg)
rf = 0.0241

START = "2008-03-01"  # 五因子齐全后
prices_s = prices.loc[START:]

def report(name, res):
    m = summarize(res["nav"], res["turnover"], rf=rf)
    print(f"{name}: 年化 {m['年化收益']:.2%} 波动 {m['年化波动']:.2%} 夏普 {m['夏普比率']:.3f} "
          f"回撤 {m['最大回撤']:.2%} 卡玛 {m['卡玛比率']:.3f} 换手 {m['年化换手']:.2f} "
          f"区间 {res.index.min().date()}~{res.index.max().date()} ({len(res)}日)")
    return m

res_erc = run_backtest(prices_s, cfg["strategy"])
report("A 截短样本·资产ERC", res_erc)

macro = pd.read_csv("data/macro.csv", encoding="utf-8-sig")
macro = macro.rename(columns={"PMI": "pmi", "CPI": "cpi_yoy", "PPI": "ppi_yoy"})
macro = macro[["date", "pmi", "cpi_yoy", "ppi_yoy"]].dropna(subset=["pmi", "cpi_yoy"])
budgets = build_budgets(macro, list(prices_s.columns), tilt=0.6)
res_reg = run_backtest(prices_s, cfg["strategy"], budgets=budgets)
report("B 截短样本·四象限倾斜0.6", res_reg)

# 倾斜强度敏感性
for tilt in (0.3, 0.9):
    b2 = build_budgets(macro, list(prices_s.columns), tilt=tilt)
    r2 = run_backtest(prices_s, cfg["strategy"], budgets=b2)
    report(f"C 截短样本·四象限倾斜{tilt}", r2)

bench = buy_and_hold(prices_s, cfg["benchmark"], cfg["strategy"].get("cost_bps", 20))
report("D 截短样本·60/40", bench)
