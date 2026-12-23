# -*- coding: utf-8 -*-
"""《全天候策略补充数据需求（末次）》：逐项标注现有起点、需补区间、公式与口径，供数据方确认有/无。"""

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

OUT = Path(r"C:\Users\Administrator\Doubao\chats\2026-12-01\new-chat\全天候策略补充数据需求（末次）.docx")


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
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(2)
    set_run_font(p.add_run(text), "黑体", 11.5, bold=True)


def subhead(doc, text):
    p = doc.add_paragraph(style="Normal")
    p.paragraph_format.first_line_indent = Pt(24)
    p.paragraph_format.line_spacing = 1.3
    p.paragraph_format.space_before = Pt(5)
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
set_run_font(title.add_run("全天候策略补充数据需求（末次）"), "黑体", 17, bold=True)

intro = doc.add_paragraph(style="Normal")
intro.paragraph_format.first_line_indent = Pt(24)
intro.paragraph_format.line_spacing = 1.3
intro.paragraph_format.space_after = Pt(4)
intro.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
set_run_font(intro.add_run("基线版本已用现有五资产数据跑通。下列为进一步完善策略所需的补充数据，每项已注明现有起点、"
                           "需要补齐的区间、计算公式与口径；取不到的区间留空即可，并请逐项标注“有 / 无”。"), "宋体", 10.5)

# 一、尾部续更
head(doc, "一、尾部续更（最优先，现有序列已到最新只差债券与宏观尾部）")

subhead(doc, "1．中债新综合财富（总值）指数续更")
line(doc, "现有起点与终点：2002-01-04 起，止于 2026-10-09；其余四类资产已到 2026-12-18。")
line(doc, "需要补齐：从 2026-10-10 续到最新交易日，日频点位。")
line(doc, "口径：中债新综合财富（总值）指数（含票息再投资），不要换成净价指数；全程口径保持不变。")

subhead(doc, "2．宏观月度因子尾部续更")
line(doc, "制造业 PMI、CPI 同比、PPI 同比、工业增加值同比：现止于 2026-11-30，请续到最新月度；信用利差现止于 2026-12-18。")
line(doc, "频率：月度，日期标当月最后一个自然日；缺失月份留空，不填 0。")

# 二、宏观因子长历史前推
head(doc, "二、宏观因子长历史前推（用于因子层面风险平价）")
item(doc, "下列因子现均在 2006 年之后才有连续值，前推目标为 2004 年 12 月，与价格面板对齐；取不到的区间留空。", before=2)

subhead(doc, "3．制造业 PMI（增长因子，月度，%）")
line(doc, "现有起点：2008-01；需前推至 2004-12。")
line(doc, "口径：国家统计局官方制造业 PMI 月度值，单位 %，不是同比。")

subhead(doc, "4．CPI 同比（通胀因子，月度，%）")
line(doc, "现有起点：2007-01；需前推至 2004-12。")
line(doc, "公式：CPI 当月同比＝（本期 CPI 指数 ÷ 上年同期 CPI 指数 − 1）×100%。")

subhead(doc, "5．PPI 同比（通胀因子，月度，%）")
line(doc, "现有起点：2006-01；需前推至 2004-12。")
line(doc, "公式：PPI 当月同比＝（本期工业生产者出厂价格指数 ÷ 上年同期 − 1）×100%。")

subhead(doc, "6．工业增加值同比（增长因子，月度，%）")
line(doc, "现有起点：2008-02；需前推至 2004-12。")
line(doc, "公式：同比＝（本期规模以上工业增加值 ÷ 上年同期增加值 − 1）×100%，可比价口径。")
line(doc, "替代：若无该序列，可用工业企业利润总额累计同比，须在备注注明替代口径。")

subhead(doc, "7．信用利差（信用因子，日频，%）")
line(doc, "现有连续起点：2008-04；需前推至 2004-12。")
line(doc, "公式：信用利差＝3 年期 AA 中票到期收益率 − 3 年期国开债到期收益率。")
line(doc, "口径要点：评级固定 AA、期限固定 3 年，全程不变；利率债基准用国开债，不用国债；两端收益率必须同期限。请注明 AA 中票指数代码与国开债收益率序列来源。")
line(doc, "替代：AA 中票不可得时，可用 AA−AAA 中票利差，或 AA 中票减国债利差，须注明实际口径。")

subhead(doc, "8．可选补充：M2 同比、社融存量同比（月度，%）")
line(doc, "用于补充流动性与信用扩张维度；十年期国债收益率已具备 2002 年起完整序列，无需再提供。")

# 三、境内扩池商品
head(doc, "三、境内扩池商品长历史（样本拉长后纳入对照）")

subhead(doc, "9．沪铜（日频，点位或价格）")
line(doc, "现有起点：2013-01-04；需前推至 2004-12。")
line(doc, "替代：若期货主力连续换月跳空无法前推，请提供上期所铜期货指数，或有色现货价格指数，并注明口径。")

subhead(doc, "10．原油（日频）")
line(doc, "现有起点：南华原油指数 2018-03-26；需前推至 2004-12。")
line(doc, "替代：若境内原油指数不可前推，请提供境内可投的能源化工综合指数；如只能用 WTI / Brent 代理，请明确标注为境外商品代理。")

subhead(doc, "11．可选：其他分散化境内商品")
line(doc, "如豆粕、白银、黑色系等，用于商品篮子内部再分散；有则提供，无则不纳入。")

# 四、口径确认
head(doc, "四、口径确认（文字答复即可，无需新序列）")
line(doc, "权益指数是否为全收益口径（分红再投资计入）；债券是否为财富（总值）指数而非净价；商品、黄金是价格口径还是财富口径。")
line(doc, "无风险利率口径：现基线以 1 年期国债到期收益率区间均值作为无风险利率，请确认是否改用 R007 或定期存款利率。")

# 五、已剔除
head(doc, "五、已剔除（不再索取）")
item(doc, "标普500全收益、纳斯达克100：两列数据为空，按要求不纳入海外权益，无需提供。")

# 格式要求
head(doc, "六、交付格式")
line(doc, "宽表，第一列 date 为 YYYY-MM-DD；日频一项一列，月度一项一列。")
line(doc, "月度数据日期标当月最后一个自然日；回测对齐时取当月最后一个交易日。")
line(doc, "缺失值留空，不填 0，不做前向填充；收益率与同比单位为 %，指数为点位。")

sign = doc.add_paragraph(style="Normal")
sign.alignment = WD_ALIGN_PARAGRAPH.RIGHT
sign.paragraph_format.space_before = Pt(16)
set_run_font(sign.add_run("韩煦　12月21日"), "楷体", 12)

doc.save(str(OUT))
print(OUT)
