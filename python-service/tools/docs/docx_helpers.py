"""Shared python-docx helpers for the project documents."""

from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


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


def prevent_row_split(row):
    tr_pr = row._tr.get_or_add_trPr()
    split = OxmlElement("w:cantSplit")
    tr_pr.append(split)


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


def add_subheading(doc, number, title):
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(10)
    paragraph.paragraph_format.space_after = Pt(3)
    set_run_font(paragraph.add_run(f"{number}  "), size=9, bold=True, color=ACCENT)
    set_run_font(paragraph.add_run(title), size=11, bold=True, color=ACCENT_DARK)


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


def add_table(
        doc, headers, rows, widths, header_fill=ACCENT, font_size=8.6,
        status_index=None, status_colors=None, bold_indexes=()):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    table.autofit = False

    header_row = table.rows[0]
    repeat_header(header_row)
    for index, header in enumerate(headers):
        cell = header_row.cells[index]
        cell.width = Cm(widths[index])
        shade(cell, header_fill)
        set_cell_margins(cell)
        set_cell_text(cell, header, size=font_size, bold=True, color=WHITE)

    for row_index, values in enumerate(rows):
        row = table.add_row()
        prevent_row_split(row)
        for index, value in enumerate(values):
            cell = row.cells[index]
            cell.width = Cm(widths[index])
            set_cell_margins(cell)
            if row_index % 2 == 1:
                shade(cell, "F6F9F7")
            text_color = INK
            if status_index is not None and index == status_index and status_colors:
                fill, text_color = status_colors.get(value, ("EEF1F0", MUTED))
                shade(cell, fill)
            set_cell_text(
                cell,
                value,
                size=font_size,
                bold=(index in bold_indexes),
                color=text_color,
            )
    return table
