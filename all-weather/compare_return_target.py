# -*- coding: utf-8 -*-
"""收益目标可行性对照：不加杠杆天花板 vs 杠杆候选档与融资成本敏感性。

目的：在干净前视引擎口径下，回答"年化 7.5% / 8% 需要付出什么代价"。本脚本只做对照实验，
不固化为正式配置；正式固化口径见 config_final.json 与 output_v2/final_metrics.csv。

两部分：
1. 不加杠杆（max_leverage=1.0）：扫 ERP 倾斜、趋势开关、风险层降仓，看现有七资产池
   不借钱的收益天花板。
2. 杠杆候选档：目标波动 6%、风险层最大降仓 35%、趋势折让 0.25，扫杠杆上限 1.15~1.30，
   并按 0% / 3% / 4.5% 年化融资利率计提杠杆利息，记录平均杠杆、敞口与回撤区间。

区间：全样本 2004-12-31 ~ 2026-10-09（warmup 252 交易日剔除）；样本外 2017-01-01 起。
无风险利率 rf=2.41%，单边成本 20bp。
"""
import itertools
import json
import os

import pandas as pd

from aw.backtest import run_backtest
from aw.metrics import summarize, metrics, yearly_returns
from aw.erp import load_valuation, erp_series, build_erp_budgets
from aw.risk_index import build_combo_risk_scale

RF = 0.0241
OOS_START = pd.Timestamp("2017-01-01")
EQUITY = ["沪深300", "中证500"]
COMMOD = ["商品", "沪铜", "豆粕"]

with open("config.json", encoding="utf-8") as fh:
    cfg = json.load(fh)
base_s = cfg["strategy"]

prices = pd.read_csv("data/panel7.csv", encoding="utf-8-sig")
prices["date"] = pd.to_datetime(prices["date"])
prices = prices.set_index("date").apply(pd.to_numeric, errors="coerce")

macro = pd.read_csv("data/macro.csv", encoding="utf-8-sig")
macro["date"] = pd.to_datetime(macro["date"])
macro = macro.set_index("date").sort_index()
rf_daily = (macro["rf_1Y"] / 100.0 / 252.0).reindex(prices.index).ffill().fillna(RF / 252.0)

valuation = load_valuation("data/valuation.csv")
erp = erp_series(valuation, macro, val_col="pe_ttm_300", signal="pct")


def oos_metrics(res: pd.DataFrame) -> dict:
    sub = res.loc[res.index >= OOS_START]
    nav = sub["nav"] / sub["nav"].iloc[0]
    return metrics(nav, ret=nav.pct_change().dropna(), rf=RF)


def assemble(lev, tilt, trend_on, cut, hc=0.25, lever_rate=0.0):
    """装配最终组合：ERP 预算 + 合成风险指数防御层，返回逐日结果。"""
    s = {**base_s, "trend_enable": trend_on, "trend_lookback": 200,
         "trend_haircut": hc, "trend_equity": EQUITY,
         "vol_target": 0.06, "max_leverage": lev}
    budgets = build_erp_budgets(list(prices.columns), erp, EQUITY, tilt=tilt) if tilt > 0 else None
    probe = run_backtest(prices, s, budgets=budgets, rf_daily=rf_daily)
    exposure = None
    if cut > 0:
        exposure = build_combo_risk_scale(
            prices, probe["ret_net"],
            {"vol_window": 90, "corr_window": 60, "min_periods": 252,
             "thr_on": 0.82, "thr_off": 0.70, "max_cut": cut, "hold": 20, "smooth": 5})
    return run_backtest(prices, s, budgets=budgets, exposure=exposure,
                        rf_daily=rf_daily, lever_rate=lever_rate)


