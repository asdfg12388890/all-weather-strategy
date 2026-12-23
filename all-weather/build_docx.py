# -*- coding: utf-8 -*-
"""生成《全天候策略回测数据需求》Word 文档。"""

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

OUT = Path(r"C:\Users\Administrator\Doubao\chats\2026-12-01\new-chat\全天候策略回测数据需求.docx")


def set_run_font(run, cn_font: str, size: float, bold: bool = False):
    run.font.name = "Times New Roman"
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = None
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), cn_font)
    # 显式置黑
    color = OxmlElement("w:color")
    color.set(qn("w:val"), "000000")
    rpr.append(color)


def body(doc, text: str):
    p = doc.add_paragraph(style="Normal")
    p.paragraph_format.first_line_indent = Pt(24)
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    set_run_font(p.add_run(text), "宋体", 12)
    return p


def heading(doc, text: str):
    p = doc.add_paragraph(style="Heading 1")
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.first_line_indent = Pt(0)
    p.paragraph_format.keep_with_next = True
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    set_run_font(p.add_run(text), "黑体", 16, bold=True)
    return p


def add_page_number(section):
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    set_run_font(run, "宋体", 10.5)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._element.append(fld_begin)
    run._element.append(instr)
    run._element.append(fld_end)


doc = Document()

# 页面设置
sec = doc.sections[0]
sec.page_width = Cm(21)
sec.page_height = Cm(29.7)
for attr in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
    setattr(sec, attr, Cm(2.5))
add_page_number(sec)

# Normal 样式
normal = doc.styles["Normal"]
normal.font.name = "Times New Roman"
normal.font.size = Pt(12)
normal.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

# 标题
title = doc.add_paragraph(style="Title")
title.alignment = WD_ALIGN_PARAGRAPH.CENTER
title.paragraph_format.space_after = Pt(18)
title.paragraph_format.space_before = Pt(0)
set_run_font(title.add_run("全天候策略回测数据需求"), "黑体", 18, bold=True)

body(doc, "按您说的思路，我先搭了一版回测框架，日频、季度再平衡、不加杠杆，用公开数据把流程跑通了。现在缺的是正式口径的数据，下面是我这边需要的东西。哪项库里不好取，麻烦您指个替代口径，我照着接。")

heading(doc, "一、行情数据")
body(doc, "统一日频，2013年1月至今，要全收益口径，含分红和付息再投资。")
body(doc, "沪深300全收益指数，或者510300的后复权净值。这条必须用全收益，价格指数每年会少掉两个点左右的分红，股票端会系统性偏低。")
body(doc, "中证500全收益指数，或者510500的后复权净值。加它主要是让A股内部有风格分散，只放沪深300的话，风险预算会全压在一种风格上。")
body(doc, "中债-总财富（总值）指数。债券是这类策略的主要底仓，权重会占到一半以上，所以口径一定要用总财富指数。实在取不到，退一步用中债10年期国债指数，或者511010的后复权净值。")
body(doc, "南华商品指数。这块想多说一句：期货主力连续合约不能用，换月那个跳空会凭空造出涨跌，回测就不干净了；单一品种也不合适，比如只给铜，代表不了一篮子商品。")
body(doc, "黄金，上海金AU9999，或者518880的后复权净值。")
body(doc, "现金腿，1年期国债收益率，或者DR007的月度均值。用来算超额收益和夏普，也当现金的收益。")

heading(doc, "二、宏观数据")
body(doc, "这部分是后面往四象限和宏观因子上做才用得到，先按月给就行：制造业PMI、CPI同比、PPI同比、M2同比。")
body(doc, "有个细节想确认一下：这几项最好给发布日，或者统计月份和发布日两列都给。按统计月份对齐会有前视偏差，1月的CPI要到2月中才公布，回测等于用了当时还看不到的数。")

heading(doc, "三、格式")
body(doc, "一张宽表最省事，第一列date写YYYY-MM-DD，后面每个资产一列，列名用上面这些名字就行。缺失值留空，别填0，我会按各资产都有数据的区间去对齐。")

heading(doc, "四、优先级")
body(doc, "要是一次拿不全，先给沪深300全收益、中债总财富、南华商品、黄金这四个，够跑一版完整的基线了。中证500和宏观数据可以后面补，不影响先出结果。")

body(doc, "麻烦您看下这个走哪个流程申请，或者直接告诉我从哪个终端导、字段怎么选，我自己导也行。")

sign = doc.add_paragraph(style="Normal")
sign.alignment = WD_ALIGN_PARAGRAPH.RIGHT
sign.paragraph_format.space_before = Pt(18)
sign.paragraph_format.first_line_indent = Pt(0)
set_run_font(sign.add_run("韩煦　12月2日"), "楷体", 12)

doc.save(str(OUT))
print(OUT)
