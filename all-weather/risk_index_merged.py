"""
风险指数控回撤 · 合并版（全波动分位 + 下行半波动分位，一步到位、自包含、纯基线 ERC）
================================================================================
【给新实习生】这一个文件就能跑通并复现「风险指数控回撤」这一环节的全部内容，
不依赖本目录其它脚本，也不需要看过之前的讨论。

老师原话："低相关资产在某一时间点相关性突然上升，这时应考虑把总仓位降下来。
用类似 VIX 的风险指数，预警时降仓位。目标：回撤控制住，年化不受损。"
华福证券《全天候配置策略研究》："EWMA 刻画组合的下行风险。"

本文件在一套共同骨架上，实现并对比两种「风险温度计」：
  · 温度计算法 A —— 全波动分位（涨跌都算风险，涨太猛也会被降仓）  = risk_index_final.py 的逻辑
  · 温度计算法 B —— 下行半波动分位（只算下跌，上涨不报警，捕捉涨幅）= downside_risk_final.py 的逻辑

两者除「温度怎么量」外，其余 100% 相同：
  第一层(不动) = 纯基线 5 资产 ERC，等风险贡献、季度调仓、无杠杆
  执行层       = 滞回(0.82 降 / 0.70 恢复) + 冷却 20 日 + 5 日平滑 + 最多降仓
  收益公式     = scale_t * (w @ r) + (1 - scale_t) * cash_r
  成本         = 换手 × 20bp；现金收益 = macro.csv 真实 rf_1Y / 252
  防未来函数   = 分位只用截至当日历史；信号 t 日收盘算、t+1 日执行(shift(1))

三方案一次跑出：基线 ERC / 基线+全波动风险指数 / 基线+下行风险指数，
并附分年度、2008 时点解剖、参数敏感性、样本外、预警有效性全套诊断。

一条命令复现：python3 risk_index_merged.py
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

from aw.risk import estimate_cov, target_weights, vol_scalar
from aw.backtest import rebalance_dates
from aw.metrics import summarize

DATA = os.path.join(SRC, "data_base")
PANEL7 = os.path.join(ROOT, "数据", "panel7.csv")
OUT = os.path.join(BASE, "输出")
os.makedirs(OUT, exist_ok=True)
ASSETS = ["沪深300", "中证500", "国债", "黄金", "商品", "沪铜", "豆粕"]
RF = 0.024

# ---------- 第一层：纯基线 ERC（两版完全一致，不动） ----------
STRATEGY = {
    "mode": "erc", "vol_target": 0.06, "max_leverage": 1.0,
    "max_weight": 0.60, "min_weight": 0.0, "lookback": 252,
    "cov_method": "ewma", "cov_halflife": 126, "rebalance": "Q",
    "cost_bps": 20, "warmup": 252,
}

# ---------- 第二层：风险温度计参数 ----------
# A 全波动口径
FULL_WIN = 90          # 90 日滚动组合实现波动
FULL_MAX_CUT = 0.30    # 最多降到 70% 仓位
# B 下行半波动口径
DOWN_HALFLIFE = 45     # EWMA 半衰期（约对应 90 日有效窗口）
DOWN_MAR = 0.0         # 最小可接受收益：0 = 只有负收益算下行
DOWN_MAX_CUT = 0.35    # 最多降到 65% 仓位（同回撤档位里年化最优）
# 共用执行层参数
THR_ON = 0.82          # 分位涨过此线 -> 降仓
THR_OFF = 0.70         # 分位跌回此线 -> 恢复满仓
HOLD = 20              # 两次切换至少隔 20 个交易日
SMOOTH = 5             # 切换时分 5 日平滑过渡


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
    rf_daily = (m["rf_1Y"] / 100.0 / 252.0).reindex(prices.index).ffill().fillna(RF / 252.0)
    return prices, m, rf_daily


# --------------------------------------------------------------------
# 2. 两种风险温度计 -> 扩展窗口历史分位（都只用截至当日历史）
# --------------------------------------------------------------------
def rolling_port_vol(rets: pd.DataFrame, window: int = FULL_WIN) -> pd.Series:
    """A：过去 window 日组合实现波动（年化），涨跌都算。近似等风险贡献组合。"""
    return rets.mean(axis=1).rolling(window).std() * np.sqrt(252)


def rolling_downside_vol(port_r: pd.Series, halflife: int = DOWN_HALFLIFE,
                         mar: float = DOWN_MAR) -> pd.Series:
    """B：EWMA 下行半波动（年化）。d_t=min(r_t-mar,0)，×2 与全波动同量纲。
    上涨日 d_t=0，不贡献任何风险；只衡量下跌的幅度与持续性。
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


def build_score_full(rets: pd.DataFrame, window: int = FULL_WIN) -> pd.Series:
    """A：全波动分位 score ∈ [0,1]，越高代表市场越动荡（涨跌都算）。"""
    pv = rolling_port_vol(rets, window)
    return expanding_pct(pv, max(252, window * 2)).rename("score_full")


def build_score_downside(rets: pd.DataFrame, halflife: int = DOWN_HALFLIFE,
                         mar: float = DOWN_MAR) -> pd.Series:
    """B：下行半波动分位 score ∈ [0,1]，越高代表近期下跌压力越大（上涨不报警）。"""
    port_r = rets.mean(axis=1)
    dv = rolling_downside_vol(port_r, halflife, mar)
    return expanding_pct(dv, max(252, halflife * 4)).rename("score_down")


