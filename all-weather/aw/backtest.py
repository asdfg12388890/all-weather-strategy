"""回测引擎：日频推进、按日历或偏离阈值再平衡、计交易成本与杠杆融资利息。

杠杆口径（修复后）：调仓日由 ``vol_scalar`` 设定目标杠杆 L；非调仓日相对权重随行情
漂移后归一化，再乘维持杠杆 L，不再把组合压回满仓 1。超额杠杆部分（L-1）可按
``lever_rate`` 计提日融资利息。原归一化导致目标杠杆只在调仓当天生效一天的缺陷已修复。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .risk import (
    estimate_cov, target_weights, trend_haircut_weights, vol_scalar,
    portfolio_vol, cap_normalize_weights, risk_cap_weights,
)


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
    lever_rate: float = 0.0,
    cost_exposure_changes: bool = True,
) -> pd.DataFrame:
    """返回逐日记录：净值、权重、杠杆、换手、成本、融资利息。

    budgets：可选的月度风险预算表（行=日期，列=资产）。给出时 ERC 按该预算分配，
    对应"四象限动态倾斜"版本；不给则是经典等风险贡献。
    exposure：可选的每日冒险比例（0~1），风险指数控回撤层用；缺省 1.0 满仓。
    rf_daily：现金腿日收益序列，exposure<1 时空仓部分按此计息；缺省 0。
    lever_rate：超额杠杆部分的年化融资利率（小数），按日计提；0 表示不计利息。
    cost_exposure_changes：是否对非调仓日的 exposure 变化计交易成本，缺省 True。
    风险指数改变敞口等价于风险资产与现金之间的真实交易，必须计费；显式传
    False 仅用于复现修复前结果或敏感性对照。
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
    asset_caps = strategy.get("asset_caps", {})
    risk_caps = strategy.get("risk_caps", {})

    sched = set(rebalance_dates(rets.index, strategy.get("rebalance", "Q")))
    assets = list(prices.columns)

    if fixed_weights is not None:
        base = pd.Series({a: float(fixed_weights.get(a, 0.0)) for a in assets})
        if base.sum() <= 0:
            raise ValueError("固定权重之和必须为正")
        base = base / base.sum()

    def budget_at(date) -> np.ndarray | None:
        if budgets is None:
            return None
        idx = budgets.index[budgets.index <= date]
        if len(idx) == 0:
            return None
        row = budgets.loc[idx[-1]].reindex(assets).fillna(0.0).to_numpy()
        return row / row.sum() if row.sum() > 0 else None

    def solve_weights(hist: pd.DataFrame, date) -> tuple[np.ndarray, float]:
        cov_df = estimate_cov(hist, method=cov_method, halflife=halflife)
        w = target_weights(
            hist, mode, min_w, max_w, cov_method, halflife,
            budget_at(date),
        ).to_numpy()
        if trend_enable:
            w_series = trend_haircut_weights(
                pd.Series(w, index=assets), prices, date,
                trend_lookback, trend_equity, trend_haircut,
            )
            w = w_series.to_numpy()
        if asset_caps:
            caps = np.array([
                min(max_w, float(asset_caps.get(a, max_w))) for a in assets
            ], dtype=float)
            w = cap_normalize_weights(w, caps, min_w)
        if risk_caps:
            w = risk_cap_weights(w, cov_df, risk_caps, assets=assets, min_w=min_w)
        if vol_target:
            L = vol_scalar(pd.Series(w, index=assets), cov_df, float(vol_target), max_lev)
        else:
            L = 1.0
        return w, L

    g = None  # 杠杆权重（和为 L）
    cur_L = 1.0
    target = None
    s_prev = 1.0
    records = []

    for t, date in enumerate(rets.index):
        r = rets.iloc[t].to_numpy(dtype=float)
        s_t = float(exposure_s.iloc[t])
        cash_r = float(cash_s.iloc[t])

        if g is None:
            if fixed_weights is not None:
                g = base.to_numpy()
                cur_L = 1.0
            elif t >= lookback // 2:
                hist = rets.iloc[max(0, t - lookback):t]
                w0, L0 = solve_weights(hist, date)
                g = w0 * L0
                cur_L = L0
            else:
                g = np.full(len(assets), 1.0 / len(assets))
                cur_L = 1.0

        # 先用昨日收盘持仓 g 计算今日收益，再按今日收益漂移权重（避免前视偏差）
        w_rel = g / g.sum() if g.sum() > 0 else g
        g_drift = w_rel * cur_L

        lever = max(cur_L - 1.0, 0.0)
        interest = lever * lever_rate / 252.0

        gross_r = float(g_drift @ r)
        w_rel = w_rel * (1.0 + r)
        w_rel = np.where(w_rel > 0, w_rel, 0.0)
        w_rel = w_rel / w_rel.sum() if w_rel.sum() > 0 else w_rel
        g_drift = w_rel * cur_L
        port_r = s_t * (gross_r - interest) + (1.0 - s_t) * cash_r

        turnover = 0.0
        cost_today = 0.0
        need_rebal = False
        if date in sched and t >= lookback:
            need_rebal = True
        elif drift_thr is not None and target is not None:
            if float(np.max(np.abs(w_rel - target))) > float(drift_thr):
                need_rebal = True

        if need_rebal:
            if fixed_weights is not None:
                new_w = base.to_numpy().copy()
                L = 1.0
            else:
                hist = rets.iloc[max(0, t - lookback + 1): t + 1]
                new_w, L = solve_weights(hist, date)
            g_new = new_w * L
            turnover = float(np.abs(s_t * g_new - s_prev * g_drift).sum())
            cost_today = turnover * cost
            g = g_new
            cur_L = L
            target = new_w.copy()
        else:
            g = g_drift
            if cost_exposure_changes:
                turnover = float(abs(s_t - s_prev) * np.abs(g_drift).sum())
                cost_today = turnover * cost

        s_prev = s_t
        nav_growth = (1.0 + port_r) * (1.0 - cost_today)

        records.append(
            {
                "date": date,
                "ret_gross": port_r,
                "turnover": turnover,
                "cost": cost_today,
                "interest": s_t * lever * lever_rate / 252.0,
                "leverage": cur_L,
                "exposure": s_t,
                "cash": 1.0 - s_t,
                **{a: s_t * g[i] for i, a in enumerate(assets)},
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
