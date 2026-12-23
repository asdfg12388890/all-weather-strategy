# -*- coding: utf-8 -*-
"""ERP 股债性价比信号（全天候增强层 P0）。

【正式采用口径】PE-TTM + 扩展历史分位（val_col=pe_ttm_300, signal=pct, tilt=0.3）。
PB 口径、Z-score 口径仅在 compare_erp_v2.py 中做对照实验，不进正式流程；
三版回测差异在千分级，PE-分位两段样本均小幅领先或持平，故固定为此口径。

定义：
    盈利收益率 EY = 100 / PE(TTM)          （单位 %）
    ERP = EY - 10Y 国债收益率(y10, %)      （股票相对债券的超额盈利收益率）

信号规则（防未来数据）：
    - ERP 用**扩展窗口**历史分位 q_t，即只用截至当月及以前的样本，不看未来；
    - q 高 = 股票相对债券便宜 -> 权益风险预算上调；q 低 = 偏贵 -> 下调；
    - 权益预算因子 factor = 1 + tilt*(2q - 1)，tilt 控制倾斜强度，
      factor 落在 [1-tilt, 1+tilt]，样本不足窗口时 factor=1（中性）。

输出为风险预算表 budgets（行=月度日期，列=资产），与 regime.build_budgets 同构，
可直接传入 run_backtest(budgets=...)。
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def load_valuation(path: str) -> pd.DataFrame:
    val = pd.read_csv(path, encoding="utf-8-sig")
    date_col = "date" if "date" in val.columns else val.columns[0]
    val[date_col] = pd.to_datetime(val[date_col])
    return val.set_index(date_col).sort_index()


def _monthly_yield(macro: pd.DataFrame, col: str = "y10") -> pd.Series:
    s = pd.to_numeric(macro[col], errors="coerce")
    return s.resample("ME").last()


def expanding_pctrank(s: pd.Series, min_history: int = 24) -> pd.Series:
    """扩展窗口百分位：q_t = 截至当月不超过当月值的样本占比。前 min_history 期记 NaN。"""
    out = pd.Series(np.nan, index=s.index, dtype=float)
    window: list[float] = []
    for dt, v in s.items():
        if pd.isna(v):
            continue
        window.append(float(v))
        if len(window) >= min_history:
            arr = np.asarray(window)
            out[dt] = float((arr <= v).mean())
    return out


def expanding_zscore(s: pd.Series, min_history: int = 24, cap: float = 2.0) -> pd.Series:
    """扩展窗口标准化偏离：z=(ERP-均值)/标准差，裁剪到 [-cap,cap]，再线性映射到 [0,1]。

    与分位同量纲（q 越大越偏便宜），前 min_history 期记 NaN。只用截至当月历史，防未来函数。
    """
    out = pd.Series(np.nan, index=s.index, dtype=float)
    window: list[float] = []
    for dt, v in s.items():
        if pd.isna(v):
            continue
        window.append(float(v))
        if len(window) >= min_history:
            arr = np.asarray(window)
            mu = arr.mean()
            sd = arr.std(ddof=0)
            z = (v - mu) / sd if sd > 1e-9 else 0.0
            z = float(np.clip(z, -cap, cap))
            out[dt] = (z / cap + 1.0) / 2.0
    return out


def erp_series(
    valuation: pd.DataFrame,
    macro: pd.DataFrame,
    val_col: str = "pe_ttm_300",
    y10_col: str = "y10",
    signal: str = "pct",
) -> pd.DataFrame:
    """返回月度表：val, ey, y10, erp, q（统一信号列，[0,1]，越大越偏便宜）。

    val_col: 估值列（pe_ttm_300 / pb_300 等）。
    signal: pct=扩展历史分位；z=扩展窗口 Z-score 映射。
    """
    y10 = _monthly_yield(macro, y10_col)
    val = pd.to_numeric(valuation[val_col], errors="coerce")
    val_m = val.resample("ME").last()
    df = pd.DataFrame({"val": val_m, "y10": y10}).dropna(subset=["val", "y10"])
    df["ey"] = 100.0 / df["val"]
    df["erp"] = df["ey"] - df["y10"]
    if signal == "z":
        df["q"] = expanding_zscore(df["erp"])
    else:
        df["q"] = expanding_pctrank(df["erp"])
    return df


def build_erp_budgets(
    assets: list[str],
    erp: pd.DataFrame,
    equity_assets: list[str],
    tilt: float = 0.3,
) -> pd.DataFrame:
    """按 ERP 扩展分位生成各月风险预算。权益腿随 factor 缩放，其余资产不变后归一化。"""
    n = len(assets)
    base = np.full(n, 1.0 / n)
    rows = {}
    for dt, row in erp.iterrows():
        q = row["q"]
        factor = 1.0 if pd.isna(q) else float(1.0 + tilt * (2.0 * q - 1.0))
        budget = base.copy()
        for i, a in enumerate(assets):
            if a in equity_assets:
                budget[i] = base[i] * factor
        budget = budget / budget.sum()
        rows[dt] = pd.Series(budget, index=assets)
    return pd.DataFrame(rows).T.sort_index()


def signal_direction_check(
    erp: pd.DataFrame,
    equity_prices: pd.Series,
    horizons: tuple[int, ...] = (3, 6),
) -> dict:
    """检验 ERP 分位与未来权益收益的方向关系（防主观信号方向做反）。

    返回各期限：相关系数、高分位组均值、低分位组均值、差值。
    """
    px = equity_prices.sort_index()
    out: dict = {}
    for h in horizons:
        fwd = px.pct_change(h * 21).shift(-h * 21)  # 未来 h 个交易日(约 h 月)收益
        df = pd.DataFrame({"q": erp["q"], "fwd": fwd}).dropna()
        if len(df) < 30:
            out[h] = {"n": len(df)}
            continue
        corr = float(df["q"].corr(df["fwd"]))
        hi = df[df["q"] >= df["q"].median()]["fwd"].mean()
        lo = df[df["q"] < df["q"].median()]["fwd"].mean()
        out[h] = {
            "n": len(df),
            "corr_q_fwd": corr,
            "high_q_fwd": float(hi),
            "low_q_fwd": float(lo),
            "spread_hi_minus_lo": float(hi - lo),
        }
    return out
