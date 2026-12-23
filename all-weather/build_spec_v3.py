# -*- coding: utf-8 -*-
"""《全天候策略数据需求（补充·口径说明）》：待补指标写清定义、公式、口径与替代。"""

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

OUT = Path(r"C:\Users\Administrator\Doubao\chats\2026-12-01\new-chat\全天候策略数据需求（补充）.docx")


def set_run_font(run, cn_font: str, size: float, bold: bool = False):
    run.font.name = "Times New Roman"
    run.font.size = Pt(size)
    run.font.bold = bold
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), cn_font)
    color = OxmlElement("w:color")
    color.set(qn("w:val"), "000000")
    rpr.append(color)


def head(doc, text):
    p = doc.add_paragraph(style="Normal")
    p.paragraph_format.first_line_indent = Pt(0)
    p.paragraph_format.line_spacing = 1.3
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(2)
    set_run_font(p.add_run(text), "黑体", 11.5, bold=True)


def subhead(doc, text):
    p = doc.add_paragraph(style="Normal")
    p.paragraph_format.first_line_indent = Pt(24)
    p.paragraph_format.line_spacing = 1.3
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(0)
    set_run_font(p.add_run(text), "黑体", 11, bold=True)


def line(doc, text, size=10.5):
    p = doc.add_paragraph(style="Normal")
    p.paragraph_format.left_indent = Pt(24)
    p.paragraph_format.first_line_indent = Pt(-11)
    p.paragraph_format.line_spacing = 1.3
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(1)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    set_run_font(p.add_run("－ "), "宋体", size)
    set_run_font(p.add_run(text), "宋体", size)


def item(doc, text, before=2, size=11):
    p = doc.add_paragraph(style="Normal")
    p.paragraph_format.first_line_indent = Pt(24)
    p.paragraph_format.line_spacing = 1.3
    p.paragraph_format.space_before = Pt(before)
    p.paragraph_format.space_after = Pt(0)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    set_run_font(p.add_run(text), "宋体", size)


doc = Document()
sec = doc.sections[0]
sec.page_width = Cm(21)
sec.page_height = Cm(29.7)
for a in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
    setattr(sec, a, Cm(2.5))

normal = doc.styles["Normal"]
normal.font.name = "Times New Roman"
normal.font.size = Pt(11)
normal.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

title = doc.add_paragraph(style="Title")
title.alignment = WD_ALIGN_PARAGRAPH.CENTER
title.paragraph_format.space_after = Pt(6)
set_run_font(title.add_run("全天候策略数据需求（补充·口径说明）"), "黑体", 17, bold=True)

intro = doc.add_paragraph(style="Normal")
intro.paragraph_format.first_line_indent = Pt(24)
intro.paragraph_format.line_spacing = 1.3
intro.paragraph_format.space_after = Pt(4)
intro.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
set_run_font(intro.add_run("已收到第一批数据，本说明逐项写明指标定义、计算公式与口径。标注“已到”的无需再取；“待补”的请按下列口径提供。"), "宋体", 10.5)

# 一、已到数据
head(doc, "一、已到数据（核对用，无需再取）")
item(doc, "1．沪深300全收益指数（H00300）：2004-12-31 起，日频；全收益口径，含成分股分红再投资。")
item(doc, "2．中证500全收益指数（H00905）：2004-12-31 起，日频；全收益口径。")
item(doc, "3．中债总财富指数（CBA00101）：2002-01-04 起，日频；总财富口径；当前止于 2026-10-09，需续更。")
item(doc, "4．南华商品指数（NH0100）：2004-06-01 起，日频。")
item(doc, "5．上海金 AU9999：2002-10-30 起，日频。")
item(doc, "6．1 年期国债到期收益率：2002-01-04 起，日频，作为无风险利率。")
item(doc, "7．10 年期国债到期收益率：2002-01-04 起，日频。")
item(doc, "8．期限利差（10Y−1Y）：2002-01-04 起，日频；公式＝10 年期国债收益率 − 1 年期国债收益率。")
item(doc, "9．制造业 PMI：2010-06 起，月度；官方制造业采购经理指数，扩散指数，50 为荣枯线，直接取公布值。")
item(doc, "10．CPI 同比：2007-01 起，月度；公式＝（本月 CPI 指数 ÷ 上年同月 CPI 指数 − 1）×100%。")
item(doc, "11．PPI 同比：2007-01 起，月度；公式＝（本月 PPI 指数 ÷ 上年同月 PPI 指数 − 1）×100%。")
item(doc, "12．沪铜主力连续（CU0）：2013-01-04 起，日频。")
item(doc, "13．南华原油指数：2018-03-26 起，日频。")

# 二、待补数据
head(doc, "二、待补数据（按下列公式与口径取）")

subhead(doc, "1．工业增加值同比（增长因子）")
line(doc, "定义：规模以上工业增加值的同比增长速度，可比价口径，国家统计局月度发布。")
line(doc, "公式：同比＝（本期工业增加值 ÷ 上年同期工业增加值 − 1）×100%。")
line(doc, "频率：月度，取当月公布值；日期标当月最后一个自然日。")
line(doc, "起止：尽量前推到 2005 年；若序列只能到 2007 年，按可得最早值提供。")
line(doc, "替代：若无工业增加值，可用工业企业利润总额累计同比，须在备注注明所用替代口径。")

subhead(doc, "2．信用利差（信用因子）")
line(doc, "定义：同期限信用债相对利率债的收益率溢价。")
line(doc, "公式：信用利差＝AA 中票到期收益率 − 同期限国开债到期收益率。")
line(doc, "口径要点：评级固定 AA；期限固定（建议 3 年，全程统一不变）；利率债基准用国开债，不用国债；两个收益率必须同期限。")
line(doc, "频率：优先日频；若只有月度可得，注明频率。")
line(doc, "起止：2005 年起。")
line(doc, "替代：AA 中票不可得时，可用 AA−AAA 中票利差，或 AA 中票减国债利差，须注明实际口径。")

subhead(doc, "3．中债总财富续更")
line(doc, "从 2026-10-09 续到最新交易日（其余资产已到 2026-12-18），口径保持总财富指数不变。")

subhead(doc, "4．宏观因子前推（可选）")
line(doc, "PMI、CPI、PPI 尽量前推到 2005 年以前，以覆盖 2008 年逆风样本；取不到的区间留空。")

# 三、已剔除
head(doc, "三、已剔除")
item(doc, "标普500全收益、纳斯达克100：按指示不纳入海外权益，不再索取。")

# 四、格式统一
head(doc, "四、格式与口径统一要求")
line(doc, "宽表，第一列 date 为 YYYY-MM-DD；日频一项一列，月度一项一列。")
line(doc, "月度数据日期标当月最后一个自然日；回测对齐时取当月最后一个交易日。")
line(doc, "缺失值留空，不填 0，不做前向填充。")
line(doc, "权益注明全收益、债券注明总财富、商品与黄金注明价格还是财富口径；收益率与同比单位为 %，指数为点位。")

sign = doc.add_paragraph(style="Normal")
sign.alignment = WD_ALIGN_PARAGRAPH.RIGHT
sign.paragraph_format.space_before = Pt(16)
set_run_font(sign.add_run("韩煦　12月21日"), "楷体", 12)

doc.save(str(OUT))
print(OUT)
