# -*- coding: utf-8 -*-
"""三层贡献拆解：纯 ERC 七资产 → 加趋势过滤 → 再加 ERP 估值倾斜。"""
import json
import copy
import pandas as pd

from aw.backtest import run_backtest
from aw.metrics import summarize
from aw.erp import load_valuation, erp_series, build_erp_budgets

RF = 0.0241
with open("config_final.json", encoding="utf-8") as fh:
    cfg = json.load(fh)
prices = pd.read_csv("data/panel7.csv", encoding="utf-8-sig")
prices["date"] = pd.to_datetime(prices["date"])
prices = prices.set_index("date").apply(pd.to_numeric, errors="coerce").dropna(how="any")
strategy0 = cfg["strategy"]

macro = pd.read_csv("data/macro.csv", encoding="utf-8-sig")
macro["date"] = pd.to_datetime(macro["date"])
macro = macro.set_index("date").sort_index()
valuation = load_valuation("data/valuation.csv")
erp = erp_series(valuation, macro, val_col="pe_ttm_300", signal="pct")
assets = list(prices.columns)
equity = strategy0.get("trend_equity", ["沪深300", "中证500"])
erp_budgets = build_erp_budgets(assets, erp, equity, tilt=0.3)

SCHEMES = {
    "A 纯ERC七资产": {"trend": False, "erp": False},
    "B 七资产+趋势": {"trend": True, "erp": False},
    "C 七资产+趋势+ERP(推荐版)": {"trend": True, "erp": True},
}

rows = []
for name, opt in SCHEMES.items():
    strat = copy.deepcopy(strategy0)
    strat["trend_enable"] = opt["trend"]
    budgets = erp_budgets if opt["erp"] else None
    for seg_name, seg in [("全样本", prices), ("样本外2017起", prices.loc["2017-01-01":])]:
        df = run_backtest(seg, strat, budgets=budgets)
        m = summarize(df["nav"], turnover=df.get("turnover"), rf=RF)
        m["方案"] = name
        m["样本"] = seg_name
        rows.append(m)

out = pd.DataFrame(rows)
cols = ["方案", "样本", "年化收益", "年化波动", "夏普比率", "索提诺比率", "最大回撤", "卡玛比率", "胜率", "年化换手"]
out = out[cols].sort_values(["样本", "方案"])
pd.set_option("display.width", 200)
pd.set_option("display.unicode.east_asian_width", True)
print(out.round(4).to_string(index=False))
out.to_csv("output_v2/decompose_contrib.csv", encoding="utf-8-sig", index=False)
print("\n已保存 output_v2/decompose_contrib.csv")
