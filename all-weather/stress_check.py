# -*- coding: utf-8 -*-
"""压力段切片 + 伪分散相关性自查（推荐版基线，不含风险指数）。

输出：
    output_v2/stress_segments.csv   各压力段收益、回撤、最低点、恢复天数
    output_v2/asset_corr_matrix.csv 七资产日收益相关矩阵（全样本）
    output_v2/asset_corr_pairs.csv  上两两相关系数排序
    output_v2/yearly_returns.csv     年度收益序列
"""
import json
import numpy as np
import pandas as pd

from aw.backtest import run_backtest
from aw.erp import load_valuation, erp_series, build_erp_budgets
from aw.metrics import drawdown, yearly_returns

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
erp = erp_series(valuation, macro, val_col="pe_ttm_300", signal="pct")
erp_budgets = build_erp_budgets(list(prices.columns), erp, equity, tilt=0.3)

df = run_backtest(prices, strategy, budgets=erp_budgets)
nav = df["nav"]
rets = prices.pct_change().dropna()


def segment_stat(name, start, end):
    seg = nav.loc[start:end]
    if len(seg) < 5:
        return {"段": name, "说明": f"样本不足（{len(seg)}个交易日）", "交易日数": len(seg)}
    dd = seg / seg.cummax() - 1.0
    low_date = dd.idxmin()
    low_nav = seg.loc[low_date]
    start_nav = seg.iloc[0]
    after = nav.loc[low_date:]
    prev_high = seg.loc[:low_date].cummax().iloc[-1]
    recover = after[after >= prev_high]
    recover_days = int((recover.index[0] - low_date).days) if len(recover) else None
    return {
        "段": name,
        "交易日数": len(seg),
        "区间收益": float(seg.iloc[-1] / start_nav - 1.0),
        "段内最大回撤": float(dd.min()),
        "最低点日期": str(low_date.date()),
        "最低点后恢复天数(自然日)": recover_days if recover_days is not None else "段内未恢复",
    }


segments = [
    segment_stat("2008 全球金融危机", "2008-01-01", "2008-12-31"),
    segment_stat("2015 股灾", "2015-06-01", "2015-09-30"),
    segment_stat("2020 新冠疫情冲击", "2020-01-01", "2020-04-30"),
    segment_stat("2022 股债商回撤", "2022-01-01", "2022-12-31"),
    segment_stat("2026 年10月(数据不足)", "2026-10-01", "2026-10-31"),
]
seg_df = pd.DataFrame(segments)
print("===== 压力段切片 =====")
print(seg_df.to_string(index=False))

corr = rets.corr()
pairs = []
cols = list(corr.columns)
for i in range(len(cols)):
    for j in range(i + 1, len(cols)):
        pairs.append({"资产A": cols[i], "资产B": cols[j], "相关系数": float(corr.loc[cols[i], cols[j]])})
pair_df = pd.DataFrame(pairs).sort_values("相关系数", ascending=False)
print("\n===== 七资产两两相关（全样本，降序）=====")
print(pair_df.to_string(index=False))


def avg_corr(seg_rets):
    c = seg_rets.corr()
    iu = np.triu_indices(c.shape[0], k=1)
    return float(c.to_numpy()[iu].mean())


print("\n===== 危机段平均两两相关 vs 全样本 =====")
print(f"全样本平均相关: {avg_corr(rets):.3f}")
for name, s, e in [("2008", "2008-01-01", "2008-12-31"),
                   ("2015股灾", "2015-06-01", "2015-09-30"),
                   ("2020-03", "2020-01-01", "2020-04-30"),
                   ("2022", "2022-01-01", "2022-12-31")]:
    seg = rets.loc[s:e]
    if len(seg) > 20:
        print(f"{name} 平均相关: {avg_corr(seg):.3f}")

yr = yearly_returns(nav)
print("\n===== 年度收益 =====")
print(yr.round(4).to_string())

dd = drawdown(nav)
under = (dd < 0).astype(int)
max_streak = streak = 0
for v in under:
    streak = streak + 1 if v else 0
    max_streak = max(max_streak, streak)
print(f"\n最长浮亏连续交易日: {max_streak}")
neg_years = [int(y) for y in yr.index if yr[y] < 0]
print(f"负收益年份: {neg_years if neg_years else '无'}")

seg_df.to_csv("output_v2/stress_segments.csv", encoding="utf-8-sig", index=False)
corr.to_csv("output_v2/asset_corr_matrix.csv", encoding="utf-8-sig")
pair_df.to_csv("output_v2/asset_corr_pairs.csv", encoding="utf-8-sig", index=False)
yr.rename("年度收益").to_csv("output_v2/yearly_returns.csv", encoding="utf-8-sig")
print("\n已保存 stress_segments / asset_corr_matrix / asset_corr_pairs / yearly_returns")
