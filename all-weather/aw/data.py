"""数据层：支持本地 CSV、akshare 在线抓取、以及离线模拟数据三种来源。

设计原则：任何一路数据出问题，程序都不应该直接崩掉，而是退回缓存或模拟数据，
保证回测框架永远能跑通。正式汇报时把 data_source 改成 csv，指向公司导出的数据即可。
"""

from __future__ import annotations

import os
from typing import Iterable

import numpy as np
import pandas as pd


# ----------------------------------------------------------------------------
# 通用工具
# ----------------------------------------------------------------------------

def _pick_col(df: pd.DataFrame, candidates: Iterable[str]) -> str | None:
    for c in candidates:
        if c in df.columns:
            return c
    # 退一步：按包含关系找
    for c in df.columns:
        for cand in candidates:
            if cand in str(c):
                return c
    return None


def _normalize(df: pd.DataFrame) -> pd.DataFrame:
    """把任意来源的行情表整理成 date / close 两列。"""
    date_col = _pick_col(df, ["日期", "date", "Date", "时间", "trade_date"])
    close_col = _pick_col(df, ["收盘", "close", "Close", "收盘价", "最新价", "点位"])
    if date_col is None or close_col is None:
        raise ValueError(f"无法识别日期或收盘列，现有列：{list(df.columns)}")
    out = df[[date_col, close_col]].copy()
    out.columns = ["date", "close"]
    out["date"] = pd.to_datetime(out["date"])
    out["close"] = pd.to_numeric(out["close"], errors="coerce")
    out = out.dropna().sort_values("date").drop_duplicates("date")
    return out.set_index("date")["close"]


# ----------------------------------------------------------------------------
# 1) 本地 CSV
# ----------------------------------------------------------------------------

def load_from_csv(csv_dir: str, assets: list[dict], panel_file: str | None = None) -> pd.DataFrame:
    """读取本地数据。

    支持两种排布：
    - 面板式：csv_dir/<panel_file 或 panel.csv>，第一列日期，其余每个资产一列（列名=资产名称）
    - 单文件式：csv_dir/<code>.csv 或 csv_dir/<name>.csv，含日期与收盘价两列
    """
    panel_path = os.path.join(csv_dir, panel_file or "panel.csv")
    if os.path.exists(panel_path):
        raw = pd.read_csv(panel_path)
        date_col = raw.columns[0]
        raw[date_col] = pd.to_datetime(raw[date_col])
        panel = raw.set_index(date_col).apply(pd.to_numeric, errors="coerce")
        missing = [a["name"] for a in assets if a["name"] not in panel.columns]
        if missing:
            raise ValueError(f"panel.csv 缺少这些资产列：{missing}")
        return panel[[a["name"] for a in assets]].sort_index()

    series = {}
    for a in assets:
        path = None
        for key in (a["code"], a["name"]):
            for suffix in (".csv", ".xlsx", ".xls"):
                p = os.path.join(csv_dir, f"{key}{suffix}")
                if os.path.exists(p):
                    path = p
                    break
            if path:
                break
        if path is None:
            raise FileNotFoundError(f"找不到 {a['name']}（{a['code']}）的数据文件，目录：{csv_dir}")
        if path.lower().endswith((".xlsx", ".xls")):
            raw = pd.read_excel(path)
        else:
            raw = pd.read_csv(path)
        series[a["name"]] = _normalize(raw)
    return pd.DataFrame(series).sort_index()


# ----------------------------------------------------------------------------
# 2) akshare 在线抓取
# ----------------------------------------------------------------------------

def _fetch_etf(code: str, start: str, end: str) -> pd.Series:
    import akshare as ak

    df = ak.fund_etf_hist_em(
        symbol=code,
        period="daily",
        start_date=start.replace("-", ""),
        end_date=end.replace("-", ""),
        adjust="hfq",  # 后复权，等价于把分红再投资，避免分红漏算导致收益被低估
    )
    return _normalize(df)


def _fetch_nh_index(code: str) -> pd.Series:
    import akshare as ak

    df = ak.futures_return_index_nh(symbol=code)
    return _normalize(df)


def _fetch_fut_sina(code: str, start: str, end: str) -> pd.Series:
    """期货主力连续合约（新浪源）。注意：主力连续存在换月跳空，只能当代理用。"""
    import akshare as ak

    df = ak.futures_main_sina(symbol=code, start_date=start.replace("-", ""), end_date=end.replace("-", ""))
    return _normalize(df)


def load_from_cache(cache_dir: str, assets: list[dict]) -> pd.DataFrame:
    """只读本地缓存（抓取过后离线复用，避免反复请求被限流）。"""
    series = {}
    for a in assets:
        path = os.path.join(cache_dir, f"{a['code']}.csv")
        if not os.path.exists(path):
            raise FileNotFoundError(f"缓存里没有 {a['name']}（{a['code']}）")
        series[a["name"]] = _normalize(pd.read_csv(path))
    return pd.DataFrame(series).sort_index()


