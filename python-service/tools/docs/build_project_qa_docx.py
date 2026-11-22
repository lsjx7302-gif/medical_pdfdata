from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


OUTPUT = Path("output/医疗PDF结构化项目_问题答疑整理.docx")


def set_run_font(run, size=None, bold=None, color=None):
    run.font.name = "微软雅黑"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    run._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
    run._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color:
        run.font.color.rgb = RGBColor(*color)


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def add_title(doc):
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run("医疗 PDF 病历结构化与术语标准化项目\n问题答疑整理")
    set_run_font(run, size=20, bold=True, color=(31, 77, 120))
    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = subtitle.add_run("整理范围：项目现状、Prompt 与规则、ICD-API、本地部署、MySQL 同步与 ICD-11 编码流程")
    set_run_font(run, size=10, color=(89, 89, 89))


def add_paragraph(doc, text, style=None, bold_prefix=None):
    paragraph = doc.add_paragraph(style=style)
    paragraph.paragraph_format.space_after = Pt(6)
    paragraph.paragraph_format.line_spacing = 1.2
    if bold_prefix and text.startswith(bold_prefix):
        run = paragraph.add_run(bold_prefix)
        set_run_font(run, size=10.5, bold=True)
        rest = paragraph.add_run(text[len(bold_prefix):])
        set_run_font(rest, size=10.5)
    else:
        run = paragraph.add_run(text)
        set_run_font(run, size=10.5)
    return paragraph


def add_bullets(doc, items):
    for item in items:
        paragraph = doc.add_paragraph(style="List Bullet")
        paragraph.paragraph_format.space_after = Pt(3)
        run = paragraph.add_run(item)
        set_run_font(run, size=10.5)


def add_code_block(doc, text):
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.left_indent = Inches(0.25)
    paragraph.paragraph_format.space_before = Pt(3)
    paragraph.paragraph_format.space_after = Pt(6)
    run = paragraph.add_run(text)
    run.font.name = "Consolas"
    run._element.rPr.rFonts.set(qn("w:ascii"), "Consolas")
    run._element.rPr.rFonts.set(qn("w:hAnsi"), "Consolas")
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    run.font.size = Pt(9.5)


def add_qa(doc, number, question, answer_parts, bullets=None, code=None):
    heading = doc.add_heading(f"{number}. {question}", level=2)
    for run in heading.runs:
        set_run_font(run, size=13, bold=True, color=(46, 116, 181))
    for part in answer_parts:
        add_paragraph(doc, part)
    if bullets:
        add_bullets(doc, bullets)
    if code:
        add_code_block(doc, code)


def add_summary_table(doc):
    heading = doc.add_heading("快速总览", level=1)
    for run in heading.runs:
        set_run_font(run, size=16, bold=True, color=(46, 116, 181))

    table = doc.add_table(rows=1, cols=3)
    table.style = "Table Grid"
    widths = [Inches(1.4), Inches(2.2), Inches(2.9)]
    headers = ["主题", "当前结论", "项目状态"]
    for index, text in enumerate(headers):
        cell = table.rows[0].cells[index]
        set_cell_shading(cell, "E8EEF5")
        cell.width = widths[index]
        run = cell.paragraphs[0].add_run(text)
        set_run_font(run, size=10.5, bold=True)

    rows = [
        ("术语标准化", "本地概念库 + 描述库 + 规则/模糊/语义候选排序", "已建立雏形"),
        ("Prompt/规则结合", "Prompt 先抽取，规则负责补抽、过滤、纠错和标准化", "已实现单阶段协同"),
        ("三级链式 Prompt", "还没有完整拆成一级、二级、三级 Prompt", "未完全实现"),
        ("ICD-API", "WHO ICD-API 已本地部署，端口 8000", "已部署"),
        ("ICD-11 查询", "诊断术语会查询 ICD-11 MMS 2026-01", "已接入"),
        ("MySQL 同步", "ICD-11 编码写入 terminology_mapping 和 diagnosis_code_mapping", "已完成"),
    ]
    for row in rows:
        cells = table.add_row().cells
        for index, text in enumerate(row):
            cells[index].width = widths[index]
            run = cells[index].paragraphs[0].add_run(text)
            set_run_font(run, size=9.5)


