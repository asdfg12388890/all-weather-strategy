# -*- coding: utf-8 -*-
"""把末次补充 csv 的宏观因子并入 data/macro.csv：信用利差前推、工业增加值补全、新增 M2。"""
import shutil
import pandas as pd

src = r"C:\Users\Administrator\Documents\xwechat_files\wxid_ayzldvglx2mv12_dda9\msg\file\2026-12\全天候策略补充数据_末次_20041231_20261218.csv"
old_path = "data/macro.csv"
shutil.copy(old_path, "data/macro_v2_backup.csv")

old = pd.read_csv(old_path, encoding="utf-8-sig")
old["date"] = pd.to_datetime(old["date"])

new = pd.read_csv(src, encoding="utf-8-sig")
new.columns = [c.strip() for c in new.columns]
new["date"] = pd.to_datetime(new["date"])

mapping = {
    "制造业PMI": "PMI",
    "CPI同比": "CPI",
    "PPI同比": "PPI",
    "工业增加值同比": "indus",
    "信用利差AA中票3Y-国开债3Y": "credit_spread",
    "M2同比": "M2",
}
newm = new.rename(columns=mapping)[["date"] + list(mapping.values())].set_index("date")

old_i = old.set_index("date")
# 外连接日期：日频利率列来自旧表，月度因子新值优先
merged = old_i.copy()
all_dates = old_i.index.union(newm.index)
merged = merged.reindex(all_dates)
for col in mapping.values():
    if col not in merged.columns:
        merged[col] = pd.NA
    newv = newm[col].dropna()
    merged.loc[newv.index, col] = newv

# 月度因子：月末值向后填充到其后的日频（利率日频列不 ffill）
monthly_cols = list(mapping.values())
merged[monthly_cols] = merged[monthly_cols].ffill()

merged = merged.reset_index().rename(columns={"index": "date"}).sort_values("date").reset_index(drop=True)
merged.to_csv(old_path, encoding="utf-8-sig", index=False)

print("合并后各因子起点 / 非空数：")
for c in merged.columns:
    if c == "date":
        continue
    s = pd.to_numeric(merged[c], errors="coerce")
    if s.notna().sum() == 0:
        print(f"  {c}: 全空")
        continue
    first = merged.loc[s.first_valid_index(), "date"]
    print(f"  {c}: 非空 {s.notna().sum()}  起 {first:%Y-%m-%d}")

monthly = ["PMI", "CPI", "PPI", "indus", "credit_spread"]
sub = merged[monthly].dropna()
if len(sub):
    print("\n五因子同时齐全最早:", merged.loc[sub.index.min(), "date"].strftime("%Y-%m-%d"))
print("总行数:", len(merged))
