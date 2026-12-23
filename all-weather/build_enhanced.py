# -*- coding: utf-8 -*-
"""生成增强版对照产物：基线 A vs 趋势过滤增强 D，图表存入 output_v2/charts。"""
import json
import os

import pandas as pd

from aw.backtest import buy_and_hold, run_backtest
from aw.data import load_prices
from aw.metrics import summarize
from aw.report import plot_equity, plot_drawdown, plot_weights

with open("config.json", encoding="utf-8") as fh:
    cfg = json.load(fh)
prices = load_prices(cfg)
base = cfg["strategy"]

s_a = {**base}
s_d = {**base, "trend_enable": True, "trend_lookback": 200, "trend_haircut": 0.5}

res_a = run_backtest(prices, s_a)
res_d = run_backtest(prices, s_d)

rf = 0.0241
for tag, res in [("基线", res_a), ("增强", res_d)]:
    m = summarize(res["nav"], res["turnover"], rf=rf)
    print(tag, {k: round(m[k], 4) for k in ["年化收益", "年化波动", "夏普比率", "最大回撤", "卡玛比率", "年化换手"]})

os.makedirs("output_v2/charts", exist_ok=True)
plot_equity({"基线 ERC": res_a["nav"], "趋势过滤增强": res_d["nav"]}, "output_v2/charts/enh_nav.png")
plot_drawdown({"基线 ERC": res_a["nav"], "趋势过滤增强": res_d["nav"]}, "output_v2/charts/enh_drawdown.png")
plot_weights(res_d, "output_v2/charts/enh_weight.png")

# 固化增强版配置（对照版本，基线 config.json 不动）
enh_cfg = json.loads(json.dumps(cfg))
enh_cfg["strategy"]["trend_enable"] = True
enh_cfg["strategy"]["trend_lookback"] = 200
enh_cfg["strategy"]["trend_haircut"] = 0.5
enh_cfg["strategy"]["trend_equity"] = ["沪深300", "中证500"]
with open("config_enhanced.json", "w", encoding="utf-8") as fh:
    json.dump(enh_cfg, fh, ensure_ascii=False, indent=2)

# 增强版逐日明细
res_d.to_csv("output_v2/enhanced_daily.csv", encoding="utf-8-sig")
print("\n对照图表与 config_enhanced.json 已生成")
