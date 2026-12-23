# -*- coding: utf-8 -*-
"""生成《全天候策略回测简报》——配套展示网页的精简 Word 版，两页内。"""

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

BASE = Path(r"C:\Users\Administrator\Doubao\chats\2026-12-01\new-chat")
CHARTS = BASE / "all-weather" / "output_v2" / "charts"
OUT = BASE / "全天候策略回测简报.docx"


def font(run, cn, size, bold=False):
    run.font.name = "Times New Roman"
    run.font.size = Pt(size)
    run.font.bold = bold
    rpr = run._element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.append(rf)
    rf.set(qn("w:eastAsia"), cn)
    color = OxmlElement("w:color")
    color.set(qn("w:val"), "000000")
    rpr.append(color)


def heading(doc, text):
    p = doc.add_paragraph(style="Normal")
    pf = p.paragraph_format
    pf.first_line_indent = Pt(0)
    pf.space_before = Pt(8)
    pf.space_after = Pt(3)
    pf.line_spacing = 1.2
    pf.keep_with_next = True
    font(p.add_run(text), "黑体", 12, bold=True)
    return p


def body(doc, text, indent=22, after=0):
    p = doc.add_paragraph(style="Normal")
    pf = p.paragraph_format
    pf.first_line_indent = Pt(indent)
    pf.line_spacing = 1.35
    pf.space_before = Pt(0)
    pf.space_after = Pt(after)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    font(p.add_run(text), "宋体", 11)
    return p


def bullet(doc, text):
    p = doc.add_paragraph(style="Normal")
    pf = p.paragraph_format
    pf.left_indent = Pt(22)
    pf.first_line_indent = Pt(-11)
    pf.line_spacing = 1.35
    pf.space_before = Pt(0)
    pf.space_after = Pt(2)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    font(p.add_run("· "), "宋体", 11)
    font(p.add_run(text), "宋体", 11)
    return p


def picture(doc, name, width=15.5):
    p = doc.add_paragraph(style="Normal")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(2)
    p.add_run().add_picture(str(CHARTS / name), width=Cm(width))


def caption(doc, text):
    p = doc.add_paragraph(style="Normal")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(6)
    font(p.add_run(text), "宋体", 9)


