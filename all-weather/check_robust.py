# -*- coding: utf-8 -*-
"""核查扩池商品相关性，以及扩池/趋势方案在截短样本的稳健性。"""
import json
import pandas as pd

from aw.backtest import run_backtest
from aw.data import load_prices
from aw.metrics import summarize

with open("config.json", encoding="utf-8") as fh:
    cfg = json.load(fh)
base_prices = load_prices(cfg)

src = r"C:\Users\Administrator\Documents\xwechat_files\wxid_ayzldvglx2mv12_dda9\msg\file\2026-12\全天候策略补充数据_末次_20041231_20261218.csv"
new = pd.read_csv(src, encoding="utf-8-sig")
new.columns = [c.strip() for c in new.columns]
new["date"] = pd.to_datetime(new["date"]).set_index("date") if False else pd.to_datetime(new["date"])
new = new.set_index("date")
for c in ["沪铜期货指数", "豆粕指数"]:
    new[c] = pd.to_numeric(new[c], errors="coerce")

prices7 = base_prices.copy()
prices7["沪铜"] = new["沪铜期货指数"]
prices7["豆粕"] = new["豆粕指数"]
prices7 = prices7.dropna(how="any")

# 日收益相关性
rets = prices7.pct_change().dropna()
print("日收益相关性（商品/黄金/铜/豆粕）:")
print(rets[["商品", "黄金", "沪铜", "豆粕"]].corr().round(3).to_string())

rf = 0.0241
def report(name, prices, strat, start=None):
    res = run_backtest(prices, strat)
    if start:
        res = res.loc[start:]
    m = summarize(res["nav"], res["turnover"], rf=rf)
    print(f"{name}: 年化 {m['年化收益']:.2%} 波动 {m['年化波动']:.2%} 夏普 {m['夏普比率']:.3f} "
          f"回撤 {m['最大回撤']:.2%} 卡玛 {m['卡玛比率']:.3f} 换手 {m['年化换手']:.2f}")
    return m

bs = cfg["strategy"]
s_tr5 = {**bs, "trend_enable": True, "trend_lookback": 200, "trend_haircut": 0.5}
s_tr7 = {**bs, "trend_enable": True, "trend_lookback": 200, "trend_haircut": 0.4}

print("\n=== 全样本 ===")
report("五资产 ERC", base_prices, bs)
report("七资产 ERC", prices7, bs)
report("五资产 趋势0.5", base_prices, s_tr5)
report("七资产 趋势0.4", prices7, s_tr7)

print("\n=== 截短 2009-03 起（剔除危机） ===")
report("五资产 ERC", base_prices, bs, "2009-03-01")
report("七资产 ERC", prices7, bs, "2009-03-01")
report("五资产 趋势0.5", base_prices, s_tr5, "2009-03-01")
report("七资产 趋势0.4", prices7, s_tr7, "2009-03-01")
