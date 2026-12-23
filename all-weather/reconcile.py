# -*- coding: utf-8 -*-
"""新旧数据重叠期对账：同日期五指数数值与相对偏差。"""
import csv
from pathlib import Path
import openpyxl

ROOT = Path(r"C:\Users\Administrator\Doubao\chats\2026-12-01\new-chat\all-weather")
PANEL = ROOT / "data" / "panel.csv"
SRC = Path(r"C:\Users\Administrator\Desktop\全天候策略数据_补充_20020104_20261218.xlsx")

# 读现有 panel
panel = {}
with open(PANEL, encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        panel[r["date"]] = r

# 读新表
wb = openpyxl.load_workbook(SRC, read_only=True, data_only=True)
ws = wb[wb.sheetnames[0]]
ws.reset_dimensions()
it = ws.iter_rows(values_only=True)
header = list(next(it))
idx = {c: i for i, c in enumerate(header)}
colmap = {
    "沪深300": "沪深300全收益指数",
    "中证500": "中证500全收益指数",
    "国债": "中债总财富指数",
    "商品": "南华商品指数",
    "黄金": "上海金AU9999",
}
new = {}
for r in it:
    if r[0] is None:
        continue
    d = r[0].strftime("%Y-%m-%d")
    new[d] = r
wb.close()

common = sorted(set(panel) & set(new))
print("panel 天数:", len(panel), " 新表天数:", len(new), " 重叠:", len(common))

# 抽样日期
samples = [common[0], common[len(common)//2], common[-1]]
for d in samples:
    print("\n---", d)
    for pk, nk in colmap.items():
        a = panel[d][pk]
        ri = idx[nk]
        b = new[d][ri] if ri < len(new[d]) else None
        if a and b is not None:
            ratio = float(b) / float(a)
            print(f"  {pk}: panel={a}  新表={b}  比值={ratio:.4f}")
        else:
            print(f"  {pk}: panel={a}  新表={b}")

# 全重叠期相对比值中位数（判断是否同口径）
import statistics
print("\n各列新表/panel 比值统计：")
for pk, nk in colmap.items():
    ratios = []
    for d in common:
        a = panel[d][pk]
        ri = idx[nk]
        b = new[d][ri] if ri < len(new[d]) else None
        if a and b is not None and float(a) != 0:
            ratios.append(float(b) / float(a))
    if ratios:
        print(f"  {pk}: n={len(ratios)} 中位比值={statistics.median(ratios):.4f} 最小={min(ratios):.4f} 最大={max(ratios):.4f}")
