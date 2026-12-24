# -*- coding: utf-8 -*-
"""高相关资产剔除对照：七资产基线 vs 分别剔除同源资产。

每个子集都沿用同一套 ERC + 趋势折 0.4 + ERP tilt0.3，对比全样本与 2017 起样本外。
"""
import json
import copy
import numpy as np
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

ALL = list(prices.columns)
EQUITY = ["沪深300", "中证500"]

SCHEMES = {
    "七资产基线": ALL,
    "剔除中证500": [a for a in ALL if a != "中证500"],
    "剔除沪深300": [a for a in ALL if a != "沪深300"],
    "剔除沪铜": [a for a in ALL if a != "沪铜"],
    "剔除豆粕": [a for a in ALL if a != "豆粕"],
    "剔除沪铜+豆粕": [a for a in ALL if a not in ("沪铜", "豆粕")],
}


def run_scheme(assets, tag):
    px = prices[assets]
    strat = copy.deepcopy(strategy0)
    eq = [a for a in EQUITY if a in assets]
    strat["trend_equity"] = eq
    budgets = build_erp_budgets(assets, erp, eq, tilt=0.3)
    rows = []
    for seg_name, seg in [("全样本", px), ("样本外2017起", px.loc["2017-01-01":])]:
        if len(seg) < 300:
            continue
        df = run_backtest(seg, strat, budgets=budgets)
        m = summarize(df["nav"], turnover=df.get("turnover"), rf=RF)
        m["方案"] = tag
        m["样本"] = seg_name
        m["资产数"] = len(assets)
        rows.append(m)
    return rows


results = []
for name, assets in SCHEMES.items():
    results += run_scheme(assets, name)

out = pd.DataFrame(results)
cols = ["方案", "样本", "资产数", "年化收益", "年化波动", "夏普比率", "索提诺比率", "最大回撤", "卡玛比率", "胜率", "年化换手"]
out = out[cols].sort_values(["样本", "方案"])
pd.set_option("display.width", 200)
pd.set_option("display.unicode.east_asian_width", True)
print(out.round(4).to_string(index=False))
out.to_csv("output_v2/drop_assets_compare.csv", encoding="utf-8-sig", index=False)
print("\n已保存 output_v2/drop_assets_compare.csv")
