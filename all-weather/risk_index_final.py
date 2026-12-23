"""
风险指数控回撤 · 最终版（一步到位，自包含，纯基线 ERC）
======================================================
老师原话："低相关资产在某一时间点相关性突然上升，这时应考虑把总仓位降下来。
用类似 VIX 的风险指数，预警时降仓位。目标：回撤控制住，年化不受损。"

本文件只做「风险指数控回撤」这一项改进，直接叠加在最初的基线 ERC 之上：
不含价格分位代理、不含 ERP/BL/美林时钟、不含 SRB 执行层。

  · 第一层(不动)   = 基线 ERC：5 资产、等风险贡献、季度调仓、无杠杆
  · 第二层(新增)   = 风险指数：90 日组合实现波动率的「扩展窗口历史分位」(VIX 式)
  · 执行层         = 滞回双阈值(0.82 降 / 0.70 恢复) + 冷却 20 日 + 5 日平滑 + 最多降三成
  · 信号 t 日收盘算、t+1 日执行(shift(1))，分位只用截至当日历史，严格防未来函数

核心收益公式：
  port_r = s_t * (w @ r) + (1 - s_t) * cash_r
  今天收益 = 冒险比例 × 资产组合收益 + 现金比例 × 现金利息
  s_t 由风险指数决定，w 由 ERC 决定，cash_r 用 macro.csv 真实 rf_1Y/252。

一条命令复现：python3 risk_index_final.py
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
sys.path.insert(0, BASE)

from aw.risk import estimate_cov, target_weights, trend_haircut_weights, vol_scalar
from aw.backtest import rebalance_dates
from aw.metrics import summarize

DATA = os.path.join(SRC, "data_base")
PANEL7 = os.path.join(ROOT, "数据", "panel7.csv")
OUT = os.path.join(BASE, "输出")
os.makedirs(OUT, exist_ok=True)
ASSETS = ["沪深300", "中证500", "国债", "黄金", "商品", "沪铜", "豆粕"]
RF = 0.024

STRATEGY = {
    "mode": "erc", "vol_target": 0.06, "max_leverage": 1.0,
    "max_weight": 0.60, "min_weight": 0.0, "lookback": 252,
    "cov_method": "ewma", "cov_halflife": 126, "rebalance": "Q",
    "cost_bps": 20, "warmup": 252,
}

# 风险指数主推参数（参数敏感性扫描后的稳健中段，非尖点）
RISK_WIN = 90
THR_ON = 0.82      # 风险分位涨过此线 -> 降仓
THR_OFF = 0.70     # 风险分位跌回此线 -> 恢复满仓
MAX_CUT = 0.30     # 最多降到七成仓位
HOLD = 20          # 两次切换至少隔 20 个交易日
SMOOTH = 5         # 切换时 5 日平滑过渡


# --------------------------------------------------------------------
# 1. 数据：价格、宏观、现金日利率
# --------------------------------------------------------------------
def load_data():
    p = pd.read_csv(PANEL7, encoding="utf-8-sig")
    p["date"] = pd.to_datetime(p["date"])
    prices = p.set_index("date").sort_index()[ASSETS]
    m = pd.read_csv(os.path.join(DATA, "macro.csv"), encoding="utf-8-sig")
    m["date"] = pd.to_datetime(m["date"])
    m = m.set_index("date").sort_index()
    # 现金日收益：真实 1 年期国债收益率 / 252（百分比转小数）
    rf_daily = (m["rf_1Y"] / 100.0 / 252.0).reindex(prices.index).ffill().fillna(RF / 252.0)
    return prices, m, rf_daily


# --------------------------------------------------------------------
# 2. 风险指数：组合实现波动率 -> 扩展窗口历史分位（防未来函数）
# --------------------------------------------------------------------
def rolling_port_vol(rets: pd.DataFrame, window: int = RISK_WIN) -> pd.Series:
    """过去 window 日组合实现波动（年化），近似等风险贡献组合，只用历史。"""
    return rets.mean(axis=1).rolling(window).std() * np.sqrt(252)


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


def build_risk_index(rets: pd.DataFrame, window: int = RISK_WIN) -> pd.Series:
    """返回 0~1 的风险分位 score，越高代表市场越恐慌（VIX 式）。"""
    pv = rolling_port_vol(rets, window)
    return expanding_pct(pv, max(252, window * 2)).rename("score")


# --------------------------------------------------------------------
# 3. 执行层：滞回 + 冷却 + 平滑（降仓是状态切换，不是天天微调）
# --------------------------------------------------------------------
def scale_hysteresis(score: pd.Series, thr_on: float = THR_ON, thr_off: float = THR_OFF,
                     max_cut: float = MAX_CUT, hold: int = HOLD, smooth: int = SMOOTH) -> pd.Series:
    """score -> 冒险比例 scale ∈ [1-max_cut, 1]。

    三道保险压住换手：
      1) 滞回双阈值：涨过 thr_on 才降仓，跌回 thr_off 才恢复，中间不动；
      2) 冷却期 hold 日：两次切换至少间隔 hold 个交易日；
      3) 平滑 smooth 日：切换时分 smooth 天过渡。
    最后 shift(1)：t 日收盘算出的信号，t+1 日才执行。
    """
    n = len(score)
    level = np.zeros(n)          # 0=满仓, 0.5=半降, 1=全降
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


# --------------------------------------------------------------------
# 4. 带现金腿的回测引擎（风险资产总仓位 = scale_t，其余拿现金）
# --------------------------------------------------------------------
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
    trend_enable = bool(strategy.get("trend_enable", False))
    trend_lookback = int(strategy.get("trend_lookback", 120))
    trend_haircut = float(strategy.get("trend_haircut", 0.5))
    trend_equity = list(strategy.get("trend_equity", ["沪深300", "中证500"]))

    sched = set(rebalance_dates(rets.index, strategy.get("rebalance", "Q")))
    assets = list(prices.columns)
    scale_s = scale.reindex(rets.index).ffill().fillna(1.0)

    w = None
    s_prev = 1.0
    records = []

    for t, date in enumerate(rets.index):
        r = rets.iloc[t].to_numpy(dtype=float)
        cash_r = float(rf_daily.reindex([date]).iloc[0]) if date in rf_daily.index else RF / 252.0
        s_t = float(scale_s.iloc[t])

        if w is None:
            if t >= lookback // 2:
                hist = rets.iloc[max(0, t - lookback):t]
                w = target_weights(hist, mode, min_w, max_w, cov_method, halflife, None).to_numpy()
                if vol_target:
                    cov_df = estimate_cov(hist, cov_method, halflife)
                    w = w * vol_scalar(pd.Series(w, index=assets), cov_df, float(vol_target), max_lev)
            else:
                w = np.full(len(assets), 1.0 / len(assets))

        # 当日收益：风险资产仓位 s_t + 现金仓位 (1 - s_t)
        port_r = s_t * float(w @ r) + (1.0 - s_t) * cash_r
        w_drift = w * (1.0 + r)
        if w_drift.sum() > 0:
            w_drift = w_drift / w_drift.sum()

        need_rebal = date in sched and t >= lookback
        if need_rebal:
            hist = rets.iloc[max(0, t - lookback + 1): t + 1]
            new_w = target_weights(hist, mode, min_w, max_w, cov_method, halflife, None).to_numpy()
            if trend_enable:
                ws = trend_haircut_weights(pd.Series(new_w, index=assets), prices, date,
                                           trend_lookback, trend_equity, trend_haircut)
                new_w = ws.to_numpy()
            if vol_target:
                cov_df = estimate_cov(hist, cov_method, halflife)
                new_w = new_w * vol_scalar(pd.Series(new_w, index=assets), cov_df, float(vol_target), max_lev)
            w = new_w
        else:
            w = w_drift

        # 换手 = 昨日实际持仓 -> 今日调仓后实际持仓（降仓/恢复的买卖也计入成本）
        turnover = float(np.abs(s_t * w - s_prev * w_drift).sum())
        cost_today = turnover * cost
        s_prev = s_t

        records.append({
            "date": date, "ret_gross": port_r, "turnover": turnover,
            "cost": cost_today, "exposure": s_t, "cash": 1.0 - s_t,
            **{a: float(s_t * w[i]) for i, a in enumerate(assets)},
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
    flat = pd.Series(1.0, index=prices.index)

    # 风险指数 -> 滞回执行层 -> 冒险比例 scale
    score = build_risk_index(rets, window=RISK_WIN)
    scale = scale_hysteresis(score, THR_ON, THR_OFF, MAX_CUT, HOLD, SMOOTH)

    df0 = run_backtest_exposure(prices, STRATEGY, flat, rf_daily)
    df1 = run_backtest_exposure(prices, STRATEGY, scale, rf_daily)

    res = pd.DataFrame([evaluate("基线 ERC", df0), evaluate("基线 ERC + 风险指数", df1)])
    cols = ["方案", "年化收益", "年化波动", "夏普比率", "索提诺比率",
            "最大回撤", "卡玛比率", "2008最大回撤", "2008年", "年化换手", "平均仓位", "降仓天数占比"]
    print("=" * 130)
    print("风险指数控回撤 · 纯基线 ERC 上的最终方案（rf=2.4%，成本20bp，无代理/无SRB）")
    print("=" * 130)
    print(res[cols].to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    res.to_csv(os.path.join(OUT, "风险指数_纯基线ERC_最终方案.csv"), index=False, encoding="utf-8-sig")
    df1.to_csv(os.path.join(OUT, "净值_风险指数_纯基线ERC_最终方案.csv"), encoding="utf-8-sig")
    pd.DataFrame({"score": score, "scale": scale}).to_csv(
        os.path.join(OUT, "风险指数_纯基线ERC_信号.csv"), encoding="utf-8-sig")

    print("\n=== 样本外(2017-2026) ===")
    for name, d in [("基线 ERC", df0), ("基线 ERC + 风险指数", df1)]:
        nav = d["nav"].loc["2017-01-01":]
        to = d["turnover"].loc["2017-01-01":]
        mm = summarize(nav, turnover=to, rf=RF)
        dd = nav / nav.cummax() - 1.0
        print(f"  {name:22s} 夏普={mm['夏普比率']:.4f} 回撤={dd.min():.4f} 年化={mm['年化收益']:.4f}")

    fwd20 = df1["ret_net"].rolling(20).sum().shift(-20)
    warn = df1["exposure"] < 0.995
    print("\n=== 预警有效性（降仓日 vs 满仓日的未来20日净收益）===")
    print(f"  降仓日(占比{warn.mean():.1%})={fwd20[warn].mean()*100:.2f}%  满仓日={fwd20[~warn].mean()*100:.2f}%")


if __name__ == "__main__":
    main()
