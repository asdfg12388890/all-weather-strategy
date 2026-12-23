# -*- coding: utf-8 -*-
"""核查 D 组（MA200 趋势过滤）年度表现、权重与 2008 敞口。"""
import json
import pandas as pd

from aw.backtest import run_backtest
from aw.data import load_prices
from aw.metrics import summarize, yearly_returns

with open("config.json", encoding="utf-8") as fh:
    cfg = json.load(fh)
prices = load_prices(cfg)
base = cfg["strategy"]

s_d = {**base, "trend_enable": True, "trend_lookback": 200, "trend_haircut": 0.5}
res = run_backtest(prices, s_d)
m = summarize(res["nav"], res["turnover"], rf=0.0241)
print("D 组:", {k: round(m[k], 4) for k in ["年化收益", "年化波动", "夏普比率", "最大回撤", "卡玛比率", "年化换手"]})

w = ["沪深300", "中证500", "国债", "商品", "黄金"]
print("\n平均权重:")
print(res[w].mean().round(3).to_string())

eq = res["沪深300"] + res["中证500"]
print("\n权益平均敞口: 全样本", round(eq.mean(), 3))
print("2008 权益平均敞口:", round(eq.loc["2008"].mean(), 3))
print("2008 国债平均权重:", round(res["国债"].loc["2008"].mean(), 3))

yr = yearly_returns(res["nav"])
print("\n年度收益:")
print(yr.round(4).to_string())

dd = res["nav"] / res["nav"].cummax() - 1
print("\n年度内最大回撤:")
print(dd.groupby(dd.index.year).min().round(4).to_string())
