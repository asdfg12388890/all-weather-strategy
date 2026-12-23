# -*- coding: utf-8 -*-
"""ERP 口径对照：PE-分位(现版) vs PB-分位 vs PE-Zscore，tilt 统一 0.3。

全样本 + 截短样本(2009-03 起)，输出年化/波动/夏普/索提诺/回撤/卡玛/换手，
并做各版信号方向检验（6 月前瞻相关与高低组收益差）。
"""
import json
import pandas as pd

from aw.backtest import run_backtest
from aw.metrics import summarize
from aw.erp import load_valuation, erp_series, build_erp_budgets, signal_direction_check

RF = 0.0241
TILT = 0.3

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
valuation = load_valuation("data/valuation.csv")

# 三个候选口径
VARIANTS = [
    ("PE-分位(现版)", dict(val_col="pe_ttm_300", signal="pct")),
    ("PB-分位", dict(val_col="pb_300", signal="pct")),
    ("PE-Zscore", dict(val_col="pe_ttm_300", signal="z")),
]

erp_map = {name: erp_series(valuation, macro, **kw) for name, kw in VARIANTS}

print("[方向检验] 各版信号 q 与未来沪深300收益：")
for name, erp in erp_map.items():
    chk = signal_direction_check(erp, prices["沪深300"], horizons=(6,))
    v = chk.get(6, {})
    if "corr_q_fwd" in v:
        print(f"  {name:<16} n={v['n']} 6月相关={v['corr_q_fwd']:.3f} "
              f"高组={v['high_q_fwd']:.2%} 低组={v['low_q_fwd']:.2%} 差={v['spread_hi_minus_lo']:.2%}")
    else:
        print(f"  {name:<16} 样本不足")

results = []


def report(name, res, tag):
    m = summarize(res["nav"], res["turnover"], rf=RF)
    print(f"{name:<22} 年化 {m['年化收益']:.2%} 波动 {m['年化波动']:.2%} 夏普 {m['夏普比率']:.3f} "
          f"索提诺 {m['索提诺比率']:.3f} 回撤 {m['最大回撤']:.2%} 卡玛 {m['卡玛比率']:.3f} "
          f"换手 {m['年化换手']:.2f}")
    results.append({"样本": tag, "方案": name, **m})
    return m


def run_block(px, tag):
    print(f"\n===== {tag} =====")
    base = run_backtest(px, strategy)
    report("推荐版(无ERP)", base, tag)
    for name, erp in erp_map.items():
        budgets = build_erp_budgets(list(px.columns), erp, equity, tilt=TILT)
        res = run_backtest(px, strategy, budgets=budgets)
        report(name, res, tag)


run_block(prices, "全样本")
run_block(prices.loc["2009-03-01":], "截短样本2009-03起")

out = pd.DataFrame(results)
out.to_csv("output_v2/erp_v2_compare.csv", encoding="utf-8-sig", float_format="%.4f", index=False)
print("\n已保存 output_v2/erp_v2_compare.csv")
