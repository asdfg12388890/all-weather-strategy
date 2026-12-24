"""运行入口。

用法：
    python run_backtest.py                        # 用 config.json，自动选数据源
    python run_backtest.py --mode demo            # 离线模拟数据，跑通流程
    python run_backtest.py --mode csv --csv-dir data
    python run_backtest.py --mode akshare
    python run_backtest.py --vol-target 0.05 --leverage 1.2 --rebalance M
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import pandas as pd

from aw.backtest import buy_and_hold, run_backtest
from aw.data import load_prices
from aw.report import write_outputs


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.json")
    ap.add_argument("--mode", choices=["auto", "csv", "akshare", "cache", "demo"], default=None)
    ap.add_argument("--csv-dir", default=None)
    ap.add_argument("--vol-target", type=float, default=None)
    ap.add_argument("--leverage", type=float, default=None)
    ap.add_argument("--rebalance", default=None, help="M / Q / A / N")
    ap.add_argument("--regime", default=None, help="可选：宏观数据 csv，启用四象限动态预算版本")
    ap.add_argument("--tilt", type=float, default=0.6, help="象限倾斜强度 0~1")
    ap.add_argument("--out", default="output")
    ap.add_argument("--no-open", action="store_true", help="跑完不自动打开网页报告")
    args = ap.parse_args()

    base = os.path.dirname(os.path.abspath(__file__))
    cfg_path = args.config if os.path.isabs(args.config) else os.path.join(base, args.config)
    with open(cfg_path, "r", encoding="utf-8") as fh:
        cfg = json.load(fh)

    if args.mode:
        cfg["data_source"] = args.mode
    if args.csv_dir:
        cfg["csv_dir"] = args.csv_dir
    if args.vol_target is not None:
        cfg["strategy"]["vol_target"] = args.vol_target
    if args.leverage is not None:
        cfg["strategy"]["max_leverage"] = args.leverage
    if args.rebalance:
        cfg["strategy"]["rebalance"] = args.rebalance

    os.chdir(base)
    prices = load_prices(cfg)

    strategy_cfg = cfg["strategy"]
    erp_budgets = None
    erp_cfg = strategy_cfg.get("erp") or {}
    rf_daily = None

    macro_e = None
    if erp_cfg.get("enable"):
        from aw.erp import build_erp_budgets, erp_series, load_valuation

        csv_dir = cfg.get("csv_dir", "data")
        macro_e = pd.read_csv(os.path.join(base, csv_dir, "macro.csv"), encoding="utf-8-sig")
        macro_e["date"] = pd.to_datetime(macro_e["date"])
        macro_e = macro_e.set_index("date").sort_index()
        valuation = load_valuation(os.path.join(base, erp_cfg.get("valuation_file", os.path.join(csv_dir, "valuation.csv"))))
        erp = erp_series(
            valuation,
            macro_e,
            val_col=erp_cfg.get("val_col", "pe_ttm_300"),
            signal=erp_cfg.get("signal", "pct"),
        )
        equity = strategy_cfg.get("trend_equity", [])
        erp_budgets = build_erp_budgets(
            list(prices.columns), erp, equity, tilt=erp_cfg.get("tilt", 0.3)
        )
        print(f"[erp] 固定口径已启用：{erp_cfg.get('val_col')} / {erp_cfg.get('signal')} / "
              f"tilt {erp_cfg.get('tilt', 0.3)}，月度样本 {erp['q'].notna().sum()}")

    # 现金腿日收益：风险指数收缩仓位后，空仓部分按 1Y 国债日收益计息
    if macro_e is not None and "rf_1Y" in macro_e.columns:
        rf_daily = (macro_e["rf_1Y"] / 100.0 / 252.0).reindex(prices.index).ffill().fillna(0.0)

    # 风险指数防御层：先跑一层带 ERP 基线取组合收益做探头输入，再生成冒险比例序列
    risk_cfg = strategy_cfg.get("risk_index") or {}
    risk_scale = None
    if risk_cfg.get("enable"):
        from aw.risk_index import build_combo_risk_scale

        probe_base = run_backtest(prices, strategy_cfg, budgets=erp_budgets, rf_daily=rf_daily)
        risk_scale = build_combo_risk_scale(prices, probe_base["ret_net"], risk_cfg)
        print(f"[risk_index] 合成·全波动+相关性防御层已启用，降仓天数占比 "
              f"{(risk_scale < 0.995).mean():.1%}")

    strategy = run_backtest(prices, strategy_cfg, budgets=erp_budgets, exposure=risk_scale, rf_daily=rf_daily)

    bench_w = cfg.get("benchmark", {})
    benchmarks = {"60/40": buy_and_hold(prices, bench_w, cfg["strategy"].get("cost_bps", 20))}
    first = prices.columns[0]
    benchmarks[f"仅{first}"] = buy_and_hold(prices, {first: 1.0}, 0)

    if args.regime:
        from aw.regime import build_budgets, load_macro

        macro = load_macro(args.regime)
        budgets = build_budgets(
            macro,
            list(prices.columns),
            cfg.get("role_map"),
            tilt=args.tilt,
        )
        benchmarks["全天候·四象限"] = run_backtest(prices, cfg["strategy"], budgets=budgets)
        print(f"[regime] 已叠加四象限风险预算，倾斜强度 {args.tilt}")

    # 无风险利率：取回测区间内 1Y 国债到期收益率均值（百分比 -> 小数），用于夏普/索提诺
    rf = 0.0
    macro_path = os.path.join(base, cfg.get("csv_dir", "data"), "macro.csv")
    if os.path.exists(macro_path):
        macro = pd.read_csv(macro_path, encoding="utf-8-sig")
        macro["date"] = pd.to_datetime(macro["date"])
        rf_series = macro.set_index("date")["rf_1Y"].dropna()
        win = rf_series.loc[strategy.index.min():strategy.index.max()]
        if len(win) > 0:
            rf = float(win.mean() / 100.0)
    print(f"[rf] 区间平均 1Y 国债收益率 {rf:.2%}")

    result = write_outputs(args.out, strategy, benchmarks, cfg, rf=rf)

    table = result["table"]
    print("\n===== 指标汇总 =====")
    print(table.round(4).to_string())
    print(f"\n输出目录：{os.path.abspath(args.out)}")
    print(f"网页报告：{os.path.abspath(result['html'])}")

    if not args.no_open:
        import webbrowser

        webbrowser.open(Path(result["html"]).resolve().as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
