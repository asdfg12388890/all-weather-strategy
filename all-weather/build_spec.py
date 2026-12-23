# -*- coding: utf-8 -*-
"""生成《全天候策略回测数据需求》精简版 Word 文档。"""

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

OUT = Path(r"C:\Users\Administrator\Doubao\chats\2026-12-01\new-chat\全天候策略回测数据需求.docx")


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


def para(doc, text: str, indent: float = 24, space_before: float = 0, space_after: float = 0):
    p = doc.add_paragraph(style="Normal")
    p.paragraph_format.first_line_indent = Pt(indent)
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    set_run_font(p.add_run(text), "宋体", 12)
    return p


doc = Document()

sec = doc.sections[0]
sec.page_width = Cm(21)
sec.page_height = Cm(29.7)
for attr in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
    setattr(sec, attr, Cm(2.5))

normal = doc.styles["Normal"]
normal.font.name = "Times New Roman"
normal.font.size = Pt(12)
normal.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

title = doc.add_paragraph(style="Title")
title.alignment = WD_ALIGN_PARAGRAPH.CENTER
title.paragraph_format.space_after = Pt(20)
title.paragraph_format.space_before = Pt(0)
set_run_font(title.add_run("全天候策略回测数据需求"), "黑体", 18, bold=True)

para(doc, "回测框架已经搭好，用公开数据能跑通，日频、季度再平衡、不加杠杆。下面五项指数的公开口径不准，想用公司的数据重跑一遍。时间从2013年1月到现在，日频，全收益口径。")

items = [
    ("1．沪深300全收益指数", "（H00300.CSI），或 510300 后复权净值"),
    ("2．中证500全收益指数", "（H00905.CSI），或 510500 后复权净值"),
    ("3．中债-总财富（总值）指数", "（CBA00101.CS），或 511010 后复权净值"),
    ("4．南华商品指数", "（NH0100.NH）"),
    ("5．上海金 AU9999", "（AU9999.SGE），或 518880 后复权净值"),
]

for name, suffix in items:
    p = doc.add_paragraph(style="Normal")
    p.paragraph_format.first_line_indent = Pt(24)
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(0)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    set_run_font(p.add_run(name), "宋体", 12, bold=True)
    set_run_font(p.add_run(suffix), "宋体", 12)

para(doc, "输出一张宽表：第一列 date 写 YYYY-MM-DD，每个指数一列，列名用上面的名称。缺失值留空，不用填0。", space_before=10)
para(doc, "某项要是库里取着不方便，按括号里的替代标的给也行，我在报告里注明口径就行。", space_before=6)

sign = doc.add_paragraph(style="Normal")
sign.alignment = WD_ALIGN_PARAGRAPH.RIGHT
sign.paragraph_format.space_before = Pt(24)
sign.paragraph_format.first_line_indent = Pt(0)
set_run_font(sign.add_run("韩煦　12月17日"), "楷体", 12)

doc.save(str(OUT))
print(OUT)