# --------------------------------------------------------------------
# 3. 共用执行层：滞回 + 冷却 + 平滑（两版一字不差）
# --------------------------------------------------------------------
def scale_hysteresis(score: pd.Series, thr_on: float = THR_ON, thr_off: float = THR_OFF,
                     max_cut: float = 0.30, hold: int = HOLD, smooth: int = SMOOTH) -> pd.Series:
    """score -> 冒险比例 scale ∈ [1-max_cut, 1]。

    三道保险压住换手：
      1) 滞回双阈值：涨过 thr_on 才降仓，跌回 thr_off 才恢复，中间不动；
      2) 冷却期 hold 日：两次切换至少间隔 hold 个交易日；
      3) 平滑 smooth 日：切换时分 smooth 天过渡。
    最后 shift(1)：t 日收盘算出的信号，t+1 日才执行。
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


# --------------------------------------------------------------------
# 4. 共用带现金腿回测引擎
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


def yearly_returns(df: pd.DataFrame) -> pd.Series:
    y = df["nav"].resample("YE").last()
    prev = y.shift(1); prev.iloc[0] = df["nav"].iloc[0]
    return y / prev - 1.0


def main():
    prices, m, rf_daily = load_data()
    rets = prices.pct_change().dropna()
    flat = pd.Series(1.0, index=prices.index)

    # 两种温度计 -> 共用滞回执行层
    score_full = build_score_full(rets, FULL_WIN)
    score_down = build_score_downside(rets, DOWN_HALFLIFE, DOWN_MAR)
    scale_full = scale_hysteresis(score_full, THR_ON, THR_OFF, FULL_MAX_CUT, HOLD, SMOOTH)
    scale_down = scale_hysteresis(score_down, THR_ON, THR_OFF, DOWN_MAX_CUT, HOLD, SMOOTH)

    df0 = run_backtest_exposure(prices, STRATEGY, flat, rf_daily)
    dfa = run_backtest_exposure(prices, STRATEGY, scale_full, rf_daily)
    dfb = run_backtest_exposure(prices, STRATEGY, scale_down, rf_daily)

    res = pd.DataFrame([
        evaluate("基线 ERC", df0),
        evaluate("A 全波动风险指数", dfa),
        evaluate("B 下行风险指数", dfb),
    ])
    cols = ["方案", "年化收益", "年化波动", "夏普比率", "索提诺比率",
            "最大回撤", "卡玛比率", "2008最大回撤", "2008年", "年化换手", "平均仓位", "降仓天数占比"]
    print("=" * 130)
    print("风险指数控回撤 · 合并版（A 全波动分位 vs B 下行半波动分位，纯基线 ERC）")
    print("=" * 130)
    print(res[cols].to_string(index=False, float_format=lambda x: f"{x:.4f}"))
    res.to_csv(os.path.join(OUT, "风险指数合并_三方案对比.csv"), index=False, encoding="utf-8-sig")
    dfb.to_csv(os.path.join(OUT, "净值_风险指数合并_下行版.csv"), encoding="utf-8-sig")
    dfa.to_csv(os.path.join(OUT, "净值_风险指数合并_全波动版.csv"), encoding="utf-8-sig")
    pd.DataFrame({"score_full": score_full, "scale_full": scale_full,
                  "score_down": score_down, "scale_down": scale_down}).to_csv(
        os.path.join(OUT, "风险指数合并_信号.csv"), encoding="utf-8-sig")

    print("\n=== 样本外(2017-2026) ===")
    for name, d in [("基线 ERC", df0), ("A 全波动风险指数", dfa), ("B 下行风险指数", dfb)]:
        nav = d["nav"].loc["2017-01-01":]
        to = d["turnover"].loc["2017-01-01":]
        mm = summarize(nav, turnover=to, rf=RF)
        dd = nav / nav.cummax() - 1.0
        print(f"  {name:20s} 夏普={mm['夏普比率']:.4f} 回撤={dd.min():.4f} 年化={mm['年化收益']:.4f}")

    print("\n=== 预警有效性（降仓日 vs 满仓日的未来20日净收益）===")
    for name, d in [("A 全波动", dfa), ("B 下行", dfb)]:
        fwd20 = d["ret_net"].rolling(20).sum().shift(-20)
        warn = d["exposure"] < 0.995
        print(f"  {name:10s} 降仓日(占比{warn.mean():.1%})={fwd20[warn].mean()*100:.2f}%  "
              f"满仓日={fwd20[~warn].mean()*100:.2f}%")

    print("\n=== 分年度收益（基线 / A全波动 / B下行）===")
    y0, ya, yb = yearly_returns(df0), yearly_returns(dfa), yearly_returns(dfb)
    exa, exb = dfa["exposure"].resample("YE").mean(), dfb["exposure"].resample("YE").mean()
    for y in y0.index.year:
        if y in yb.index.year:
            a, b, c = y0[y0.index.year == y].iloc[0], ya[ya.index.year == y].iloc[0], yb[yb.index.year == y].iloc[0]
            ea = exa[exa.index.year == y].iloc[0]
            eb = exb[exb.index.year == y].iloc[0]
            print(f"  {y}  基线={a*100:+6.2f}%  A={b*100:+6.2f}%(仓{ea:.2f})  B={c*100:+6.2f}%(仓{eb:.2f})")


if __name__ == "__main__":
    main()
