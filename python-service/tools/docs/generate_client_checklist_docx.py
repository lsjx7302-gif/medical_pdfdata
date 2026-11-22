"""Generate the focused client confirmation checklist as a Word document.

Run from the repository root:
    .venv/Scripts/python.exe python-service/tools/docs/generate_client_checklist_docx.py
"""

from pathlib import Path
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


OUTPUT = Path(__file__).resolve().parents[3] / "docs" / "病例项目甲方确认清单.docx"

ACCENT = "0B6B5E"
ACCENT_DARK = "084C43"
INK = "162622"
MUTED = "5B6F69"
LINE = "D3E0DB"
ACCENT_SOFT = "E4F2EE"
AMBER = "985812"
AMBER_SOFT = "F7ECDC"
WHITE = "FFFFFF"


def set_run_font(run, size=10.5, bold=False, color=INK, name="微软雅黑"):
    run.font.name = name
    run.font.size = Pt(size)
    run.bold = bold
    run.font.color.rgb = RGBColor.from_string(color)
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), name)
    rfonts.set(qn("w:ascii"), name)
    rfonts.set(qn("w:hAnsi"), name)


def shade(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    for existing in tc_pr.findall(qn("w:shd")):
        tc_pr.remove(existing)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_cell_margins(cell, top=90, left=110, bottom=90, right=110):
    tc_pr = cell._tc.get_or_add_tcPr()
    margins = tc_pr.first_child_found_in("w:tcMar")
    if margins is None:
        margins = OxmlElement("w:tcMar")
        tc_pr.append(margins)
    for edge, value in (("top", top), ("left", left),
                        ("bottom", bottom), ("right", right)):
        node = margins.find(qn(f"w:{edge}"))
        if node is None:
            node = OxmlElement(f"w:{edge}")
            margins.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def repeat_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    header = OxmlElement("w:tblHeader")
    header.set(qn("w:val"), "true")
    tr_pr.append(header)


def add_bottom_border(paragraph, color=LINE, size=6, space=4):
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), str(size))
    bottom.set(qn("w:space"), str(space))
    bottom.set(qn("w:color"), color)
    p_bdr.append(bottom)
    p_pr.append(p_bdr)


def add_page_field(paragraph):
    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = "PAGE"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    run._r.append(begin)
    run._r.append(instr)
    run._r.append(end)


def set_cell_text(cell, text, size=9, bold=False, color=INK):
    cell.text = ""
    paragraph = cell.paragraphs[0]
    paragraph.paragraph_format.space_before = Pt(1)
    paragraph.paragraph_format.space_after = Pt(1)
    paragraph.paragraph_format.line_spacing = 1.25
    set_run_font(paragraph.add_run(text), size=size, bold=bold, color=color)


def add_body(doc, text, size=10.5, color=INK, space_after=4):
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(space_after)
    paragraph.paragraph_format.line_spacing = 1.35
    set_run_font(paragraph.add_run(text), size=size, color=color)
    return paragraph


def add_bullet(doc, text, size=10.5, color=INK):
    paragraph = doc.add_paragraph(style="List Bullet")
    paragraph.paragraph_format.space_after = Pt(2)
    paragraph.paragraph_format.line_spacing = 1.3
    set_run_font(paragraph.add_run(text), size=size, color=color)
    return paragraph


def add_check(doc, text, size=10.5):
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(2)
    paragraph.paragraph_format.line_spacing = 1.3
    set_run_font(paragraph.add_run("□  "), size=size, color=ACCENT)
    set_run_font(paragraph.add_run(text), size=size)
    return paragraph


def add_section_heading(doc, number, title, subtitle=""):
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(14)
    paragraph.paragraph_format.space_after = Pt(2)
    set_run_font(paragraph.add_run(f"{number}  "), size=10, bold=True, color=ACCENT)
    set_run_font(paragraph.add_run(title), size=14, bold=True, color=ACCENT_DARK)
    add_bottom_border(paragraph, color=ACCENT, size=8, space=4)
    if subtitle:
        paragraph = doc.add_paragraph()
        paragraph.paragraph_format.space_after = Pt(6)
        set_run_font(paragraph.add_run(subtitle), size=9.5, color=MUTED)


