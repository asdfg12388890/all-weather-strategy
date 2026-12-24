# -*- coding: utf-8 -*-
"""趋势规则第二轮：压力段 + 分年度对照，定位全样本回撤恶化来源；试 OR/AND 混合规则。"""
import os
import copy
import json
import pandas as pd

import aw.backtest as bt
from aw.metrics import summarize, drawdown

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


def _norm(w):
    t = w.sum()
    return w / t if t > 0 else w


def _ma(hist, n):
    return hist.tail(n).mean()


def rule_base(w, prices, date, lookback, equity, haircut):
    w = w.copy()
    hist = prices.loc[:date]
    if len(hist) < lookback:
        return w
    ma = _ma(hist, lookback)
    last = hist.iloc[-1]
    for a in equity:
        if a in w.index and pd.notna(ma[a]) and pd.notna(last[a]) and last[a] < ma[a]:
            w[a] *= haircut
    return _norm(w)


def rule_dual(w, prices, date, lookback, equity, haircut):
    w = w.copy()
    hist = prices.loc[:date]
    if len(hist) < lookback:
        return w
    ma_s = _ma(hist, 50)
    ma_l = _ma(hist, lookback)
    for a in equity:
        if a in w.index and pd.notna(ma_s[a]) and pd.notna(ma_l[a]) and ma_s[a] < ma_l[a]:
            w[a] *= haircut
    return _norm(w)


def rule_or(w, prices, date, lookback, equity, haircut):
    w = w.copy()
    hist = prices.loc[:date]
    if len(hist) < lookback:
        return w
    ma_s = _ma(hist, 50)
    ma_l = _ma(hist, lookback)
    last = hist.iloc[-1]
    for a in equity:
        if a not in w.index or pd.isna(ma_l[a]) or pd.isna(last[a]):
            continue
        below = last[a] < ma_l[a]
        bear = pd.notna(ma_s[a]) and ma_s[a] < ma_l[a]
        if below or bear:
            w[a] *= haircut
    return _norm(w)


def rule_and(w, prices, date, lookback, equity, haircut):
    w = w.copy()
    hist = prices.loc[:date]
    if len(hist) < lookback:
        return w
    ma_s = _ma(hist, 50)
    ma_l = _ma(hist, lookback)
    last = hist.iloc[-1]
    for a in equity:
        if a not in w.index or pd.isna(ma_l[a]) or pd.isna(last[a]):
            continue
        below = last[a] < ma_l[a]
        bear = pd.notna(ma_s[a]) and ma_s[a] < ma_l[a]
        if below and bear:
            w[a] *= haircut
    return _norm(w)


RULES = {
    "BASE 价格破MA200": rule_base,
    "V2 双均线50/200": rule_dual,
    "V6 OR 破位∪空头": rule_or,
    "V7 AND 破位∩空头": rule_and,
}

SEGMENTS = [
    ("2008 金融危机", "2008-01-01", "2008-12-31"),
    ("2015 股灾", "2015-06-01", "2015-09-30"),
    ("2020 疫情", "2020-01-01", "2020-04-30"),
    ("2022 回撤", "2022-01-01", "2022-12-31"),
]

ORIG = bt.trend_haircut_weights
total_rows, seg_rows, yearly_rows = [], [], []

for name, func in RULES.items():
    strat = copy.deepcopy(base_strat)
    strat["trend_enable"] = True
    bt.trend_haircut_weights = func
    res = {}
    for seg_name, seg in [("全样本", prices), ("样本外2017起", prices.loc["2017-01-01":])]:
        df = bt.run_backtest(seg, strat)
        m = summarize(df["nav"], turnover=df.get("turnover"), rf=RF)
        m["方案"] = name
        m["样本"] = seg_name
        m["权益均敞口"] = (df["沪深300"] + df["中证500"]).mean()
        total_rows.append(m)
        res[seg_name] = df
    nav = res["全样本"]["nav"]
    for sname, s, e in SEGMENTS:
        seg_nav = nav.loc[s:e]
        if len(seg_nav) < 5:
            continue
        dd = seg_nav / seg_nav.cummax() - 1.0
        seg_rows.append({
            "方案": name, "段": sname, "区间收益": float(seg_nav.iloc[-1] / seg_nav.iloc[0] - 1),
            "段内最大回撤": float(dd.min()),
        })
    yr = nav.resample("YE").last().pct_change()
    for y, v in yr.dropna().items():
        yearly_rows.append({"方案": name, "年份": y.year, "年度收益": float(v)})

bt.trend_haircut_weights = ORIG

total = pd.DataFrame(total_rows)
tcols = ["方案", "样本", "年化收益", "年化波动", "夏普比率", "索提诺比率", "最大回撤", "卡玛比率", "年化换手", "权益均敞口"]
total = total[tcols].sort_values(["样本", "方案"])
print("===== 总指标 =====")
print(total.round(4).to_string(index=False))

seg = pd.DataFrame(seg_rows)
seg_p = seg.pivot_table(index="段", columns="方案", values="段内最大回撤")
print("\n===== 压力段内最大回撤 =====")
print(seg_p.round(4).to_string())
seg_r = seg.pivot_table(index="段", columns="方案", values="区间收益")
print("\n===== 压力段区间收益 =====")
print(seg_r.round(4).to_string())

yr = pd.DataFrame(yearly_rows).pivot_table(index="年份", columns="方案", values="年度收益")
print("\n===== 年度收益 =====")
print(yr.round(4).to_string())

total.to_csv("output_v2/trend_rule_stress_total.csv", encoding="utf-8-sig", index=False)
seg.to_csv("output_v2/trend_rule_stress_seg.csv", encoding="utf-8-sig", index=False)
yr.to_csv("output_v2/trend_rule_yearly.csv", encoding="utf-8-sig")
print("\n已保存 trend_rule_stress_total / stress_seg / yearly")
