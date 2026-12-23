# -*- coding: utf-8 -*-
"""生成《全天候策略一页说明》——口头汇报提词用，控制在一页。"""

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

OUT = Path(r"C:\Users\Administrator\Doubao\chats\2026-12-01\new-chat\全天候策略一页说明.docx")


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


def q(doc, text):
    """小标题：领导会问的那句话。"""
    p = doc.add_paragraph(style="Normal")
    pf = p.paragraph_format
    pf.first_line_indent = Pt(0)
    pf.space_before = Pt(7)
    pf.space_after = Pt(2)
    pf.line_spacing = 1.0
    pf.keep_with_next = True
    font(p.add_run(text), "黑体", 11.5, bold=True)
    return p


def body(doc, text):
    p = doc.add_paragraph(style="Normal")
    pf = p.paragraph_format
    pf.first_line_indent = Pt(22)
    pf.line_spacing = 1.35
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    font(p.add_run(text), "宋体", 11)
    return p


def build():
    doc = Document()

    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2.0)
    sec.bottom_margin = Cm(2.0)
    sec.left_margin = Cm(2.4)
    sec.right_margin = Cm(2.4)

    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(11)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")

    # 标题
    p = doc.add_paragraph(style="Normal")
    pf = p.paragraph_format
    pf.first_line_indent = Pt(0)
    pf.space_before = Pt(0)
    pf.space_after = Pt(2)
    pf.line_spacing = 1.0
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    font(p.add_run("全天候策略：一页说明"), "黑体", 18, bold=True)

    p = doc.add_paragraph(style="Normal")
    pf = p.paragraph_format
    pf.first_line_indent = Pt(0)
    pf.space_before = Pt(0)
    pf.space_after = Pt(8)
    pf.line_spacing = 1.0
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    font(p.add_run("2006 年 1 月—2026 年 10 月｜5032 个交易日｜公司指数数据｜韩煦  12 月 21 日"), "宋体", 9.5)

    q(doc, "一、这是什么东西")
    body(doc, "一句话：它不预测市场。经济增长和通胀各有好坏，一共四种天气，"
              "我事先把风险平均铺在四种天气上，所以不管来哪种天气，都不会被单一资产打死。"
              "桥水 1996 年给达里奥家族信托做的就是这个，后来成了全球最大的对冲基金之一。")

    q(doc, "二、具体三步")
    body(doc, "第一步，选五个东西：沪深 300、中证 500、债券、商品、黄金。"
              "股票要两种，是为了不押注到底大盘还是中盘更好；商品和黄金是为了对冲通胀。")
    body(doc, "第二步是关键：不平均分钱，平均分风险。债券很稳，所以给它近六成的钱；股票很颠，只给一成多。"
              "钱分得很不均，但目的不是多买债券，是让它把整个组合的波动压下来。")
    body(doc, "第三步，每季度检查一次，哪个涨多了、哪个跌多了，把比例拉回目标。这叫再平衡。")

    q(doc, "三、凭什么这么配")
    body(doc, "老办法是 60% 股票、40% 债券，看着很分散。但股票波动是债券的二十多倍，"
              "算下来这个组合九成以上的风险其实全来自股票那部分。股票一跌，40% 的债券根本拉不住。")
    body(doc, "按风险分配的思路，是不让任何一类资产独占风险：另外四类——沪深300、中证500、商品、黄金，"
              "每一类都承担 22.7% 到 26.1% 的风险；债券拿走近六成的钱，却只贡献约 0.8% 的风险，它负责把整体波动压住。")

    q(doc, "四、跑出来什么结果")
    body(doc, "基线五资产年化 7.17%，波动 5.46%，夏普 0.87，最大回撤 -16.34%。扩入沪铜、豆粕再叠一层趋势过滤后的推荐版，"
              "年化 7.20%，波动 5.13%，夏普 0.93，最大回撤 -13.85%。")
    body(doc, "同期 60% 股 40% 债的组合年化 8.13%，最大回撤 -63.40%；只买沪深300 年化 9.91%，最大回撤 -72.04%。")
    body(doc, "收益比两类基准低一点，但波动只有股票的五分之一、最惨回撤不到股票的四分之一。这是它唯一的价值，也是全部的价值。")

    q(doc, "五、什么时候会失灵")
    body(doc, "2008 年金融危机，60/40 亏 56.64%、沪深300 亏 65.61%，本策略全年只回撤 8.49%；"
              "2018 年、2022 年股债双杀，策略分别 +1.60%、+1.99%，同期 60/40 都是两位数亏损。"
              "样本已经覆盖 2008 危机、2015 股灾、2018 和 2022 几段逆风。")
    body(doc, "要说清楚的局限：样本里债券仍占近六成，低利率环境下它把整体波动压得很低；"
              "夏普是按 1 年期国债均值 2.41% 扣的无风险收益算的，海外同类研究一般在 0.5 到 0.8。")

    q(doc, "六、最后推荐哪一版")
    body(doc, "推荐版是七资产（沪深300、中证500、国债、黄金、南华商品、沪铜、豆粕）加趋势过滤：股票跌破 200 日均线时权益仓位收到四成，"
              "不加杠杆。扩池是两段行情都成立的分散改善；趋势主要负责危机段压回撤，属于右侧择时。")
    body(doc, "另外两条路试过但没采纳：加到 1.2 倍杠杆没看出收益增益、换手翻倍；按 PMI/CPI 分四象限挪预算也没有明显改善。"
              "趋势在震荡市会反复止损磨损，要样本外再验证；期权做尾部对冲缺数据，放下一步。")

    q(doc, "七、还差什么")
    body(doc, "信用利差已前推到 2006 年、工业增加值缺口补全、新增 M2，但 PMI、CPI、M2、工业增加值仍 2008 年起才连续且是月度，"
              "因子层面风险平价样本偏短；下一步把因子序列前推更长，在增长、通胀、利率、信用层面做风险平价，"
              "再把原油等样本拉长后纳入对照，最后上模拟盘看真实成本。")

    # 页码
    footer = sec.footer
    fp = footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = fp.add_run()
    for instr in ("begin", "PAGE", "end"):
        el = OxmlElement("w:fldChar" if instr != "PAGE" else "w:instrText")
        if instr == "PAGE":
            el.set(qn("xml:space"), "preserve")
            el.text = " PAGE "
        else:
            el.set(qn("w:fldCharType"), instr)
        r._r.append(el)
    font(r, "宋体", 9)

    doc.save(OUT)
    print("saved:", OUT)


if __name__ == "__main__":
    build()
