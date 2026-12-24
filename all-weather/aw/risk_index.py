# -*- coding: utf-8 -*-
"""风险指数控回撤层（全天候增强层 P0，下行风险版）。

思路来源：华福证券《全天候配置策略研究》EWMA 刻画组合下行风险；
半方差 / 下行风险平价思想（Markowitz 1959、Sortino & Price 1994、Estrada 2007）：
上涨不算风险，只惩罚下跌，牛市/反弹期不误降仓，尽量捕捉涨幅同时压住回撤。

风险指数：
    d_t = min(r_t - MAR, 0)                     # 只留下跌，MAR=0
    DSV_t = EWMA(d_t^2, halflife=45)            # 下行半方差（指数加权）
    sigma_down_t = sqrt(2 * 252 * DSV_t)        # ×2 与全波动同量纲
    score_t = expanding_pct(sigma_down_t)        # 扩展窗口历史分位，不看未来

执行层（滞回 + 冷却 + 平滑，滞后一天执行防未来函数）：
    score 涨过 THR_ON 降仓，跌回 THR_OFF 恢复；三档 level 0/0.5/1；
    scale = 1 - MAX_CUT * level，即冒险比例落在 [1-MAX_CUT, 1]。
"""

from __future__ import annotations

import numpy as np
import pandas as pd

TRADING_DAYS = 252


def rolling_downside_vol(port_r: pd.Series, halflife: int = 45, mar: float = 0.0) -> pd.Series:
    """EWMA 下行半波动（年化）。上涨日 d_t=0，不贡献风险。"""
    lam = 0.5 ** (1.0 / halflife)
    d = np.minimum(port_r.to_numpy(dtype=float) - mar, 0.0)
    dsq = pd.Series(d ** 2, index=port_r.index).ewm(alpha=1 - lam, adjust=False).mean()
    return np.sqrt(dsq * 2.0 * TRADING_DAYS)


def rolling_full_vol(port_r: pd.Series, window: int = 90) -> pd.Series:
    """窗口实现全波动（年化）：涨跌都计入，对应同事 A 版 90 日滚动 std 口径。"""
    return port_r.rolling(window, min_periods=window).std() * np.sqrt(TRADING_DAYS)


def rolling_avg_corr(rets: pd.DataFrame, window: int = 60) -> pd.Series:
    """滚动窗口内资产两两相关系数的平均值（上三角，剔除对角）。

    衡量"平时低相关、危机阶段同涨同跌"的相关性陡升；窗口不足返回 NaN。
    """
    n = rets.shape[1]
    if n < 2:
        return pd.Series(np.nan, index=rets.index)
    vals = np.full(len(rets), np.nan)
    arr = rets.to_numpy(dtype=float)
    for t in range(len(rets)):
        lo = t - window + 1
        if lo < 0:
            continue
        win = arr[lo:t + 1]
        if np.isnan(win).any():
            continue
        cov = np.corrcoef(win, rowvar=False)
        iu = np.triu_indices(n, k=1)
        pair = cov[iu]
        pair = pair[~np.isnan(pair)]
        if len(pair) > 0:
            vals[t] = float(pair.mean())
    return pd.Series(vals, index=rets.index)


def expanding_pct(s: pd.Series, min_periods: int = 252) -> pd.Series:
    """扩展窗口历史分位：截至 t 日历史中 <= 当前值的比例，绝不看未来。"""
    arr = s.to_numpy(dtype=float)
    n = len(arr)
    out = np.full(n, np.nan)
    for t in range(min_periods - 1, n):
        hist = arr[:t + 1]
        hist = hist[~np.isnan(hist)]
        cur = arr[t]
        if np.isnan(cur) or len(hist) < min_periods:
            continue
        out[t] = float((hist <= cur).mean())
    return pd.Series(out, index=s.index)


def build_downside_score(
    port_r: pd.Series,
    halflife: int = 45,
    mar: float = 0.0,
    min_periods: int = 252,
) -> pd.Series:
    """0~1 的下行风险分位 score，越高代表近期下跌压力越大（上涨不报警）。"""
    dv = rolling_downside_vol(port_r, halflife, mar)
    return expanding_pct(dv, min_periods=max(min_periods, halflife * 4)).rename("score")


