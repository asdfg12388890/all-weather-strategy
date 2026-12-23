# -*- coding: utf-8 -*-
"""核查：0 值日期与上下文；信用利差按年覆盖；债券两列口径对照。"""
import csv
from pathlib import Path
from collections import defaultdict

BASE = Path(r"C:\Users\Administrator\Doubao\chats\2026-12-01\new-chat\all-weather\data")
PENDING = Path(r"C:\Users\Administrator\Desktop\全天候策略待补数据_20060101_20261218.csv")
RAW = BASE / "raw_公司数据.csv"

rows = []
with open(PENDING, encoding="utf-8-sig") as f:
    for x in csv.DictReader(f):
        rows.append(x)

# 1. CPI/PPI 的 0 值
for col in ["CPI同比", "PPI同比"]:
    print(f"=== {col} 0 值行 ===")
    for i, x in enumerate(rows):
        if x[col] not in ("", None) and float(x[col]) == 0:
            prev = rows[i-1][col] if i > 0 else ""
            nxt = rows[i+1][col] if i+1 < len(rows) else ""
            print(f"  {x['date']}: 0  (前 {prev}, 后 {nxt})")

# 2. 信用利差按年非空计数
by_year = defaultdict(int)
for x in rows:
    v = x["信用利差AA中票3Y-国开债3Y"]
    if v not in ("", None):
        by_year[x["date"][:4]] += 1
print("\n=== 信用利差按年非空 ===")
for y in sorted(by_year):
    print(f"  {y}: {by_year[y]}")

# 3. 旧 raw 债券两列对照
print("\n=== 旧 raw 表头 ===")
with open(RAW, encoding="utf-8-sig") as f:
    r = csv.DictReader(f)
    print(r.fieldnames)
    raw = list(r)
bond_cols = [c for c in (r.fieldnames or []) if "债" in c]
print("债券列:", bond_cols)
if len(bond_cols) >= 2:
    a, b = bond_cols[0], bond_cols[1]
    for x in raw[:2] + raw[-2:]:
        print(f"  {x['date']}: {a}={x[a]}  {b}={x[b]}")
