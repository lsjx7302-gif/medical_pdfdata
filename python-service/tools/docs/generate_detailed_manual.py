from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


# Derived rather than hardcoded: the manual prints the project location, and a
# literal path goes stale as soon as the checkout moves.
PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT = Path("output/医疗PDF结构化与术语标准化系统_详细说明书.docx")
BLUE = "2E74B5"
DARK_BLUE = "1F4D78"
LIGHT_BLUE = "E8EEF5"
LIGHT_GRAY = "F2F4F7"
INK = "243447"


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def set_cell_margins(cell, top=90, start=120, bottom=90, end=120):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for edge, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        tag = "w:" + edge
        node = tc_mar.find(qn(tag))
        if node is None:
            node = OxmlElement(tag)
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_repeat_table_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)


def set_table_widths(table, widths):
    table.autofit = False
    for row in table.rows:
        for index, width in enumerate(widths):
            row.cells[index].width = Inches(width)
            tc_pr = row.cells[index]._tc.get_or_add_tcPr()
            tc_w = tc_pr.first_child_found_in("w:tcW")
            if tc_w is None:
                tc_w = OxmlElement("w:tcW")
                tc_pr.append(tc_w)
            tc_w.set(qn("w:w"), str(int(width * 1440)))
            tc_w.set(qn("w:type"), "dxa")
    tbl_pr = table._tbl.tblPr
    tbl_w = tbl_pr.first_child_found_in("w:tblW")
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        tbl_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), str(int(sum(widths) * 1440)))
    tbl_w.set(qn("w:type"), "dxa")


def font_run(run, name="Microsoft YaHei", size=None, bold=None, color=None):
    run.font.name = name
    run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), name)
    run._element.get_or_add_rPr().rFonts.set(qn("w:ascii"), name)
    run._element.get_or_add_rPr().rFonts.set(qn("w:hAnsi"), name)
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def add_text(doc, text, bold_prefix=None):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.25
    if bold_prefix and text.startswith(bold_prefix):
        r1 = p.add_run(bold_prefix)
        font_run(r1, bold=True, color=INK)
        r2 = p.add_run(text[len(bold_prefix):])
        font_run(r2)
    else:
        font_run(p.add_run(text))
    return p


def add_bullets(doc, items):
    for item in items:
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.left_indent = Inches(0.375)
        p.paragraph_format.first_line_indent = Inches(-0.188)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.line_spacing = 1.25
        font_run(p.add_run(item))


def add_steps(doc, items):
    for item in items:
        p = doc.add_paragraph(style="List Number")
        p.paragraph_format.left_indent = Inches(0.375)
        p.paragraph_format.first_line_indent = Inches(-0.188)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.line_spacing = 1.25
        font_run(p.add_run(item))


def add_code(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Inches(0.25)
    p.paragraph_format.right_indent = Inches(0.25)
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(8)
    p.paragraph_format.line_spacing = 1.05
    p_pr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), "F6F8FA")
    p_pr.append(shd)
    for line in text.splitlines():
        r = p.add_run(line)
        font_run(r, name="Consolas", size=9)
        r.add_break()
    return p


def add_callout(doc, label, text, fill=LIGHT_BLUE):
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_widths(table, [6.5])
    cell = table.cell(0, 0)
    set_cell_shading(cell, fill)
    set_cell_margins(cell, 140, 180, 140, 180)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run(label + "：")
    font_run(r, bold=True, color=DARK_BLUE)
    font_run(p.add_run(text))
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def add_table(doc, headers, rows, widths):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.rows[0]._tr.get_or_add_trPr()
    set_repeat_table_header(table.rows[0])
    for i, header in enumerate(headers):
        cell = table.rows[0].cells[i]
        set_cell_shading(cell, LIGHT_BLUE)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0)
        font_run(p.add_run(str(header)), size=9.5, bold=True, color=DARK_BLUE)
        set_cell_margins(cell)
    for row in rows:
        cells = table.add_row().cells
        for i, value in enumerate(row):
            cells[i].vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p = cells[i].paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.1
            font_run(p.add_run(str(value)), size=9.2)
            set_cell_margins(cells[i])
    set_table_widths(table, widths)
    doc.add_paragraph().paragraph_format.space_after = Pt(3)
    return table


def add_heading(doc, text, level=1):
    p = doc.add_heading(text, level=level)
    p.paragraph_format.keep_with_next = True
    return p


def add_page_number(paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = paragraph.add_run("第 ")
    font_run(run, size=9, color="666666")
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    paragraph._p.append(fld)
    run2 = paragraph.add_run(" 页")
    font_run(run2, size=9, color="666666")


def configure_document(doc):
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    section.top_margin = Inches(0.85)
    section.bottom_margin = Inches(0.8)
    section.left_margin = Inches(1.0)
    section.right_margin = Inches(1.0)
    section.header_distance = Inches(0.35)
    section.footer_distance = Inches(0.35)

    normal = doc.styles["Normal"]
    normal.font.name = "Microsoft YaHei"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = RGBColor.from_string(INK)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.25

    for style_name in ("List Bullet", "List Number"):
        style = doc.styles[style_name]
        style.font.name = "Microsoft YaHei"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        style.font.size = Pt(10.5)

    settings = {
        "Title": (28, DARK_BLUE, 0, 12),
        "Heading 1": (16, BLUE, 18, 10),
        "Heading 2": (13, BLUE, 14, 7),
        "Heading 3": (11.5, DARK_BLUE, 10, 5),
    }
    for name, (size, color, before, after) in settings.items():
        style = doc.styles[name]
        style.font.name = "Microsoft YaHei"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        style.font.size = Pt(size)
        style.font.color.rgb = RGBColor.from_string(color)
        style.font.bold = True
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)

    header = section.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    font_run(header.add_run("医疗PDF结构化与术语标准化系统｜详细说明书"), size=8.5, color="7A8793")
    add_page_number(section.footer.paragraphs[0])


