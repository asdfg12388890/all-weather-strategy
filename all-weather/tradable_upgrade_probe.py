# -*- coding: utf-8 -*-
"""现有可交易资产池改进实验：不修改正式配置，不引入新资产。

统一使用 config_final.json 的双层 ERC + ERP + 风险指数口径，比较全样本、
2009-03 起与 2017 起三个区间。动态敞口候选对敞口变化计交易成本。
"""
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
from aw.risk_index import build_combo_risk_scale, rolling_full_vol

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
OUT = ROOT / "output_upgrade_probe"
OUT.mkdir(exist_ok=True)
RF = 0.0241

with open("config_final.json", encoding="utf-8") as fh:
    CFG = json.load(fh)
BASE = CFG["strategy"]
ASSETS = [a["name"] for a in CFG["assets"]]

prices = pd.read_csv("data/panel7.csv", encoding="utf-8-sig")
prices["date"] = pd.to_datetime(prices["date"])
prices = prices.set_index("date").apply(pd.to_numeric, errors="coerce").sort_index()
macro = pd.read_csv("data/macro.csv", encoding="utf-8-sig")
macro["date"] = pd.to_datetime(macro["date"])
macro = macro.set_index("date").sort_index()
rf_daily = (macro["rf_1Y"] / 100.0 / 252.0).reindex(prices.index).ffill().fillna(RF / 252.0)
valuation = load_valuation("data/valuation.csv")
erp = erp_series(valuation, macro, val_col="pe_ttm_300", signal="pct")
EQUITY = BASE["trend_equity"]
budgets = build_erp_budgets(ASSETS, erp, EQUITY, tilt=BASE["erp"]["tilt"])
risk_params = {k: v for k, v in BASE["risk_index"].items() if k not in ("enable", "mode")}


def segment_metrics(res: pd.DataFrame, start: str | None = None) -> dict:
    sub = res if start is None else res.loc[res.index >= pd.Timestamp(start)]
    nav = sub["nav"] / sub["nav"].iloc[0]
    return summarize(nav, sub["turnover"], rf=RF)


def assemble(strategy: dict, dynamic_guard: bool = False, charge_exposure: bool = False):
    probe = run_backtest(prices, strategy, budgets=budgets, rf_daily=rf_daily)
    exposure = build_combo_risk_scale(prices, probe["ret_net"], risk_params)
    if dynamic_guard:
        # 只用当日及以前数据，shift(1) 后执行；风险层仍可进一步降仓。
        vol = rolling_full_vol(probe["ret_net"], window=90)
        guard = (0.07 / vol).clip(lower=0.75, upper=1.0).shift(1).fillna(1.0)
        exposure = pd.concat([exposure, guard], axis=1).min(axis=1)
    return run_backtest(
        prices, strategy, budgets=budgets, exposure=exposure, rf_daily=rf_daily,
        cost_exposure_changes=charge_exposure,
    )


variants: list[tuple[str, dict, bool, bool]] = [
    ("B0_基线", {}, False, True),
    ("A1_黄金上限20%", {"asset_caps": {"黄金": 0.20}}, False, False),
    ("A2_国债上限55%", {"asset_caps": {"国债": 0.55}}, False, False),
    ("A3_国债上限50%", {"asset_caps": {"国债": 0.50}}, False, False),
    ("A4_国债55%黄金20%", {"asset_caps": {"国债": 0.55, "黄金": 0.20}}, False, False),
    ("B1_协方差504日EWMA", {"lookback": 504}, False, False),
    ("B2_协方差252日样本", {"cov_method": "sample"}, False, False),
    ("B3_协方差252日LW", {"cov_method": "lw"}, False, False),
    ("B4_协方差252日对角收缩", {"cov_method": "shrink"}, False, False),
    ("C1_季度加偏离5%", {"drift_threshold": 0.05}, False, False),
    ("C2_半年再平衡", {"rebalance": "H"}, False, False),
    ("C3_月度加偏离8%", {"rebalance": "M", "drift_threshold": 0.08}, False, False),
    ("C4_纯月度再平衡", {"rebalance": "M"}, False, False),
    ("D1_杠杆上限85%", {"max_leverage": 0.85}, False, False),
    ("D2_波动7%动态降杠杆", {}, True, True),
    ("X0_旧口径不计敞口成本", {}, False, False),
]

# pandas 3 的 H 不是内置频率，补上半年末调仓支持。
import aw.backtest as bt
_original_rebalance_dates = bt.rebalance_dates

def _rebalance_dates(index, freq):
    if str(freq).upper() == "H":
        s = pd.Series(index, index=index)
        return pd.DatetimeIndex(s.resample("2QE").max().dropna().values)
    return _original_rebalance_dates(index, freq)

bt.rebalance_dates = _rebalance_dates

rows, yearly, avg_weights, navs = [], {}, {}, {}
baseline_res = None
for name, override, dynamic_guard, charge_exposure in variants:
    print(f"运行 {name} ...", flush=True)
    strategy = copy.deepcopy(BASE)
    strategy.update(override)
    res = assemble(strategy, dynamic_guard, charge_exposure)
    if name == "B0_基线":
        baseline_res = res.copy()
    row = {"方案": name}
    for label, start in [("全样本", None), ("2009后", "2009-03-01"), ("2017后", "2017-01-01")]:
        m = segment_metrics(res, start)
        for metric in ["年化收益", "年化波动", "夏普比率", "最大回撤", "卡玛比率", "年化换手"]:
            row[f"{label}_{metric}"] = m[metric]
    yr = yearly_returns(res["nav"])
    row["最差年度收益"] = float(yr.min())
    row["正收益年份占比"] = float((yr > 0).mean())
    row["平均杠杆"] = float(res["leverage"].mean())
    row["平均敞口"] = float(res["exposure"].mean())
    rows.append(row)
    yearly[name] = yr
    avg_weights[name] = res[ASSETS].mean()
    navs[name] = res["nav"]