def add_callout(doc, text, warn=False):
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = table.cell(0, 0)
    shade(cell, AMBER_SOFT if warn else ACCENT_SOFT)
    set_cell_margins(cell, top=120, left=160, bottom=120, right=160)
    cell.text = ""
    paragraph = cell.paragraphs[0]
    paragraph.paragraph_format.line_spacing = 1.35
    set_run_font(
        paragraph.add_run(text),
        size=9.5,
        color=AMBER if warn else ACCENT_DARK,
    )
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def add_question_table(doc, rows):
    headers = ["#", "需要确认的问题", "为什么现在要定", "建议默认"]
    widths = [0.9, 6.0, 5.0, 5.1]
    table = doc.add_table(rows=1, cols=4)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    table.autofit = False

    header_row = table.rows[0]
    repeat_header(header_row)
    for index, header in enumerate(headers):
        cell = header_row.cells[index]
        cell.width = Cm(widths[index])
        shade(cell, ACCENT)
        set_cell_margins(cell)
        set_cell_text(cell, header, size=9, bold=True, color=WHITE)

    for row_index, (number, question, why, default) in enumerate(rows):
        row = table.add_row()
        values = [number, question, why, default]
        for index, value in enumerate(values):
            cell = row.cells[index]
            cell.width = Cm(widths[index])
            set_cell_margins(cell)
            if row_index % 2 == 1:
                shade(cell, "F6F9F7")
            if index == 3:
                shade(cell, ACCENT_SOFT)
            set_cell_text(
                cell,
                value,
                size=9,
                bold=(index == 1),
                color=ACCENT_DARK if index == 3 else INK,
            )


