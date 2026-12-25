"""
宏观三层 tilt 全叠加 · 独立模块（数据最好的宏观版本）
====================================================================
把「三维金字塔」宏观三层单独抽出来，做成一份干净、自包含、可直接运行的脚本。
采用实测中宏观回测夏普最高的一版：三层 tilt 全叠加（战略 + 战术 + 扰动，
只调资产内部风险预算、不降总仓）。

三层信号（均滞后生效、末尾防未来函数，成本 20bp 双边）：
  战略层：BIS 中国金融周期（信贷/GDP 缺口 + 房价，递归 HP 滤波）→ 高位避险 tilt
  战术层：RECI × FCI 八状态（macro.csv）→ 按状态查表 tilt
  扰动层：GPR 地缘风险（gpr_monthly.csv，90% 分位）→ 避险 tilt

核心产出 build_macro_tilt() 是一个日频风险预算矩阵（index=日期, columns=七资产），
可直接乘到任何防御底座的 ERC 权重上；本文件独立运行时给出「纯宏观（无刹车）」
主结果，并附叠加全波动/下行刹车的对照，方便看宏观在完整组合里的位置。

一条命令复现：python3 macro_tilt_only.py
"""
from __future__ import annotations
import os
import sys
import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
SRC = os.path.join(ROOT, "03_源代码")
DATA = os.path.join(ROOT, "数据")
OUT = os.path.join(BASE, "输出")
sys.path.insert(0, SRC)
sys.path.insert(0, BASE)

import downside_risk_final as m
import risk_index_merged as mg
from aw.risk import target_weights, estimate_cov, vol_scalar
from aw.backtest import rebalance_dates

ASSETS = m.ASSETS
STRATEGY = m.STRATEGY
RF = m.RF
role = {"沪深300": "股票", "中证500": "股票", "国债": "债券", "黄金": "黄金",
        "商品": "商品", "沪铜": "商品", "豆粕": "商品"}


# ============================ 战略层：BIS 金融周期 ============================
STRAT_SAFE = {"股票": 0.75, "债券": 1.25, "商品": 0.90, "黄金": 1.25}


def _recursive_hp_gap(y, lamb=400000.0, min_obs=24):
    s = y.dropna(); out = {}
    for t in range(min_obs, len(s)):
        arr = s.iloc[:t + 1].to_numpy(dtype=float); n = len(arr)
        I = np.eye(n); D = np.diff(I, 2, axis=0)
        trend = np.linalg.solve(I + lamb * (D.T @ D), arr)
        out[s.index[t]] = float(arr[-1] - trend[-1])
    return pd.Series(out)


def _zq(s, win=36):
    return (s - s.rolling(win, min_periods=12).mean()) / s.rolling(win, min_periods=12).std()


def build_strategy_tilt(rets, mc, strength=1.0):
    """战略层 tilt：金融周期高位 → 保守资产加预算、权益减预算（不降总仓）。"""
    cg = pd.read_csv(os.path.join(DATA, "bis_china_credit_gap.csv"), encoding="utf-8-sig")
    cg["date"] = pd.to_datetime(cg["date"]); cg = cg.set_index("date").sort_index()
    hp = pd.read_csv(os.path.join(DATA, "bis_china_house_price.csv"), encoding="utf-8-sig")
    hp["date"] = pd.to_datetime(hp["date"]); hp = hp.set_index("date").sort_index()
    fc = pd.concat([_zq(_recursive_hp_gap(cg["credit_gdp_ratio"])), _zq(hp["hp_N_7"])],
                   axis=1).mean(axis=1).rename("fc").dropna().shift(1)
    fc_high = (fc > fc.rolling(24, min_periods=12).quantile(0.75)).astype(float)
    high_d = fc_high.reindex(rets.index, method="ffill").fillna(0.0)
    raw = pd.DataFrame({a: 1.0 + strength * (STRAT_SAFE[role[a]] - 1.0) * high_d
                        for a in ASSETS}, index=rets.index)
    return raw.div(raw.sum(axis=1), axis=0), int(fc_high.sum())


