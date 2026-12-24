# -*- coding: utf-8 -*-
"""P3 探测：股指期货/国债期货主力连续 vs 本地现货跟踪差对照（探索性，不固化）。

只拉取已验证可联网的 IF0、T0；其余品种接口不稳，先在 aw/futures.py 映射表留档。
差额中混有分红/票息口径差异，结果仅供判断替代可行性，不作为滚贴水增强结论。
"""
import os, sys, warnings
warnings.filterwarnings("ignore")
import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
from aw import futures

DATA = os.path.join(BASE, "data")
CACHE = os.path.join(DATA, "cache")
OUT = os.path.join(BASE, "output_v2")
os.makedirs(CACHE, exist_ok=True)
os.makedirs(OUT, exist_ok=True)

panel = pd.read_csv(os.path.join(DATA, "panel7.csv"))
panel["date"] = pd.to_datetime(panel["date"])
panel = panel.set_index("date")

pairs = [("IF0", "沪深300"), ("T0", "国债")]


def load_fut(sym: str) -> pd.Series:
    cache = os.path.join(CACHE, f"fut_{sym}.csv")
    if os.path.exists(cache):
        d = pd.read_csv(cache)
        d["date"] = pd.to_datetime(d["date"])
        return d.set_index("date")["close"].astype(float)
    import akshare as ak
    d = ak.futures_zh_daily_sina(symbol=sym)
    d = d[["date", "close"]].copy()
    d["date"] = pd.to_datetime(d["date"])
    d["close"] = pd.to_numeric(d["close"], errors="coerce")
    d = d.dropna().sort_values("date").drop_duplicates("date")
    d.to_csv(cache, index=False, encoding="utf-8-sig")
    return d.set_index("date")["close"]


rows = []
for sym, spot_col in pairs:
    try:
        fut = load_fut(sym)
        res = futures.tracking_diff(panel[spot_col], fut)
        res["asset"] = spot_col
        res["futures"] = sym
        rows.append(res)
        print(f"[ok] {spot_col} {sym} {res}")
    except Exception as exc:
        print(f"[fail] {spot_col} {sym} {type(exc).__name__} {str(exc)[:160]}")

out = pd.DataFrame(rows)
cols = ["asset", "futures", "sample", "start", "end", "spot_annual", "fut_annual",
        "annual_diff", "spot_vol", "fut_vol", "ret_corr", "tracking_err", "note"]
out = out.reindex(columns=cols)
out.to_csv(os.path.join(OUT, "p3_futures_tracking.csv"), index=False, encoding="utf-8-sig")
print("saved:", os.path.join(OUT, "p3_futures_tracking.csv"))
