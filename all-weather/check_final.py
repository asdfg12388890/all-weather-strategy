# -*- coding: utf-8 -*-
"""最终候选：七资产 + 趋势 MA200 折0.4，年度表现/权重/敞口分解。"""
import json
import pandas as pd

from aw.backtest import run_backtest
from aw.data import load_prices
from aw.metrics import summarize, yearly_returns

with open("config.json", encoding="utf-8") as fh:
    cfg = json.load(fh)
base_prices = load_prices(cfg)

src = r"C:\Users\Administrator\Documents\xwechat_files\wxid_ayzldvglx2mv12_dda9\msg\file\2026-12\全天候策略补充数据_末次_20041231_20261218.csv"
new = pd.read_csv(src, encoding="utf-8-sig")
new.columns = [c.strip() for c in new.columns]
new["date"] = pd.to_datetime(new["date"])
new = new.set_index("date")
prices7 = base_prices.copy()
prices7["沪铜"] = pd.to_numeric(new["沪铜期货指数"], errors="coerce")
prices7["豆粕"] = pd.to_numeric(new["豆粕指数"], errors="coerce")
prices7 = prices7.dropna(how="any")

s = {**cfg["strategy"], "trend_enable": True, "trend_lookback": 200, "trend_haircut": 0.4}
res = run_backtest(prices7, s)
m = summarize(res["nav"], res["turnover"], rf=0.0241)
print("七资产趋势0.4:", {k: round(m[k], 4) for k in ["年化收益", "年化波动", "夏普比率", "最大回撤", "卡玛比率", "年化换手"]})

cols = list(prices7.columns)
print("\n平均权重:")
print(res[cols].mean().round(3).to_string())

eq = res["沪深300"] + res["中证500"]
print("\n权益平均敞口: 全样本", round(eq.mean(), 3), " 2008:", round(eq.loc["2008"].mean(), 3))

yr = yearly_returns(res["nav"])
print("\n年度收益:")
print(yr.round(4).to_string())
dd = res["nav"] / res["nav"].cummax() - 1
print("\n年度内最大回撤:")
print(dd.groupby(dd.index.year).min().round(4).to_string())

# 存七资产面板备用
prices7.to_csv("data/panel7.csv", encoding="utf-8-sig")
print("\n已存 data/panel7.csv")
