# -*- coding: utf-8 -*-
"""P0 对照：推荐版(七资产+趋势)  vs  叠加 ERP 股债性价比风险预算。

输出全样本与截短样本(2009-03 起)的年化/波动/夏普/索提诺/回撤/卡玛/换手，
并先做 ERP 信号方向检验（高分位是否对应未来更高权益收益）。
"""
import json
import pandas as pd

from aw.backtest import run_backtest, buy_and_hold
from aw.metrics import summarize
from aw.erp import load_valuation, erp_series, build_erp_budgets, signal_direction_check

RF = 0.0241  # 与现有 final_metrics 口径一致（区间 1Y 国债均值）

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

erp = erp_series(valuation, macro)
print(f"[erp] 月度样本 {erp.dropna(subset=['erp']).shape[0]}  "
      f"{erp.index.min():%Y-%m} ~ {erp.index.max():%Y-%m}")

# 方向检验：ERP 分位 vs 未来权益收益
chk = signal_direction_check(erp, prices["沪深300"])
print("\n[方向检验] ERP 分位 q 与未来沪深300收益：")
for h, v in chk.items():
    if "corr_q_fwd" in v:
        print(f"  未来{h}月: n={v['n']} 相关={v['corr_q_fwd']:.3f} "
              f"高分位={v['high_q_fwd']:.2%} 低分位={v['low_q_fwd']:.2%} "
              f"差={v['spread_hi_minus_lo']:.2%}")
    else:
        print(f"  未来{h}月: n={v['n']} 样本不足")


results = []


def report(name, res, tag):
    m = summarize(res["nav"], res["turnover"], rf=RF)
    print(f"{name:<28} 年化 {m['年化收益']:.2%} 波动 {m['年化波动']:.2%} 夏普 {m['夏普比率']:.3f} "
          f"索提诺 {m['索提诺比率']:.3f} 回撤 {m['最大回撤']:.2%} 卡玛 {m['卡玛比率']:.3f} "
          f"换手 {m['年化换手']:.2f}")
    results.append({"样本": tag, "方案": name, **m})
    return m


def run_block(px, tag):
    print(f"\n===== {tag} =====")
    base = run_backtest(px, strategy)
    report("推荐版(七资产+趋势)", base, tag)
    for tilt in (0.2, 0.3, 0.5):
        budgets = build_erp_budgets(list(px.columns), erp, equity, tilt=tilt)
        res = run_backtest(px, strategy, budgets=budgets)
        report(f"推荐版+ERP tilt{tilt}", res, tag)


run_block(prices, "全样本")
run_block(prices.loc["2009-03-01":], "截短样本2009-03起")

bench = buy_and_hold(prices, cfg["benchmark"], strategy.get("cost_bps", 20))
report("基准 60/40", bench, "全样本")

out = pd.DataFrame(results)
out.to_csv("output_v2/erp_compare.csv", encoding="utf-8-sig", float_format="%.4f", index=False)
print("\n已保存 output_v2/erp_compare.csv")
