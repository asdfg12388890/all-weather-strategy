# -*- coding: utf-8 -*-
"""对比现有 macro.csv 与新 csv 的因子起点。"""
import pandas as pd

old = pd.read_csv("data/macro.csv", encoding="utf-8-sig")
old.columns = [c.strip() for c in old.columns]
print("现有 macro.csv 列:", list(old.columns))
old["date"] = pd.to_datetime(old["date"])
for c in old.columns:
    if c == "date":
        continue
    s = pd.to_numeric(old[c], errors="coerce")
    if s.notna().sum() == 0:
        print(f"  [旧] {c}: 全空")
        continue
    first = old.loc[s.first_valid_index(), "date"]
    print(f"  [旧] {c}: 非空 {s.notna().sum()}  起 {first:%Y-%m-%d}")

print("\n现有面板 panel.csv 日期范围:")
panel = pd.read_csv("data/panel.csv", encoding="utf-8-sig")
panel.columns = [c.strip() for c in panel.columns]
print("  列:", list(panel.columns))
print("  行:", len(panel))
