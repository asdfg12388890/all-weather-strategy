# -*- coding: utf-8 -*-
"""检查扩池商品（沪铜、豆粕）价格连续性与收益分布。"""
import pandas as pd
import numpy as np

src = r"C:\Users\Administrator\Documents\xwechat_files\wxid_ayzldvglx2mv12_dda9\msg\file\2026-12\全天候策略补充数据_末次_20041231_20261218.csv"
df = pd.read_csv(src, encoding="utf-8-sig")
df.columns = [c.strip() for c in df.columns]
df["date"] = pd.to_datetime(df["date"])

for c in ["沪铜期货指数", "豆粕指数"]:
    s = pd.to_numeric(df[c], errors="coerce")
    print(f"\n{c}: 非空 {s.notna().sum()} 起 {df.loc[s.first_valid_index(),'date']:%Y-%m-%d} 止 {df.loc[s.last_valid_index(),'date']:%Y-%m-%d}")
    r = s.pct_change().dropna()
    print(f"  日收益均值 {r.mean():.4%} 年化波动 {r.std()*np.sqrt(252):.2%} 最大单日 {r.min():.2%} ~ {r.max():.2%}")
    # 缺失天数
    full = pd.bdate_range(df["date"].min(), df["date"].max())
    miss = len(full) - s.notna().sum()
    print(f"  日历交易日缺失约 {miss} 天")
