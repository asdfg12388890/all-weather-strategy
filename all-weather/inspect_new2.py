# -*- coding: utf-8 -*-
"""逐列起止日期、缺失结构、月度列样例；新旧重叠期对比。"""
from pathlib import Path
import openpyxl
from datetime import datetime

SRC = Path(r"C:\Users\Administrator\Desktop\全天候策略数据_补充_20020104_20261218.xlsx")

wb = openpyxl.load_workbook(SRC, read_only=True, data_only=True)
ws = wb[wb.sheetnames[0]]
ws.reset_dimensions()
it = ws.iter_rows(values_only=True)
header = list(next(it))
data = [r for r in it if not all(v is None for v in r)]
print("total rows:", len(data))

def cell(r, j):
    return r[j] if j < len(r) else None

for j, col in enumerate(header):
    if j == 0:
        continue
    vals = [(r[0], cell(r, j)) for r in data if cell(r, j) is not None]
    if not vals:
        print(f"{col}: 全空")
        continue
    first_d, first_v = vals[0]
    last_d, last_v = vals[-1]
    zeros = sum(1 for _, v in vals if v == 0)
    print(f"{col}: 起 {first_d.date()} ({first_v})  止 {last_d.date()} ({last_v})  n={len(vals)}  zero={zeros}")

# 月度宏观列样例
for col in ["制造业PMI", "CPI同比", "PPI同比", "工业增加值同比", "信用利差"]:
    j = header.index(col)
    vals = [(r[0], cell(r, j)) for r in data if cell(r, j) is not None]
    print(f"\n{col} 样例:", vals[:3], "...", vals[-3:])

# 日频列相邻日期间隔样例（国债收益率）
j = header.index("1年期国债到期收益率")
vals = [r[0] for r in data if cell(r, j) is not None]
print("\n1Y 收益率 前 5 个日期:", [d.date() for d in vals[:5]])
print("1Y 收益率 后 5 个日期:", [d.date() for d in vals[-5:]])
wb.close()
