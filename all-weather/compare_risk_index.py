# -*- coding: utf-8 -*-
"""P0 风险指数控回撤层对照：推荐版(七资产+趋势+固定ERP) 叠加不同风险指数口径。

口径（风险指数均取推荐版实际组合收益为探头输入，相关性探头取资产收益面板）：
    B 下行半波动   : EWMA 下行半波动扩展分位（上涨不报警）
    A 全波动       : EWMA 全波动扩展分位（涨跌都算风险）
    相关性         : 60 日滚动资产间平均相关的扩展分位
    合成·下行+相关性 : max(下行分位, 相关性分位)
    合成·全波动+相关性: max(全波动分位, 相关性分位)

执行层统一滞回双阈值 + 冷却 + 平滑，滞后一天；空仓部分按 1Y 国债日收益计息。
区间：全样本 / 截短 2009-03 起 / 样本外 2017 起；并解剖 2008 极端段与预警有效性。
"""
import json
import numpy as np
import pandas as pd

from aw.backtest import run_backtest
from aw.metrics import summarize, drawdown
from aw.erp import load_valuation, erp_series, build_erp_budgets
from aw.risk_index import (
    build_downside_score,
    build_vol_score,
    build_corr_score,
    combine_scores,
    scale_hysteresis,
)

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

rets = prices.pct_change().dropna()

# 先跑基线推荐版，用其实际组合日收益作为风险指数探头输入（不再用资产等权均值近似）
base = run_backtest(prices, strategy, budgets=erp_budgets, rf_daily=rf_daily)
port_ret = base["ret_net"]

down_score = build_downside_score(port_ret, halflife=45, mar=0.0, min_periods=252)
vol_score = build_vol_score(port_ret, window=90, min_periods=252)
corr_score = build_corr_score(rets, window=60, min_periods=252)
combo_down = combine_scores(down_score, corr_score, mode="max")
combo_vol = combine_scores(vol_score, corr_score, mode="max")

SCORE_SERIES = {
    "B 下行半波动": down_score,
    "A 全波动": vol_score,
    "相关性探头": corr_score,
    "合成·下行+相关性": combo_down,
    "合成·全波动+相关性": combo_vol,
}

SCALE = {
    name: scale_hysteresis(
        score, thr_on=0.82, thr_off=0.70, max_cut=0.35, hold=20, smooth=5
    )
    for name, score in SCORE_SERIES.items()
}

results = []
warn_rows = []


def evaluate(name: str, df: pd.DataFrame, tag: str) -> dict:
    m = summarize(df["nav"], turnover=df.get("turnover"), rf=RF)
    m["样本"] = tag
    m["方案"] = name
    m["平均仓位"] = float(df["exposure"].mean())
    m["降仓天数占比"] = float((df["exposure"] < 0.995).mean())
    dd = drawdown(df["nav"])
    if 2008 in dd.index.year:
        m["2008最大回撤"] = float(dd[dd.index.year == 2008].min())
    yr = df["nav"].resample("YE").last()
    prev = yr.shift(1)
    prev.iloc[0] = df["nav"].iloc[0]
    yrret = yr / prev - 1.0
    if 2008 in yrret.index.year:
        m["2008年"] = float(yrret[yrret.index.year == 2008].iloc[0])
    return m


def run_block(px, tag):
    print(f"\n===== {tag} =====")
    base_df = run_backtest(px, strategy, budgets=erp_budgets, rf_daily=rf_daily)
    rows = [("推荐版(无风险指数)", base_df, None)]
    for name, scale in SCALE.items():
        df = run_backtest(px, strategy, budgets=erp_budgets, exposure=scale, rf_daily=rf_daily)
        rows.append((name, df, scale))
    for name, df, scale in rows:
        m = evaluate(name, df, tag)
        print(f"{name:<18} 年化 {m['年化收益']:.2%} 波动 {m['年化波动']:.2%} 夏普 {m['夏普比率']:.3f} "
              f"索提诺 {m['索提诺比率']:.3f} 回撤 {m['最大回撤']:.2%} 卡玛 {m['卡玛比率']:.3f} "
              f"换手 {m['年化换手']:.2f} 仓位 {m['平均仓位']:.2%}")
        results.append(m)
    return base_df


base_full = run_block(prices, "全样本")
run_block(prices.loc["2009-03-01":], "截短样本2009-03起")
run_block(prices.loc["2017-01-01":], "样本外2017起")

# 预警有效性：各口径降仓日 vs 满仓日的未来 20 日净收益
print("\n=== 预警有效性（未来20日净收益，全样本）===")
fwd20 = base_full["ret_net"].rolling(20).sum().shift(-20)
for name, scale in SCALE.items():
    df = run_backtest(prices, strategy, budgets=erp_budgets, exposure=scale, rf_daily=rf_daily)
    warn = df["exposure"] < 0.995
    f = df["ret_net"].rolling(20).sum().shift(-20)
    warn_rows.append({
        "方案": name,
        "降仓占比": float(warn.mean()),
        "降仓日未来20日": float(f[warn].mean()) if warn.any() else np.nan,
        "满仓日未来20日": float(f[~warn].mean()),
    })
    print(f"  {name:<18} 降仓占比 {warn.mean():.1%}  降仓日 {f[warn].mean()*100:.2f}%  满仓日 {f[~warn].mean()*100:.2f}%")

out = pd.DataFrame(results)
out.to_csv("output_v2/risk_index_compare.csv", encoding="utf-8-sig", float_format="%.4f", index=False)
pd.DataFrame(warn_rows).to_csv(
    "output_v2/risk_index_warn.csv", encoding="utf-8-sig", float_format="%.4f", index=False
)
print("\n已保存 output_v2/risk_index_compare.csv 与 risk_index_warn.csv")