def build_vol_score(
    port_r: pd.Series,
    window: int = 90,
    min_periods: int = 252,
) -> pd.Series:
    """0~1 的全波动风险分位 score（A 版口径，90 日实现波动，涨跌都算风险）。"""
    vv = rolling_full_vol(port_r, window)
    return expanding_pct(vv, min_periods=max(min_periods, window * 2)).rename("score")


def build_corr_score(
    rets: pd.DataFrame,
    window: int = 60,
    min_periods: int = 252,
) -> pd.Series:
    """0~1 的相关性风险分位 score：资产间平均相关的扩展历史分位。"""
    corr = rolling_avg_corr(rets, window)
    return expanding_pct(corr, min_periods=max(min_periods, window * 4)).rename("score")


def combine_scores(
    primary: pd.Series,
    corr: pd.Series,
    mode: str = "max",
    w_corr: float = 0.5,
) -> pd.Series:
    """波动探头与相关性探头合成为双因子风险分位。

    mode:
        max  : 任一探头报警即报警（老板原意 max(波动, 相关性)）；
        avg  : 两探头按 (1-w_corr)·波动 + w_corr·相关性 加权。
    相关性序列预热期为 NaN 时回退到波动探头，避免早期误报。
    """
    p = primary.reindex(corr.index)
    c = corr.reindex(primary.index)
    c = c.reindex(p.index)
    if mode == "avg":
        w = np.clip(w_corr, 0.0, 1.0)
        combined = (1.0 - w) * p + w * c
    else:
        combined = pd.concat([p, c], axis=1).max(axis=1)
    combined = combined.where(~c.isna(), p)
    return combined.rename("score")


def build_combo_risk_scale(
    prices: pd.DataFrame,
    port_ret: pd.Series,
    params: dict | None = None,
) -> pd.Series:
    """正式流程封装：合成·全波动+相关性风险指数 -> 冒险比例序列 scale ∈ [1-max_cut, 1]。

    prices：资产价格面板；port_ret：先跑一层基线组合得到的日净收益（全波动探头输入）。
    params 可覆盖探头窗口、滞回阈值、最大降仓、冷却与平滑参数；缺省为已验证口径。
    """
    p = {
        "vol_window": 90,
        "corr_window": 60,
        "min_periods": 252,
        "thr_on": 0.82,
        "thr_off": 0.70,
        "max_cut": 0.35,
        "hold": 20,
        "smooth": 5,
    }
    if params:
        p.update(params)

    rets = prices.pct_change().dropna()
    vol_score = build_vol_score(port_ret, window=p["vol_window"], min_periods=p["min_periods"])
    corr_score = build_corr_score(rets, window=p["corr_window"], min_periods=p["min_periods"])
    combo = combine_scores(vol_score, corr_score, mode="max")
    return scale_hysteresis(
        combo,
        thr_on=p["thr_on"],
        thr_off=p["thr_off"],
        max_cut=p["max_cut"],
        hold=p["hold"],
        smooth=p["smooth"],
    )


def scale_hysteresis(
    score: pd.Series,
    thr_on: float = 0.82,
    thr_off: float = 0.70,
    max_cut: float = 0.35,
    hold: int = 20,
    smooth: int = 5,
) -> pd.Series:
    """score -> 冒险比例 scale ∈ [1-max_cut, 1]；最后 shift(1) 滞后一天执行。

    level 三档：0 满仓、0.5 半档降仓、1 最大降仓。hold 为两次切换最小间隔交易日。
    """
    n = len(score)
    level = np.zeros(n)
    last_change = -10 ** 9
    cur = 0.0
    s = score.to_numpy(dtype=float)
    for t in range(n):
        v = s[t]
        if np.isnan(v):
            level[t] = cur
            continue
        if t - last_change < hold:
            level[t] = cur
            continue
        if cur == 0.0 and v >= thr_on:
            new = 1.0 if v >= thr_on + (1 - thr_on) * 0.5 else 0.5
        elif cur > 0.0 and v <= thr_off:
            new = 0.0
        elif cur == 0.5 and v >= thr_on + (1 - thr_on) * 0.5:
            new = 1.0
        elif cur == 1.0 and v <= thr_on:
            new = 0.5
        else:
            new = cur
        if new != cur:
            cur = new
            last_change = t
        level[t] = cur
    raw = pd.Series(1.0 - max_cut * level, index=score.index)
    if smooth > 1:
        raw = raw.rolling(smooth, min_periods=1).mean()
    return raw.shift(1)