def build():
    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(1.8)
    section.left_margin = Cm(2.0)
    section.right_margin = Cm(2.0)

    normal = doc.styles["Normal"]
    normal.font.name = "微软雅黑"
    normal.font.size = Pt(10.5)
    normal_rpr = normal.element.get_or_add_rPr()
    normal_rfonts = normal_rpr.find(qn("w:rFonts"))
    if normal_rfonts is None:
        normal_rfonts = OxmlElement("w:rFonts")
        normal_rpr.append(normal_rfonts)
    normal_rfonts.set(qn("w:eastAsia"), "微软雅黑")
    normal.paragraph_format.line_spacing = 1.35
    normal.paragraph_format.space_after = Pt(4)

    header = section.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    set_run_font(header.add_run("病例项目 · 甲方沟通"), size=8.5, color=MUTED)

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.LEFT
    set_run_font(footer.add_run("病例项目 · v1.1 · 2026-11-19    "), size=8, color=MUTED)
    set_run_font(footer.add_run("第 "), size=8, color=MUTED)
    add_page_field(footer)
    set_run_font(footer.add_run(" 页"), size=8, color=MUTED)

    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(6)
    paragraph.paragraph_format.space_after = Pt(0)
    set_run_font(paragraph.add_run("病例结构化项目 · 甲方沟通"), size=9, bold=True, color=ACCENT)

    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(2)
    paragraph.paragraph_format.space_after = Pt(4)
    set_run_font(paragraph.add_run("甲方确认清单"), size=24, bold=True, color=INK)

    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(8)
    set_run_font(
        paragraph.add_run(
            "当前系统已有 10 份样例病例，支持查看、审核、管理三类角色；"
            "术语审核结论会沉淀，并在后续抽取中复用。本次会议只聚焦以下问题。"
        ),
        size=10.5,
        color=MUTED,
    )

    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(10)
    add_bottom_border(paragraph, color=ACCENT, size=12, space=6)
    set_run_font(
        paragraph.add_run("版本 v1.1    ·    2026-11-19    ·    用途：需求 / 验收沟通"),
        size=8.5,
        color=MUTED,
    )

    add_section_heading(doc, "00", "本次会议要确认的 4 件事")
    for index, text in enumerate([
        "使用对象与账号：谁查看、谁审核、谁管理，是否分账号。",
        "审核责任：谁审术语、诊断、血压、检验，多久处理一次。",
        "病例数量：能否提供更多脱敏病例，覆盖真实模板和扫描件。",
        "术语与编码权威：谁最终确认概念和编码，采用什么标准。",
    ], start=1):
        paragraph = doc.add_paragraph()
        paragraph.paragraph_format.space_after = Pt(2)
        set_run_font(paragraph.add_run(f"{index}.  "), size=10.5, bold=True, color=ACCENT)
        set_run_font(paragraph.add_run(text), size=10.5)

    add_section_heading(
        doc, "01", "4 个核心问题",
        "其余细节可以等系统产出后再提优化意见。",
    )
    add_question_table(doc, [
        (
            "01",
            "谁使用这套系统？查看、审核、管理是否必须分账号？",
            "决定角色模型和前端页面。当前系统支持查看、审核、管理三类角色。",
            "先设查看（VIEWER）/ 审核（REVIEWER）/ 管理（ADMIN）三类账号，试点科室小范围使用。",
        ),
        (
            "02",
            "谁负责审核术语、诊断、血压和检验？多久处理一次？",
            "审核结论会沉淀并影响后续抽取；需要明确责任人，而不是由技术人员代审。",
            "1–2 名临床/病案审核员 + 1 名管理员；每日或每周固定时段处理。",
        ),
        (
            "03",
            "能否多提供一些病例？",
            "当前只有 10 份样例；更多真实病例能暴露模板、扫描件和术语差异，直接影响规则覆盖和验收可信度。",
            "先提供 20–50 份脱敏病例，覆盖不同科室、模板和扫描件，并附简单标注。",
        ),
        (
            "04",
            "术语和编码的最终权威是谁？",
            "系统会把自动通过和不确定术语都放进待确认队列；需要明确谁有权确认和修改。",
            "由甲方临床/编码负责人最终确认；疾病以 ICD-11 为准，检验采用 LOINC 2.80。",
        ),
    ])

    add_section_heading(
        doc, "02", "术语、编码与审核",
        "术语不需要在会上逐条定编码，重点确认审核责任和规则。",
    )
    for text in [
        "疾病编码以 ICD-11 为唯一外部准入吗？ICD-10 是否也要输出？",
        "检验 LOINC 2.80 是否满足？是否需要 SNOMED CT、国家或省级编码？",
        "术语概念库由谁维护？新增概念/别名的审批流程是什么？",
        "审核责任人是谁？每日/每周审核量和时限？是否需要双人复核？",
        "“不映射/驳回”的适用规则是什么？驳回后是否还需要出现在报表？",
        "系统自动通过的术语也要医护确认，是否认可这一流程？",
        "审核结论是否允许后续修改？如何留痕和追溯？",
    ]:
        add_bullet(doc, text, size=10.2)

    add_callout(
        doc,
        "术语不需要在会上逐条定编码。系统会把“不确定”和“系统自动通过但未经医护确认”的术语"
        "统一放入待确认队列；医护审核通过后结论会沉淀，后续同一术语自动复用。"
        "本次只需确认审核责任人和审批规则。",
    )

    add_section_heading(
        doc, "03", "权限与账号",
        "审核和查看是否必须不同账号，是本次要确认的重点。",
    )
    for text in [
        "谁使用：临床医生、编码员、质控、科研、管理员？各自最常做什么？",
        "查看和审核是否必须不同账号？是否需要科室/患者范围隔离？",
        "是否需要管理员创建/停用账号、修改角色、重置密码？",
        "是否接入院内账号、SSO 或 LDAP？账号由谁发放？",
        "审核任务是否需要管理员指派，还是审核员自行认领？",
        "是否需要审计日志查询和导出？保留多久？",
    ]:
        add_bullet(doc, text, size=10.2)

    add_section_heading(
        doc, "04", "需要甲方准备",
        "这些材料直接决定后续开发和验收。",
    )
    for text in [
        "20–50 份脱敏病例，覆盖不同科室、模板和扫描件",
        "试点人员名单、角色、使用场景及账号来源/权限要求（院内账号、SSO、科室范围）",
        "术语/编码最终负责人和审核审批规则",
    ]:
        add_check(doc, text, size=10)

    doc.add_page_break()
    add_section_heading(
        doc, "05", "会议决策记录",
        "每条结论写清负责人和截止时间；未形成结论的按建议默认推进。",
    )
    headers = ["#", "议题", "甲方结论", "负责人", "截止时间"]
    widths = [0.9, 4.2, 6.1, 2.9, 2.9]
    table = doc.add_table(rows=1, cols=5)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    table.autofit = False
    header_row = table.rows[0]
    repeat_header(header_row)
    for index, header_text in enumerate(headers):
        cell = header_row.cells[index]
        cell.width = Cm(widths[index])
        shade(cell, ACCENT)
        set_cell_margins(cell)
        set_cell_text(cell, header_text, size=9, bold=True, color=WHITE)

    for row_index, (number, topic) in enumerate([
        ("01", "使用对象与账号"),
        ("02", "审核责任人与时限"),
        ("03", "病例数量与样例"),
        ("04", "术语与编码权威"),
        ("05", "权限与数据范围"),
        ("06", "术语审核规则"),
    ]):
        row = table.add_row()
        for index, value in enumerate([number, topic, "", "", ""]):
            cell = row.cells[index]
            cell.width = Cm(widths[index])
            set_cell_margins(cell, top=130, bottom=130)
            if row_index % 2 == 1:
                shade(cell, "F6F9F7")
            set_cell_text(cell, value, size=9, bold=(index == 1))

    add_callout(
        doc,
        "会后备忘录：我方在 2 个工作日内发出会议纪要；甲方按约定时间提供病例、试点账号和审核规则。",
        warn=True,
    )

    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(16)
    add_bottom_border(paragraph, color=LINE, size=6, space=4)
    set_run_font(
        paragraph.add_run("本清单用于会议确认，不替代正式需求规格说明书。"),
        size=8.5,
        color=MUTED,
    )

    doc.core_properties.title = "病例项目甲方确认清单"
    doc.core_properties.subject = "甲方沟通与需求确认"
    doc.core_properties.author = "病例项目组"
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUTPUT)
    print(f"generated: {OUTPUT} ({OUTPUT.stat().st_size} bytes)")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        OUTPUT = Path(sys.argv[1])
    build()
