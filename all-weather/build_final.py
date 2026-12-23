# -*- coding: utf-8 -*-
"""固化推荐版：七资产扩池 + 趋势 MA200 弱势权益折0.4；生成对照产物。"""
import json
import os

import pandas as pd

from aw.backtest import buy_and_hold, run_backtest
from aw.metrics import summarize, yearly_returns
from aw.report import plot_equity, plot_drawdown, plot_weights, plot_yearly

base_panel = pd.read_csv("data/panel.csv", encoding="utf-8-sig")
base_panel["date"] = pd.to_datetime(base_panel["date"])
base_panel = base_panel.set_index("date").apply(pd.to_numeric, errors="coerce")

panel7 = pd.read_csv("data/panel7.csv", encoding="utf-8-sig")
panel7["date"] = pd.to_datetime(panel7["date"])
panel7 = panel7.set_index("date").apply(pd.to_numeric, errors="coerce")

with open("config.json", encoding="utf-8") as fh:
    cfg = json.load(fh)
base_s = cfg["strategy"]
rf = 0.0241

# 基线：五资产 ERC
res_base = run_backtest(base_panel, base_s)
# 推荐版：七资产 + 趋势 MA200 折0.4
final_s = {**base_s, "trend_enable": True, "trend_lookback": 200, "trend_haircut": 0.4,
           "trend_equity": ["沪深300", "中证500"]}
res_final = run_backtest(panel7, final_s)

bench6040 = buy_and_hold(panel7, cfg["benchmark"], base_s.get("cost_bps", 20))
bench300 = buy_and_hold(panel7, {"沪深300": 1.0}, 0)

os.makedirs("output_v2/charts", exist_ok=True)
plot_equity({"五资产基线": res_base["nav"], "推荐版(七资产+趋势)": res_final["nav"],
             "60/40": bench6040["nav"], "沪深300": bench300["nav"]}, "output_v2/charts/final_nav.png")
plot_drawdown({"五资产基线": res_base["nav"], "推荐版(七资产+趋势)": res_final["nav"],
               "60/40": bench6040["nav"], "沪深300": bench300["nav"]}, "output_v2/charts/final_drawdown.png")
plot_weights(res_final, "output_v2/charts/final_weight.png")
plot_yearly(res_final["nav"], bench6040["nav"], "output_v2/charts/final_annual.png")

rows = {}
for name, res in [("五资产基线", res_base), ("推荐版", res_final), ("60/40", bench6040), ("沪深300", bench300)]:
    rows[name] = summarize(res["nav"], res["turnover"], rf=rf)
table = pd.DataFrame(rows).T
table.to_csv("output_v2/final_metrics.csv", encoding="utf-8-sig", float_format="%.4f")
res_final.to_csv("output_v2/final_daily.csv", encoding="utf-8-sig")

print(table.round(4).to_string())
print("\n推荐版平均权重:")
print(res_final[list(panel7.columns)].mean().round(3).to_string())

# 固化推荐版配置
final_cfg = json.loads(json.dumps(cfg))
final_cfg["assets"] = [
    {"name": "沪深300", "code": "H00300", "kind": "index", "note": "中证沪深300全收益指数"},
    {"name": "中证500", "code": "H00905", "kind": "index", "note": "中证中证500全收益指数"},
    {"name": "国债", "code": "CBA00101", "kind": "index", "note": "中债-新综合财富(总值)指数"},
    {"name": "黄金", "code": "AU9999", "kind": "index", "note": "上海金AU9999"},
    {"name": "商品", "code": "NH0100", "kind": "index", "note": "南华商品指数"},
    {"name": "沪铜", "code": "CU", "kind": "index", "note": "沪铜期货指数"},
    {"name": "豆粕", "code": "M", "kind": "index", "note": "豆粕指数"},
]
final_cfg["strategy"] = final_s
final_cfg["panel_file"] = "panel7.csv"
with open("config_final.json", "w", encoding="utf-8") as fh:
    json.dump(final_cfg, fh, ensure_ascii=False, indent=2)
print("\n已存 config_final.json / final_metrics.csv / final_daily.csv")