metrics_df = pd.DataFrame(rows).set_index("方案")
metrics_df.to_csv(OUT / "upgrade_metrics.csv", encoding="utf-8-sig", float_format="%.6f")
pd.DataFrame(yearly).to_csv(OUT / "upgrade_yearly.csv", encoding="utf-8-sig", float_format="%.6f")
pd.DataFrame(avg_weights).T.to_csv(OUT / "upgrade_weights.csv", encoding="utf-8-sig", float_format="%.6f")
pd.DataFrame(navs).to_csv(OUT / "upgrade_nav.csv", encoding="utf-8-sig", float_format="%.8f")

# 与已推送正式版逐日核对，确保新增可选功能没有改变基线。
official = pd.read_csv("output_v2/final_daily.csv", encoding="utf-8-sig")
official["date"] = pd.to_datetime(official["date"])
official = official.set_index("date")
joined = baseline_res[["nav", "ret_net"]].join(official[["nav", "ret_net"]], rsuffix="_official", how="inner")
replication_error = float(np.max(np.abs(joined["nav"] - joined["nav_official"])))
if replication_error > 1e-10:
    raise AssertionError(f"基线复现失败，最大净值误差 {replication_error}")

# 基线风险贡献：每日用昨日可见历史估计协方差，再乘当日收盘权重。
rets = prices.pct_change().replace([np.inf, -np.inf], np.nan).dropna()
rc_records = []
for date, row in baseline_res.iterrows():
    hist = rets.loc[rets.index < date].tail(BASE["lookback"])
    if len(hist) < 60:
        continue
    cov = estimate_cov(hist, method=BASE["cov_method"], halflife=BASE["cov_halflife"]).to_numpy()
    w = row[ASSETS].to_numpy(dtype=float) * float(row["exposure"])
    rc = risk_contributions(w, cov)
    rc_records.append({"date": date, **dict(zip(ASSETS, rc))})
rc_daily = pd.DataFrame(rc_records).set_index("date")
rc_daily.to_csv(OUT / "baseline_risk_contribution_daily.csv", encoding="utf-8-sig", float_format="%.6f")
rc_summary = pd.DataFrame({
    "全样本平均风险贡献": rc_daily.mean(),
    "2017后平均风险贡献": rc_daily.loc[rc_daily.index >= "2017-01-01"].mean(),
    "风险贡献95分位": rc_daily.quantile(0.95),
    "风险贡献最大值": rc_daily.max(),
})
rc_summary.to_csv(OUT / "baseline_risk_contribution_summary.csv", encoding="utf-8-sig", float_format="%.6f")

# 静态瞬时冲击：使用全样本平均权重，不代表路径回测，也不假设策略会应急调仓。
avg_w = baseline_res[ASSETS].mean()
scenarios = {
    "股债双杀": {"沪深300": -0.20, "中证500": -0.22, "国债": -0.10},
    "通胀冲击": {"沪深300": -0.15, "中证500": -0.18, "国债": -0.08, "黄金": 0.10,
               "商品": 0.30, "沪铜": 0.30, "豆粕": 0.20},
    "利率快速上行": {"沪深300": -0.08, "中证500": -0.10, "国债": -0.15, "黄金": -0.03},
    "黄金逆风": {"黄金": -0.20},
    "股债相关性转正": {"沪深300": -0.15, "中证500": -0.18, "国债": -0.08,
                     "黄金": -0.05, "商品": -0.10, "沪铜": -0.12, "豆粕": -0.08},
}
stress_rows = []
for name, shocks in scenarios.items():
    pnl = float(sum(avg_w[a] * r for a, r in shocks.items()))
    stress_rows.append({"场景": name, "瞬时组合冲击": pnl, "风险层满仓敞口假设": True})
pd.DataFrame(stress_rows).to_csv(OUT / "static_stress.csv", encoding="utf-8-sig", float_format="%.6f")

# 成本敏感性：正式基线在 20/35/50bp 下的结果。
cost_rows = []
for bps in [20, 35, 50]:
    strategy = copy.deepcopy(BASE)
    strategy["cost_bps"] = bps
    res = assemble(strategy)
    m = segment_metrics(res)
    oos = segment_metrics(res, "2017-01-01")
    cost_rows.append({"单边成本bp": bps, "全样本年化": m["年化收益"],
                      "全样本回撤": m["最大回撤"], "2017后年化": oos["年化收益"],
                      "2017后回撤": oos["最大回撤"]})
pd.DataFrame(cost_rows).to_csv(OUT / "cost_sensitivity.csv", encoding="utf-8-sig", float_format="%.6f")

print("\n基线复现最大误差:", replication_error)
print("\n" + metrics_df.round(4).to_string())
print("\n风险贡献:\n" + rc_summary.round(4).to_string())
print("\n静态压力:\n" + pd.DataFrame(stress_rows).round(4).to_string(index=False))
print("\n成本敏感性:\n" + pd.DataFrame(cost_rows).round(4).to_string(index=False))
print(f"\n已保存到 {OUT}")
