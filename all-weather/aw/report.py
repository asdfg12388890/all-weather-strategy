"""结果输出：图表、Excel、Markdown 简报。"""

from __future__ import annotations

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from .metrics import drawdown, metrics, summarize, yearly_returns

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False


def _save(fig, path: str) -> None:
    fig.tight_layout()
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)


def plot_equity(navs: dict[str, pd.Series], path: str) -> None:
    fig, ax = plt.subplots(figsize=(11, 5.5))
    for name, nav in navs.items():
        ax.plot(nav.index, nav / nav.iloc[0], label=name, linewidth=1.6)
    ax.set_yscale("log")
    ax.set_title("净值走势（对数坐标，起点归一）")
    ax.set_ylabel("净值")
    ax.grid(alpha=0.25)
    ax.legend(frameon=False)
    _save(fig, path)


def plot_drawdown(navs: dict[str, pd.Series], path: str) -> None:
    fig, ax = plt.subplots(figsize=(11, 4.2))
    for name, nav in navs.items():
        ax.fill_between(nav.index, drawdown(nav), 0, alpha=0.35, label=name)
    ax.set_title("回撤")
    ax.set_ylabel("回撤幅度")
    ax.grid(alpha=0.25)
    ax.legend(frameon=False)
    _save(fig, path)


def plot_weights(result: pd.DataFrame, path: str) -> None:
    cols = [c for c in result.columns if c not in ("ret_gross", "ret_net", "turnover", "cost", "leverage", "nav", "interest", "exposure", "cash")]
    w = result[cols]
    fig, ax = plt.subplots(figsize=(11, 4.6))
    ax.stackplot(w.index, [w[c].to_numpy() for c in cols], labels=cols, alpha=0.85)
    ax.set_title("目标权重演变")
    ax.set_ylabel("权重")
    ax.set_ylim(0, max(1.0, float(w.sum(axis=1).max()) * 1.05))
    ax.legend(loc="upper left", ncol=len(cols), frameon=False, fontsize=8)
    _save(fig, path)


def plot_yearly(strategy: pd.Series, bench: pd.Series, path: str) -> None:
    y1 = yearly_returns(strategy)
    y2 = yearly_returns(bench)
    idx = sorted(set(y1.index) | set(y2.index))
    x = range(len(idx))
    fig, ax = plt.subplots(figsize=(11, 4.2))
    ax.bar([i - 0.2 for i in x], [y1.get(i, 0) for i in idx], width=0.4, label="全天候")
    ax.bar([i + 0.2 for i in x], [y2.get(i, 0) for i in idx], width=0.4, label="60/40")
    ax.set_xticks(list(x))
    ax.set_xticklabels(idx)
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_title("年度收益对比")
    ax.set_ylabel("收益率")
    ax.grid(alpha=0.25, axis="y")
    ax.legend(frameon=False)
    _save(fig, path)


