# -*- coding: utf-8 -*-
"""《全天候策略数据需求（补充）》精简清单版。"""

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


def para(doc, text, indent=24, size=11, bold=False, before=0, after=0, line=1.35):
    p = doc.add_paragraph(style="Normal")
    p.paragraph_format.first_line_indent = Pt(indent)
    p.paragraph_format.line_spacing = line
    p.paragraph_format.space_before = Pt(before)
    p.paragraph_format.space_after = Pt(after)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    set_run_font(p.add_run(text), "宋体", size, bold=bold)
    return p


def head(doc, text):
    p = doc.add_paragraph(style="Normal")
    p.paragraph_format.first_line_indent = Pt(0)
    p.paragraph_format.line_spacing = 1.35
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(1)
    set_run_font(p.add_run(text), "黑体", 11.5, bold=True)


def item(doc, text, before=2):
    p = doc.add_paragraph(style="Normal")
    p.paragraph_format.first_line_indent = Pt(24)
    p.paragraph_format.line_spacing = 1.35
    p.paragraph_format.space_before = Pt(before)
    p.paragraph_format.space_after = Pt(0)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    set_run_font(p.add_run(text), "宋体", 11)
    return p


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
title.paragraph_format.space_after = Pt(10)
set_run_font(title.add_run("全天候策略数据需求（补充）"), "黑体", 18, bold=True)

head(doc, "一、第一批")
item(doc, "1．五个指数历史前推：沪深300全收益（H00300）、中证500全收益（H00905）、"
          "中债总财富（CBA00101）、南华商品（NH0100）、上海金AU9999，前推至 2002—2004 年。")
item(doc, "2．无风险利率：1 年期国债到期收益率，或 DR007 日均，日频，2005 年起。")

head(doc, "二、第二批")
item(doc, "3．宏观因子：制造业 PMI、工业增加值同比、CPI 同比、PPI 同比、十年期国债收益率、"
          "十年期与一年期期限利差、信用利差。月度为主，利率类日频。")
item(doc, "4．扩池资产：美股标普500 全收益或纳斯达克100；铜沪铜主力（CU0）或 LME 铜；"
          "原油 SC 主力或南华原油指数。日频，2013 年起。")

head(doc, "三、格式")
para(doc, "宽表，第一列 date 为 YYYY-MM-DD，一项一列。缺失留空，不填 0，不做前向填充。", before=2)

sign = doc.add_paragraph(style="Normal")
sign.alignment = WD_ALIGN_PARAGRAPH.RIGHT
sign.paragraph_format.space_before = Pt(16)
set_run_font(sign.add_run("韩煦　12月20日"), "楷体", 12)

doc.save(str(OUT))
print(OUT)