def download_akshare(assets: list[dict], start: str, end: str, cache_dir: str) -> pd.DataFrame:
    """逐资产抓取，成功的写入缓存，失败的尝试读缓存。"""
    os.makedirs(cache_dir, exist_ok=True)
    series = {}
    for a in assets:
        cache = os.path.join(cache_dir, f"{a['code']}.csv")
        try:
            if a["kind"] == "etf":
                s = _fetch_etf(a["code"], start, end)
            elif a["kind"] == "nh_index":
                s = _fetch_nh_index(a["code"])
            elif a["kind"] == "fut_sina":
                s = _fetch_fut_sina(a["code"], start, end)
            else:
                raise ValueError(f"未知资产类型：{a['kind']}")
            s.to_frame("close").to_csv(cache, encoding="utf-8-sig")
            print(f"  [ok]   {a['name']} {a['code']}  {s.index.min():%Y-%m-%d} ~ {s.index.max():%Y-%m-%d}  {len(s)} 条")
            series[a["name"]] = s
        except Exception as exc:  # noqa: BLE001
            if os.path.exists(cache):
                s = _normalize(pd.read_csv(cache))
                print(f"  [cache] {a['name']} {a['code']} 抓取失败，改用缓存：{exc}")
                series[a["name"]] = s
            else:
                print(f"  [fail] {a['name']} {a['code']} 抓取失败且无缓存：{exc}")
    if not series:
        raise RuntimeError("akshare 全部抓取失败，且无本地缓存")
    return pd.DataFrame(series).sort_index()


# ----------------------------------------------------------------------------
# 3) 离线模拟数据（仅用于跑通程序与自测，不可用于任何汇报）
# ----------------------------------------------------------------------------

def make_demo_data(start: str = "2013-08-01", end: str = "2026-12-01", seed: int = 20261201) -> pd.DataFrame:
    """构造一段带宏观情景切换的模拟行情。

    用"增长因子 + 通胀因子"驱动：股票吃增长，债券吃增长下行与通胀上行，
    商品吃通胀，黄金部分跟通胀。刻意放入 2022 年式的股债同跌区间，
    用来检验策略在滞胀环境下的表现。收益率量级已按国内资产的实际波动做过校准。
    """
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(start=start, end=end)
    n = len(idx)

    # 宏观状态：0=增长强, 1=增长弱(衰退), 2=通胀高(过热)
    state = np.zeros(n, dtype=int)
    prob = np.array([[0.90, 0.08, 0.02], [0.15, 0.80, 0.05], [0.05, 0.10, 0.85]])
    for t in range(1, n):
        state[t] = rng.choice(3, p=prob[state[t - 1]])

    growth_dir = np.where(state == 0, 1.0, np.where(state == 1, -1.0, 0.0))
    infl_dir = np.where(state == 2, 1.0, np.where(state == 1, -0.6, 0.0))

    # 2022 型滞胀：增长掉、通胀冲
    stress = (idx >= "2022-01-01") & (idx <= "2022-06-30")
    growth_dir[stress] = -0.5
    infl_dir[stress] = 0.9

    f_g = growth_dir + rng.normal(0, 0.35, n)
    f_i = infl_dir + rng.normal(0, 0.35, n)
    # 去均值：让因子只承担"相对好坏"，不贡献长期漂移，避免模拟数据出现不切实际的高收益
    f_g = f_g - f_g.mean()
    f_i = f_i - f_i.mean()

    def clip(x: np.ndarray) -> np.ndarray:
        return np.clip(x, -0.25, 0.25)

    rets = {
        "沪深300": clip(0.00030 + 0.0040 * f_g + rng.normal(0, 0.0100, n)),
        "中证500": clip(0.00033 + 0.0055 * f_g + rng.normal(0, 0.0120, n)),
        "国债":    clip(0.00010 - 0.0018 * f_g - 0.0025 * f_i + rng.normal(0, 0.0018, n)),
        "黄金":    clip(0.00012 + 0.0040 * f_i + rng.normal(0, 0.0080, n)),
        "商品":    clip(0.00015 + 0.0070 * f_i + rng.normal(0, 0.0100, n)),
    }
    prices = {k: 100 * np.exp(np.cumsum(v)) for k, v in rets.items()}
    return pd.DataFrame(prices, index=idx).round(4)


# ----------------------------------------------------------------------------
# 4) 统一入口
# ----------------------------------------------------------------------------

def load_prices(cfg: dict) -> pd.DataFrame:
    mode = cfg.get("data_source", "auto")
    assets = cfg["assets"]
    start, end = cfg["start_date"], cfg["end_date"]
    csv_dir = cfg.get("csv_dir", "data")
    cache_dir = cfg.get("cache_dir", "data/cache")

    panel = None
    if mode == "cache":
        panel = load_from_cache(cache_dir, assets)
        print(f"[data] 本地缓存载入成功：{panel.shape[0]} 行")

    if panel is None and mode in ("csv", "auto") and os.path.isdir(csv_dir):
        try:
            panel = load_from_csv(csv_dir, assets, panel_file=cfg.get("panel_file"))
            print(f"[data] 本地 CSV 载入成功：{panel.shape[0]} 行")
        except Exception as exc:  # noqa: BLE001
            if mode == "csv":
                raise
            print(f"[data] 本地 CSV 不可用：{exc}")

    if panel is None and mode in ("akshare", "auto"):
        print("[data] 尝试 akshare 在线抓取……")
        try:
            panel = download_akshare(assets, start, end, cache_dir)
        except Exception as exc:  # noqa: BLE001
            if mode == "akshare":
                raise
            print(f"[data] akshare 不可用：{exc}")

    if panel is None:
        print("[data] 使用离线模拟数据（仅用于跑通流程，结论不可采信）")
        panel = make_demo_data(start, end)

    panel = panel.loc[str(start):str(end)].dropna(how="all").ffill()
    # 只保留所有资产都已上市之后的区间，避免早期缺失值被前向填充
    panel = panel.dropna(how="any")
    if len(panel) < 252:
        raise RuntimeError(f"有效样本不足一年（{len(panel)} 个交易日），请检查数据")
    print(f"[data] 回测区间 {panel.index.min():%Y-%m-%d} ~ {panel.index.max():%Y-%m-%d}，{len(panel)} 个交易日")
    return panel
