"""
最终版「改进的那一部分」代码 · 下行风险指数控回撤
====================================================================
这份文件只整理「在最初基线 7 资产 ERC 之上新增的改进部分」，
基线 ERC 的求解逻辑一行没改，全部复用 aw.risk / aw.backtest。

改动全景（一眼看懂）：
  · 基线 ERC（不动）：每季用 252 日 EWMA 协方差解 ERC，得 7 资产权重 w，求和=100%
        aw/backtest.py 第 91 行：port_r = float(w @ r)   # 满仓吃风险资产收益
  · 改进（新增）：只在上面这一行外面套一层「总冒险比例 scale」
        port_r = scale * (w @ r) + (1 - scale) * cash_r
        scale ∈ [0.65, 1.0]，由「下行风险指数」决定，剩下的钱进现金腿。

改进一共就 3 块（下面用 ★ 标出）：
  ★ 第 1 块  参数：下行风险指数 + 滞回执行层的阈值
  ★ 第 2 块  信号：EWMA 下行半波动 -> 扩展窗口历史分位 score（只惩罚下跌）
  ★ 第 3 块  执行：滞回 + 冷却 + 平滑 -> 冒险比例 scale（带 shift 防未来函数）
  ★ 第 4 处  收益公式改 1 行：满仓 (w@r) -> 分仓 scale*(w@r)+(1-scale)*cash_r

一条命令复现：python3 改进部分_最终版_下行风险指数.py
（与 downside_risk_final.py 结果完全一致，本文件是它的「改进部分」精简整理版）
"""
from __future__ import annotations

import os
import sys
import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
SRC = os.path.join(ROOT, "03_源代码")
sys.path.insert(0, SRC)

# 基线 ERC 的现成件（不动，直接复用）
from aw.risk import estimate_cov, target_weights, vol_scalar
from aw.backtest import rebalance_dates
from aw.metrics import summarize

DATA = os.path.join(SRC, "data_base")
PANEL7 = os.path.join(ROOT, "数据", "panel7.csv")
OUT = os.path.join(BASE, "输出")
os.makedirs(OUT, exist_ok=True)
ASSETS = ["沪深300", "中证500", "国债", "黄金", "商品", "沪铜", "豆粕"]
RF = 0.024

# --------------------------------------------------------------------
# 基线部分（不动）——列在这里只为对照，改进不碰它
# --------------------------------------------------------------------
STRATEGY = {
    "mode": "erc", "vol_target": 0.06, "max_leverage": 1.0,
    "max_weight": 0.60, "min_weight": 0.0, "lookback": 252,
    "cov_method": "ewma", "cov_halflife": 126, "rebalance": "Q",
    "cost_bps": 20, "warmup": 252,
}


# ====================================================================
# ★ 第 1 块：改进层参数（基线没有，新增）
# ====================================================================
DOWN_HALFLIFE = 45     # EWMA 半衰期（约对应 90 日有效窗口）
MAR = 0.0              # 最小可接受收益：0 = 只有负收益才算「下行」
THR_ON = 0.82          # 下行风险分位涨过此线 -> 开始降仓
THR_OFF = 0.70         # 分位跌回此线 -> 恢复满仓
MAX_CUT = 0.35         # 最多降到 65% 仓位（同回撤档位里年化最优）
HOLD = 20              # 两次切换至少隔 20 个交易日（防来回抖动）
SMOOTH = 5             # 切换时 5 日平滑过渡


# ====================================================================
# ★ 第 2 块：信号 —— EWMA 下行半波动 -> 扩展窗口历史分位
#    只惩罚下跌：上涨日 d_t=0，不推高风险分位，牛市不误降仓
# ====================================================================
def rolling_downside_vol(port_r: pd.Series, halflife: int = DOWN_HALFLIFE,
                         mar: float = MAR) -> pd.Series:
    """EWMA 下行半波动（年化）。
    d_t = min(r_t - MAR, 0)：只留下跌，上涨日记 0。
    ×2 是为了与全波动同量纲；×252 年化。
    """
    lam = 0.5 ** (1.0 / halflife)
    d = np.minimum(port_r.to_numpy(dtype=float) - mar, 0.0)
    dsq = pd.Series(d ** 2, index=port_r.index).ewm(alpha=1 - lam, adjust=False).mean()
    return np.sqrt(dsq * 2.0 * 252.0)


