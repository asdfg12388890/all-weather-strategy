# -*- coding: utf-8 -*-
"""探查新补充 xlsx：sheet、表头、区间、缺失、样例。"""
import sys
from pathlib import Path
import openpyxl

SRC = Path(r"C:\Users\Administrator\Desktop\全天候策略数据_补充_20020104_20261218.xlsx")

wb = openpyxl.load_workbook(SRC, read_only=True, data_only=True)
print("sheets:", wb.sheetnames)
for name in wb.sheetnames:
    ws = wb[name]
    ws.reset_dimensions()
    rows = ws.iter_rows(values_only=True)
    try:
        header = next(rows)
    except StopIteration:
        print(f"\n[{name}] 空表"); continue
    print(f"\n=== [{name}] max_row={ws.max_row} max_col={ws.max_column}")
    print("header:", header)
    # 收集首行/末行与各列非空计数
    first = None
    last = None
    n = 0
    nonempty = [0] * len(header)
    for r in rows:
        if all(v is None for v in r):
            continue
        if first is None:
            first = r
        last = r
        n += 1
        for i, v in enumerate(r):
            if v is not None:
                nonempty[i] += 1
    print("data rows:", n)
    print("first:", first)
    print("last:", last)
    print("nonempty per col:", dict(zip(header, nonempty)))
wb.close()