def build_document():
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Inches(0.8)
    section.bottom_margin = Inches(0.8)
    section.left_margin = Inches(0.85)
    section.right_margin = Inches(0.85)

    styles = doc.styles
    styles["Normal"].font.name = "微软雅黑"
    styles["Normal"]._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    styles["Normal"].font.size = Pt(10.5)

    add_title(doc)
    add_summary_table(doc)

    heading = doc.add_heading("详细问答", level=1)
    for run in heading.runs:
        set_run_font(run, size=16, bold=True, color=(46, 116, 181))

    add_qa(
        doc,
        1,
        "“建立本地医学术语服务……”是什么意思？",
        [
            "这句话的核心意思是：项目要建立一个本地医学术语标准化模块，把病历 PDF/OCR 里不统一、不规范甚至识别错误的医学写法，统一映射到同一个标准医学概念。",
            "概念库负责保存“这个概念是谁”，例如给“原发性高血压”分配唯一编号 LC-DIS-000001。描述库负责保存“它可能怎么写”，例如高血压病、高血压、HTN、EH、血压高、OCR 错写等。",
            "匹配顺序从最确定到最不确定：完全匹配、标准化匹配、同义词匹配、规则匹配、模糊匹配，最后才用语义模型辅助排序。这样既提高召回率，又避免模型直接编造医学编码。",
        ],
    )

    add_qa(
        doc,
        2,
        "“诊断词库对新病种和新 OCR 错字覆盖有限，检验项目结构化程度低于血压”是什么意思？",
        [
            "意思是诊断和检验两块还需要继续加强。诊断词库目前能处理常见疾病和部分 OCR 错字，但遇到新病种、新简称、新错写，仍可能漏识别或误识别。",
            "检验项目比血压复杂。血压通常只需要拆出收缩压、舒张压、单位、时间和来源；检验项目还要拆指标名称、数值、单位、样本类型、检测时间、异常标记、参考范围等，所以目前结构化成熟度低于血压。",
        ],
    )

    add_qa(
        doc,
        3,
        "“下周建立检验指标标准行……”是什么意思？",
        [
            "这句话是在说：下一步要把检验检查结果从散乱文本变成数据库里可以保存、查询、统计的一行行结构化记录。",
            "例如病历写“白细胞 9.8×10^9/L，血红蛋白 98g/L↓”，系统需要拆成白细胞计数和血红蛋白两条标准行，并分别保存指标名称、标准概念 ID、原始值、数值、单位、样本类型、检测时间、异常标记、来源片段和置信度。",
        ],
    )

    add_qa(
        doc,
        4,
        "关于项目内容还有哪些没做？",
        [
            "当前已经基本完成 PDF 预处理、隐私脱敏、诊断和血压抽取、术语服务雏形、JSON/CSV/MySQL 同步保存、ICD-API 本地部署和 ICD-11 编码落库。",
            "还没完全完成的是检验项目系统化结构化、完整 ICD-11/LOINC 等标准库沉淀、诊断词库扩充、长期动态指标数据库、统计分析和可视化界面、前后端交互系统、性能测试和更完整的准确率评估。",
        ],
    )

    add_qa(
        doc,
        5,
        "Prompt/规则结合体现在哪里？",
        [
            "体现在“模型先理解和抽取，规则再校验和收口”。Prompt 负责让大模型从病历文本中抽取患者基本信息、主诉、诊断、血压、检验结果等字段。",
            "规则模块负责进一步补抽、纠错、过滤和标准化。例如血压用正则识别数值，用规则绑定病程记录时间，过滤“目标血压”“建议监测血压”；诊断用规则清理签名、页眉、检查描述和 OCR 噪声；术语标准化用本地词库、规则、模糊匹配和置信度判断。",
        ],
    )

    add_qa(
        doc,
        6,
        "三级链式 Prompt 现在有做吗？",
        [
            "严格说还没有完整实现。现在项目有单阶段 Prompt 抽取和规则后处理，但没有明确拆成一级 Prompt、二级 Prompt、三级 Prompt 的串联流程。",
            "可以说目前实现了 Prompt 与规则协同的信息抽取雏形：Prompt 负责初步抽取，规则负责血压拆分、时间绑定、参考值过滤、诊断噪声清洗和术语标准化。后续如果要写三级链式 Prompt，需要再补二级结构化 Prompt 和三级完整性校验 Prompt。",
        ],
    )

    add_qa(
        doc,
        7,
        "ICD-11/完整医学标准库怎么完整接入？",
        [
            "完整接入不是复制一张编码表，而是把 WHO ICD-11 标准库变成项目里的可查询、可版本管理、可映射、可审核的术语服务。",
            "诊断编码应优先接 ICD-11 MMS。项目需要通过 ICD-API 获取编码、标准名称、URI、版本、层级和候选结果，再把这些结果和本地概念库、描述库、审核机制结合起来。",
            "同时要注意：ICD-11 主要用于疾病诊断；检验项目更适合 LOINC，药品可考虑 ATC，手术操作可考虑 ICHI 或本地手术编码。",
        ],
    )

    add_qa(
        doc,
        8,
        "怎么申请 WHO ICD API 账号，是否需要钱？",
        [
            "WHO ICD-API 需要注册账号获取 client_id 和 client_secret。云端 API 通过 OAuth2 client credentials 获取 token 后调用。",
            "从官方公开说明看，注册 ICD-API 账号不是购买账号的流程，课程项目和科研原型一般可以理解为免费注册使用。但正式商用或医院部署时，需要再核对 WHO 最新许可条款。",
            "本项目后来选择了 ICD-API 本地部署，本地容器模式不需要 OAuth2 token，程序直接访问本机地址即可。",
        ],
        code="本地 API 地址示例：\nhttp://localhost:8000/icd",
    )

    add_qa(
        doc,
        9,
        "WHO ICD-API 页面应该选哪个？",
        [
            "在 API Access 页面应选择 “I accept the terms in the license agreement”。这表示接受许可协议，之后才能看到或生成 API keys。",
            "左侧 API Documentation、Swagger、GitHub repository 是文档和示例；右侧 Embedded Classification Tools 是嵌入式分类工具，不是申请 API key 的入口。",
        ],
    )

    add_qa(
        doc,
        10,
        "ICD-API 本地部署在做什么？",
        [
            "本地部署就是在电脑上运行一个 WHO ICD-API 服务。项目不用每次联网去请求 WHO 云端，而是访问本机的 ICD-11 查询服务。",
            "本项目通过 Docker 启动了容器 medical-icd-api，端口映射到 8000。服务启动后，可以打开 ICD-11 浏览器、Swagger 接口文档，也可以让程序直接调用 ICD 查询接口。",
        ],
        code="Swagger: http://localhost:8000/swagger/index.html\nICD-11 Browser: http://localhost:8000/browse11\nCoding Tool: http://localhost:8000/ct11",
    )

    add_qa(
        doc,
        11,
        "Docker Desktop 日志窗口是在做什么？",
        [
            "Docker Desktop 里看到的 medical-icd-api 日志，是 ICD-API 容器启动和运行时打印的后台日志，不是报错页面，也不需要人工填写。",
            "其中 API starting 表示服务正在启动；Saving Analytics is OFF 表示查询统计没有发送给 WHO；大块字符图案只是 ICD-API 的启动 logo。保持 Docker Desktop 开着，项目就可以在后台访问本地 ICD-11 服务。",
        ],
    )

    add_qa(
        doc,
        12,
        "“项目术语标准化模块自动查询本地 WHO ICD-API，并补充 ICD-11 MMS 编码”是什么意思？",
        [
            "意思是系统抽到诊断词后，不只保存原始诊断，还会去本机 ICD-API 查询它在 ICD-11 MMS 标准中的编码。",
            "例如病历写“冠心病”，系统先通过本地术语库映射到“冠状动脉粥样硬化性心脏病”，再访问本地 ICD-API，得到 ICD-11 MMS 编码 BA5Z、标准名称“未特指的慢性缺血性心脏病”、URI 和匹配分数。",
        ],
    )

    add_qa(
        doc,
        13,
        "ICD-11 编码需要和数据库同步吗？",
        [
            "需要同步，但不建议把整个 ICD-11 全库都塞进业务表。更合理的是：抽取到诊断后，把实际命中的 ICD-11 编码结果写入数据库，支持查询、统计和人工复核。",
            "本项目已把 ICD-11 编码结果同步写入 MySQL。一方面在 terminology_mapping 表回填 ICD-11 字段，另一方面新增 diagnosis_code_mapping 表专门保存诊断编码映射。",
        ],
    )

    add_qa(
        doc,
        14,
        "ICD-11 编码结果怎么同步写入 MySQL？",
        [
            "现在写入 MySQL 时，系统会检查诊断类 normalized_terms 是否已有 ICD-11 查询结果；如果旧 JSON 里还没有，就用当前术语服务重新生成一次诊断术语映射，并调用本地 ICD-API 补编码。",
            "随后系统会写两处：terminology_mapping 表保存术语映射证据并回填 icd11_code、icd11_title、icd11_uri、icd11_release_id；diagnosis_code_mapping 表单独保存原始诊断、本地概念 ID、ICD-11 编码、标题、URI、匹配分数、置信度、审核状态和完整证据 JSON。",
        ],
    )

    add_qa(
        doc,
        15,
        "这些 ICD-11 编码到底是怎么回事？流程能不能举例？",
        [
            "可以把 ICD-11 编码理解成“给诊断贴一个国际标准身份证”。例如病历里写“出院诊断：高血压”，系统先抽取诊断词“高血压”，再查本地术语库，把它映射到本地概念 LC-DIS-000001。",
            "之后系统调用本地 WHO ICD-API，查询 ICD-11 MMS 2026-01，得到 BA00.Z，对应标准名称“原发性高血压，未特指”，并保存 URI、匹配分数和审核状态。",
            "最终数据库 diagnosis_code_mapping 中会形成一行可查询记录。以后可以直接按 icd11_code='BA00.Z' 查所有标准化为 ICD-11 高血压编码的病历。",
        ],
        code="病历原文：高血压\n本地概念：LC-DIS-000001 原发性高血压\nICD-11 MMS：BA00.Z 原发性高血压，未特指\n数据库表：diagnosis_code_mapping",
    )

    heading = doc.add_heading("可直接用于汇报的总结", level=1)
    for run in heading.runs:
        set_run_font(run, size=16, bold=True, color=(46, 116, 181))
    add_paragraph(
        doc,
        "本项目已经实现从医疗 PDF/OCR 文本中抽取患者信息、诊断和血压等关键内容，并通过本地术语库、规则匹配、置信度和人工审核机制进行医学术语标准化。在 ICD-11 接入方面，项目完成了 WHO ICD-API 的本地 Docker 部署，并将诊断术语自动查询 ICD-11 MMS 2026-01 编码。编码结果已同步写入 MySQL 的 terminology_mapping 和 diagnosis_code_mapping 表，支持后续按 ICD-11 编码查询、统计和复核。",
    )

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUTPUT)
    return OUTPUT


if __name__ == "__main__":
    print(build_document())
