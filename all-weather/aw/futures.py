# -*- coding: utf-8 -*-
"""P3 期货替代与滚贴水（探索模块，未接入正式回测流程）。

定位：正式回测全部基于现货/全收益指数口径，未计入期货替代跟踪误差、贴水展期收益与移仓成本。
本模块维护资产->期货品种映射表，提供基差率、年化基差、展期收益纯函数与跟踪差对照框架。
口径限制：主力连续无法算规范展期收益；全收益与价格口径差额混有分红票息，不可越界解读为贴水增强。
"""
from __future__ import annotations
import numpy as np
import pandas as pd

FUTURES_MAP: list[dict] = [
    {"asset": "沪深300", "futures": "IF0", "product": "沪深300股指期货", "exchange": "中金所 CFFEX", "list_date": "2010-04-16", "spot": "沪深300", "spot_kind": "total_return", "note": "价格口径不含分红，比对时需扣除分红影响"},
    {"asset": "中证500", "futures": "IC0", "product": "中证500股指期货", "exchange": "中金所 CFFEX", "list_date": "2015-04-16", "spot": "中证500", "spot_kind": "total_return", "note": "2015 年上市，样本短；价格口径不含分红"},
    {"asset": "国债", "futures": "T0", "product": "10年期国债期货", "exchange": "中金所 CFFEX", "list_date": "2013-09-06", "spot": "国债", "spot_kind": "total_return", "note": "本地为中债财富指数（含票息），期货为价格口径"},
    {"asset": "黄金", "futures": "AU0", "product": "沪金期货", "exchange": "上期所 SHFE", "list_date": "2008-01-09", "spot": "黄金", "spot_kind": "price", "note": "现货 AU9999 与期货口径接近，分红票息影响可忽略"},
    {"asset": "沪铜", "futures": "CU0", "product": "沪铜期货", "exchange": "上期所 SHFE", "list_date": "1992-05-28", "spot": "沪铜", "spot_kind": "price", "note": "本地现货序列即沪铜期货指数，口径接近"},
    {"asset": "豆粕", "futures": "M0", "product": "豆粕期货", "exchange": "大商所 DCE", "list_date": "2000-07-17", "spot": "豆粕", "spot_kind": "price", "note": "农产品期货，展期结构受季节性供需影响"},
    {"asset": "商品", "futures": None, "product": "南华商品指数（无单一对应期货）", "exchange": "—", "list_date": "—", "spot": "商品", "spot_kind": "price", "note": "需用一篮子商品期货替代，无法用单一连续合约表示"},
]


def mapping_by_asset(asset: str) -> dict | None:
    for row in FUTURES_MAP:
        if row["asset"] == asset:
            return row
    return None


def basis_rate(fut: pd.Series, spot: pd.Series) -> pd.Series:
    """基差率 = (现货 - 期货) / 期货。正为贴水(backwardation)，负为升水(contango)。"""
    fut, spot = fut.align(spot, join="inner")
    return (spot - fut) / fut


def annualized_basis(basis: pd.Series, days_per_year: int = 252) -> pd.Series:
    """日度基差率折算年化基差（简化线性年化，未复利）。"""
    return basis * days_per_year


def roll_return(near: pd.Series, far: pd.Series, n_days: int) -> float:
    """单段展期收益（近月-次远月年化）；near/far 为相邻到期合约同一时点价格。"""
    near, far = near.align(far, join="inner")
    if len(near) == 0 or far.iloc[0] <= 0:
        return np.nan
    return (near.iloc[0] / far.iloc[0] - 1.0) * (365.0 / max(n_days, 1))


def tracking_diff(spot: pd.Series, futures: pd.Series) -> dict:
    """期货替代现货跟踪差对照：年化收益、波动、日收益相关、跟踪误差、年化收益差。
    差额中若现货为全收益口径，会混入分红/票息，不能直接解读为贴水增强。"""
    spot = spot.rename("spot").to_frame()
    futures = futures.rename("fut").to_frame()
    df = spot.join(futures, how="inner").dropna()
    if len(df) < 60:
        return {"sample": len(df), "note": "对齐样本不足 60 个交易日"}
    r = df.pct_change().dropna()
    spot_ann = r["spot"].mean() * 252
    fut_ann = r["fut"].mean() * 252
    spot_vol = r["spot"].std() * np.sqrt(252)
    fut_vol = r["fut"].std() * np.sqrt(252)
    corr = r["spot"].corr(r["fut"])
    excess = r["fut"] - r["spot"]
    tracking_err = excess.std() * np.sqrt(252)
    return {
        "sample": len(df),
        "start": df.index.min().strftime("%Y-%m-%d"),
        "end": df.index.max().strftime("%Y-%m-%d"),
        "spot_annual": round(spot_ann, 4),
        "fut_annual": round(fut_ann, 4),
        "annual_diff": round(fut_ann - spot_ann, 4),
        "spot_vol": round(spot_vol, 4),
        "fut_vol": round(fut_vol, 4),
        "ret_corr": round(corr, 4),
        "tracking_err": round(tracking_err, 4),
    }
