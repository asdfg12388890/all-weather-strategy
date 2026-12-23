"""四象限风险预算（全天候 2.0 的可选增强层）。

思路：桥水原版给四个宏观情景各 25% 的风险预算（完全静态）。国内实践中更常见的
做法是用宏观数据的"预期差"动态倾斜风险预算——增长/通胀超预期时，把预算往当期
占优的资产挪一点。这里实现一个克制版本：只做温和倾斜，不做大幅择时。

需要一张月度宏观表（见 data_spec.md），列名固定：
    date, pmi, cpi_yoy, ppi_yoy
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# 四个象限下的大类资产"风险预算"倾向（列须与资产名对齐）
QUADRANT_BUDGETS = {
    "增长上_通胀上": {"股票": 0.30, "债券": 0.10, "商品": 0.35, "黄金": 0.25},
    "增长上_通胀下": {"股票": 0.45, "债券": 0.15, "商品": 0.20, "黄金": 0.20},
    "增长下_通胀上": {"股票": 0.10, "债券": 0.20, "商品": 0.45, "黄金": 0.25},
    "增长下_通胀下": {"股票": 0.10, "债券": 0.50, "商品": 0.15, "黄金": 0.25},
}

# 资产名称 -> 角色映射（允许自定义，比如 A股拆成沪深300/中证500）
DEFAULT_ROLE_MAP = {
    "沪深300": "股票",
    "中证500": "股票",
    "国债": "债券",
    "黄金": "黄金",
    "商品": "商品",
}


def _zscore(s: pd.Series) -> pd.Series:
    sd = s.std()
    if sd == 0 or np.isnan(sd):
        return pd.Series(0.0, index=s.index)
    return (s - s.mean()) / sd


def build_budgets(
    macro: pd.DataFrame,
    assets: list[str],
    role_map: dict[str, str] | None = None,
    smooth: int = 3,
    tilt: float = 0.6,
) -> pd.DataFrame:
    """输出每个月的风险预算向量（列=资产，行=月末日期）。

    tilt 控制倾斜强度：0 等于退化回等权预算（原版全天候），1 等于完全按象限表倾斜。
    smooth 为对倾斜后的预算做几月移动平均，降低换手。
    """
    role_map = {**DEFAULT_ROLE_MAP, **(role_map or {})}
    macro = macro.copy()
    macro["date"] = pd.to_datetime(macro["date"])
    macro = macro.set_index("date").sort_index()

    # 增长预期差：PMI 相对自身 12 个月均值的偏离
    growth = _zscore(macro["pmi"] - macro["pmi"].rolling(12, min_periods=3).mean())
    # 通胀预期差：CPI 同比 3 个月动量的变化
    infl = _zscore(macro["cpi_yoy"].diff(3))

    g_lab = pd.Series(np.where(growth > 0, "增长上", "增长下"), index=macro.index)
    i_lab = pd.Series(np.where(infl > 0, "通胀上", "通胀下"), index=macro.index)
    quad = g_lab + "_" + i_lab

    rows = []
    for dt, q in quad.items():
        base = np.full(len(assets), 1.0 / len(assets))
        target = np.zeros(len(assets))
        table = QUADRANT_BUDGETS.get(q, {})
        for i, a in enumerate(assets):
            role = role_map.get(a)
            target[i] = table.get(role, 0.0)
        if target.sum() <= 0:
            target = base
        target = target / target.sum()
        rows.append(pd.Series((1 - tilt) * base + tilt * target, index=assets, name=dt))

    budgets = pd.DataFrame(rows)
    budgets = budgets.rolling(smooth, min_periods=1).mean()
    budgets = budgets.div(budgets.sum(axis=1), axis=0)
    return budgets


def load_macro(path: str) -> pd.DataFrame:
    macro = pd.read_csv(path)
    need = {"date", "pmi", "cpi_yoy", "ppi_yoy"}
    missing = need - set(macro.columns)
    if missing:
        raise ValueError(f"宏观数据缺少列：{missing}")
    return macro
