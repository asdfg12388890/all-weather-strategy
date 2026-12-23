# -*- coding: utf-8 -*-
"""盘点新末次补充数据 csv 的宏观因子覆盖。"""
import pandas as pd

src = r"C:\Users\Administrator\Documents\xwechat_files\wxid_ayzldvglx2mv12_dda9\msg\file\2026-12\全天候策略补充数据_末次_20041231_20261218.csv"
df = pd.read_csv(src, encoding="utf-8-sig")
df.columns = [c.strip() for c in df.columns]
print("形状:", df.shape)
print("列名:", list(df.columns))
print("\n前 3 行:")
print(df.head(3).to_string())

# 日期列识别
date_col = [c for c in df.columns if "date" in c.lower() or "日期" in c or "时间" in c]
print("\n日期候选列:", date_col)
if date_col:
    d = pd.to_datetime(df[date_col[0]], errors="coerce")
    print("日期范围:", d.min(), "~", d.max(), "有效日期数:", d.notna().sum())

print("\n各列非空数 / 首末有效值:")
for c in df.columns:
    if c in date_col:
        continue
    s = pd.to_numeric(df[c], errors="coerce")
    nn = s.notna().sum()
    if nn == 0:
        print(f"  {c}: 全空")
        continue
    first = s.first_valid_index()
    last = s.last_valid_index()
    print(f"  {c}: 非空 {nn}  起 {df.loc[first, date_col[0]] if date_col else first}  止 {df.loc[last, date_col[0]] if date_col else last}")