def write_outputs(
    out_dir: str,
    strategy: pd.DataFrame,
    benchmarks: dict[str, pd.DataFrame],
    config: dict,
    rf: float = 0.0,
) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    chart_dir = os.path.join(out_dir, "charts")
    os.makedirs(chart_dir, exist_ok=True)

    navs = {"全天候": strategy["nav"]}
    for name, df in benchmarks.items():
        navs[name] = df["nav"]

    plot_equity(navs, os.path.join(chart_dir, "01_净值.png"))
    plot_drawdown(navs, os.path.join(chart_dir, "02_回撤.png"))
    plot_weights(strategy, os.path.join(chart_dir, "03_权重.png"))
    if "60/40" in benchmarks:
        plot_yearly(strategy["nav"], benchmarks["60/40"]["nav"], os.path.join(chart_dir, "04_年度收益.png"))

    rows = {}
    rows["全天候"] = summarize(strategy["nav"], strategy["turnover"], rf=rf)
    for name, df in benchmarks.items():
        rows[name] = summarize(df["nav"], df["turnover"], rf=rf)
    table = pd.DataFrame(rows).T
    table.to_csv(os.path.join(out_dir, "metrics.csv"), encoding="utf-8-sig", float_format="%.4f")

    strategy.to_csv(os.path.join(out_dir, "strategy_daily.csv"), encoding="utf-8-sig")

    with pd.ExcelWriter(os.path.join(out_dir, "回测结果.xlsx"), engine="openpyxl") as xw:
        table.round(4).to_excel(xw, sheet_name="指标汇总")
        pd.DataFrame(navs).to_excel(xw, sheet_name="净值")
        strategy.to_excel(xw, sheet_name="逐日明细")
        yearly = pd.DataFrame({k: yearly_returns(v) for k, v in navs.items()})
        yearly.to_excel(xw, sheet_name="年度收益")

    md = ["# 全天候策略回测简报", ""]
    md.append(f"区间：{strategy.index.min():%Y-%m-%d} ~ {strategy.index.max():%Y-%m-%d}，"
              f"{len(strategy)} 个交易日")
    md.append("")
    md.append(f"配权模式：`{config['strategy']['mode']}`，再平衡：`{config['strategy']['rebalance']}`，"
              f"目标波动：{config['strategy']['vol_target']}，杠杆上限：{config['strategy']['max_leverage']}，"
              f"单边成本：{config['strategy']['cost_bps']}bp")
    md.append("")
    md.append("## 核心指标")
    md.append("")
    for col in ["累计收益", "年化收益", "年化波动", "夏普比率", "最大回撤", "卡玛比率", "年化换手"]:
        if col in table.columns:
            line = f"- **{col}**：" + "；".join(
                f"{k} {v:.2%}" if col not in ("夏普比率", "卡玛比率", "年化换手") else f"{k} {v:.2f}"
                for k, v in table[col].items()
            )
            md.append(line)
    md.append("")
    md.append("## 年度收益")
    md.append("")
    for k, v in navs.items():
        md.append(f"- {k}：" + "，".join(f"{y} 年 {r:.2%}" for y, r in yearly_returns(v).items()))
    md.append("")
    md.append("## 平均权重")
    md.append("")
    cols = [c for c in strategy.columns if c not in ("ret_gross", "ret_net", "turnover", "cost", "leverage", "nav", "interest", "exposure", "cash")]
    md.append("，".join(f"{c} {strategy[c].mean():.1%}" for c in cols))
    md.append("")
    md.append("## 图表")
    md.append("")
    for f in sorted(os.listdir(chart_dir)):
        md.append(f"- charts/{f}")
    with open(os.path.join(out_dir, "summary.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(md))

    html_path = _write_html(out_dir, strategy, benchmarks, config, table, chart_dir, rf)
    return {"table": table, "charts": chart_dir, "html": html_path}


def _b64(path: str) -> str:
    import base64

    with open(path, "rb") as fh:
        return base64.b64encode(fh.read()).decode()


def _write_html(out_dir, strategy, benchmarks, config, table, chart_dir, rf: float = 0.0) -> str:
    """生成一页式网页报告，图表内嵌，双击即看，不依赖任何外部文件。"""
    st = config["strategy"]
    s_row = table.loc["全天候"]

    def card(title, value, sub=""):
        return (
            f'<div class="kpi"><div class="kpi-t">{title}</div>'
            f'<div class="kpi-v">{value}</div><div class="kpi-s">{sub}</div></div>'
        )

    kpis = "".join(
        [
            card("年化收益", f"{s_row['年化收益']:.2%}"),
            card("年化波动", f"{s_row['年化波动']:.2%}", "目标 6%，受杠杆上限约束"),
            card("夏普比率", f"{s_row['夏普比率']:.2f}", f"超额 1Y 国债，均值 {rf:.2%}"),
            card("最大回撤", f"{s_row['最大回撤']:.2%}"),
            card("卡玛比率", f"{s_row['卡玛比率']:.2f}"),
            card("年化换手", f"{s_row['年化换手']:.2f}", "单边成本 20bp"),
        ]
    )

    def bench_card(name, row):
        return (
            f'<div class="bench"><div class="bench-n">{name}</div>'
            f'<div class="bench-r"><span>年化</span><b>{row["年化收益"]:.2%}</b></div>'
            f'<div class="bench-r"><span>波动</span><b>{row["年化波动"]:.2%}</b></div>'
            f'<div class="bench-r"><span>夏普</span><b>{row["夏普比率"]:.2f}</b></div>'
            f'<div class="bench-r"><span>回撤</span><b>{row["最大回撤"]:.2%}</b></div>'
            f"</div>"
        )

    benches = "".join(bench_card(k, table.loc[k]) for k in table.index if k != "全天候")

    imgs = "".join(
        f'<figure><img src="data:image/png;base64,{_b64(os.path.join(chart_dir, f))}"/>'
        f"<figcaption>{cap}</figcaption></figure>"
        for f, cap in [
            ("01_净值.png", "净值走势（对数坐标）"),
            ("02_回撤.png", "回撤曲线"),
            ("03_权重.png", "目标权重演变"),
            ("04_年度收益.png", "分年度收益对比"),
        ]
        if os.path.exists(os.path.join(chart_dir, f))
    )

    wcols = [c for c in strategy.columns if c not in ("ret_gross", "ret_net", "turnover", "cost", "leverage", "nav", "interest", "exposure", "cash")]
    avg_w = " · ".join(f"{c} {strategy[c].mean():.1%}" for c in wcols)

    html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>全天候策略回测报告</title>
<style>
*{{box-sizing:border-box}}
body{{margin:0;background:#f6f7f9;font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif;color:#1d2129}}
.wrap{{max-width:1080px;margin:0 auto;padding:40px 24px 64px}}
h1{{font-size:26px;margin:0 0 8px;font-weight:600;letter-spacing:.5px}}
.meta{{color:#86909c;font-size:13px;margin-bottom:8px}}
.tags{{display:flex;gap:8px;flex-wrap:wrap;margin:16px 0 28px}}
.tag{{background:#eef1f6;color:#4e5969;font-size:12px;padding:4px 10px;border-radius:4px}}
h2{{font-size:16px;font-weight:600;margin:36px 0 14px;padding-left:10px;border-left:3px solid #1f3a5f;color:#1f3a5f}}
.kpis{{display:grid;grid-template-columns:repeat(6,1fr);gap:12px}}
.kpi{{background:#fff;border:1px solid #e5e6eb;border-radius:8px;padding:16px 14px}}
.kpi-t{{font-size:12px;color:#86909c}}
.kpi-v{{font-size:22px;font-weight:600;margin:6px 0 2px;color:#1f3a5f}}
.kpi-s{{font-size:11px;color:#a9aeb8;min-height:14px}}
.benches{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}}
.bench{{background:#fff;border:1px solid #e5e6eb;border-radius:8px;padding:16px}}
.bench-n{{font-size:13px;font-weight:600;margin-bottom:10px;color:#1d2129}}
.bench-r{{display:flex;justify-content:space-between;font-size:13px;padding:4px 0;color:#86909c}}
.bench-r b{{color:#1d2129;font-weight:600}}
figure{{margin:0 0 24px;background:#fff;border:1px solid #e5e6eb;border-radius:8px;padding:12px}}
figure img{{width:100%;display:block}}
figcaption{{text-align:center;color:#86909c;font-size:12px;margin-top:8px}}
.note{{background:#fff;border:1px solid #e5e6eb;border-left:3px solid #1f3a5f;border-radius:6px;padding:14px 16px;font-size:13px;line-height:1.9;color:#4e5969}}
</style></head><body><div class="wrap">
<h1>全天候策略回测报告</h1>
<div class="meta">{strategy.index.min():%Y-%m-%d} — {strategy.index.max():%Y-%m-%d}　·　{len(strategy)} 个交易日</div>
<div class="tags">
<span class="tag">配权 {st.get('mode')}</span><span class="tag">再平衡 {st.get('rebalance')}</span>
<span class="tag">目标波动 {st.get('vol_target'):.0%}</span><span class="tag">杠杆上限 {st.get('max_leverage')}</span>
<span class="tag">成本 {st.get('cost_bps')}bp</span><span class="tag">协方差 {st.get('cov_method')} / {st.get('lookback')}日</span>
</div>
<h2>核心指标</h2><div class="kpis">{kpis}</div>
<h2>与基准对比</h2><div class="benches">{benches}</div>
<h2>净值与回撤</h2>{imgs}
<h2>平均权重</h2><div class="note">{avg_w}</div>
<h2>说明</h2><div class="note">债券资金权重高不等于风险贡献高：债券波动低，需要更大的资金量才能承担与股票相同的风险。风险指数改变组合敞口时，风险资产与现金之间的交易同样计入换手和成本。实际波动低于目标值，是因为杠杆上限被设为 1.0，无法再加杠杆。</div>
</div></body></html>"""

    path = os.path.join(out_dir, "回测报告.html")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html)
    return path
