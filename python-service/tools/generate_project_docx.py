from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import html


# Derived rather than hardcoded: the document prints the project location, and a
# literal path goes stale as soon as the checkout moves.
PROJECT_ROOT = Path(__file__).resolve().parent.parent

OUTPUT = Path("output/项目说明文档.docx")


def esc(text):
    return html.escape(str(text), quote=False)


def paragraph(text="", style=None, bold=False):
    style_xml = f'<w:pStyle w:val="{style}"/>' if style else ""
    bold_xml = "<w:b/>" if bold else ""
    return (
        "<w:p>"
        f"<w:pPr>{style_xml}</w:pPr>"
        "<w:r>"
        f"<w:rPr><w:rFonts w:eastAsia=\"宋体\" w:ascii=\"Calibri\"/>{bold_xml}</w:rPr>"
        f"<w:t xml:space=\"preserve\">{esc(text)}</w:t>"
        "</w:r>"
        "</w:p>"
    )


def bullets(items):
    return "".join(paragraph(f"• {item}") for item in items)


def table(headers, rows):
    def cell(text, header=False):
        shade = '<w:shd w:fill="D9EAF7"/>' if header else ""
        return (
            "<w:tc><w:tcPr>"
            '<w:tcW w:w="2400" w:type="dxa"/>'
            f"{shade}"
            "</w:tcPr>"
            f"{paragraph(text, bold=header)}"
            "</w:tc>"
        )

    xml = ["<w:tbl><w:tblPr><w:tblStyle w:val=\"TableGrid\"/><w:tblW w:w=\"0\" w:type=\"auto\"/>"]
    xml.append("<w:tblBorders>")
    for border in ["top", "left", "bottom", "right", "insideH", "insideV"]:
        xml.append(f'<w:{border} w:val="single" w:sz="4" w:space="0" w:color="auto"/>')
    xml.append("</w:tblBorders></w:tblPr>")
    xml.append("<w:tr>" + "".join(cell(h, True) for h in headers) + "</w:tr>")
    for row in rows:
        xml.append("<w:tr>" + "".join(cell(v) for v in row) + "</w:tr>")
    xml.append("</w:tbl>")
    return "".join(xml)


