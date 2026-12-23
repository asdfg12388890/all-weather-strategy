"""绩效指标。"""

from __future__ import annotations

import numpy as np
import pandas as pd

TRADING_DAYS = 252


def drawdown(nav: pd.Series) -> pd.Series:
    return nav / nav.cummax() - 1.0


def metrics(nav: pd.Series, ret: pd.Series | None = None, rf: float = 0.0) -> dict:
    if ret is None:
        ret = nav.pct_change().dropna()
    n = len(ret)
    if n == 0:
        return {}
    years = n / TRADING_DAYS
    total = float(nav.iloc[-1] / nav.iloc[0] - 1.0)
    cagr = (1.0 + total) ** (1.0 / years) - 1.0 if years > 0 else 0.0
    vol = float(ret.std() * np.sqrt(TRADING_DAYS))
    dd = drawdown(nav)
    mdd = float(dd.min())
    sharpe = (cagr - rf) / vol if vol > 0 else np.nan
    downside = ret[ret < 0].std() * np.sqrt(TRADING_DAYS)
    sortino = (cagr - rf) / downside if downside and downside > 0 else np.nan
    calmar = cagr / abs(mdd) if mdd < 0 else np.nan
    return {
        "累计收益": total,
        "年化收益": cagr,
        "年化波动": vol,
        "夏普比率": sharpe,
        "索提诺比率": sortino,
        "最大回撤": mdd,
        "卡玛比率": calmar,
        "胜率": float((ret > 0).mean()),
        "年化换手": np.nan,
    }


def yearly_returns(nav: pd.Series) -> pd.Series:
    year_end = nav.resample("YE").last()
    year_start = nav.resample("YE").first()
    prev = year_end.shift(1)
    prev.iloc[0] = nav.iloc[0]
    return (year_end / prev - 1.0).rename(lambda d: d.year)


def summarize(nav: pd.Series, turnover: pd.Series | None = None, rf: float = 0.0) -> dict:
    m = metrics(nav, rf=rf)
    if turnover is not None and len(turnover) > 0:
        m["年化换手"] = float(turnover.sum() / (len(turnover) / TRADING_DAYS))
    return m
