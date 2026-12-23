# -*- coding: utf-8 -*-
"""探查待补 CSV：列、起止、非空、0 值、样例；并与现有 panel 对账债券口径。"""
import csv
from pathlib import Path
from datetime import datetime

SRC = Path(r"C:\Users\Administrator\Desktop\全天候策略待补数据_20060101_20261218.csv")
PANEL = Path(r"C:\Users\Administrator\Doubao\chats\2026-12-01\new-chat\all-weather\data\panel.csv")

rows = []
with open(SRC, encoding="utf-8-sig") as f:
    r = csv.DictReader(f)
    header = r.fieldnames
    for x in r:
        rows.append(x)
print("header:", header)
print("rows:", len(rows))

cols = [c for c in header if c != "date"]
for c in cols:
    vals = [(x["date"], x[c]) for x in rows if x[c] not in (None, "",)]
    if not vals:
        print(f"\n{c}: 全空")
        continue
    first_d, first_v = vals[0]
    last_d, last_v = vals[-1]
    zeros = sum(1 for _, v in vals if float(v) == 0)
    nums = [float(v) for _, v in vals]
    print(f"\n{c}: 起 {first_d} ({first_v})  止 {last_d} ({last_v})  n={len(vals)}  zero={zeros}  min={min(nums):.3f} max={max(nums):.3f}")
    print("  样例:", vals[:2], "...", vals[-2:])

# 债券列与现有 panel 对账
bond_col = next((c for c in cols if "中债" in c or "债券" in c or "国债" in c), None)
print("\n债券候选列:", bond_col)
if bond_col:
    panel = {}
    with open(PANEL, encoding="utf-8-sig") as f:
        for x in csv.DictReader(f):
            panel[x["date"]] = x
    new = {x["date"]: x[bond_col] for x in rows if x[bond_col] not in (None, "")}
    common = sorted(set(panel) & set(new))
    print("重叠交易日:", len(common))
    import statistics
    ratios = []
    for d in common:
        a = float(panel[d]["国债"]); b = float(new[d])
        if a:
            ratios.append(b / a)
    print(f"新/panel 比值 中位={statistics.median(ratios):.4f} 最小={min(ratios):.4f} 最大={max(ratios):.4f}")
    for d in [common[0], common[len(common)//2], common[-1]]:
        print(f"  {d}: panel={panel[d]['国债']}  新={new[d]}")
