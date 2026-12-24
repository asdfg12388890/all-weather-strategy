"""回测引擎：日频推进、按日历或偏离阈值再平衡、计交易成本。"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .risk import estimate_cov, target_weights, trend_haircut_weights, vol_scalar, portfolio_vol


FREQ_MAP = {"M": "ME", "Q": "QE", "A": "YE", "Y": "YE", "W": "W"}


def rebalance_dates(index: pd.DatetimeIndex, freq: str) -> pd.DatetimeIndex:
    """取每个周期最后一个交易日作为调仓日。"""
    if freq.upper() in ("N", "NONE", "BUYHOLD"):
        return pd.DatetimeIndex([])
    rule = FREQ_MAP.get(freq.upper(), "QE")
    s = pd.Series(index, index=index)
    return pd.DatetimeIndex(s.resample(rule).max().dropna().values)


def run_backtest(
    prices: pd.DataFrame,
    strategy: dict,
    fixed_weights: dict | None = None,
    budgets: pd.DataFrame | None = None,
    exposure: pd.Series | None = None,
    rf_daily: pd.Series | None = None,
) -> pd.DataFrame:
    """返回逐日记录：净值、权重、杠杆、换手、成本。

    budgets：可选的月度风险预算表（行=日期，列=资产）。给出时 ERC 按该预算分配，
    对应"四象限动态倾斜"版本；不给则是经典等风险贡献。
    exposure：可选的每日冒险比例（0~1），风险指数控回撤层用；缺省 1.0 满仓。
    rf_daily：现金腿日收益序列，exposure<1 时空仓部分按此计息；缺省 0。
    """
    rets = prices.pct_change().replace([np.inf, -np.inf], np.nan).dropna()
    if rets.empty:
        raise ValueError("价格序列太短")

    exposure_s = pd.Series(1.0, index=rets.index)
    if exposure is not None:
        exposure_s = exposure.reindex(rets.index).ffill().fillna(1.0).clip(0.0, 1.0)
    cash_s = pd.Series(0.0, index=rets.index)
    if rf_daily is not None:
        cash_s = rf_daily.reindex(rets.index).ffill().fillna(0.0)

    lookback = int(strategy.get("lookback", 252))
    cost = float(strategy.get("cost_bps", 20)) / 1e4
    min_w = float(strategy.get("min_weight", 0.0))
    max_w = float(strategy.get("max_weight", 1.0))
    vol_target = strategy.get("vol_target")
    max_lev = float(strategy.get("max_leverage", 1.0) or 1.0)
    mode = strategy.get("mode", "erc")
    cov_method = strategy.get("cov_method", "ewma")
    halflife = int(strategy.get("cov_halflife", 126))
    drift_thr = strategy.get("drift_threshold")
    trend_enable = bool(strategy.get("trend_enable", False))
    trend_lookback = int(strategy.get("trend_lookback", 120))
    trend_haircut = float(strategy.get("trend_haircut", 0.5))
    trend_equity = list(strategy.get("trend_equity", ["沪深300", "中证500"]))

    sched = set(rebalance_dates(rets.index, strategy.get("rebalance", "Q")))
    assets = list(prices.columns)

    if fixed_weights is not None:
        base = pd.Series({a: float(fixed_weights.get(a, 0.0)) for a in assets})
        if base.sum() <= 0:
            raise ValueError("固定权重之和必须为正")
        base = base / base.sum()

    w = None
    target = None
    s_prev = 1.0
    records = []

    def budget_at(date) -> np.ndarray | None:
        if budgets is None:
            return None
        idx = budgets.index[budgets.index <= date]
        if len(idx) == 0:
            return None
        row = budgets.loc[idx[-1]].reindex(assets).fillna(0.0).to_numpy()
        return row / row.sum() if row.sum() > 0 else None

    for t, date in enumerate(rets.index):
        r = rets.iloc[t].to_numpy(dtype=float)
        s_t = float(exposure_s.iloc[t])
        cash_r = float(cash_s.iloc[t])

        if w is None:
            # 首个交易日建仓：用调仓日之前的历史估权重，不足则等权
            if t >= lookback // 2 and fixed_weights is None:
                hist = rets.iloc[max(0, t - lookback):t]
                w = target_weights(hist, mode, min_w, max_w, cov_method, halflife, budget_at(date)).to_numpy()
                cov_df = estimate_cov(hist, cov_method, halflife)
                if vol_target:
                    w = w * vol_scalar(pd.Series(w, index=assets), cov_df, float(vol_target), max_lev)
            elif fixed_weights is not None:
                w = base.to_numpy()
            else:
                w = np.full(len(assets), 1.0 / len(assets))

        # 权重随行情自然漂移（风险资产内部归一化）
        w_drift = w * (1.0 + r)
        if w_drift.sum() > 0:
            w_drift = w_drift / w_drift.sum()

        port_r = s_t * float(w @ r) + (1.0 - s_t) * cash_r

        turnover = 0.0
        cost_today = 0.0
        lev = s_t

        need_rebal = False
        if date in sched and t >= lookback:
            need_rebal = True
        elif drift_thr is not None and target is not None:
            if float(np.max(np.abs(w_drift - target))) > float(drift_thr):
                need_rebal = True

        if need_rebal:
            if fixed_weights is not None:
                new_w = base.to_numpy().copy()
            else:
                hist = rets.iloc[max(0, t - lookback + 1): t + 1]
                new_w = target_weights(hist, mode, min_w, max_w, cov_method, halflife, budget_at(date)).to_numpy()
                if trend_enable:
                    w_series = trend_haircut_weights(
                        pd.Series(new_w, index=assets), prices, date,
                        trend_lookback, trend_equity, trend_haircut,
                    )
                    new_w = w_series.to_numpy()
                if vol_target:
                    cov_df = estimate_cov(hist, cov_method, halflife)
                    new_w = new_w * vol_scalar(pd.Series(new_w, index=assets), cov_df, float(vol_target), max_lev)
            turnover = float(np.abs(s_t * new_w - s_prev * w_drift).sum())
            cost_today = turnover * cost
            w = new_w
            target = new_w.copy()
            lev = s_t
        else:
            w = w_drift

        s_prev = s_t
        nav_growth = (1.0 + port_r) * (1.0 - cost_today)

        records.append(
            {
                "date": date,
                "ret_gross": port_r,
                "turnover": turnover,
                "cost": cost_today,
                "leverage": lev,
                "exposure": s_t,
                "cash": 1.0 - s_t,
                **{a: s_t * w[i] for i, a in enumerate(assets)},
            }
        )

    df = pd.DataFrame(records).set_index("date")
    df["ret_net"] = (1.0 + df["ret_gross"]) * (1.0 - df["cost"]) - 1.0

    # 预热期：协方差需要至少 lookback 天历史才有意义。不足一年时的等权占位
    # 属于回测装置，不是策略表现，必须从绩效统计中剔除，否则会把建仓前的
    # 假跌算成最大回撤（2013 年钱荒即属此类）。
    warmup = strategy.get("warmup", None)
    warm = int(lookback if warmup is None else warmup)
    if warm > 0 and len(df) > warm + 60:
        df = df.iloc[warm:].copy()

    df["nav"] = (1.0 + df["ret_net"]).cumprod()
    return df


def buy_and_hold(prices: pd.DataFrame, weights: dict, cost_bps: float = 0) -> pd.DataFrame:
    return run_backtest(prices, {"rebalance": "N", "cost_bps": cost_bps}, fixed_weights=weights)
