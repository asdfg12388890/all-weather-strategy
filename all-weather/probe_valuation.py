# -*- coding: utf-8 -*-
"""探查 akshare 指数估值(PE/PB)可得性，用于 ERP 股债性价比。"""
import traceback
import akshare as ak

for sym in ["沪深300", "中证500"]:
    for kind, fn in [("PE", ak.stock_index_pe_lg), ("PB", ak.stock_index_pb_lg)]:
        try:
            df = fn(symbol=sym)
            print(f"[ok] {sym} {kind}  shape={df.shape}  cols={list(df.columns)}")
            print(df.head(2).to_string())
            print(df.tail(2).to_string())
        except Exception as exc:
            print(f"[fail] {sym} {kind}  {type(exc).__name__}: {exc}")
            traceback.print_exc(limit=1)
        print("-" * 60)
