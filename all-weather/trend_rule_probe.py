# -*- coding: utf-8 -*-
"""趋势信号入场/退出规则改进对照（探索性，未接入正式流程）。

基线：七资产 + 现有趋势（MA200 下方权益腿 ×haircut，二元打折）。
对照变体：双均线排列、均线斜率确认、退出缓冲、N 日确认；另列无趋势参照。
剥离 ERP 层，避免估值倾斜干扰趋势规则本身的判断。
口径与 decompose.py 一致：rf=2.41%，全样本 + 2017 起样本外。
"""
import os
import copy
import json
import pandas as pd

import aw.backtest as bt
from aw.metrics import summarize

RF = 0.0241
ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)

with open("config_final.json", encoding="utf-8") as fh:
    cfg = json.load(fh)

prices = pd.read_csv("data/panel7.csv", encoding="utf-8-sig")
prices["date"] = pd.to_datetime(prices["date"])
prices = prices.set_index("date").apply(pd.to_numeric, errors="coerce").dropna(how="any")
base_strat = cfg["strategy"]
equity = list(base_strat.get("trend_equity", ["沪深300", "中证500"]))


def _normalize(w):
    total = w.sum()
    return w / total if total > 0 else w


def rule_base(w, prices, date, lookback, equity, haircut):
    w = w.copy()
    hist = prices.loc[:date]
    if len(hist) < lookback:
        return w
    ma = hist.tail(lookback).mean()
    last = hist.iloc[-1]
    for a in equity:
        if a in w.index and pd.notna(ma[a]) and pd.notna(last[a]) and last[a] < ma[a]:
            w[a] *= haircut
    return _normalize(w)


def rule_dual_ma(w, prices, date, lookback, equity, haircut):
    w = w.copy()
    hist = prices.loc[:date]
    if len(hist) < lookback:
        return w
    ma_s = hist.tail(50).mean()
    ma_l = hist.tail(lookback).mean()
    for a in equity:
        if a in w.index and pd.notna(ma_s[a]) and pd.notna(ma_l[a]) and ma_s[a] < ma_l[a]:
            w[a] *= haircut
    return _normalize(w)


def rule_slope(w, prices, date, lookback, equity, haircut):
    w = w.copy()
    hist = prices.loc[:date]
    if len(hist) < lookback + 10:
        return w
    ma_now = hist.tail(lookback).mean()
    ma_prev = hist.iloc[:-10].tail(lookback).mean()
    last = hist.iloc[-1]
    for a in equity:
        if a not in w.index or pd.isna(ma_now[a]) or pd.isna(last[a]):
            continue
        below = last[a] < ma_now[a]
        if below:
            slope_down = pd.notna(ma_prev[a]) and ma_now[a] < ma_prev[a]
            w[a] *= haircut if slope_down else 0.7
    return _normalize(w)


def rule_buffer(w, prices, date, lookback, equity, haircut):
    w = w.copy()
    hist = prices.loc[:date]
    if len(hist) < lookback:
        return w
    ma = hist.tail(lookback).mean()
    last = hist.iloc[-1]
    for a in equity:
        if a in w.index and pd.notna(ma[a]) and pd.notna(last[a]) and last[a] < ma[a] * 1.02:
            w[a] *= haircut
    return _normalize(w)


def rule_confirm(w, prices, date, lookback, equity, haircut):
    w = w.copy()
    hist = prices.loc[:date]
    if len(hist) < lookback + 10:
        return w
    ma = hist.tail(lookback).mean()
    for a in equity:
        if a not in w.index or pd.isna(ma[a]):
            continue
        below = (hist[a].tail(10) < ma[a]).all()
        if below:
            w[a] *= haircut
    return _normalize(w)


VARIANTS = {
    "A 无趋势(参照)": None,
    "BASE MA200二元(现状)": rule_base,
    "V2 双均线50/200": rule_dual_ma,
    "V3 均线斜率确认": rule_slope,
    "V4 退出缓冲+2%": rule_buffer,
    "V5 10日破位确认": rule_confirm,
}

ORIG = bt.trend_haircut_weights
rows = []

for name, func in VARIANTS.items():
    strat = copy.deepcopy(base_strat)
    strat["trend_enable"] = func is not None
    if func is not None:
        bt.trend_haircut_weights = func
    else:
        bt.trend_haircut_weights = ORIG
    for seg_name, seg in [("全样本", prices), ("样本外2017起", prices.loc["2017-01-01":])]:
        df = bt.run_backtest(seg, strat)
        m = summarize(df["nav"], turnover=df.get("turnover"), rf=RF)
        eq = (df["沪深300"] + df["中证500"]).mean()
        m["方案"] = name
        m["样本"] = seg_name
        m["权益均敞口"] = eq
        rows.append(m)

bt.trend_haircut_weights = ORIG

out = pd.DataFrame(rows)
cols = ["方案", "样本", "年化收益", "年化波动", "夏普比率", "索提诺比率", "最大回撤",
        "卡玛比率", "胜率", "年化换手", "权益均敞口"]
out = out[cols].sort_values(["样本", "方案"])
pd.set_option("display.width", 220)
pd.set_option("display.unicode.east_asian_width", True)
print(out.round(4).to_string(index=False))
out.to_csv("output_v2/trend_rule_probe.csv", encoding="utf-8-sig", index=False)
print("\n已保存 output_v2/trend_rule_probe.csv")