def document_xml():
    parts = []
    parts.append(paragraph("PDF 医疗病历结构化抽取项目说明文档", "Title"))
    parts.append(paragraph(f"生成位置：{PROJECT_ROOT}", bold=True))
    parts.append(paragraph("本文档说明当前项目的功能、运行方式、输出结构和 MySQL 数据库存储设计。"))

    parts.append(paragraph("一、项目概述", "Heading1"))
    parts.append(paragraph(
        "本项目用于批量读取 PDF 病历文件，通过 PDF 文本解析、高清 OCR、规则抽取和可选大模型抽取，"
        "提取患者信息、主诉、血压记录、诊断信息等结构化内容，并保存到 JSON 文件和 MySQL 数据库。"
    ))

    parts.append(paragraph("二、主要功能", "Heading1"))
    parts.append(bullets([
        "批量处理 data/raw/pdf 目录下所有 PDF 文件。",
        "对低质量 PDF 文本层自动启用高清 OCR，提高中文病历识别质量。",
        "抽取患者姓名/脱敏标识、性别、年龄、主诉、诊断情况。",
        "抽取血压值，并区分入院时、入院后、治疗后、出院时、转科后、动态血压、病程中等阶段。",
        "支持范围血压，例如 125-151/60-80mmHg。",
        "抽取结果保存为 JSON，同时写入 MySQL 结构化表。",
        "保留原始 OCR 文本和完整 JSON 到 medical_record，便于追溯。"
    ]))

    parts.append(paragraph("三、使用模型", "Heading1"))
    parts.append(paragraph("当前项目主流程采用“规则抽取优先、模型兜底增强”的方式。"))
    parts.append(table(
        ["模型/组件", "配置位置", "用途", "当前状态"],
        [
            [
                "Qwen/Qwen3.6-35B-A3B",
                "core/extraction/llm.py",
                "当规则没有抽到目标字段时，用于文本病历结构化抽取。",
                "已接入主流程，服务地址 https://api.siliconflow.cn/v1。可用 SILICONFLOW_MODEL / SILICONFLOW_API_KEY / SILICONFLOW_BASE_URL 覆盖。规则能命中时会跳过，避免等待模型。"
            ],
            [
                "Tesseract OCR",
                "core/ingest/pdf_parser.py",
                "对低质量 PDF 或扫描 PDF 做中文 OCR，提取可处理文本。",
                "已接入主流程。"
            ],
        ]
    ))
    parts.append(paragraph(
        "实际运行路径为：PDF 文本解析/OCR -> 规则抽取 -> 必要时调用 SiliconFlow 上的 Qwen 模型。"
    ))

    parts.append(paragraph("四、目录结构", "Heading1"))
    parts.append(table(
        ["路径", "说明"],
        [
            ["main.py", "项目入口，支持单文件和批量处理，负责 JSON 和 MySQL 保存。"],
            ["core/ingest/pdf_parser.py", "PDF 文本解析和 OCR 处理。"],
            ["core/extraction/", "患者信息、诊断、血压等核心抽取逻辑。"],
            ["core/extraction/fusion.py", "多个文本分块抽取结果的合并逻辑。"],
            ["core/pipeline.py", "PDF 到结构化结果的主流程。"],
            ["db/mysql_client.py", "MySQL 建表和数据写入逻辑。"],
            ["data/raw/pdf", "待处理 PDF 文件目录。"],
            ["output", "JSON 结果和批量汇总文件输出目录。"],
        ]
    ))

    parts.append(paragraph("五、运行方式", "Heading1"))
    parts.append(paragraph("默认批量运行 data/raw/pdf 目录："))
    parts.append(paragraph("python main.py"))
    parts.append(paragraph("指定 PDF 目录："))
    parts.append(paragraph("python main.py data/raw/pdf"))
    parts.append(paragraph("指定单个 PDF："))
    parts.append(paragraph("python main.py data/raw/pdf/test.pdf"))
    parts.append(paragraph("只保存 JSON，不写入 MySQL："))
    parts.append(paragraph("python main.py --no-db"))

    parts.append(paragraph("六、输出文件", "Heading1"))
    parts.append(table(
        ["输出", "说明"],
        [
            ["output/json/<pdf文件名>.json", "每个 PDF 对应一个结构化结果文件。"],
            ["output/batch_summary_时间.json", "批量运行汇总结果。"],
            ["MySQL medical_record", "保存原始 OCR 文本和完整结构化 JSON。"],
            ["MySQL patient_info / diagnosis_info / clinical_indicator", "保存拆分后的结构化业务数据。"],
        ]
    ))

    parts.append(paragraph("七、核心抽取字段", "Heading1"))
    parts.append(table(
        ["字段", "说明"],
        [
            ["name", "患者姓名或脱敏姓名，例如 陈*鸿。"],
            ["gender", "性别。"],
            ["age", "年龄。"],
            ["chief_complaint", "主诉。"],
            ["diagnoses", "诊断列表，包含诊断类型和诊断内容。"],
            ["blood_pressure", "主血压值，优先取入院相关血压。"],
            ["blood_pressure_records", "所有血压记录，包含阶段、关联入院次数、血压值和上下文。"],
            ["admission_conditions", "入院情况片段及其中血压。"],
        ]
    ))

    parts.append(paragraph("八、血压阶段识别", "Heading1"))
    parts.append(paragraph("血压记录会写入 blood_pressure_records，结构如下："))
    parts.append(table(
        ["字段", "说明"],
        [
            ["index", "血压记录序号。"],
            ["stage", "血压来源阶段，例如 入院时、治疗后、动态血压。"],
            ["admission_index", "关联第几次入院；无法判断时为空。"],
            ["blood_pressure.systolic", "收缩压，支持范围值。"],
            ["blood_pressure.diastolic", "舒张压，支持范围值。"],
            ["blood_pressure.raw", "原始血压文本。"],
            ["context", "血压附近上下文，用于人工校验。"],
        ]
    ))
    parts.append(paragraph("示例：125-151/60-80mmHg 会解析为收缩压 125-151，舒张压 60-80。"))

    parts.append(paragraph("九、MySQL 数据库设计", "Heading1"))
    parts.append(paragraph("数据库名：medical。连接配置位于 db/mysql_client.py，当前默认配置为 localhost / root / 123456。"))
    parts.append(paragraph("1. patient_info 患者信息表", "Heading2"))
    parts.append(table(
        ["字段", "含义"],
        [
            ["patient_id", "患者 ID，当前默认使用 PDF 文件名。"],
            ["gender", "性别。"],
            ["age", "年龄。"],
            ["masked_identifier", "脱敏标识，来自抽取出的姓名。"],
            ["created_at / updated_at", "创建和更新时间。"],
        ]
    ))

    parts.append(paragraph("2. diagnosis_info 诊断信息表", "Heading2"))
    parts.append(table(
        ["字段", "含义"],
        [
            ["diagnosis_id", "诊断记录 ID，自增主键。"],
            ["patient_id", "关联患者 ID。"],
            ["disease_name", "疾病名称。"],
            ["diagnosis_time", "诊断时间，从病历日期中抽取。"],
            ["diagnosis_basis", "诊断依据或原始诊断上下文。"],
            ["created_at", "记录创建时间。"],
        ]
    ))

    parts.append(paragraph("3. clinical_indicator 临床指标表", "Heading2"))
    parts.append(table(
        ["字段", "含义"],
        [
            ["indicator_id", "临床指标 ID，自增主键。"],
            ["patient_id", "关联患者 ID。"],
            ["blood_pressure_value", "血压值，例如 140/65mmHg。"],
            ["detection_time", "检测时间。"],
            ["abnormal_level", "异常等级：正常、偏高、高、危急、偏低。"],
            ["related_diagnosis", "关联诊断，优先关联高血压诊断。"],
            ["trend_timestamp", "趋势分析时间戳。"],
            ["created_at", "记录创建时间。"],
        ]
    ))

    parts.append(paragraph("十、当前验证结果", "Heading1"))
    parts.append(paragraph("使用 data/raw/pdf/test.pdf 验证，已能写入 MySQL。当前示例患者信息："))
    parts.append(table(
        ["字段", "值"],
        [
            ["patient_id", "test"],
            ["gender", "男"],
            ["age", "10 岁"],
            ["masked_identifier", "陈*鸿"],
            ["主要主诉", "发现肝功能异常 6 天"],
            ["示例血压", "140/65mmHg"],
        ]
    ))
    parts.append(paragraph("诊断表已清洗出主要疾病名：肝功能异常、脂肪肝、维生素D缺乏、左心室肥厚、黑棘皮病、肥胖症、高胰岛素血症。"))

    parts.append(paragraph("十一、注意事项", "Heading1"))
    parts.append(bullets([
        "OCR 结果会受 PDF 扫描质量影响，低质量扫描件仍可能出现误识别。",
        "血压阶段识别基于上下文关键词，复杂叙述下建议保留 context 字段用于人工复核。",
        "同一个 PDF 重复运行时，patient_info 会更新，diagnosis_info 和 clinical_indicator 会按 patient_id 清理后重写，避免重复数据。",
        "如果不希望写入 MySQL，可使用 --no-db 参数。",
        "如需正式生产使用，建议将数据库账号密码改为环境变量配置。"
    ]))

    body = "".join(parts)
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:body>
    {body}
    <w:sectPr>
      <w:pgSz w:w="11906" w:h="16838"/>
      <w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440"/>
    </w:sectPr>
  </w:body>