def build():
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2.2)
    sec.bottom_margin = Cm(2.2)
    sec.left_margin = Cm(2.4)
    sec.right_margin = Cm(2.4)

    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(11)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

    p = doc.add_paragraph(style="Normal")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(2)
    font(p.add_run("全天候策略回测简报"), "黑体", 18, bold=True)

    p = doc.add_paragraph(style="Normal")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(8)
    font(p.add_run("2006-01-18 至 2026-10-09｜5032 个交易日｜季度再平衡｜无杠杆｜单边成本 20bp｜韩煦  12 月 21 日"), "宋体", 9.5)

    heading(doc, "一、核心结论")
    body(doc, "基线五资产全天候组合年化 7.17%、波动 5.46%、夏普 0.87、最大回撤 -16.34%。"
              "同期 60/40 股债组合年化 8.13%、回撤 -63.40%，沪深300 年化 9.91%、回撤 -72.04%。"
              "全天候收益略低于两类基准，但年化波动仅为沪深300 的约五分之一、最大回撤约为其四分之一，"
              "风险调整后收益明显占优，在 2008 年金融危机、2015 年股灾、2018 年与 2022 年逆风段均未出现尾部失控。")
    body(doc, "在基线之上，扩入沪铜、豆粕两条商品并叠加克制的趋势过滤，形成推荐版：年化 7.20%、波动 5.13%、"
              "夏普 0.93、最大回撤 -13.85%、卡玛 0.52，回撤较基线收窄约 2.5 个百分点。", after=2)

    heading(doc, "二、指标对比")
    body(doc, "推荐版（七资产+趋势）：累计 300.73%，年化 7.20%，年化波动 5.13%，夏普 0.93，索提诺 1.25，"
              "最大回撤 -13.85%，卡玛 0.52，日胜率 55.93%，年化换手 0.42。")
    body(doc, "五资产基线：累计 298.24%，年化 7.17%，年化波动 5.46%，夏普 0.87，索提诺 1.16，"
              "最大回撤 -16.34%，卡玛 0.44，日胜率 55.93%，年化换手 0.36。")
    body(doc, "60/40 股债组合：累计 376.14%，年化 8.13%，波动 19.94%，夏普 0.29，索提诺 0.36，"
              "最大回撤 -63.40%，卡玛 0.13，日胜率 53.09%，年化换手 0.00。")
    body(doc, "仅沪深300：累计 559.52%，年化 9.91%，波动 25.19%，夏普 0.30，索提诺 0.38，"
              "最大回撤 -72.04%，卡玛 0.14，日胜率 52.99%，年化换手 0.00。", after=2)

    heading(doc, "三、净值与年度表现")
    picture(doc, "final_nav.png")
    caption(doc, "图 1　基线、推荐版与两类基准累计净值（初始净值 1，对数坐标）")
    picture(doc, "final_annual.png")
    caption(doc, "图 2　推荐版分年度收益对比")
    body(doc, "推荐版 21 个完整年度中仅 2008 年（-7.18%）、2011 年（-1.21%）、2013 年（-3.03%）三年为负；"
              "2026 年为截至 10 月 9 日的年内收益。", after=2)

    heading(doc, "四、参数稳健性")
    bullet(doc, "对再平衡频率、目标波动、回看窗口共扫描 36 组参数：夏普落在 0.70–1.02，最大回撤 -17.2%～-13.6%，"
                "年化波动 5.2%–8.3%，结论不依赖单一最优参数。")
    bullet(doc, "再平衡频率：月度、季度、年度再平衡排序稳定；基准取季度，换手 0.36，兼顾调仓及时性与交易成本。")
    bullet(doc, "回看窗口 126 / 252 / 504 日结论一致；目标波动 4%–8% 邻域内回撤均在 -17% 以内，策略结构稳健。")

    heading(doc, "五、推荐方案与对照结论")
    bullet(doc, "商品扩池：纳入沪铜、豆粕。剔除 2008 危机段后，扩池组合夏普 0.90、回撤 -6.42%、卡玛 1.04，"
                "优于五资产基线的 0.79、-7.79%、0.82，分散改善在两段样本都成立。")
    bullet(doc, "趋势过滤：收盘价低于 200 日均线时权益腿收缩到四成；推荐版 2008 年危机段权益敞口压到约 4%。"
                "趋势属右侧择时，平稳段存在反复止损磨损，样本外待模拟盘验证。")
    bullet(doc, "未纳入的方向：1.2 倍杠杆在本样本无增益、换手翻倍到 0.77；PMI/CPI 四象限倾斜对照无明显改善；"
                "二者均不进推荐版。期权尾部对冲缺数据，列入下一步。")
    picture(doc, "final_drawdown.png")
    caption(doc, "图 3　基线与推荐版回撤对照")

    heading(doc, "六、局限与下一步")
    bullet(doc, "宏观因子：信用利差已前推至 2006 年 4 月、工业增加值缺口已补全、新增 M2 同比；但 PMI、CPI、M2、"
                "工业增加值仍自 2008 年初才连续且为月度，因子层面风险平价样本偏短，列入下一步。")
    bullet(doc, "资产池：推荐版已纳入沪铜、豆粕；南华原油指数 2018 年起样本偏短，暂未纳入；美股两列数据为空，已按要求剔除。")
    bullet(doc, "数据口径：债券统一采用中债新综合财富（总值）指数；权益为全收益指数；2026 年行情截至 10 月 9 日。")
    bullet(doc, "对标方向：参照同业成品框架，梳理宏观因子穿透、双层风险约束与尾部风险自适应管理三层结构。")

    p = doc.add_paragraph(style="Normal")
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.line_spacing = 1.2
    font(p.add_run("口径说明：权益使用全收益指数，债券使用新综合财富（总值）指数；组合不加杠杆；季度日历调仓；"
                   "单边交易成本 20bp；夏普、索提诺以区间平均 1Y 国债收益率 2.41% 为无风险利率。"
                   "本简报为内部研究回测结果，不构成投资建议。"), "宋体", 9)

    doc.save(OUT)
    print("saved:", OUT)


if __name__ == "__main__":
    build()
