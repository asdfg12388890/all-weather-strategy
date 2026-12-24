"""风险度量与配权：协方差估计、等风险贡献（ERC）求解、波动率目标。"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import minimize


TRADING_DAYS = 252


def ewma_cov(returns: pd.DataFrame, halflife: int = 126) -> pd.DataFrame:
    """指数加权协方差，近期数据权重更高，年化。"""
    lam = 0.5 ** (1.0 / halflife)
    x = returns.to_numpy(dtype=float)
    n = x.shape[0]
    w = lam ** np.arange(n - 1, -1, -1)
    w = w / w.sum()
    mu = w @ x
    xc = x - mu
    cov = (xc * w[:, None]).T @ xc
    # 指数加权的自由度修正
    cov /= 1.0 - np.sum(w ** 2)
    return pd.DataFrame(cov * TRADING_DAYS, index=returns.columns, columns=returns.columns)


def sample_cov(returns: pd.DataFrame) -> pd.DataFrame:
    return returns.cov() * TRADING_DAYS


def shrink_cov(returns: pd.DataFrame, delta: float = 0.3) -> pd.DataFrame:
    """向对角矩阵收缩，缓解资产间相关性被高估、权重过度集中的问题。"""
    s = sample_cov(returns).to_numpy()
    d = np.diag(np.diag(s))
    blended = (1.0 - delta) * s + delta * d
    return pd.DataFrame(blended, index=returns.columns, columns=returns.columns)


def estimate_cov(returns: pd.DataFrame, method: str = "ewma", halflife: int = 126) -> pd.DataFrame:
    if len(returns) < 20:
        raise ValueError("协方差估计样本不足 20 个交易日")
    if method == "ewma":
        return ewma_cov(returns, halflife)
    if method == "shrink":
        return shrink_cov(returns)
    if method == "lw":
        return lw_cov(returns)
    return sample_cov(returns)


def lw_cov(returns: pd.DataFrame) -> pd.DataFrame:
    """Ledoit-Wolf 式收缩：样本协方差向对角平均方差收缩，收缩强度按数据偏差估计。"""
    x = returns.to_numpy(dtype=float)
    n, p = x.shape
    xc = x - x.mean(axis=0)
    S = (xc.T @ xc) / n
    F = np.diag(np.diag(S))  # 目标：对角保留各资产自身方差，off-diagonal 收缩到 0
    y = xc ** 2
    beta_mat = (y.T @ y) / n - S ** 2
    beta = float(np.sum(beta_mat) / p)
    delta = float(np.sum((S - F) ** 2) / p)
    shrink = float(np.clip(beta / max(delta, 1e-12), 0.0, 1.0))
    C = (1.0 - shrink) * S + shrink * F
    return pd.DataFrame(C * TRADING_DAYS, index=returns.columns, columns=returns.columns)


def risk_contributions(w: np.ndarray, cov: np.ndarray) -> np.ndarray:
    """各资产对组合方差的贡献占比，和为 1。"""
    w = np.asarray(w, dtype=float)
    port_var = float(w @ cov @ w)
    if port_var <= 0:
        return np.full(len(w), 1.0 / len(w))
    return (w * (cov @ w)) / port_var


def inverse_vol_weights(cov: np.ndarray) -> np.ndarray:
    vol = np.sqrt(np.diag(cov))
    inv = 1.0 / vol
    return inv / inv.sum()


def _cap_normalize(w: np.ndarray, max_w: float, min_w: float = 0.0) -> np.ndarray:
    """把权重投影到"和为1且单资产不超过上限"的可行域（water-filling）。

    直接 clip 后再归一化会把权重重新推过上限，必须迭代：把越界的钉在上限，
    释放出来的额度按比例分给尚未触顶的资产，直到无人越界。
    """
    w = np.clip(np.asarray(w, dtype=float), max(min_w, 0.0), max_w)
    total = w.sum()
    if total <= 0:
        return np.full(len(w), 1.0 / len(w))
    w = w / total

    for _ in range(200):
        over = w > max_w + 1e-12
        if not over.any():
            break
        w = np.where(over, max_w, w)
        free = ~over
        gap = 1.0 - w[over].sum()
        rest = w[free].sum()
        if rest <= 1e-14:
            w[free] = gap / max(free.sum(), 1)
            break
        w[free] = w[free] / rest * gap

    return w / w.sum()


def cap_normalize_weights(w: np.ndarray, caps: np.ndarray, min_w: float = 0.0) -> np.ndarray:
    """投影到权重和为 1、各资产上限不同的可行域；越界资产钉在上限。"""
    w = np.asarray(w, dtype=float)
    caps = np.asarray(caps, dtype=float)
    if np.any(caps <= 0) or caps.sum() < 1.0 - 1e-12:
        raise ValueError("单资产上限不可行：上限之和必须至少为 1")
    w = np.clip(w, max(min_w, 0.0), caps)
    total = w.sum()
    if total <= 0:
        raise ValueError("权重之和必须为正")
    w = w / total
    pinned = np.zeros(len(w), dtype=bool)
    for _ in range(len(w) + 1):
        over = (w > caps + 1e-12) & ~pinned
        if not over.any():
            break
        w[over] = caps[over]
        pinned |= over
        free = ~pinned
        gap = 1.0 - w[pinned].sum()
        rest = w[free].sum()
        if gap < -1e-10:
            raise ValueError("权重上限不可行")
        if not free.any():
            break
        w[free] = w[free] / rest * max(gap, 0.0) if rest > 0 else max(gap, 0.0) / free.sum()
    return w / w.sum()


def erc_weights(
    cov: np.ndarray,
    budget: np.ndarray | None = None,
    min_w: float = 0.0,
    max_w: float = 1.0,
) -> np.ndarray:
    """等风险贡献求解：让每个资产的风险贡献等于给定预算。

    budget 默认为等权（每个 1/N）。

    用对数障碍形式（Spinu 2013）：min 0.5*y'Σy - Σ b_i·ln(y_i)，再令 w=y/Σy。
    该问题严格凸、Newton 类方法收敛快，不存在 SLSQP 在本问题上频繁报
    "Positive directional derivative for linesearch" 的问题。
    解出权重后再做 water-filling 投影，保证单资产上限真正生效。
    """
    cov = np.asarray(cov, dtype=float)
    n = cov.shape[0]
    if budget is None:
        budget = np.full(n, 1.0 / n)
    budget = np.asarray(budget, dtype=float)
    budget = budget / budget.sum()
    budget = np.maximum(budget, 1e-12)

    def f(y: np.ndarray) -> float:
        return float(0.5 * y @ cov @ y - np.sum(budget * np.log(y)))

    def g(y: np.ndarray) -> np.ndarray:
        return cov @ y - budget / y

    y0 = np.sqrt(budget / np.maximum(np.diag(cov), 1e-12))
    res = minimize(
        f,
        y0,
        jac=g,
        method="L-BFGS-B",
        bounds=[(1e-12, None)] * n,
        options={"maxiter": 5000, "ftol": 1e-16, "gtol": 1e-12},
    )
    y = np.maximum(res.x, 1e-12)
    w = y / y.sum()
    return _cap_normalize(w, max_w, min_w)


def dual_layer_erc_weights(
    returns: pd.DataFrame,
    budget: np.ndarray | None = None,
    cov_method: str = "ewma",
    halflife: int = 126,
    max_w: float = 1.0,
    min_w: float = 0.0,
) -> np.ndarray:
    """双层等风险贡献：静态四象限内 ERC，象限间再做 ERC。

    四象限只用于资产分组，不预测宏观状态，四个象限始终同时参与配置：
    过热=股票+商品+铜，复苏=股票+国债，滞胀=黄金+商品+豆粕，衰退=国债+黄金。
    先在各象限内按风险预算求 ERC，再把象限视为组合资产求外层 ERC，
    最后施加单资产上下限。ERP 预算仅作用于象限内，外层仍为风险等权。
    """
    quadrants = {
        "过热": ["沪深300", "中证500", "商品", "沪铜"],
        "复苏": ["沪深300", "中证500", "国债"],
        "滞胀": ["黄金", "商品", "豆粕"],
        "衰退": ["国债", "黄金"],
    }
    cols = list(returns.columns)
    cov = estimate_cov(returns, cov_method, halflife)
    quad_rets: dict[str, np.ndarray] = {}
    quad_inner: dict[str, tuple[list[int], np.ndarray]] = {}
    for name, members in quadrants.items():
        idx = [cols.index(a) for a in members if a in cols]
        if len(idx) < 2:
            continue
        qcov = cov.iloc[idx, idx].to_numpy()
        if budget is None:
            qbudget = None
        else:
            qbudget = np.asarray(budget, dtype=float)[idx]
            qbudget = qbudget / qbudget.sum() if qbudget.sum() > 0 else None
        w_in = erc_weights(qcov, budget=qbudget, min_w=0.0, max_w=1.0)
        quad_inner[name] = (idx, w_in)
        quad_rets[name] = returns.iloc[:, idx].to_numpy() @ w_in

    if not quad_inner:
        return erc_weights(cov.to_numpy(), budget=budget, min_w=min_w, max_w=max_w)

    qr = pd.DataFrame(quad_rets, index=returns.index)
    outer = erc_weights(estimate_cov(qr, cov_method, halflife).to_numpy())
    outer_map = dict(zip(qr.columns, outer))
    w = np.zeros(len(cols))
    for name, (idx, w_in) in quad_inner.items():
        for j, i in enumerate(idx):
            w[i] += outer_map[name] * w_in[j]
    return _cap_normalize(w, max_w, min_w)


def risk_cap_weights(
    weights: np.ndarray,
    cov: np.ndarray | pd.DataFrame,
    risk_caps: dict[str, float] | np.ndarray,
    assets: list[str] | None = None,
    min_w: float = 0.0,
) -> np.ndarray:
    """在权重和为 1 的约束下，对指定资产施加风险贡献上限。

    采用最小权重偏离目标：min ||w-w0||^2，约束 w_i(Sigma w)_i/(w'Sigma w)<=cap_i。
    求解失败或约束未满足时显式报错，绝不静默返回越界结果。
    """
    cov_df = cov if isinstance(cov, pd.DataFrame) else pd.DataFrame(cov)
    cols = list(cov_df.columns)
    w0 = np.asarray(weights, dtype=float)
    if assets is None:
        assets = cols
    if isinstance(risk_caps, dict):
        caps = np.array([float(risk_caps.get(a, 1.0)) for a in assets])
    else:
        caps = np.asarray(risk_caps, dtype=float)
    if len(caps) != len(w0) or np.any(caps <= 0) or np.any(caps > 1):
        raise ValueError("风险贡献上限必须位于 (0,1] 且与资产数一致")
    sigma = cov_df.to_numpy(dtype=float)

    def rc(w):
        var = float(w @ sigma @ w)
        return w * (sigma @ w) / var if var > 0 else np.zeros(len(w))

    constraints = [
        {"type": "eq", "fun": lambda w: float(w.sum() - 1.0),
         "jac": lambda w: np.ones(len(w))},
        {"type": "ineq", "fun": lambda w: caps - rc(w)},
    ]
    res = minimize(
        lambda w: float(np.sum((w - w0) ** 2)), w0,
        jac=lambda w: 2.0 * (w - w0), method="SLSQP",
        bounds=[(max(min_w, 0.0), 1.0)] * len(w0), constraints=constraints,
        options={"maxiter": 1000, "ftol": 1e-12},
    )
    w = np.maximum(res.x, max(min_w, 0.0))
    w = w / w.sum()
    violation = float(np.max(rc(w) - caps))
    if not res.success or violation > 1e-6:
        raise RuntimeError(f"风险贡献约束求解失败: {res.message}, 越界={violation:.6g}")
    return w


def portfolio_vol(w: np.ndarray, cov: np.ndarray) -> float:
    return float(np.sqrt(max(w @ np.asarray(cov) @ w, 0.0)))


def trend_haircut_weights(
    w: pd.Series,
    prices: pd.DataFrame,
    date,
    lookback: int,
    equity_assets: list[str],
    haircut: float,
) -> pd.Series:
    """趋势过滤：价格位于 lookback 日均线之下的权益腿，权重打折到 haircut，其余资产按比例归一化。

    用于在弱势市场收缩权益敞口，压尾部回撤；历史不足窗口时不打折。
    """
    w = w.copy()
    hist = prices.loc[:date]
    if len(hist) < lookback:
        return w
    ma = hist.tail(lookback).mean()
    last = hist.iloc[-1]
    for a in equity_assets:
        if a in w.index and pd.notna(ma[a]) and pd.notna(last[a]) and last[a] < ma[a]:
            w[a] *= haircut
    total = w.sum()
    return w / total if total > 0 else w


def target_weights(
    returns: pd.DataFrame,
    mode: str = "erc",
    min_w: float = 0.0,
    max_w: float = 1.0,
    cov_method: str = "ewma",
    halflife: int = 126,
    budget: np.ndarray | None = None,
) -> pd.Series:
    """给定历史收益窗口，输出目标权重。budget 为各资产的风险预算，默认风险等权。"""
    cov_df = estimate_cov(returns, method=cov_method, halflife=halflife)
    cov = cov_df.to_numpy()

    if mode == "erc":
        w = erc_weights(cov, budget=budget, min_w=min_w, max_w=max_w)
    elif mode == "dual_erc":
        w = dual_layer_erc_weights(
            returns, budget=budget, cov_method=cov_method,
            halflife=halflife, max_w=max_w, min_w=min_w,
        )
    elif mode == "inv_vol":
        w = inverse_vol_weights(cov)
    elif mode == "equal":
        w = np.full(cov.shape[0], 1.0 / cov.shape[0])
    else:
        raise ValueError(f"未知配权模式：{mode}")

    w = np.clip(w, min_w, max_w)
    w = w / w.sum()
    return pd.Series(w, index=returns.columns)


def vol_scalar(weights: pd.Series, cov_df: pd.DataFrame, vol_target: float, max_leverage: float) -> float:
    """把组合整体杠杆调到目标波动率，并受杠杆上限约束。"""
    if vol_target is None or vol_target <= 0:
        return 1.0
    vol = portfolio_vol(weights.to_numpy(), cov_df.to_numpy())
    if vol <= 0:
        return 1.0
    return float(min(vol_target / vol, max_leverage))