</w:document>"""


def styles_xml():
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:style w:type="paragraph" w:default="1" w:styleId="Normal">
    <w:name w:val="Normal"/>
    <w:rPr><w:rFonts w:eastAsia="宋体" w:ascii="Calibri"/><w:sz w:val="22"/></w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Title">
    <w:name w:val="Title"/>
    <w:rPr><w:rFonts w:eastAsia="黑体" w:ascii="Calibri"/><w:b/><w:sz w:val="36"/></w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Heading1">
    <w:name w:val="heading 1"/>
    <w:rPr><w:rFonts w:eastAsia="黑体" w:ascii="Calibri"/><w:b/><w:sz w:val="30"/></w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Heading2">
    <w:name w:val="heading 2"/>
    <w:rPr><w:rFonts w:eastAsia="黑体" w:ascii="Calibri"/><w:b/><w:sz w:val="26"/></w:rPr>
  </w:style>
  <w:style w:type="table" w:styleId="TableGrid">
    <w:name w:val="Table Grid"/>
    <w:tblPr><w:tblBorders>
      <w:top w:val="single" w:sz="4" w:space="0" w:color="auto"/>
      <w:left w:val="single" w:sz="4" w:space="0" w:color="auto"/>
      <w:bottom w:val="single" w:sz="4" w:space="0" w:color="auto"/>
      <w:right w:val="single" w:sz="4" w:space="0" w:color="auto"/>
      <w:insideH w:val="single" w:sz="4" w:space="0" w:color="auto"/>
      <w:insideV w:val="single" w:sz="4" w:space="0" w:color="auto"/>
    </w:tblBorders></w:tblPr>
  </w:style>
</w:styles>"""


def write_docx():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(OUTPUT, "w", ZIP_DEFLATED) as docx:
        docx.writestr("[Content_Types].xml", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
</Types>""")
        docx.writestr("_rels/.rels", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>""")
        docx.writestr("word/_rels/document.xml.rels", """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>""")
        docx.writestr("word/document.xml", document_xml())
        docx.writestr("word/styles.xml", styles_xml())


if __name__ == "__main__":
    write_docx()
    print(OUTPUT)
