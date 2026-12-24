# -*- coding: utf-8 -*-
"""组合保留层：推荐版 + ERP(PE分位 tilt0.3) + 风险指数(合成·全波动+相关性)。

弃用口径：下行半波动探头、PB 分位、PE-Zscore、纯相关性单探头。
风险指数执行层沿用已验证参数：滞回双阈值 0.82/0.70，最大降仓 35%，冷却 20 日，平滑 5 日，滞后一天。
区间：全样本 / 截短 2009-03 起 / 样本外 2017 起。
"""
import json
import pandas as pd

from aw.backtest import run_backtest
from aw.metrics import summarize
from aw.erp import load_valuation, erp_series, build_erp_budgets
from aw.risk_index import build_vol_score, build_corr_score, combine_scores, scale_hysteresis

RF = 0.0241

with open("config_final.json", encoding="utf-8") as fh:
    cfg = json.load(fh)
prices = pd.read_csv("data/panel7.csv", encoding="utf-8-sig")
prices["date"] = pd.to_datetime(prices["date"])
prices = prices.set_index("date").apply(pd.to_numeric, errors="coerce").dropna(how="any")
strategy = cfg["strategy"]
equity = strategy.get("trend_equity", ["沪深300", "中证500"])

macro = pd.read_csv("data/macro.csv", encoding="utf-8-sig")
macro["date"] = pd.to_datetime(macro["date"])
macro = macro.set_index("date").sort_index()
rf_daily = (macro["rf_1Y"] / 100.0 / 252.0).reindex(prices.index).ffill().fillna(RF / 252.0)

valuation = load_valuation("data/valuation.csv")
erp = erp_series(valuation, macro, val_col="pe_ttm_300", signal="pct")
erp_budgets = build_erp_budgets(list(prices.columns), erp, equity, tilt=0.3)

# 风险指数探头：先用含 ERP 的基线组合收益做全波动探头输入，相关性探头取资产收益面板
rets = prices.pct_change().dropna()
base_erp = run_backtest(prices, strategy, budgets=erp_budgets, rf_daily=rf_daily)
vol_score = build_vol_score(base_erp["ret_net"], window=90, min_periods=252)
corr_score = build_corr_score(rets, window=60, min_periods=252)
combo_score = combine_scores(vol_score, corr_score, mode="max")
risk_scale = scale_hysteresis(combo_score, thr_on=0.82, thr_off=0.70, max_cut=0.35, hold=20, smooth=5)

ROWS = []


def report(name, res, tag):
    m = summarize(res["nav"], res["turnover"], rf=RF)
    m["样本"] = tag
    m["方案"] = name
    m["平均仓位"] = float(res["exposure"].mean())
    m["降仓占比"] = float((res["exposure"] < 0.995).mean())
    ROWS.append(m)
    print(f"{name:<22} 年化 {m['年化收益']:.2%} 波动 {m['年化波动']:.2%} 夏普 {m['夏普比率']:.3f} "
          f"索提诺 {m['索提诺比率']:.3f} 回撤 {m['最大回撤']:.2%} 卡玛 {m['卡玛比率']:.3f} "
          f"换手 {m['年化换手']:.2f} 仓位 {m['平均仓位']:.2%} 降仓 {m['降仓占比']:.1%}")


def run_block(px, tag):
    print(f"\n===== {tag} =====")
    report("基线(七资产+趋势)", run_backtest(px, strategy, rf_daily=rf_daily), tag)
    report("+ERP(PE分位0.3)", run_backtest(px, strategy, budgets=erp_budgets, rf_daily=rf_daily), tag)
    report("+风险指数(合成)", run_backtest(px, strategy, exposure=risk_scale, rf_daily=rf_daily), tag)
    report("最终组合(ERP+风险指数)", run_backtest(px, strategy, budgets=erp_budgets, exposure=risk_scale, rf_daily=rf_daily), tag)


run_block(prices, "全样本")
run_block(prices.loc["2009-03-01":], "截短样本2009-03起")
run_block(prices.loc["2017-01-01":], "样本外2017起")

out = pd.DataFrame(ROWS)
out.to_csv("output_v2/combined_defense_compare.csv", encoding="utf-8-sig", float_format="%.4f", index=False)
print("\n已保存 output_v2/combined_defense_compare.csv")