# ============================ 战术层：RECI × FCI 八状态 ============================
PYRAMID_TILT = {
    "实体上行_宽松强化": {"股票": 1.40, "债券": 0.70, "商品": 1.25, "黄金": 0.90},
    "实体上行_宽松收敛": {"股票": 1.20, "债券": 0.85, "商品": 1.15, "黄金": 0.95},
    "实体上行_紧缩收敛": {"股票": 1.05, "债券": 0.95, "商品": 1.10, "黄金": 1.05},
    "实体上行_紧缩强化": {"股票": 0.85, "债券": 1.10, "商品": 0.95, "黄金": 1.15},
    "实体下行_宽松强化": {"股票": 1.15, "债券": 1.05, "商品": 0.90, "黄金": 1.10},
    "实体下行_宽松收敛": {"股票": 0.90, "债券": 1.25, "商品": 0.85, "黄金": 1.10},
    "实体下行_紧缩收敛": {"股票": 0.80, "债券": 1.35, "商品": 0.80, "黄金": 1.15},
    "实体下行_紧缩强化": {"股票": 0.65, "债券": 1.45, "商品": 0.75, "黄金": 1.30},
}


def _hp_cycle(y, lamb=14400.0):
    y = y.dropna().to_numpy(dtype=float); n = len(y)
    if n < 8:
        return pd.Series([], dtype=float)
    I = np.eye(n); D = np.diff(I, 2, axis=0)
    trend = np.linalg.solve(I + lamb * (D.T @ D), y)
    return pd.Series(y - trend)


