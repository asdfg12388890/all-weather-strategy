# -*- coding: utf-8 -*-
"""把公司导出的 CSV 整理成程序用的 panel.csv。

映射：
    沪深300全收益指数        -> 沪深300
    中证500全收益指数        -> 中证500
    中债-总财富（总值）指数   -> 国债
    南华商品指数             -> 商品
    上海金AU9999            -> 黄金
"""

import shutil
from pathlib import Path

import pandas as pd

SRC = Path(r"C:\Users\Administrator\Desktop\全天候策略回测数据_20130104_20261217.csv")
AW = Path(r"C:\Users\Administrator\Doubao\chats\2026-12-01\new-chat\all-weather")
DATA = AW / "data"

MAP = {
    "沪深300全收益指数": "沪深300",
    "中证500全收益指数": "中证500",
    "中债-总财富（总值）指数": "国债",
    "南华商品指数": "商品",
    "上海金AU9999": "黄金",
}

DATA.mkdir(parents=True, exist_ok=True)
shutil.copy2(SRC, DATA / "raw_公司数据.csv")

raw = pd.read_csv(SRC, encoding="utf-8-sig")
raw["date"] = pd.to_datetime(raw["date"])
raw = raw.sort_values("date").drop_duplicates("date")

panel = raw[["date"] + list(MAP)].rename(columns=MAP).set_index("date")
for c in panel.columns:
    panel[c] = pd.to_numeric(panel[c], errors="coerce")

before = len(panel)
panel = panel.dropna(how="any")
print(f"原始 {before} 行，五列齐全 {len(panel)} 行")
print(f"区间 {panel.index.min():%Y-%m-%d} ~ {panel.index.max():%Y-%m-%d}")

panel.to_csv(DATA / "panel.csv", encoding="utf-8-sig")
print("已写出", DATA / "panel.csv")

# 顺便看一下两个债券口径的差别，供后面说明用
if "中债-新综合财富（总值）指数" in raw.columns:
    alt = raw.set_index("date")["中债-新综合财富（总值）指数"].dropna()
    base = raw.set_index("date")["中债-总财富（总值）指数"].dropna()
    common = alt.index.intersection(base.index)
    yrs = len(common) / 252
    r1 = (base.loc[common].iloc[-1] / base.loc[common].iloc[0]) ** (1 / yrs) - 1
    r2 = (alt.loc[common].iloc[-1] / alt.loc[common].iloc[0]) ** (1 / yrs) - 1
    print(f"债券口径对比：总财富年化 {r1*100:.2f}%  新综合财富年化 {r2*100:.2f}%")
