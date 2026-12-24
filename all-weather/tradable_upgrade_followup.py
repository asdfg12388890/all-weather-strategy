# -*- coding: utf-8 -*-
"""改进实验补充：黄金权重约束、504日窗口计费版本、固定子区间稳定性。"""
from __future__ import annotations
import copy
import json
import os
from pathlib import Path
import numpy as np
import pandas as pd
from aw.backtest import run_backtest
from aw.erp import load_valuation, erp_series, build_erp_budgets
from aw.metrics import summarize
from aw.risk_index import build_combo_risk_scale

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
OUT = ROOT / "output_upgrade_probe"
RF = 0.0241
CFG = json.load(open("config_final.json", encoding="utf-8"))
BASE = CFG["strategy"]
ASSETS = [a["name"] for a in CFG["assets"]]
prices = pd.read_csv("data/panel7.csv", encoding="utf-8-sig")
prices["date"] = pd.to_datetime(prices["date"])
prices = prices.set_index("date").apply(pd.to_numeric, errors="coerce").sort_index()
macro = pd.read_csv("data/macro.csv", encoding="utf-8-sig")
macro["date"] = pd.to_datetime(macro["date"])
macro = macro.set_index("date").sort_index()
rf_daily = (macro["rf_1Y"] / 100 / 252).reindex(prices.index).ffill().fillna(RF / 252)
valuation = load_valuation("data/valuation.csv")
erp = erp_series(valuation, macro, val_col="pe_ttm_300", signal="pct")
budgets = build_erp_budgets(ASSETS, erp, BASE["trend_equity"], tilt=BASE["erp"]["tilt"])
risk_params = {k: v for k, v in BASE["risk_index"].items() if k not in ("enable", "mode")}


def run(override, charge=False):
    s = copy.deepcopy(BASE)
    s.update(override)
    probe = run_backtest(prices, s, budgets=budgets, rf_daily=rf_daily)
    exposure = build_combo_risk_scale(prices, probe["ret_net"], risk_params)
    return run_backtest(prices, s, budgets=budgets, exposure=exposure, rf_daily=rf_daily,
                        cost_exposure_changes=charge)


def met(res, start=None, end=None):
    sub = res if start is None else res.loc[res.index >= pd.Timestamp(start)]
    if end is not None:
        sub = sub.loc[sub.index <= pd.Timestamp(end)]
    nav = sub["nav"] / sub["nav"].iloc[0]
    return summarize(nav, sub["turnover"], rf=RF)

rows, navs = [], {}
for name, override, charge in [
    ("A5_黄金上限12%", {"asset_caps": {"黄金": 0.12}}, False),
    ("A6_黄金上限10%", {"asset_caps": {"黄金": 0.10}}, False),
    ("B5_504日窗口_风险层计费", {"lookback": 504}, True),
]:
    print("运行", name, flush=True)
    res = run(override, charge)
    navs[name] = res["nav"]
    row = {"方案": name}
    for label, start in [("全样本", None), ("2009后", "2009-03-01"), ("2017后", "2017-01-01")]:
        m = met(res, start)
        for k in ["年化收益", "年化波动", "夏普比率", "最大回撤", "卡玛比率", "年化换手"]:
            row[f"{label}_{k}"] = m[k]
    rows.append(row)
extra = pd.DataFrame(rows).set_index("方案")
extra.to_csv(OUT / "followup_metrics.csv", encoding="utf-8-sig", float_format="%.6f")
pd.DataFrame(navs).to_csv(OUT / "followup_nav.csv", encoding="utf-8-sig", float_format="%.8f")

# 用已保存净值检查固定子区间；每年换手需从原指标表读取，不参与分段比较。
nav_all = pd.read_csv(OUT / "upgrade_nav.csv", encoding="utf-8-sig")
nav_all["date"] = pd.to_datetime(nav_all["date"])
nav_all = nav_all.set_index("date")
periods = [("2006-2010", "2006-01-01", "2010-12-31"),
           ("2011-2015", "2011-01-01", "2015-12-31"),
           ("2016-2020", "2016-01-01", "2020-12-31"),
           ("2021-2026", "2021-01-01", "2026-12-31")]
sub_rows = []
for name in nav_all.columns:
    for label, start, end in periods:
        nav = nav_all.loc[start:end, name]
        nav = nav / nav.iloc[0]
        m = summarize(nav, rf=RF)
        sub_rows.append({"方案": name, "区间": label, "年化收益": m["年化收益"],
                         "夏普比率": m["夏普比率"], "最大回撤": m["最大回撤"]})
pd.DataFrame(sub_rows).to_csv(OUT / "subperiod_metrics.csv", encoding="utf-8-sig", float_format="%.6f")
print("\n" + extra.round(4).to_string())
print("\n固定子区间（基线/B1/A2/C2）:")
sub = pd.DataFrame(sub_rows)
print(sub[sub["方案"].isin(["B0_基线", "B1_协方差504日EWMA", "A2_国债上限55%", "C2_半年再平衡"])].round(4).to_string(index=False))
