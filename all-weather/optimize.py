# -*- coding: utf-8 -*-
"""定向优化：五/七资产 × 趋势过滤，小范围参数扫描，选综合最优。"""
import json
import pandas as pd

from aw.backtest import run_backtest
from aw.data import load_prices
from aw.metrics import summarize

with open("config.json", encoding="utf-8") as fh:
    cfg = json.load(fh)
base_prices = load_prices(cfg)
rf = 0.0241

# 新 csv 扩池商品
src = r"C:\Users\Administrator\Documents\xwechat_files\wxid_ayzldvglx2mv12_dda9\msg\file\2026-12\全天候策略补充数据_末次_20041231_20261218.csv"
new = pd.read_csv(src, encoding="utf-8-sig")
new.columns = [c.strip() for c in new.columns]
new["date"] = pd.to_datetime(new["date"])
new = new.set_index("date")
copper = pd.to_numeric(new["沪铜期货指数"], errors="coerce")
meal = pd.to_numeric(new["豆粕指数"], errors="coerce")

prices7 = base_prices.copy()
prices7["沪铜"] = copper
prices7["豆粕"] = meal
prices7 = prices7.dropna(how="any")
print("七资产面板:", prices7.index.min().date(), "~", prices7.index.max().date(), len(prices7), "日\n")

def report(name, prices, strat):
    res = run_backtest(prices, strat)
    m = summarize(res["nav"], res["turnover"], rf=rf)
    eq = res["沪深300"] + res["中证500"]
    print(f"{name}: 年化 {m['年化收益']:.2%} 波动 {m['年化波动']:.2%} 夏普 {m['夏普比率']:.3f} "
          f"回撤 {m['最大回撤']:.2%} 卡玛 {m['卡玛比率']:.3f} 换手 {m['年化换手']:.2f} 权益均敞 {eq.mean():.1%}")
    return m, res

base_s = cfg["strategy"]

# 1. 五资产 ERC
report("1 五资产·ERC", base_prices, base_s)
# 2. 七资产 ERC
report("2 七资产·ERC", prices7, base_s)

# 3. 五资产趋势 D（MA200 半仓）
s_tr = {**base_s, "trend_enable": True, "trend_lookback": 200, "trend_haircut": 0.5}
report("3 五资产·趋势MA200半仓", base_prices, s_tr)

# 4. 七资产趋势 MA200 半仓
report("4 七资产·趋势MA200半仓", prices7, s_tr)

# 5. 七资产趋势参数小扫
for lb in (120, 200, 250):
    for hc in (0.4, 0.5, 0.6):
        s = {**base_s, "trend_enable": True, "trend_lookback": lb, "trend_haircut": hc}
        report(f"5 七资产·MA{lb} 折{hc}", prices7, s)