def expanding_pct(s: pd.Series, min_periods: int = 252) -> pd.Series:
    """扩展窗口历史分位：t 日分位 = 截至 t 日历史中 <= 当前值的比例，绝不看未来。"""
    arr = s.to_numpy(dtype=float)
    n = len(arr)
    out = np.full(n, np.nan)
    for t in range(min_periods - 1, n):
        hist = arr[:t + 1]
        hist = hist[~np.isnan(hist)]
        cur = arr[t]
        if np.isnan(cur) or len(hist) < min_periods:
            continue
        out[t] = (hist <= cur).mean()
    return pd.Series(out, index=s.index)


def build_risk_index(rets: pd.DataFrame, halflife: int = DOWN_HALFLIFE,
                     mar: float = MAR) -> pd.Series:
    """0~1 的下行风险分位 score，越高代表近期下跌压力越大（上涨不报警）。
    用 7 资产等权平均日收益近似 ERC 组合日收益，与最终版口径一致。
    """
    port_r = rets.mean(axis=1)
    dv = rolling_downside_vol(port_r, halflife, mar)
    return expanding_pct(dv, max(252, halflife * 4)).rename("score")


# ====================================================================
# ★ 第 3 块：执行 —— 滞回 + 冷却 + 平滑 -> 冒险比例 scale
#    输出 scale ∈ [1-MAX_CUT, 1]；最后 shift(1) 滞后一天执行，防未来函数
# ====================================================================
def scale_hysteresis(score: pd.Series, thr_on: float = THR_ON, thr_off: float = THR_OFF,
                     max_cut: float = MAX_CUT, hold: int = HOLD,
                     smooth: int = SMOOTH) -> pd.Series:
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
        if t - last_change < hold:              # 冷却期：不满 20 日不动
            level[t] = cur
            continue
        if cur == 0.0 and v >= thr_on:          # 满仓 -> 报警：先降到半档或满档
            new = 1.0 if v >= thr_on + (1 - thr_on) * 0.5 else 0.5
        elif cur > 0.0 and v <= thr_off:        # 降仓中 -> 风险退去：恢复满仓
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
    raw = pd.Series(1.0 - max_cut * level, index=score.index)   # 0->1.0, 0.5->0.825, 1->0.65
    if smooth > 1:
        raw = raw.rolling(smooth, min_periods=1).mean()
    return raw.shift(1)                         # 滞后一天，防未来函数


# --------------------------------------------------------------------
# 数据加载（与基线一致，非改进）
# --------------------------------------------------------------------
def load_data():
    p = pd.read_csv(PANEL7, encoding="utf-8-sig")
    p["date"] = pd.to_datetime(p["date"])
    prices = p.set_index("date").sort_index()[ASSETS]
    m = pd.read_csv(os.path.join(DATA, "macro.csv"), encoding="utf-8-sig")
    m["date"] = pd.to_datetime(m["date"])
    m = m.set_index("date").sort_index()
    rf_daily = (m["rf_1Y"] / 100.0 / 252.0).reindex(prices.index).ffill().fillna(RF / 252.0)
    return prices, m, rf_daily