# ---------- 第一部分：不加杠杆天花板 ----------
nolev_rows = []
for tilt, trend_on, cut in itertools.product([0.0, 0.3, 0.5], [True, False], [0.35, 0.0]):
    res = assemble(1.0, tilt, trend_on, cut)
    m = summarize(res["nav"], res["turnover"], rf=RF)
    oos = oos_metrics(res)
    avg_w = res[list(prices.columns)].mean()
    nolev_rows.append({
        "ERP倾斜": tilt, "趋势层": "开" if trend_on else "关", "风险层降仓": cut,
        "全样本年化": m["年化收益"], "全样本波动": m["年化波动"], "全样本夏普": m["夏普比率"],
        "全样本回撤": m["最大回撤"], "全样本卡玛": m["卡玛比率"],
        "样本外年化": oos["年化收益"], "样本外回撤": oos["最大回撤"], "样本外夏普": oos["夏普比率"],
        "权益均值": float(avg_w[EQUITY].sum()), "国债均值": float(avg_w["国债"]),
    })

nolev = pd.DataFrame(nolev_rows).sort_values("全样本年化", ascending=False)
os.makedirs("output_v2", exist_ok=True)
nolev.to_csv("output_v2/return_target_nolev.csv", encoding="utf-8-sig",
             float_format="%.4f", index=False)
print("=== 不加杠杆天花板（按全样本年化排序）===")
print(nolev.to_string(index=False, float_format=lambda x: f"{x:.4f}"))

# ---------- 第二部分：杠杆候选档 + 融资成本 ----------
lev_rows, yearly_rows = [], {}
for lev in [1.15, 1.20, 1.25, 1.30]:
    res0 = assemble(lev, 0.3, True, 0.35, lever_rate=0.0)
    res3 = assemble(lev, 0.3, True, 0.35, lever_rate=0.03)
    res45 = assemble(lev, 0.3, True, 0.35, lever_rate=0.045)
    m0, m3, m45 = summarize(res0["nav"], res0["turnover"], rf=RF), \
        summarize(res3["nav"], res3["turnover"], rf=RF), \
        summarize(res45["nav"], res45["turnover"], rf=RF)
    oos = oos_metrics(res0)
    dd = res0["nav"] / res0["nav"].cummax() - 1.0
    trough = dd.idxmin()
    peak = res0["nav"].loc[:trough].idxmax()
    avg_w = res0[list(prices.columns)].mean()
    lev_rows.append({
        "杠杆上限": lev,
        "全样本年化_不计息": m0["年化收益"], "全样本回撤": m0["最大回撤"],
        "全样本夏普": m0["夏普比率"], "全样本卡玛": m0["卡玛比率"],
        "全样本波动": m0["年化波动"], "全样本换手": m0["年化换手"],
        "样本外年化": oos["年化收益"], "样本外回撤": oos["最大回撤"], "样本外夏普": oos["夏普比率"],
        "扣3%息年化": m3["年化收益"], "扣4.5%息年化": m45["年化收益"],
        "回撤起点": peak.strftime("%Y-%m-%d"), "回撤谷底": trough.strftime("%Y-%m-%d"),
        "平均杠杆": float(res0["leverage"].mean()), "最大杠杆": float(res0["leverage"].max()),
        "权益均值": float(avg_w[EQUITY].sum()), "国债均值": float(avg_w["国债"]),
        "黄金均值": float(avg_w["黄金"]), "商品均值": float(avg_w[COMMOD].sum()),
    })
    yearly_rows[lev] = yearly_returns(res0["nav"])

lev_df = pd.DataFrame(lev_rows)
lev_df.to_csv("output_v2/return_target_leverage.csv", encoding="utf-8-sig",
              float_format="%.4f", index=False)
pd.DataFrame(yearly_rows).to_csv("output_v2/return_target_leverage_yearly.csv",
                                 encoding="utf-8-sig", float_format="%.4f")

print("\n=== 杠杆候选档（不计息口径）===")
print(lev_df.to_string(index=False, float_format=lambda x: f"{x:.4f}"))
print("\n已保存 output_v2/return_target_nolev.csv、return_target_leverage.csv、"
      "return_target_leverage_yearly.csv")
