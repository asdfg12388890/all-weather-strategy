# -*- coding: utf-8 -*-
"""合并长历史 xlsx 与待补 csv，清洗后生成新 panel.csv 与 macro.csv。

口径：
- 债券统一用新综合财富（总值）口径（新两源一致），不与旧总财富混用。
- 价格表：五资产日频，dropna(how=any)，预热期由回测引擎剔除。
- 宏观表：利率日频，宏观/信用月度或日频，缺失留空；前后皆空的误填 0 改回空。
"""
import csv
from pathlib import Path

import pandas as pd

BASE = Path(r"C:\Users\Administrator\Doubao\chats\2026-12-01\new-chat\all-weather\data")
XLSX = BASE / "全天候策略数据_补充_20020104_20261218.xlsx"
PENDING = BASE / "全天候策略待补数据_20060101_20261218.csv"

PRICE_MAP = {
    "沪深300全收益指数": "沪深300",
    "中证500全收益指数": "中证500",
    "中债总财富指数": "国债",
    "南华商品指数": "商品",
    "上海金AU9999": "黄金",
}
MACRO_XLSX = {
    "1年期国债到期收益率": "rf_1Y",
    "10年期国债收益率": "y10",
    "期限利差10Y-1Y": "spread",
    "制造业PMI": "PMI",
    "CPI同比": "CPI",
    "PPI同比": "PPI",
}
PENDING_MAP = {
    "信用利差AA中票3Y-国开债3Y": "credit_spread",
    "工业增加值同比": "indus",
    "制造业PMI": "PMI",
    "CPI同比": "CPI",
    "PPI同比": "PPI",
}

# 1. 读长历史 xlsx
xl = pd.read_excel(XLSX)
xl["date"] = pd.to_datetime(xl["date"])
xl = xl.sort_values("date").drop_duplicates("date").set_index("date")

price = xl[list(PRICE_MAP)].rename(columns=PRICE_MAP)
for c in price.columns:
    price[c] = pd.to_numeric(price[c], errors="coerce")

macro = xl[list(MACRO_XLSX)].rename(columns=MACRO_XLSX)
for c in macro.columns:
    macro[c] = pd.to_numeric(macro[c], errors="coerce")

# 2. 读待补 csv，补信用利差、工业增加值，并回填宏观缺失
pend = pd.read_csv(PENDING, encoding="utf-8-sig")
pend["date"] = pd.to_datetime(pend["date"])
pend = pend.sort_values("date").drop_duplicates("date").set_index("date")
for src, dst in PENDING_MAP.items():
    if src in pend.columns:
        pend[dst] = pd.to_numeric(pend[src], errors="coerce")
        if dst in macro.columns:
            macro[dst] = macro[dst].combine_first(pend[dst])
        else:
            macro[dst] = pend[dst]

# 3. 清洗：前后皆空的误填 0 改回空（月度宏观）
def clean_zero(s: pd.Series) -> pd.Series:
    s = s.copy()
    idx = s.index
    vals = s.to_numpy(copy=True)
    for i in range(len(vals)):
        if pd.notna(vals[i]) and vals[i] == 0:
            prev = vals[i - 1] if i > 0 else None
            nxt = vals[i + 1] if i + 1 < len(vals) else None
            if pd.isna(prev) and pd.isna(nxt):
                vals[i] = None
    return pd.Series(vals, index=idx)

for c in ["PMI", "CPI", "PPI", "indus"]:
    if c in macro.columns:
        macro[c] = clean_zero(macro[c])

# 4. 价格表：五资产齐全的交易日
price_full = price.dropna(how="any")
print("价格表：", price_full.index.min().date(), "~", price_full.index.max().date(),
      len(price_full), "行")
print(price_full.describe().loc[["min", "max", "mean"]].round(2).to_string())

macro = macro.loc[price_full.index.min():price_full.index.max()]
print("\n宏观表：", macro.index.min().date(), "~", macro.index.max().date(), len(macro), "行")
for c in macro.columns:
    print(f"  {c}: 非空 {macro[c].notna().sum()}  起点 {macro[c].first_valid_index()}")

# 5. 备份旧 panel，写出新 panel.csv 与 macro.csv
old = BASE / "panel.csv"
if old.exists():
    backup = BASE / "panel_v1_backup.csv"
    if not backup.exists():
        old.rename(backup)
price_full.to_csv(BASE / "panel.csv", encoding="utf-8-sig")
macro.to_csv(BASE / "macro.csv", encoding="utf-8-sig")
print("\n已写出 panel.csv 与 macro.csv")