# ====================================================================
# ★ 第 4 处：收益公式改 1 行 —— 带现金腿的回测
#    基线： port_r = float(w @ r)                              # 第 91 行
#    改进： port_r = s_t * (w @ r) + (1 - s_t) * cash_r        # 只改这一处
#    其余权重求解（target_weights / 季度调仓 / 漂移 / 成本）完全照搬基线
# ====================================================================
def run_backtest_exposure(prices: pd.DataFrame, strategy: dict, scale: pd.Series,
                          rf_daily: pd.Series) -> pd.DataFrame:
    rets = prices.pct_change().replace([np.inf, -np.inf], np.nan).dropna()
    lookback = int(strategy.get("lookback", 252))
    cost = float(strategy.get("cost_bps", 20)) / 1e4
    min_w = float(strategy.get("min_weight", 0.0))
    max_w = float(strategy.get("max_weight", 1.0))
    cov_method = strategy.get("cov_method", "ewma")
    halflife = int(strategy.get("cov_halflife", 126))
    mode = strategy.get("mode", "erc")
    vol_target = strategy.get("vol_target")
    max_lev = float(strategy.get("max_leverage", 1.0) or 1.0)

    sched = set(rebalance_dates(rets.index, strategy.get("rebalance", "Q")))
    assets = list(prices.columns)
    scale_s = scale.reindex(rets.index).ffill().fillna(1.0)

    w = None
    s_prev = 1.0
    records = []
    for t, date in enumerate(rets.index):
        r = rets.iloc[t].to_numpy(dtype=float)
        cash_r = float(rf_daily.reindex([date]).iloc[0]) if date in rf_daily.index else RF / 252.0
        s_t = float(scale_s.iloc[t])                     # ★ 改进：当日冒险比例
        if w is None:
            if t >= lookback // 2:
                hist = rets.iloc[max(0, t - lookback):t]
                w = target_weights(hist, mode, min_w, max_w, cov_method, halflife, None).to_numpy()
                if vol_target:
                    cov_df = estimate_cov(hist, cov_method, halflife)
                    w = w * vol_scalar(pd.Series(w, index=assets), cov_df, float(vol_target), max_lev)
            else:
                w = np.full(len(assets), 1.0 / len(assets))

        # ★★ 唯一改动的核心行：满仓 (w@r) -> 按 scale 分仓，其余进现金腿
        port_r = s_t * float(w @ r) + (1.0 - s_t) * cash_r

        w_drift = w * (1.0 + r)
        if w_drift.sum() > 0:
            w_drift = w_drift / w_drift.sum()

        need_rebal = date in sched and t >= lookback
        if need_rebal:
            hist = rets.iloc[max(0, t - lookback + 1): t + 1]
            w = target_weights(hist, mode, min_w, max_w, cov_method, halflife, None).to_numpy()
            if vol_target:
                cov_df = estimate_cov(hist, cov_method, halflife)
                w = w * vol_scalar(pd.Series(w, index=assets), cov_df, float(vol_target), max_lev)
        else:
            w = w_drift

        turnover = float(np.abs(s_t * w - s_prev * w_drift).sum())
        cost_today = turnover * cost
        s_prev = s_t
        records.append({
            "date": date, "ret_gross": port_r, "turnover": turnover,
            "cost": cost_today, "exposure": s_t, "cash": 1.0 - s_t,
            **{a: float(s_t * w[i]) for i, a in enumerate(assets)},   # ★ 实际持仓 = scale × ERC权重
        })

    df = pd.DataFrame(records).set_index("date")
    df["ret_net"] = (1.0 + df["ret_gross"]) * (1.0 - df["cost"]) - 1.0
    warm = int(strategy.get("warmup", 252))
    if warm > 0 and len(df) > warm + 60:
        df = df.iloc[warm:].copy()
    df["nav"] = (1.0 + df["ret_net"]).cumprod()
    return df


def evaluate(name: str, df: pd.DataFrame) -> dict:
    m = summarize(df["nav"], turnover=df.get("turnover"), rf=RF)
    m["方案"] = name
    m["平均仓位"] = float(df["exposure"].mean())
    m["降仓天数占比"] = float((df["exposure"] < 0.995).mean())
    dd = df["nav"] / df["nav"].cummax() - 1.0
    m["2008最大回撤"] = float(dd[dd.index.year == 2008].min()) if 2008 in dd.index.year else np.nan
    y = df["nav"].resample("YE").last()
    prev = y.shift(1); prev.iloc[0] = df["nav"].iloc[0]
    yrret = y / prev - 1.0
    if 2008 in yrret.index.year:
        m["2008年"] = float(yrret[yrret.index.year == 2008].iloc[0])
    return m


def main():
    prices, m, rf_daily = load_data()
    rets = prices.pct_change().dropna()
    flat = pd.Series(1.0, index=prices.index)            # 基线：scale 恒为 1（满仓）

    # ★ 改进链路：下行风险分位 -> 滞回执行 -> 冒险比例 scale
    score = build_risk_index(rets, DOWN_HALFLIFE, MAR)
    scale = scale_hysteresis(score, THR_ON, THR_OFF, MAX_CUT, HOLD, SMOOTH)

    df0 = run_backtest_exposure(prices, STRATEGY, flat, rf_daily)    # 基线 ERC
    df1 = run_backtest_exposure(prices, STRATEGY, scale, rf_daily)   # 基线 ERC + 改进

    res = pd.DataFrame([evaluate("基线 ERC", df0),
                        evaluate("基线 ERC + 下行风险指数", df1)])
    cols = ["方案", "年化收益", "年化波动", "夏普比率", "索提诺比率",
            "最大回撤", "卡玛比率", "2008最大回撤", "2008年",
            "年化换手", "平均仓位", "降仓天数占比"]
    print("=" * 130)
    print("最终版改进部分：基线 ERC + 下行风险指数（EWMA 下行半波动 + 滞回 + 现金腿）")
    print("=" * 130)
    print(res[cols].to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    res.to_csv(os.path.join(OUT, "下行风险指数_纯基线ERC_最终方案.csv"), index=False, encoding="utf-8-sig")


if __name__ == "__main__":
    main()