def build():
    doc = Document()
    configure_document(doc)

    # Cover
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(110)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    font_run(p.add_run("项目详细说明书"), size=13, bold=True, color=BLUE)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(8)
    font_run(p.add_run("医疗PDF结构化与术语标准化系统"), size=28, bold=True, color=DARK_BLUE)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(54)
    font_run(p.add_run("从病历PDF到结构化数据库与标准医学概念"), size=14, color="53697A")
    add_callout(doc, "文档定位", "面向项目使用者、管理人员、医务人员和开发人员。即使不了解编程，也可以借助本说明书理解系统做什么、怎么运行、术语如何映射、数据库如何保存，以及哪些结果需要人工确认。", fill="EDF4F8")
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(60)
    font_run(p.add_run(f"项目目录：{PROJECT_ROOT}"), size=10, color="666666")
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    font_run(p.add_run("文档版本：V1.0｜更新日期：2026年7月"), size=10, color="666666")
    doc.add_page_break()

    add_heading(doc, "阅读指南", 1)
    add_text(doc, "如果只想了解项目用途，建议阅读第1～3章；如果要维护医学标准库，重点阅读第8～14章；如果要部署和排错，重点阅读第15～19章。")
    add_table(doc, ["读者", "建议重点"], [
        ["普通使用者", "项目概览、运行步骤、结果怎么看、常见问题"],
        ["医务人员/审核人员", "术语映射、置信度、审核队列、标准库维护规则"],
        ["数据管理人员", "数据库结构、时间与指标关联、数据质量与隐私"],
        ["开发人员", "目录结构、处理流程、规则引擎、扩展和测试"],
    ], [1.6, 4.9])

    add_heading(doc, "目录", 1)
    toc = [
        "1. 项目概览", "2. 用一句话理解系统", "3. 完整处理流程", "4. 项目目录与组件",
        "5. PDF解析与OCR", "6. 医疗信息结构化抽取", "7. 时间与指标数据关联",
        "8. 为什么需要医学术语标准化", "9. 本地标准概念库", "10. 同义词和别名库",
        "11. 术语预处理规则", "12. 六级术语匹配", "13. 复合术语与检验指标拆分",
        "14. 置信度和人工审核", "15. MySQL数据库设计", "16. 数据写入与检索",
        "17. 运行方法", "18. 输出结果解释", "19. 常见故障与解决办法",
        "20. 数据质量、安全与隐私", "21. V1标准库建设计划", "22. 测试与验收",
        "附录A. JSON示例", "附录B. SQL查询示例", "附录C. 常用术语解释"
    ]
    add_bullets(doc, toc)
    doc.add_page_break()

    add_heading(doc, "1. 项目概览", 1)
    add_text(doc, "本项目用于批量读取医院病历PDF，将原本只能由人阅读的长篇文字，转换成计算机可以查询、统计和分析的结构化数据。系统重点处理患者基本信息、主诉、诊断、血压记录、时间、科室、检验指标和医学术语标准化。")
    add_text(doc, "传统病历中的同一含义可能写成多种形式。例如“原发性高血压”“高血压病”“HTN”和“EH”表达接近，但不能简单把原文全部替换成一个词。本项目会保留病历原词，同时把它们关联到统一的本地概念。")
    add_callout(doc, "重要原则", "原文永远保留；标准化结果作为新增关联保存。系统不会悄悄修改医生原始记录。")
    add_heading(doc, "1.1 项目解决的主要问题", 2)
    add_bullets(doc, [
        "PDF格式不统一：有的PDF包含文字层，有的是扫描图片。",
        "医院模板不统一：姓名、主诉、诊断、血压等字段标题和位置不同。",
        "同一个医学概念有多个名字、缩写和OCR错误。",
        "一个病历中可能有多个时间点、多个血压和多次入院记录。",
        "低质量识别结果不能直接进入数据库，需要置信度和人工审核。",
        "需要保留原文、结构化结果、标准概念和审核证据，便于追溯。",
    ])
    add_heading(doc, "1.2 当前已实现与尚未完成", 2)
    add_table(doc, ["范围", "当前状态", "说明"], [
        ["PDF文字提取与OCR", "已实现", "逐页比较文字层和OCR质量，选择较好的文本"],
        ["患者、主诉、诊断、血压抽取", "已实现", "规则优先，大模型兜底"],
        ["时间与血压关联", "已实现", "保存检测时间、阶段、上下文和置信度"],
        ["本地概念与别名库", "已实现基础框架", "已覆盖优先20项和23种单位，尚非全量标准库"],
        ["六级术语匹配", "已实现", "模糊匹配不能单独自动编码"],
        ["人工审核队列", "已实现", "支持待审核、通过、纠正和拒绝"],
        ["完整ICD/LOINC/SNOMED发布包", "未内置", "需取得合法版本后导入并由专业人员核验"],
    ], [1.6, 1.4, 3.5])

    add_heading(doc, "2. 用一句话理解系统", 1)
    add_code(doc, "病历PDF → 读取文字/OCR → 分块 → 规则抽取 → 必要时模型补充\n→ 合并去重 → 医学术语标准化 → 置信度判断 → JSON/CSV/MySQL")
    add_text(doc, "可以把系统想象成一个“病历整理员”：先看懂PDF，把有用信息摘出来，再把不同写法放到统一分类中。遇到不确定内容时，它不会强行做决定，而是放到人工审核队列。")

    add_heading(doc, "3. 完整处理流程", 1)
    add_steps(doc, [
        "读取输入路径。可以处理一个PDF，也可以批量处理data/raw/pdf目录中的全部PDF。",
        "逐页提取PDF文字。如果文字质量太差，则将该页转成高清图片并执行中文OCR。",
        "把整篇病历切成带重叠的小文本块，避免内容过长，也避免字段被切断后完全丢失。",
        "使用正则表达式和章节规则抽取姓名、性别、年龄、主诉、诊断、入院情况和血压。",
        "规则没有抽到目标字段时，才调用SiliconFlow接口上的Qwen模型，并要求它输出固定JSON。",
        "把多个文本块的结果合并，对诊断、血压和检验结果去重。",
        "对诊断、症状和检验名称执行术语预处理与六级映射。",
        "根据词面、上下文、类型和编码核验结果计算置信度。",
        "高置信度且满足安全条件的结果自动通过；不确定结果进入人工审核。",
        "保存JSON和CSV，并把原文、患者、诊断、指标、术语映射和审核任务写入MySQL。",
    ])
    add_heading(doc, "3.1 为什么采用“规则优先，模型兜底”", 2)
    add_text(doc, "姓名、日期、血压等字段有明确格式，使用规则更快、更稳定，也便于解释。大模型适合处理不规则叙述，但运行慢，而且可能产生不可靠内容。因此系统优先使用确定性规则，只有必要时才调用模型。")

    add_heading(doc, "4. 项目目录与组件", 1)
    add_table(doc, ["路径", "作用", "普通理解"], [
        ["main.py", "程序入口与结果保存", "总开关"],
        ["core/ingest/pdf_parser.py", "PDF文字与OCR", "把PDF变成文字"],
        ["core/ingest/chunker.py", "文本分块", "把长病历切成小段"],
        ["core/extraction/", "字段抽取与血压识别", "从文字中找关键信息"],
        ["core/extraction/fusion.py", "结果合并去重", "把小段结果重新拼起来"],
        ["core/knowledge/terminology.py", "医学术语预处理与映射", "把不同写法关联到统一概念"],
        ["db/mysql_client.py", "建表、写入、审核", "把结果放进数据库"],
        ["assets/terminology", "概念、别名和单位目录", "标准词典"],
        ["tests", "自动化测试", "防止修改后旧功能坏掉"],
    ], [2.0, 2.5, 2.0])

    add_heading(doc, "5. PDF解析与OCR", 1)
    add_heading(doc, "5.1 两类PDF", 2)
    add_bullets(doc, [
        "文字型PDF：可以直接复制文字，优先读取文字层。",
        "扫描型PDF：页面实际上是图片，需要OCR把图片变成文字。",
    ])
    add_heading(doc, "5.2 页面质量选择", 2)
    add_text(doc, "系统不会盲目相信PDF自带文字。它会检查文字长度、中文比例、医疗关键词和乱码情况。若质量不足，就对该页执行OCR，再比较两种结果，保留质量更高的一份。")
    add_heading(doc, "5.3 OCR的局限", 2)
    add_text(doc, "OCR可能把“高血压”识别成乱码，把“WBC”识别成“W B C”，把全角斜线识别成“／”。因此后续还需要字符规范化、OCR错误库和人工审核。扫描清晰度越低，最终效果越不稳定。")

    add_heading(doc, "6. 医疗信息结构化抽取", 1)
    add_heading(doc, "6.1 固定输出结构", 2)
    add_table(doc, ["字段", "含义", "示例"], [
        ["name", "姓名或脱敏姓名", "张*三"], ["gender", "性别", "男"], ["age", "年龄", "65岁"],
        ["chief_complaint", "患者就诊的主要原因", "胸痛3天"],
        ["diagnoses", "不同类型和时间的诊断列表", "入院诊断：冠心病"],
        ["blood_pressure_records", "所有可识别的血压事件", "2026-07-20 140/90mmHg"],
        ["lab_results", "检验项目、数值和单位", "葡萄糖 7.2 mmol/L"],
        ["normalized_terms", "术语映射与审核信息", "HTN → LC-DIS-000001"],
    ], [1.6, 2.7, 2.2])
    add_heading(doc, "6.2 血压识别", 2)
    add_text(doc, "系统支持120/80、120／80mmHg、收缩压120舒张压80，以及125-140/60-65mmHg等写法。识别后会检查合理范围，并要求收缩压大于舒张压。")
    add_heading(doc, "6.3 血压阶段", 2)
    add_table(doc, ["标准阶段", "可能出现的原文"], [
        ["入院时", "入院时、入院情况、入院查体"], ["治疗后", "治疗后、经治疗、用药后、复查"],
        ["目前情况", "目前、当前血压"], ["出院时", "出院前、出院情况"],
        ["动态血压", "动态血压、24小时动态血压"], ["来源待确认", "无法从上下文确定"],
    ], [2.0, 4.5])
    add_callout(doc, "防误识别", "“建议监测血压”属于医嘱，不是患者真实测量值；系统会尽量排除这类参考性表达。")

    add_heading(doc, "7. 时间与指标数据关联", 1)
    add_text(doc, "时间和指标不能分开保存。系统以指标出现的位置为中心，在前后上下文中寻找日期、阶段、科室和入院次数，形成一条完整的医疗事件。")
    add_code(doc, '{\n  "date_time": "2026-07-20 09:30:00",\n  "stage": "入院时",\n  "blood_pressure": {"systolic": "150", "diastolic": "90"},\n  "context": "患者于2026年7月20日入院，测血压150/90mmHg"\n}')
    add_heading(doc, "7.1 没有时间怎么办", 2)
    add_text(doc, "如果指标值真实，但附近没有可靠日期，数据库时间字段保存为NULL，而不是空字符串。这样既保留指标，也避免MySQL的DATETIME错误。没有可靠时间的记录不能用于严格的趋势分析。")
    add_heading(doc, "7.2 去重规则", 2)
    add_bullets(doc, [
        "血压通常按检测时间和血压值组合去重。",
        "诊断按类型、内容、科室和时间去重。",
        "检验按项目名称、数值和单位去重。",
        "同一患者、同一规范术语、同一词库版本只创建一条审核任务。",
    ])

    add_heading(doc, "8. 为什么需要医学术语标准化", 1)
    add_text(doc, "如果直接统计原始名称，“原发性高血压”“高血压病”“HTN”会被当成三种疾病，统计结果就会失真。术语标准化的目的不是篡改原文，而是建立统一的语义索引。")
    add_table(doc, ["病历原词", "描述身份", "本地概念", "外部编码"], [
        ["原发性高血压", "标准名称", "LC-DIS-000001", "ICD-10-CM I10"],
        ["高血压病", "同义词", "LC-DIS-000001", "由本地概念关联"],
        ["HTN", "英文缩写", "LC-DIS-000001", "由本地概念关联"],
        ["血压高", "口语别名", "LC-DIS-000001", "需要上下文判断"],
    ], [1.5, 1.3, 1.8, 1.9])

    add_heading(doc, "9. 本地标准概念库", 1)
    add_heading(doc, "9.1 为什么不能直接拿ICD编码当内部编号", 2)
    add_text(doc, "外部标准可能升级、拆分、合并或更换版本。如果内部主键直接使用I10，一旦外部编码变化，历史数据会很难维护。因此项目先建立稳定的本地概念编号，例如LC-DIS-000001，再把它映射到外部标准。")
    add_code(doc, "本地概念 LC-DIS-000001\n  ├─ 标准名称：原发性高血压\n  ├─ 唯一定义：无明确继发原因的持续性体循环动脉血压升高\n  ├─ 描述：高血压病、高血压、HTN、EH、血压高……\n  └─ 外部映射：ICD-10-CM / I10 / 2026 / equivalent")
    add_heading(doc, "9.2 一个合格概念必须具备的字段", 2)
    add_table(doc, ["字段", "规则"], [
        ["local_concept_id", "永久稳定，不使用外部编码拼接；删除概念后也不重复使用旧编号"],
        ["term_type", "疾病、症状、检验、生命体征、单位、药物、操作等"],
        ["preferred_name", "本院认可的唯一标准显示名称"],
        ["definition", "说明概念唯一含义，避免同名异义"],
        ["descriptions/aliases", "保存标准名、同义词、缩写、口语和OCR变体"],
        ["external_mappings", "外部体系、编码、版本、等价关系和首选标记"],
        ["context_keywords", "用于上下文消歧的正向证据"],
        ["negative_keywords", "提示不是该概念的反向证据"],
    ], [2.0, 4.5])
    add_heading(doc, "9.3 外部映射等价关系", 2)
    add_table(doc, ["关系", "含义", "自动处理"], [
        ["equivalent", "本地概念和外部编码基本等价", "满足其他条件时可自动通过"],
        ["broader", "外部编码比本地概念更宽泛", "通常需要审核"],
        ["narrower", "外部编码比本地概念更具体", "不能直接自动使用"],
        ["related", "仅相关，不代表完全相同", "不得仅凭高分自动编码"],
    ], [1.3, 3.2, 2.0])
    add_callout(doc, "版本规则", "每次正式发布词库都要使用新版本号。历史映射继续指向旧版本概念快照，不能用新定义覆盖旧记录。")

    add_heading(doc, "10. 同义词和别名库", 1)
    add_text(doc, "同义词不是简单的字符串替换表。每个描述都是独立实体，有自己的编号、类型、语言、来源、状态和版本，但它们共同指向一个本地概念。")
    add_table(doc, ["描述", "类型", "来源示例", "共同概念"], [
        ["原发性高血压", "preferred", "本地标准", "LC-DIS-000001"],
        ["高血压病", "synonym", "临床词典", "LC-DIS-000001"],
        ["高血压", "common_name", "临床常用", "LC-DIS-000001"],
        ["HTN / EH", "abbreviation", "本院缩写", "LC-DIS-000001"],
        ["血压高", "colloquial", "临床语料", "LC-DIS-000001"],
        ["高 血 压", "ocr_variant", "OCR错误库", "LC-DIS-000001"],
    ], [1.6, 1.4, 1.8, 1.7])
    add_heading(doc, "10.1 别名收集规则", 2)
    add_bullets(doc, [
        "每个标准概念建议收集5～20条描述，少于5条通常覆盖不足，过多则需检查是否混入不同含义。",
        "缩写必须记录使用科室和来源；同一缩写可能在不同科室代表不同含义。",
        "OCR错误必须来自真实样本或可解释的识别规律，不能随意编造。",
        "口语表达只作为候选线索，不能在没有上下文时直接自动编码。",
        "失效别名设置为inactive，不应直接从历史版本中删除。",
        "不得把左右侧、急慢性、样本类型和诊断状态等限定词当成无意义字符删除。",
    ])

    add_heading(doc, "11. 术语预处理规则", 1)
    add_text(doc, "预处理只统一字符和格式，不负责决定医学含义。系统把“展示用的保守规范化文本”和“仅供索引的匹配键”分开保存。")
    add_table(doc, ["原始写法", "预处理结果", "规则"], [
        ["Ⅱ型糖尿病", "2型糖尿病", "Unicode和罗马数字规范化"],
        ["II型糖尿病", "2型糖尿病", "罗马数字规范化"],
        ["２型糖尿病", "2型糖尿病", "全角数字转半角"],
        ["高 血 压", "高血压", "合并中文OCR拆字"],
        ["W B C", "WBC", "合并英文缩写拆字"],
        ["mmol／L", "mmol/L", "全角斜线规范化"],
        ["mg·dL-1", "mg/dL", "单位格式规范化"],
    ], [2.0, 2.0, 2.5])
    add_heading(doc, "11.1 绝对不能过度清洗的内容", 2)
    add_table(doc, ["类别", "必须保留"], [
        ["侧别", "左、右侧"], ["病程", "急性、慢性"], ["病因", "原发性、继发性"],
        ["肯定/否定", "有、无"], ["样本", "血清、血浆、全血"],
        ["进食状态", "空腹、餐后"], ["测量方式", "定性、定量"],
        ["诊断状态", "疑似、确诊、排除"], ["手术阶段", "术前、术后"],
        ["趋势", "上升、下降"],
    ], [2.0, 4.5])

    add_heading(doc, "12. 六级术语匹配", 1)
    add_text(doc, "系统不让大模型直接生成编码，而是逐级从可靠到不可靠进行匹配。前一级成功后，通常不再进入更模糊的级别。")
    add_table(doc, ["级别", "方法", "例子", "风险控制"], [
        ["1", "标准名称完全匹配", "2型糖尿病", "最可靠"],
        ["2", "预处理后匹配标准名称", "Ⅱ型糖尿病→2型糖尿病", "保留预处理轨迹"],
        ["3", "同义词/缩写匹配", "HTN→高血压概念", "保留命中的描述编号"],
        ["4", "复合术语规则拆分", "空腹血清葡萄糖定量上升", "属性不删除"],
        ["5", "模糊字符串匹配", "冠心疾≈冠心病", "不能单独自动编码"],
        ["6", "语义模型重排候选", "从数据库10个候选中排序", "模型不得创造候选或编码"],
    ], [0.6, 1.8, 2.1, 2.0])
    add_heading(doc, "12.1 第六级模型的权限边界", 2)
    add_bullets(doc, [
        "可以拆分术语、判断术语类型、解释上下文。",
        "可以对数据库已经返回的候选排序。",
        "可以说明为什么无法映射。",
        "不能生成新的本地概念编号。",
        "不能生成数据库中不存在的ICD、LOINC或SNOMED编码。",
        "模型返回候选集外编号时，程序自动丢弃。",
    ])
    add_code(doc, "原始术语\n  ↓\n数据库返回最多10个候选\n  ↓\n模型根据上下文排序\n  ↓\n程序检查本地概念和外部编码是否真实存在\n  ↓\n输出最高分候选或进入人工审核")

    add_heading(doc, "13. 复合术语与检验指标拆分", 1)
    add_text(doc, "复合术语包含基础概念和多个属性。系统只为了检索临时拆分，最终结果仍保留完整原文和全部属性。")
    add_code(doc, '“空腹血清葡萄糖定量上升”\n基础概念：葡萄糖\n样本：血清\n进食状态：空腹\n测量方式：定量\n趋势：上升')
    add_heading(doc, "13.1 当前属性分组", 2)
    add_table(doc, ["属性", "示例"], [
        ["laterality", "左侧、右侧"], ["course", "急性、慢性"],
        ["etiology", "原发性、继发性"], ["assertion", "疑似、确诊、排除、有、无"],
        ["specimen", "血清、血浆、全血"], ["fasting_state", "空腹、餐后"],
        ["measurement_method", "定性、定量"], ["procedure_timing", "术前、术后"],
        ["trend", "上升、下降"],
    ], [2.4, 4.1])
    add_callout(doc, "检验编码提醒", "“葡萄糖”与“空腹血清葡萄糖”不一定对应同一个LOINC编码。若外部映射只是related而非equivalent，即使置信度很高，也必须审核。")

    add_heading(doc, "14. 置信度和人工审核", 1)
    add_heading(doc, "14.1 通俗理解", 2)
    add_text(doc, "置信度就是系统对自己判断有多大把握。可以把它理解为交通灯：把握大是绿灯，不确定是黄灯，缺乏证据是红灯。但高分也不等于医学上绝对正确。")
    add_heading(doc, "14.2 当前计算方式", 2)
    add_code(doc, "综合置信度 = 词面匹配 × 0.65 + 上下文 × 0.25 + 类型一致性 × 0.10")
    add_text(doc, "系统还会检查第一候选和第二候选的差距、匹配级别、外部编码是否存在、等价关系是否为equivalent。只有同时满足安全条件才自动通过。")
    add_table(doc, ["decision", "含义", "处理"], [
        ["auto_approved", "证据充分且安全条件满足", "自动保存标准概念"],
        ["needs_review", "有候选但仍不确定", "进入人工审核"],
        ["unmapped", "无可靠候选", "只有像真实医学术语时才进入审核"],
        ["human_approved", "人工确认原候选", "记录审核人和时间"],
        ["human_corrected", "人工改选其他概念", "保存纠正结果"],
        ["human_rejected", "人工确认不应映射", "保留拒绝证据"],
    ], [1.8, 2.6, 2.1])
    add_heading(doc, "14.3 审核队列如何防止垃圾数据", 2)
    add_bullets(doc, [
        "删除诊断开头的1.、2、三）等编号。",
        "过滤过长文本、OCR乱码和明显病历段落。",
        "过滤治疗经过、医嘱、建议、转科计划等非疾病文本。",
        "只有具有疾病、症状或检验项目特征的unmapped结果才进入审核。",
        "同一患者、同一术语和同一版本不重复创建任务。",
        "已审核记录不会被自动清理程序删除。",
    ])

    add_heading(doc, "15. MySQL数据库设计", 1)
    add_text(doc, "数据库采用“原始层、业务层、术语层、审核层”分层保存。这样既能快速查询，也能追溯原文和映射依据。")
    add_table(doc, ["数据层", "主要表", "用途"], [
        ["原始层", "visit、medical_record", "保存文件/就诊标识、原文和完整JSON"],
        ["业务层", "patient_info、diagnosis_info、clinical_indicator", "患者、诊断和临床指标"],
        ["术语层", "terminology_version、terminology_concept、terminology_description、terminology_concept_code、terminology_rule", "版本化本地概念、描述、外部编码和规则"],
        ["映射审核层", "terminology_mapping、terminology_review", "每次映射证据和人工审核任务"],
    ], [1.2, 2.5, 2.8])
    add_heading(doc, "15.1 关键表说明", 2)
    add_table(doc, ["表", "关键字段", "说明"], [
        ["patient_info", "patient_id、gender、age", "当前patient_id通常来自PDF文件名"],
        ["diagnosis_info", "disease_name、diagnosis_time、basis", "保存拆分后的诊断"],
        ["clinical_indicator", "blood_pressure_value、detection_time、confidence", "当前主要保存血压事件"],
        ["terminology_concept", "concept_id、preferred_name、definition、version", "本地概念快照"],
        ["terminology_description", "description_id、term_text、type、source", "一概念多描述"],
        ["terminology_mapping", "raw_term、concept_id、confidence、decision", "机器映射记录"],
        ["terminology_review", "status、reviewer、selected_concept_id", "待审核和人工结论"],
    ], [1.6, 2.9, 2.0])
    add_callout(doc, "当前边界", "patient_id目前以PDF文件名为主，不能保证同一患者跨多个PDF自动归并。正式建设纵向患者档案时，应接入稳定、脱敏的患者主索引。")

    add_heading(doc, "16. 数据写入与检索", 1)
    add_heading(doc, "16.1 写入策略", 2)
    add_bullets(doc, [
        "medical_record保留完整原文和JSON，便于重跑与追溯。",
        "患者信息使用upsert，有则更新、无则新增。",
        "诊断和指标按patient_id重建，避免同一PDF重复产生趋势点。",
        "空日期写入SQL NULL，不再把空字符串写入DATETIME。",
        "术语映射按患者、类型、规范词和版本查重。",
        "低置信度结果保存候选和规则证据，便于人工复核。",
    ])
    add_heading(doc, "16.2 常用检索思路", 2)
    add_text(doc, "查询通常围绕患者、指标类型和时间进行。数据库已为患者、诊断时间和趋势时间建立索引。详细SQL见附录B。")

    add_heading(doc, "17. 运行方法", 1)
    add_heading(doc, "17.1 环境准备", 2)
    add_bullets(doc, [
        "安装Python及项目依赖。",
        "准备MySQL数据库medical，并确认db/mysql_client.py中的连接配置。",
        "如需模型兜底，配置SILICONFLOW_API_KEY（或在core/extraction/llm.py中设置）。",
        "如需扫描件OCR，确认OCR相关依赖和中文语言包可用。",
        "把待处理PDF放入data/raw/pdf。",
    ])
    add_heading(doc, "17.2 命令示例", 2)
    add_code(doc, "# 批量处理默认目录\npython main.py\n\n# 处理指定目录\npython main.py data/raw/pdf --output-dir output\n\n# 处理单个PDF\npython main.py data/raw/pdf/test.pdf --output-dir output\n\n# 只生成文件，不写MySQL\npython main.py data/raw/pdf/test.pdf --no-db")
    add_heading(doc, "17.3 数据库专项验证", 2)
    add_code(doc, "python -m tools.verify_db_save")
    add_text(doc, "该命令使用现有JSON重新验证4份示例数据的数据库写入，并返回每份文件的诊断行数、指标行数和待审核数量。")

    add_heading(doc, "18. 输出结果解释", 1)
    add_table(doc, ["输出", "位置", "用途"], [
        ["单文件JSON", "output/json/*.json", "完整结构化结果"],
        ["批量汇总JSON", "output/batch_summary_*.json", "批处理状态"],
        ["血压CSV", "output/tables", "人工查看血压记录"],
        ["诊断CSV", "output/tables", "人工查看诊断"],
        ["MySQL", "medical数据库", "查询、统计和审核"],
    ], [1.4, 2.7, 2.4])
    add_heading(doc, "18.1 normalized_terms怎么看", 2)
    add_code(doc, '{\n  "raw_term": "HTN",\n  "normalized_term": "HTN",\n  "term_type": "disease",\n  "selected_concept": {\n    "local_concept_id": "LC-DIS-000001",\n    "preferred_name": "原发性高血压",\n    "matched_description": {"term": "HTN", "description_type": "abbreviation"}\n  },\n  "confidence": 0.935,\n  "decision": "auto_approved",\n  "terminology_version": "2026.07.1"\n}')

    add_heading(doc, "19. 常见故障与解决办法", 1)
    add_table(doc, ["现象", "常见原因", "处理"], [
        ["数据库1292日期错误", "空字符串写入DATETIME", "当前已修复为空值写NULL；确认使用最新代码"],
        ["只有部分PDF保存成功", "某份结构化数据触发数据库字段错误", "运行verify_db_save查看逐文件错误"],
        ["审核表大量pending", "OCR噪声、重复诊断、词库覆盖不足", "使用最新过滤规则；扩充词库；人工审核高价值术语"],
        ["reviewer等字段为NULL", "任务尚未人工审核", "属于正常状态，审核后才填写"],
        ["review_id很大", "MySQL自增编号不会因删除而回退", "不是错误，不建议重置主键"],
        ["模型接口超时", "网络不通或SiliconFlow接口异常", "检查api.siliconflow.cn连通性和SILICONFLOW_TIMEOUT_SECONDS；规则命中时会跳过模型"],
        ["文字大量乱码", "PDF编码或OCR质量差", "检查原始PDF，改进OCR语言包和图像清晰度"],
        ["术语高分但仍需审核", "模糊匹配或外部关系不是equivalent", "这是安全策略，不应强行改为自动通过"],
    ], [1.6, 2.4, 2.5])

    add_heading(doc, "20. 数据质量、安全与隐私", 1)
    add_bullets(doc, [
        "病历包含敏感个人信息，应限制数据库和输出目录访问权限。",
        "当前数据库用户名和密码写在代码中，只适合本地开发；生产环境必须改成环境变量或密钥管理。",
        "姓名等标识应脱敏；用于跨系统关联时应使用稳定的不可逆患者主索引。",
        "原文和结构化结果都要记录来源文件、处理时间和词库版本。",
        "自动通过不等于临床诊断确认，输出不能替代医生判断。",
        "导入ICD、LOINC、SNOMED CT等标准时必须遵守授权和版本要求。",
        "人工审核操作要记录审核人、时间、原候选、最终选择和意见。",
    ])

    add_heading(doc, "21. V1标准库建设计划", 1)
    add_heading(doc, "21.1 目标范围", 2)
    add_table(doc, ["类型", "V1目标", "当前", "状态"], [
        ["常见疾病", "50～100", "7", "尚缺43达到最低目标"],
        ["常见检验指标", "100～300", "10", "尚缺90达到最低目标"],
        ["常见症状", "50～100", "2", "尚缺48达到最低目标"],
        ["生命体征", "至少4", "4", "已达到"],
        ["常见单位", "20～50", "23", "已达到"],
        ["每个概念描述", "5～20", "当前目录已检查", "现有概念无违规项"],
    ], [1.7, 1.4, 1.0, 2.4])
    add_heading(doc, "21.2 已优先覆盖的20项", 2)
    add_bullets(doc, [
        "疾病：高血压、糖尿病、冠心病、肺炎、脑梗死、慢性肾病、心力衰竭。",
        "检验：白细胞计数、血红蛋白、血小板计数、葡萄糖、肌酐、尿素、总胆固醇、甘油三酯、低密度脂蛋白。",
        "生命体征：收缩压、舒张压、体温、心率。",
    ])
    add_heading(doc, "21.3 新增概念的审核流程", 2)
    add_steps(doc, [
        "从本院真实病历中统计高频未映射术语。",
        "由临床或检验专业人员判断它是否代表独立概念。",
        "分配永久本地概念编号，填写唯一、清晰的定义。",
        "确定本院标准显示名称和术语类型。",
        "收集5～20条真实别名、缩写、口语和OCR变体，并记录来源。",
        "根据上下文补充正向和负向关键词。",
        "核验外部标准编码、版本和等价关系；不确定时可以暂不填外部编码。",
        "加入测试样例，包括正确匹配、容易混淆和必须拒绝的反例。",
        "提高词库版本号，发布后保留旧版本快照。",
    ])

    add_heading(doc, "22. 测试与验收", 1)
    add_text(doc, "项目目前包含PDF抽取、时间格式、术语预处理、别名关联、六级匹配、模型候选约束、审核过滤和数据库安全日期等自动测试。最近验证共18项测试通过。")
    add_heading(doc, "22.1 建议验收指标", 2)
    add_table(doc, ["指标", "建议计算方法"], [
        ["字段准确率", "抽取正确字段数÷人工标注字段数"],
        ["术语精确率", "自动通过中正确映射数÷全部自动通过数"],
        ["术语召回率", "成功找到正确候选数÷应映射术语总数"],
        ["审核命中率", "审核队列中真实医学术语数÷审核任务总数"],
        ["重复任务率", "重复审核任务数÷审核任务总数，目标接近0"],
        ["数据库成功率", "成功保存PDF数÷处理成功PDF数"],
        ["可追溯率", "能定位原文、候选、版本和证据的记录比例，目标100%"],
    ], [2.0, 4.5])
    add_heading(doc, "22.2 上线前检查清单", 2)
    add_bullets(doc, [
        "使用本院真实、脱敏的标注集校准置信度阈值。",
        "至少由两名专业人员抽查高风险疾病和检验编码。",
        "验证同一患者多份PDF的身份关联策略。",
        "把数据库密码移出源代码。",
        "确认备份、权限、日志、异常回滚和数据保留策略。",
        "确认外部医学标准的授权和版本。",
        "确认审核队列不会被OCR垃圾淹没。",
    ])

    doc.add_page_break()
    add_heading(doc, "附录A：完整JSON示例", 1)
    add_code(doc, '{\n  "name": "张*三",\n  "gender": "男",\n  "age": "65岁",\n  "chief_complaint": "胸痛3天",\n  "blood_pressure_records": [{\n    "date_time": "2026-07-20 09:30:00",\n    "stage": "入院时",\n    "blood_pressure": {"systolic": "150", "diastolic": "90", "raw": "150/90mmHg"},\n    "confidence": 0.95\n  }],\n  "diagnoses": [{"type": "入院诊断", "content": "冠心病"}],\n  "normalized_terms": [{\n    "raw_term": "冠心病",\n    "term_type": "disease",\n    "selected_concept": {\n      "local_concept_id": "LC-DIS-000003",\n      "preferred_name": "冠状动脉粥样硬化性心脏病",\n      "external_mappings": [{"system": "ICD-10-CM", "code": "I25.10", "version": "2026"}]\n    },\n    "confidence": 0.935,\n    "decision": "auto_approved"\n  }]\n}')

    add_heading(doc, "附录B：SQL查询示例", 1)
    add_heading(doc, "B.1 查询患者血压时间线", 2)
    add_code(doc, "SELECT blood_pressure_value, detection_time, abnormal_level, confidence\nFROM clinical_indicator\nWHERE patient_id = 'test'\nORDER BY trend_timestamp;")
    add_heading(doc, "B.2 查询待审核术语", 2)
    add_code(doc, "SELECT r.review_id, m.patient_id, m.raw_term, m.confidence, m.decision\nFROM terminology_review r\nJOIN terminology_mapping m ON m.mapping_id = r.mapping_id\nWHERE r.status = 'pending'\nORDER BY m.confidence DESC, r.created_at;")
    add_heading(doc, "B.3 查询本地概念的全部别名", 2)
    add_code(doc, "SELECT c.concept_id, c.preferred_name, d.description_id, d.term_text, d.description_type\nFROM terminology_concept c\nJOIN terminology_description d\n  ON d.concept_id = c.concept_id\n AND d.terminology_version = c.terminology_version\nWHERE c.concept_id = 'LC-DIS-000001';")

    add_heading(doc, "附录C：常用术语解释", 1)
    add_table(doc, ["术语", "通俗解释"], [
        ["结构化数据", "按固定字段保存、可以查询和统计的数据"],
        ["OCR", "把图片里的文字识别成计算机文字"],
        ["Schema", "约定输出中有哪些字段及字段格式"],
        ["本地概念", "系统内部对一个唯一医学含义分配的稳定编号"],
        ["同义词/别名", "同一概念在不同场景下的不同说法"],
        ["候选召回", "先从词库找出可能正确的一组概念"],
        ["上下文消歧", "结合前后文字判断某个词到底表示什么"],
        ["置信度", "系统对当前结果的把握程度，用于自动通过或人工审核"],
        ["版本快照", "保留某个时间点的概念和规则，避免历史含义被覆盖"],
        ["NULL", "数据库中的“没有值”，不同于空字符串"],
    ], [2.0, 4.5])

    add_callout(doc, "最终说明", "本系统是医疗信息整理和辅助标准化工具，不替代医生诊断。任何用于临床决策、科研发表或跨机构交换的标准编码，都应经过适当的专业审核和版本核验。", fill="FFF4E5")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUTPUT)
    print(OUTPUT.resolve())


if __name__ == "__main__":
    build()
