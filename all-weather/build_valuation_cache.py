# -*- coding: utf-8 -*-
"""拉取并缓存指数估值(PE-TTM / PB)，供 ERP 股债性价比信号使用。

输出 data/valuation.csv：date, pe_ttm_300, pb_300, pe_ttm_500, pb_500
数据为月度（月末）口径；公开行情数据，仅作策略研究使用。
"""
import akshare as ak
import pandas as pd


def _fetch(symbol: str) -> pd.DataFrame:
    pe = ak.stock_index_pe_lg(symbol=symbol)
    pb = ak.stock_index_pb_lg(symbol=symbol)
    pe = pe[["日期", "滚动市盈率"]].rename(columns={"滚动市盈率": "pe"})
    pb = pb[["日期", "市净率"]].rename(columns={"市净率": "pb"})
    df = pe.merge(pb, on="日期", how="outer")
    df["日期"] = pd.to_datetime(df["日期"])
    return df.sort_values("日期").set_index("日期")


hs300 = _fetch("沪深300").rename(columns={"pe": "pe_ttm_300", "pb": "pb_300"})
zz500 = _fetch("中证500").rename(columns={"pe": "pe_ttm_500", "pb": "pb_500"})
val = hs300.join(zz500, how="outer")
val = val.dropna(how="all")
val.to_csv("data/valuation.csv", encoding="utf-8-sig")
print(f"[ok] 估值缓存 {val.shape[0]} 行  {val.index.min():%Y-%m-%d} ~ {val.index.max():%Y-%m-%d}")
print(val.head(3).to_string())
print(val.tail(3).to_string())
