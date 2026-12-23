"""参数敏感性扫描：换一个维度看策略稳不稳，而不是只看一组最优参数。"""

from __future__ import annotations

import argparse
import itertools
import json
import os

import pandas as pd

from aw.backtest import run_backtest
from aw.data import load_prices
from aw.metrics import summarize


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.json")
    ap.add_argument("--mode", default=None, choices=["auto", "csv", "akshare", "cache", "demo"])
    ap.add_argument("--out", default="output/sensitivity.csv")
    args = ap.parse_args()

    base = os.path.dirname(os.path.abspath(__file__))
    os.chdir(base)
    with open(args.config, "r", encoding="utf-8") as fh:
        cfg = json.load(fh)
    if args.mode:
        cfg["data_source"] = args.mode
    prices = load_prices(cfg)

    # 无风险利率：区间平均 1Y 国债收益率
    rf = 0.0
    macro_path = os.path.join(cfg.get("csv_dir", "data"), "macro.csv")
    if os.path.exists(macro_path):
        macro = pd.read_csv(macro_path, encoding="utf-8-sig")
        macro["date"] = pd.to_datetime(macro["date"])
        rf = float(macro.set_index("date")["rf_1Y"].dropna().mean() / 100.0)

    grid = {
        "rebalance": ["M", "Q", "A"],
        "vol_target": [0.04, 0.05, 0.06, 0.08],
        "lookback": [126, 252, 504],
    }
    rows = []
    for reb, vt, lb in itertools.product(grid["rebalance"], grid["vol_target"], grid["lookback"]):
        s = {**cfg["strategy"], "rebalance": reb, "vol_target": vt, "lookback": lb}
        res = run_backtest(prices, s)
        m = summarize(res["nav"], res["turnover"], rf=rf)
        rows.append(
            {
                "再平衡": reb,
                "目标波动": vt,
                "回看窗口": lb,
                "年化收益": m["年化收益"],
                "年化波动": m["年化波动"],
                "夏普比率": m["夏普比率"],
                "最大回撤": m["最大回撤"],
                "年化换手": m["年化换手"],
            }
        )
        print(f"{reb:>2}  vt={vt:.2f}  lb={lb:>3}  夏普 {m['夏普比率']:.3f}  回撤 {m['最大回撤']:.2%}")

    df = pd.DataFrame(rows).sort_values("夏普比率", ascending=False)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    df.to_csv(args.out, index=False, encoding="utf-8-sig", float_format="%.4f")
    print(f"\n已保存 {args.out}（共 {len(df)} 组）")
    print("\n夏普最高的 5 组：")
    print(df.head(5).to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
