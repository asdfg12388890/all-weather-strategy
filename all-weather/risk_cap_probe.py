# -*- coding: utf-8 -*-
"""黄金风险贡献上限实验；使用已修复的敞口交易成本口径。"""
from __future__ import annotations
import copy
import json
import os
from pathlib import Path
import numpy as np
import pandas as pd
from aw.backtest import run_backtest
from aw.erp import load_valuation, erp_series, build_erp_budgets
from aw.metrics import summarize, yearly_returns
from aw.risk import estimate_cov, risk_contributions
from aw.risk_index import build_combo_risk_scale

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
OUT = ROOT / "output_risk_cap_probe"
OUT.mkdir(exist_ok=True)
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


def run(override):
    s = copy.deepcopy(BASE)
    s.update(override)
    probe = run_backtest(prices, s, budgets=budgets, rf_daily=rf_daily)
    exposure = build_combo_risk_scale(prices, probe["ret_net"], risk_params)
    return run_backtest(prices, s, budgets=budgets, exposure=exposure, rf_daily=rf_daily)


def met(res, start=None):
    sub = res if start is None else res.loc[res.index >= pd.Timestamp(start)]
    nav = sub["nav"] / sub["nav"].iloc[0]
    return summarize(nav, sub["turnover"], rf=RF)

rows, yearly, navs, rc_means = [], {}, {}, {}
for name, override in [
    ("R0_正式基线", {}),
    ("R1_黄金风险贡献上限25%", {"risk_caps": {"黄金": 0.25}}),
    ("R2_黄金风险贡献上限20%", {"risk_caps": {"黄金": 0.20}}),
    ("R3_黄金权重上限12%", {"asset_caps": {"黄金": 0.12}}),
]:
    print("运行", name, flush=True)
    res = run(override)
    row = {"方案": name}
    for label, start in [("全样本", None), ("2009后", "2009-03-01"), ("2017后", "2017-01-01")]:
        m = met(res, start)
        for k in ["年化收益", "年化波动", "夏普比率", "最大回撤", "卡玛比率", "年化换手"]:
            row[f"{label}_{k}"] = m[k]
    rows.append(row)
    yearly[name] = yearly_returns(res["nav"])
    navs[name] = res["nav"]
    rets = prices.pct_change().dropna()
    rc_rows = []
    for date, r in res.iterrows():
        hist = rets.loc[rets.index < date].tail(BASE["lookback"])
        if len(hist) < 60:
            continue
        cov = estimate_cov(hist, BASE["cov_method"], BASE["cov_halflife"]).to_numpy()
        w = r[ASSETS].to_numpy(float) * r["exposure"]
        rc_rows.append(risk_contributions(w, cov))
    rc = pd.DataFrame(rc_rows, columns=ASSETS)
    rc_means[name] = rc.mean()

metrics_df = pd.DataFrame(rows).set_index("方案")
metrics_df.to_csv(OUT / "risk_cap_metrics.csv", encoding="utf-8-sig", float_format="%.6f")
pd.DataFrame(yearly).to_csv(OUT / "risk_cap_yearly.csv", encoding="utf-8-sig", float_format="%.6f")
pd.DataFrame(navs).to_csv(OUT / "risk_cap_nav.csv", encoding="utf-8-sig", float_format="%.8f")
pd.DataFrame(rc_means).T.to_csv(OUT / "risk_cap_contributions.csv", encoding="utf-8-sig", float_format="%.6f")
print("\n" + metrics_df.round(4).to_string())
print("\n平均风险贡献:\n" + pd.DataFrame(rc_means).T.round(4).to_string())
