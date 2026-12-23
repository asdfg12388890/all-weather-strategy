# -*- coding: utf-8 -*-
"""对照：全样本基线 vs 截到 2008-04 因子齐全后，资产基线与四象限动态预算版本。"""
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

def report(name, res):
    m = summarize(res["nav"], res["turnover"], rf=rf)
    print(f"{name}: 年化 {m['年化收益']:.2%} 波动 {m['年化波动']:.2%} 夏普 {m['夏普比率']:.3f} "
          f"回撤 {m['最大回撤']:.2%} 卡玛 {m['卡玛比率']:.3f} 换手 {m['年化换手']:.2f} "
          f"区间 {res.index.min().date()}~{res.index.max().date()} ({len(res)}日)")
    return m

# 1. 全样本基线
res_all = run_backtest(prices, cfg["strategy"])
report("A 全样本2006起·资产ERC", res_all)

# 1b. 全历史预热，绩效从 2008-04-22 起统计（保留 2008 危机段）
res_all2 = res_all.loc["2008-04-22":]
report("B 全历史预热·2008起统计", res_all2)

# 2. 截短：2008-04-22 起（预热也从这天算，2008 危机被剔除）
prices_short = prices.loc["2008-04-22":]
res_short = run_backtest(prices_short, cfg["strategy"])
report("C 截短2008起·资产ERC", res_short)

# 3. 四象限动态预算（截短样本）
macro = pd.read_csv("data/macro.csv", encoding="utf-8-sig")
macro = macro.rename(columns={"PMI": "pmi", "CPI": "cpi_yoy", "PPI": "ppi_yoy"})
macro = macro[["date", "pmi", "cpi_yoy", "ppi_yoy"]].dropna(subset=["pmi", "cpi_yoy"])
budgets = build_budgets(macro, list(prices_short.columns), tilt=0.6)
res_reg = run_backtest(prices_short, cfg["strategy"], budgets=budgets)
report("D 截短2008起·四象限倾斜", res_reg)

# 基准对照（截短）
bench = buy_and_hold(prices_short, cfg["benchmark"], cfg["strategy"].get("cost_bps", 20))
report("E 截短2008起·60/40", bench)
eq = buy_and_hold(prices_short, {"沪深300": 1.0}, 0)
report("F 截短2008起·沪深300", eq)