def _recursive_slope(y, lamb=14400.0):
    s = y.dropna(); out = {}; start = max(8, len(s) // 3)
    for t in range(start, len(s)):
        cyc = _hp_cycle(s.iloc[:t + 1], lamb)
        if len(cyc) >= 2:
            out[s.index[t]] = float(cyc.iloc[-1] - cyc.iloc[-2])
    return pd.Series(out)


def _z36(s):
    return (s - s.rolling(36, min_periods=18).mean()) / s.rolling(36, min_periods=18).std()


def build_tactical_tilt(rets, mc):
    """战术层 tilt：RECI(实体冷热) × FCI(金融条件水平与斜率) 八状态查表。"""
    mac = mc.copy()
    if "date" in mac.columns:
        mac["date"] = pd.to_datetime(mac["date"]); mac = mac.set_index("date")
    mac.index = pd.to_datetime(mac.index)
    mm = mac.sort_index().resample("ME").last()
    reci = pd.DataFrame({"indus": _z36(mm["indus"]), "PMI": _z36(mm["PMI"]),
                         "CPI": _z36(mm["CPI"]), "PPI": _z36(mm["PPI"])}).mean(axis=1)
    reci_slope = _recursive_slope(reci)
    fci = pd.DataFrame({"y10": -_z36(mm["y10"]), "credit_spread": -_z36(mm["credit_spread"]),
                        "M2": _z36(mm["M2"]), "spread": _z36(mm["spread"])}).mean(axis=1)
    fci_slope = fci - fci.shift(3)
    st = pd.DataFrame(index=mm.index)
    st["reci_up"] = reci_slope > 0
    st["fci_loose"] = fci > 0
    st["fci_strengthen"] = fci_slope > 0
    st["fci_state"] = np.where(st["fci_loose"],
                        np.where(st["fci_strengthen"], "宽松强化", "宽松收敛"),
                        np.where(st["fci_strengthen"], "紧缩强化", "紧缩收敛"))
    st["state8"] = np.where(st["reci_up"], "实体上行_", "实体下行_") + st["fci_state"]
    st = st.shift(1).dropna(subset=["reci_up", "fci_state"])
    rows = {}
    for dt, r in st.iterrows():
        t = PYRAMID_TILT.get(r["state8"], {})
        raw = np.maximum([1.0 + 0.5 * (t.get(role[a], 1.0) - 1.0) for a in ASSETS], 1e-6)
        rows[dt] = pd.Series(raw / raw.sum(), index=ASSETS)
    tact = pd.DataFrame(rows).T
    tact.index = pd.to_datetime(tact.index)
    return tact.reindex(rets.index, method="ffill"), len(st)


# ============================ 扰动层：GPR ============================
GPR_SAFE = {"股票": 0.80, "债券": 1.20, "商品": 0.85, "黄金": 1.35}


def build_disturbance_tilt(rets):
    """扰动层 tilt：GPR 破历史 90% 分位 → 避险 tilt（不降总仓）。"""
    gpr = pd.read_csv(os.path.join(DATA, "gpr_monthly.csv"), encoding="utf-8-sig")
    gpr["month"] = pd.to_datetime(gpr["month"]); gpr = gpr.set_index("month").sort_index()
    arr = gpr["GPR"].dropna().to_numpy(dtype=float)
    pct = np.full(len(arr), np.nan)
    for t in range(36, len(arr)):
        pct[t] = (arr[:t + 1] <= arr[t]).mean()
    gpr_pct = pd.Series(pct, index=gpr["GPR"].dropna().index)
    high = (gpr_pct >= 0.90).astype(float); high[high.isna()] = np.nan
    high = high.shift(1).dropna()
    high_d = high.reindex(rets.index, method="ffill").fillna(0.0)
    bud = pd.DataFrame({a: 1.0 + (GPR_SAFE[role[a]] - 1.0) * high_d
                        for a in ASSETS}, index=rets.index)
    return bud.div(bud.sum(axis=1), axis=0), int(high.sum())


# ============================ 三层 tilt 全叠加 ============================
def combine_budgets(*buds):
    """多层 tilt 相乘后归一化；全部只调内部比例、不降总仓。"""
    out = pd.DataFrame(1.0, index=buds[0].index, columns=ASSETS)
    for b in buds:
        if b is not None:
            out = out * b.reindex(out.index, method="ffill").fillna(1.0)
    return out.div(out.sum(axis=1), axis=0)


def build_macro_tilt(prices, mc):
    """宏观部分的唯一产出：三层 tilt 全叠加的日频风险预算矩阵。"""
    rets = prices.pct_change().replace([np.inf, -np.inf], np.nan).dropna()
    strat, n_strat = build_strategy_tilt(rets, mc)
    tact, n_tact = build_tactical_tilt(rets, mc)
    dist, n_dist = build_disturbance_tilt(rets)
    tilt = combine_budgets(strat, tact, dist)
    return tilt, {"战略层高位季": n_strat, "战术层月": n_tact, "扰动层高风险月": n_dist}


# ============================ 统一回测引擎 ============================
def run_backtest(prices, rf_daily, scale=None, budgets=None):
    rets = prices.pct_change().replace([np.inf, -np.inf], np.nan).dropna()
    lookback = int(STRATEGY.get("lookback", 252))
    cost = float(STRATEGY.get("cost_bps", 20)) / 1e4
    max_w = float(STRATEGY.get("max_weight", 0.60))
    cov_method = STRATEGY.get("cov_method", "ewma")
    halflife = int(STRATEGY.get("cov_halflife", 126))
    sched = set(rebalance_dates(rets.index, STRATEGY.get("rebalance", "Q")))
    scale_s = (pd.Series(1.0, index=rets.index) if scale is None
               else scale.reindex(rets.index).ffill().fillna(1.0))

    def bud_at(date):
        if budgets is None:
            return None
        idx = budgets.index[budgets.index <= date]
        if len(idx) == 0:
            return None
        row = budgets.loc[idx[-1]].reindex(ASSETS)
        return None if row.isna().all() else row.to_numpy()

    vol_target = STRATEGY.get("vol_target")
    max_lev = float(STRATEGY.get("max_leverage", 1.0) or 1.0)
    w = None; s_prev = 1.0; rec = []
    for t, date in enumerate(rets.index):
        r = rets.iloc[t].to_numpy(dtype=float)
        cash_r = float(rf_daily.reindex([date]).iloc[0]) if date in rf_daily.index else RF / 252.0
        s_t = float(scale_s.iloc[t])
        if w is None:
            if t >= lookback // 2:
                hist = rets.iloc[max(0, t - lookback):t]
                w = target_weights(hist, "erc", 0.0, max_w, cov_method, halflife, bud_at(date)).to_numpy()
                if vol_target:
                    cov_df = estimate_cov(hist, cov_method, halflife)
                    w = w * vol_scalar(pd.Series(w, index=ASSETS), cov_df, float(vol_target), max_lev)
            else:
                w = np.full(len(ASSETS), 1.0 / len(ASSETS))
        port_r = s_t * float(w @ r) + (1.0 - s_t) * cash_r
        w_drift = w * (1.0 + r)
        if w_drift.sum() > 0:
            w_drift = w_drift / w_drift.sum()
        if date in sched and t >= lookback:
            hist = rets.iloc[max(0, t - lookback + 1): t + 1]
            w = target_weights(hist, "erc", 0.0, max_w, cov_method, halflife, bud_at(date)).to_numpy()
            if vol_target:
                cov_df = estimate_cov(hist, cov_method, halflife)
                w = w * vol_scalar(pd.Series(w, index=ASSETS), cov_df, float(vol_target), max_lev)
        else:
            w = w_drift
        turnover = float(np.abs(s_t * w - s_prev * w_drift).sum())
        s_prev = s_t
        rec.append({"date": date, "ret_gross": port_r, "turnover": turnover,
                    "cost": turnover * cost, "exposure": s_t})
    df = pd.DataFrame(rec).set_index("date")
    df["ret_net"] = (1 + df["ret_gross"]) * (1 - df["cost"]) - 1
    warm = int(STRATEGY.get("warmup", 252))
    if warm > 0 and len(df) > warm + 60:
        df = df.iloc[warm:].copy()
    df["nav"] = (1 + df["ret_net"]).cumprod()
    return df


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    prices, mc, rf_daily = m.load_data()
    rets = prices.pct_change().replace([np.inf, -np.inf], np.nan).dropna()
    macro_tilt, cover = build_macro_tilt(prices, mc)

    # 防御底座（仅作对照，宏观本身不降总仓）
    scaleB = mg.scale_hysteresis(
        mg.build_score_downside(rets, mg.DOWN_HALFLIFE, mg.DOWN_MAR),
        mg.THR_ON, mg.THR_OFF, mg.DOWN_MAX_CUT, mg.HOLD, mg.SMOOTH)
    scaleA = mg.scale_hysteresis(
        mg.build_score_full(rets, mg.FULL_WIN),
        mg.THR_ON, mg.THR_OFF, mg.FULL_MAX_CUT, mg.HOLD, mg.SMOOTH)

    plans = [
        ("基线 7 资产 ERC（无宏观、无刹车）", None, None),
        ("【宏观·三层 tilt 全叠加】纯宏观（无刹车）", None, macro_tilt),
        ("　└ 叠加全波动刹车 A（完整组合参考）", scaleA, macro_tilt),
        ("　└ 叠加下行刹车 B（完整组合参考）", scaleB, macro_tilt),
    ]
    res = []
    print("=" * 100)
    print("宏观三层 tilt 全叠加 · 独立模块回测（七资产 ERC，成本 20bp，rf=2.41%）")
    print("=" * 100)
    for name, sc, bud in plans:
        df = run_backtest(prices, rf_daily, sc, bud)
        mm = m.evaluate(name, df)
        mm["方案"] = name
        res.append(mm)
        print(f"  {name:40s} 年化{mm['年化收益']*100:5.2f}% 夏普{mm['夏普比率']:.4f} "
              f"索提诺{mm['索提诺比率']:.4f} 卡玛{mm['卡玛比率']:.3f} 回撤{mm['最大回撤']*100:6.2f}% "
              f"2008年{mm['2008年']*100:6.2f}% 换手{mm['年化换手']:.4f} 仓位{mm['平均仓位']*100:5.1f}%")
    cols = [c for c in ["方案", "年化收益", "年化波动", "夏普比率", "索提诺比率", "卡玛比率",
                        "最大回撤", "2008最大回撤", "2008年", "年化换手", "平均仓位", "降仓天数占比"]
            if c in res[0].keys()]
    pd.DataFrame(res)[cols].to_csv(os.path.join(OUT, "宏观三层_tilt全叠加_独立回测.csv"),
                                   index=False, encoding="utf-8-sig")
    macro_tilt.to_csv(os.path.join(OUT, "宏观三层_tilt全叠加_预算矩阵.csv"), encoding="utf-8-sig")
    print("\n信号覆盖：", cover)
    print("输出：输出/宏观三层_tilt全叠加_独立回测.csv、宏观三层_tilt全叠加_预算矩阵.csv")
