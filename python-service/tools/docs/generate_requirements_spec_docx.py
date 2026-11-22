"""Generate the project requirements specification (Word).

Run from the repository root:
    .venv/Scripts/python.exe python-service/tools/docs/generate_requirements_spec_docx.py
"""

from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from docx_helpers import (
    ACCENT,
    ACCENT_DARK,
    ACCENT_SOFT,
    AMBER,
    AMBER_SOFT,
    INK,
    LINE,
    MUTED,
    WHITE,
    add_bottom_border,
    add_body,
    add_bullet,
    add_callout,
    add_page_field,
    add_section_heading,
    add_subheading,
    add_table,
    set_run_font,
    shade,
    set_cell_text,
    set_cell_margins,
)


OUTPUT = Path(__file__).resolve().parents[3] / "docs" / "病例项目需求规格说明书_v0.1.docx"

STATUS_COLORS = {
    "已确认": ("E4F2EE", ACCENT_DARK),
    "已实现": ("E4F2EE", ACCENT_DARK),
    "部分实现": (AMBER_SOFT, AMBER),
    "待开发": ("EEF1F0", MUTED),
    "待确认": (AMBER_SOFT, AMBER),
    "不纳入本期": ("F0F0F0", MUTED),
}


def setup_document():
    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(1.8)
    section.left_margin = Cm(2.0)
    section.right_margin = Cm(2.0)
    section.different_first_page_header_footer = True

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
    set_run_font(
        header.add_run("医疗 PDF 病历结构化与管理系统 · 需求规格说明书 v0.1"),
        size=8,
        color=MUTED,
    )

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.LEFT
    set_run_font(footer.add_run("项目文档 · 2026-11-19    "), size=8, color=MUTED)
    set_run_font(footer.add_run("第 "), size=8, color=MUTED)
    add_page_field(footer)
    set_run_font(footer.add_run(" 页"), size=8, color=MUTED)

    return doc


def add_cover(doc):
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(42)
    paragraph.paragraph_format.space_after = Pt(4)
    set_run_font(
        paragraph.add_run("医疗 PDF 病历结构化与管理系统"),
        size=11,
        bold=True,
        color=ACCENT,
    )

    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(4)
    set_run_font(paragraph.add_run("需求规格说明书"), size=30, bold=True, color=INK)

    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(16)
    set_run_font(paragraph.add_run("v0.1（草案）"), size=15, color=MUTED)

    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(24)
    add_bottom_border(paragraph, color=ACCENT, size=12, space=8)

    for label, value in [
        ("文档版本", "v0.1"),
        ("编制日期", "2026-11-19"),
        ("文档状态", "草案，待甲方确认"),
        ("编制单位", "项目组"),
        ("适用范围", "医疗 PDF 病历结构化与管理系统本期建设"),
    ]:
        paragraph = doc.add_paragraph()
        paragraph.paragraph_format.space_after = Pt(2)
        set_run_font(paragraph.add_run(f"{label}："), size=9.5, bold=True, color=MUTED)
        set_run_font(paragraph.add_run(value), size=9.5)

    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(24)
    paragraph.paragraph_format.space_after = Pt(2)
    set_run_font(
        paragraph.add_run(
            "本文件用于统一项目范围、功能、数据、接口和验收口径。"
            "标记【待确认】的内容需甲方书面确认后生效；"
            "标记【待开发】的内容尚未完成。"
        ),
        size=9.5,
        color=MUTED,
    )
    paragraph = doc.add_paragraph()
    set_run_font(paragraph.add_run("项目文档 · 请以双方确认版本为准"), size=8.5, color=MUTED)

    doc.add_page_break()


def add_document_control(doc):
    add_section_heading(doc, "0", "文档控制")
    add_table(
        doc,
        ["版本", "日期", "状态", "说明"],
        [["v0.1", "2026-11-19", "草案", "初版；整合已实现功能、已确认规则和待确认事项。"]],
        widths=[1.8, 2.6, 2.4, 10.2],
        font_size=9,
    )
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(10)
    set_run_font(
        paragraph.add_run(
            "说明：本文件是需求基线草案，不替代详细设计、接口文档和数据库表说明。"
            "相关技术细节见第 13 节参考资料。"
        ),
        size=9.5,
        color=MUTED,
    )


def add_toc(doc):
    add_section_heading(doc, "", "目录")
    sections = [
        "1  文档说明",
        "2  项目背景与目标",
        "3  项目范围",
        "4  用户角色与权限",
        "5  业务流程",
        "6  功能需求",
        "7  数据需求",
        "8  接口需求",
        "9  非功能需求",
        "10  验收标准",
        "11  状态矩阵：已确认 / 待确认 / 已实现 / 待开发",
        "12  已知限制与风险",
        "13  假设、依赖与变更管理",
        "14  待甲方确认问题",
        "15  签署",
        "附录 A  参考资料",
    ]
    for item in sections:
        paragraph = doc.add_paragraph()
        paragraph.paragraph_format.space_after = Pt(2)
        set_run_font(paragraph.add_run(item), size=10)


def build():
    doc = setup_document()
    add_cover(doc)
    add_document_control(doc)
    add_toc(doc)

    # 1
    add_section_heading(doc, "1", "文档说明")
    add_subheading(doc, "1.1", "编写目的")
    add_body(
        doc,
        "本文档定义医疗 PDF 病历结构化与管理系统本期的建设范围、用户角色、业务流程、"
        "功能需求、数据需求、接口需求、非功能需求和验收标准，作为开发、测试、"
        "甲方确认和验收的共同基线。",
    )
    add_subheading(doc, "1.2", "适用范围")
    add_body(
        doc,
        "适用于 PDF / 扫描病历的结构化抽取、术语与编码标准化、人工审核与修正、"
        "数据重建、查询、报表、审计，以及 Java 管理后端和 Python 抽取服务的本期建设。"
        "前端、院内系统对接和患者身份合并按本文档标记的范围执行。",
    )
    add_subheading(doc, "1.3", "读者对象")
    add_body(
        doc,
        "甲方项目负责人、临床/病案审核人员、信息科、开发与测试团队、验收人员。",
    )
    add_subheading(doc, "1.4", "术语与缩写")
    add_table(
        doc,
        ["术语", "说明"],
        [
            ["PDF / OCR", "便携式文档格式 / 光学字符识别；扫描件需 OCR。"],
            ["ABPM", "动态血压监测。"],
            ["BP", "血压。"],
            ["ICD-11", "世界卫生组织国际疾病分类第 11 版，用于疾病/诊断编码。"],
            ["LOINC", "检验项目与观测标识标准，用于检验项目编码。"],
            ["LLM", "大语言模型；本系统用于动态血压兜底和部分抽取辅助。"],
            ["JWT", "基于令牌的登录认证机制。"],
            ["RBAC", "基于角色的访问控制。"],
            ["UAT", "用户验收测试。"],
        ],
        widths=[3.2, 13.8],
        font_size=9,
        bold_indexes=(0,),
    )
    add_subheading(doc, "1.5", "状态标记")
    add_table(
        doc,
        ["标记", "含义"],
        [
            ["已实现", "当前代码已具备，相关测试通过。"],
            ["部分实现", "核心能力已有，但界面、批量、外围或完整闭环尚未完成。"],
            ["待开发", "本期或后续计划开发，当前尚未提供。"],
            ["待确认", "需要甲方确认后才能定稿或进入开发。"],
            ["不纳入本期", "明确不在本期范围，后续单独立项。"],
        ],
        widths=[3.0, 14.0],
        font_size=9,
        bold_indexes=(0,),
        status_index=0,
        status_colors=STATUS_COLORS,
    )
    add_subheading(doc, "1.6", "相关文档")
    for item in [
        "HANDOFF.md：Python 抽取系统交接文档。",
        "docs/管理后端实施方案.md：Java 管理后端实施方案与进度。",
        "docs/api.md：Python FastAPI 接口说明。",
        "docs/数据库表说明.md：临床表逐字段说明。",
        "docs/待办事项.md：未解决问题清单。",
        "docs/病例项目甲方确认清单.docx：本次需求/权限/术语确认清单。",
    ]:
        add_bullet(doc, item, size=9.8)

    # 2
    add_section_heading(doc, "2", "项目背景与目标")
    add_subheading(doc, "2.1", "项目背景")
    add_body(
        doc,
        "医院病历以 PDF、扫描件和不同模板的文书为主，关键信息分散在入院记录、病程记录、"
        "诊断、检验和动态血压报告等章节中。人工整理耗时、口径不一致，术语和编码难以复用。"
        "项目目标是在系统运行时自动抽取并标准化关键数据，同时保留人工审核、修正和追溯能力。",
    )
    add_subheading(doc, "2.2", "建设目标")
    for item in [
        "稳定抽取患者身份（脱敏）、住院、医疗事件、血压、诊断和检验。",
        "用本地概念库、ICD-11 和 LOINC 对术语和编码进行标准化。",
        "提供审核、修正、重建和审计能力，保证数据可追溯。",
        "同一份数据统一输出到 JSON、四张 CSV、MySQL 和管理 API。",
        "人工审核结论按术语沉淀，后续抽取自动复用。",
    ]:
        add_bullet(doc, item, size=10.2)
    add_subheading(doc, "2.3", "成功标准")
    add_body(
        doc,
        "在双方确认的样例集上，结构化结果行数和关键字段达到验收标准；"
        "JSON、CSV、MySQL 和接口数据保持一致；审核/修正/重建闭环可用；"
        "合规、权限和审计要求通过甲方确认。",
    )

    # 3
    add_section_heading(doc, "3", "项目范围")
    add_subheading(doc, "3.1", "本期范围")
    for item in [
        "PDF / 扫描件上传、文本层解析、OCR 和结果缓存。",
        "患者身份识别与脱敏、就诊/住院关联、医疗事件与章节定位。",
        "血压、诊断、检验的结构化抽取和报表输出。",
        "本地概念库、术语匹配、ICD-11 疾病编码、LOINC 检验编码。",
        "术语审核、通用审核任务、人工修正、单次住院重建。",
        "JSON、四张 CSV、MySQL、Java 管理 API、结果文件下载和审计。",
        "登录、JWT、refresh/logout、角色权限。",
    ]:
        add_bullet(doc, item, size=10.1)
    add_subheading(doc, "3.2", "本期不包含 / 后续范围")
    for item in [
        "医护审核前端页面（待确认是否必须在上线前提供）。",
        "用户/角色管理界面与批量账号维护（当前只有初始管理员）。",
        "针对血压/诊断/检验/事件/患者的直接编辑接口（当前通过修正层）。",
        "HIS / EMR / LIS / PACS 对接、HL7/FHIR、SSO/LDAP。",
        "患者身份合并与跨院主索引。",
        "CSV 结果文件下载（当前支持 JSON 结果文件）。",
        "移动端、离线使用和患者端。",
    ]:
        add_bullet(doc, item, size=10.1)
    add_subheading(doc, "3.3", "系统边界")
    add_table(
        doc,
        ["组件", "职责", "数据库权限"],
        [
            ["Python 抽取服务", "PDF/OCR、抽取、术语、事实和报表生成；生产环境无状态。", "生产不写 MySQL"],
            ["Java 管理后端", "临床/管理表唯一写者；审核、修正、重建、查询、审计。", "临床 + 管理表 DML"],
            ["MySQL", "临床结构化数据、管理表、术语和审计。", "共享 medical 库"],
            ["ICD-11 / LLM / OCR", "外部编码、模型和 OCR 依赖；按配置启用。", "无"],
        ],
        widths=[3.4, 10.2, 3.4],
        font_size=9,
        bold_indexes=(0,),
    )

    # 4
    add_section_heading(doc, "4", "用户角色与权限")
    add_subheading(doc, "4.1", "角色定义")
    add_table(
        doc,
        ["角色", "典型用户", "职责"],
        [
            ["VIEWER", "科研、质控、科室查看人员", "查看患者、住院、事件、血压、诊断、检验、报表和审核队列；不能修改。"],
            ["REVIEWER", "临床医生、编码员、病案审核员", "审核术语和临床数据、提交修正、触发重建、上传抽取。"],
            ["ADMIN", "系统管理员、项目负责人", "用户/角色管理、全量审核同步、自动通过术语回填、审计日志和全部数据。"],
        ],
        widths=[2.4, 5.0, 9.6],
        font_size=9,
        bold_indexes=(0,),
    )
    add_subheading(doc, "4.2", "权限矩阵")
    add_table(
        doc,
        ["功能", "VIEWER", "REVIEWER", "ADMIN"],
        [
            ["患者/住院/事件/血压/诊断/检验/报表查询", "✓", "✓", "✓"],
            ["审核队列查看", "✓", "✓", "✓"],
            ["审核认领、通过、驳回、评论", "—", "✓", "✓"],
            ["术语审核提交结论", "—", "✓", "✓"],
            ["自动通过术语回填", "—", "—", "✓"],
            ["人工修正创建/修改/退役", "—", "✓", "✓"],
            ["单次住院重建", "—", "✓", "✓"],
            ["上传抽取", "—", "✓", "✓"],
            ["结果文件下载", "—", "✓", "✓"],
            ["审计日志查询", "—", "—", "✓"],
            ["用户/角色管理", "—", "—", "待开发"],
        ],
        widths=[8.6, 2.8, 2.8, 2.8],
        font_size=9,
    )
    add_subheading(doc, "4.3", "账号与数据范围（待确认）")
    for item in [
        "当前为全局角色，尚未实现科室/患者范围隔离。",
        "当前只有启动时的初始管理员，用户管理 API/界面待开发。",
        "是否接入院内账号、SSO 或 LDAP 待确认。",
        "审核任务是否由管理员指派、是否需要双人复核待确认。",
    ]:
        add_bullet(doc, item, size=9.8)
    add_subheading(doc, "4.4", "审核责任（待确认）")
    add_body(
        doc,
        "需甲方指定术语、诊断、血压、检验的审核责任人、每日/每周审核量和时限。"
        "审核结论会写入 terminology_learned，并在后续抽取中复用；因此审核责任和审批规则"
        "是上线前的必要确认项。",
    )

    # 5
    add_section_heading(doc, "5", "业务流程")
    add_subheading(doc, "5.1", "主流程")
    add_table(
        doc,
        ["步骤", "参与方", "输入", "输出", "状态"],
        [
            ["1 上传/接入", "REVIEWER/ADMIN 或上游系统", "PDF/扫描件", "待处理病例", "已实现"],
            ["2 文本解析/OCR", "Python", "PDF", "规范化文本、页码", "已实现"],
            ["3 结构化抽取", "Python", "文本", "事件、血压、诊断、检验", "已实现"],
            ["4 术语与编码", "Python + 本地概念库", "原始术语", "标准概念、ICD-11/LOINC", "已实现"],
            ["5 待确认队列", "系统", "自动通过/不确定术语", "pending / pending_confirmation", "已实现"],
            ["6 医护审核/修正", "REVIEWER/ADMIN", "审核队列", "人工结论、修正层", "部分实现（前端待开发）"],
            ["7 重建", "Java + Python", "raw_original + 修正 + learned", "effective 数据", "已实现"],
            ["8 查询/输出/审计", "全部角色", "结构化数据", "JSON/CSV/MySQL/API/审计", "已实现"],
        ],
        widths=[3.0, 4.0, 3.5, 4.5, 2.0],
        font_size=8.6,
        bold_indexes=(0,),
    )
    add_subheading(doc, "5.2", "关键控制点")
    for item in [
        "系统自动通过（auto_approved）不等于医护确认；自动通过术语同样进入待确认队列。",
        "审核结论按“术语类型 + 归一化文本 + 术语库版本”沉淀，后续同一术语自动复用。",
        "人工修正不直接改原始抽取；通过 manual_change 记录，重建时应用并保留原始值。",
        "重建从归档 raw_original 开始，应用 ACTIVE 修正和 learned 术语，再统一落库。",
        "归档过期时返回 409，修正保持 ACTIVE，等下次抽取生效。",
        "所有审核、修正、重建和用户管理操作写审计日志。",
    ]:
        add_bullet(doc, item, size=9.8)

    # 6
    add_section_heading(doc, "6", "功能需求")
    add_body(
        doc,
        "下表按编号列出本期功能。状态以当前代码和测试为准；“待确认”表示需要甲方确认后"
        "才能定稿或进入开发。",
        size=9.5,
        color=MUTED,
    )
    add_table(
        doc,
        ["编号", "功能", "需求说明", "状态"],
        [
            ["FR-01", "病例上传与解析", "支持 PDF 与扫描件；OCR 提取文本；上传大小默认 50MB；结果缓存。", "已实现"],
            ["FR-02", "患者身份与脱敏", "识别姓名/住院号并脱敏；生成患者内部编号和住院编号；同名同姓不自动合并。", "已实现"],
            ["FR-03", "医疗事件与章节", "识别入院、病程、查房、会诊、出院等事件；记录时间、科室、医生、页码。", "已实现"],
            ["FR-04", "血压", "只收动态血压四类值：动态值、全天/日间/夜间平均值；时间优先报告旁日期、病程抬头、文书抬头；过滤建议值/目标值/范围值。", "已实现"],
            ["FR-05", "诊断", "识别疾病诊断和会诊诊断；过滤签名、页眉、乱码、检查描述；区分确诊/待查/排除等状态；输出 ICD-11。", "已实现"],
            ["FR-06", "检验", "抽取项目、数值/定性值、单位、标本、时间、参考范围、异常标记；输出 LOINC 2.80；跨入院重复保留多行。", "已实现"],
            ["FR-07", "术语标准化", "本地概念库 + 六级匹配 + 置信度；疾病用 ICD-11，检验用 LOINC；低置信度进入审核。", "已实现"],
            ["FR-08", "术语审核与复用", "待审队列包含 pending 和 pending_confirmation；支持通过/纠正/驳回；结论写入 terminology_learned 并复用；审核前端见 FR-17。", "已实现"],
            ["FR-09", "通用审核任务", "按血压、诊断、检验、事件、诊断编码规则生成任务；支持认领、通过、驳回、重开、评论。", "已实现"],
            ["FR-10", "人工修正", "支持 UPSERT/DELETE/APPEND；同一实体只允许一条 ACTIVE；匹配不到标为 ORPHANED；保留原始值和审计。", "已实现"],
            ["FR-11", "重建", "从归档 raw_original + ACTIVE 修正 + learned 术语重建；job 跟踪；同一 visit 加锁；归档过期 409。", "已实现"],
            ["FR-12", "查询与报表", "患者/住院/事件/血压/诊断/检验/报表行/来源文书/归档状态查询；四张 CSV 与 JSON 同源。", "已实现"],
            ["FR-13", "结果输出", "JSON、四张 CSV、MySQL、管理 API；结果文件支持 json/raw/raw_original/report_rows；CSV 文件下载待补。", "部分实现"],
            ["FR-14", "审计", "记录操作者、动作、实体、患者/住院、before/after；支持 ADMIN 查询。", "已实现"],
            ["FR-15", "认证与权限", "JWT 登录；refresh token 轮换和 logout；BCrypt 12；VIEWER/REVIEWER/ADMIN 角色。", "已实现"],
            ["FR-16", "用户/角色管理", "管理员创建/停用账号、修改角色、重置密码；账号来源和 SSO 待确认。", "待开发"],
            ["FR-17", "审核前端", "术语确认、通用审核、修正、病例详情和报表页面；当前只有后端 API。", "待开发"],
            ["FR-18", "院内系统集成", "HIS/EMR/LIS/PACS、HL7/FHIR、SSO/LDAP；需甲方提供接口文档。", "待确认"],
            ["FR-19", "批量抽取/任务编排", "当前 Python 支持批量；Java 管理端为单文件同步抽取；批量队列和异步任务待确认。", "部分实现"],
            ["FR-20", "患者身份合并", "patient_identity_link 表已建；合并/拆分接口待开发（后续）。", "待开发"],
        ],
        widths=[1.2, 3.2, 9.6, 3.0],
        font_size=8.2,
        bold_indexes=(0, 1),
        status_index=3,
        status_colors=STATUS_COLORS,
    )
    add_subheading(doc, "6.1", "已确认业务规则")
    for item in [
        "血压：只保留动态血压四类值；单次、四肢、入院查体等只保留在原始 JSON。",
        "检验：跨入院的重复检验保留多行，不按值合并；按 visit 过滤统计。",
        "诊断：报表层严格过滤噪声，事实层保留并标记 is_noise；两层口径有意不同。",
        "术语：疾病类必须通过 ICD-11 核验；检验采用 LOINC；自动通过仍需医护确认（待甲方书面确认）。",
        "人工修正：报表层和事实层共用修正表；事实层保留 original_* 原始值。",
        "输出：report_rows 是 JSON / CSV / MySQL 的统一出口；Java 是临床表唯一写者。",
        "归档：全文/JSON 存档当前默认保留 7 天（待甲方确认）；结构化表长期保留；原始 PDF 由上游保存。",
    ]:
        add_bullet(doc, item, size=9.8)
    add_subheading(doc, "6.2", "当前实现边界")
    add_callout(
        doc,
        "当前后端已具备抽取、审核、修正、重建、查询、结果下载和审计能力；"
        "审核前端、用户管理、直接编辑接口和院内系统对接尚未完成。"
        "本文档不会把“后端已实现”等同于“业务已验收”。",
    )

    # 7
    add_section_heading(doc, "7", "数据需求")
    add_subheading(doc, "7.1", "数据实体")
    add_table(
        doc,
        ["数据组", "主要表/对象", "说明"],
        [
            ["临床主数据", "patient_info、visit、source_document", "患者、住院和来源文书。"],
            ["事实数据", "medical_event、blood_pressure、diagnosis", "事件和事实层，保留原始值/标记。"],
            ["报表数据", "clinical_indicator、diagnosis_info、lab_info", "报表行，由 report_rows 统一生成。"],
            ["术语数据", "terminology_*、diagnosis_code_mapping", "概念、映射、审核、learned、ICD 编码。"],
            ["管理数据", "app_user、app_refresh_token、manual_change、review_task、review_action、audit_log、rebuild_job", "登录、修正、审核、审计和重建任务。"],
            ["归档", "medical_record", "按 visit 保存脱敏全文和结构化 JSON 快照。"],
        ],
        widths=[3.0, 8.2, 5.8],
        font_size=8.8,
        bold_indexes=(0,),
    )
    add_subheading(doc, "7.2", "输出数据")
    for item in [
        "JSON 运行结果：每个 PDF 一份，包含 raw、raw_original、report_rows。",
        "四张 CSV：总览表、血压记录表、诊断表、检验记录表，与 JSON report_rows 同源。",
        "MySQL：临床事实/报表表与 JSON/CSV 保持一致。",
        "管理 API：患者/住院/审核/修正/重建/术语/结果文件/审计。",
    ]:
        add_bullet(doc, item, size=9.8)
    add_subheading(doc, "7.3", "数据保留（待确认）")
    for item in [
        "结构化表长期保留；全文/JSON 存档默认 7 天，可通过配置调整。",
        "原始 PDF 属于上游输入，本系统不归档、不自动删除。",
        "审计日志保留期限待甲方确认。",
        "数据所有权、删除策略和历史回填范围待确认。",
    ]:
        add_bullet(doc, item, size=9.8)
    add_subheading(doc, "7.4", "数据质量规则")
    for item in [
        "血压时间不能为空；无法确定时间时标为“时间待确认”，而不是编造时间。",
        "诊断不能把签名、页眉、乱码、检查描述当疾病诊断。",
        "检验过滤明显不合理的 OCR 粘连数值；单位/参考范围按原文输出。",
        "JSON、CSV、MySQL 和接口数据必须一致；差异视为缺陷。",
        "所有人工修改和重建必须有审计记录。",
    ]:
        add_bullet(doc, item, size=9.8)

    # 8
    add_section_heading(doc, "8", "接口需求")
    add_subheading(doc, "8.1", "Python 内部接口")
    add_table(
        doc,
        ["接口", "用途", "约束"],
        [
            ["GET /internal/v1/health", "存活与契约版本", "Bearer service token；不查 DB"],
            ["POST /internal/v1/extract", "上传 PDF 抽取", "multipart；返回 raw/report_rows，不写库"],
            ["POST /internal/v1/rebuild", "归档 raw 重建", "raw_original + 修正 + learned；返回 payload"],
            ["POST /internal/v1/terminology/decision-plan", "术语审核落库计划", "校验规则并返回 learned match_key；不写库"],
        ],
        widths=[6.2, 5.6, 5.2],
        font_size=8.8,
        bold_indexes=(0,),
    )
    add_subheading(doc, "8.2", "Java 管理 API")
    add_table(
        doc,
        ["接口组", "主要能力", "状态"],
        [
            ["/api/v1/auth", "登录、refresh、logout、me", "已实现"],
            ["/api/v1/patients、/visits", "患者/住院/事件/血压/诊断/检验/报表/归档查询", "已实现"],
            ["/api/v1/extractions", "上传 PDF 抽取", "已实现"],
            ["/api/v1/manual-changes", "修正创建/更新/退役/重新启用/孤儿列表", "已实现"],
            ["/api/v1/visits/{id}/rebuild", "单次住院重建；rebuild-jobs 查询", "已实现"],
            ["/api/v1/reviews", "通用审核任务", "已实现"],
            ["/api/v1/terminology", "术语审核、概念搜索、自动通过回填", "已实现"],
            ["/api/v1/visits/{id}/artifacts/{name}", "结果文件下载（JSON；CSV 待补）", "部分实现"],
            ["/api/v1/audit-logs", "审计查询", "已实现"],
        ],
        widths=[6.0, 8.6, 2.4],
        font_size=8.8,
        bold_indexes=(0,),
        status_index=2,
        status_colors=STATUS_COLORS,
    )
    add_subheading(doc, "8.3", "外部集成（待确认）")
    for item in [
        "HIS / EMR / LIS / PACS 是否对接、接口标准和网络位置。",
        "HL7 / FHIR / 自定义接口的选择。",
        "院内账号、SSO、LDAP 或统一身份认证。",
        "接口鉴权、限流、超时、重试和对账要求。",
    ]:
        add_bullet(doc, item, size=9.8)
    add_subheading(doc, "8.4", "接口约束")
    for item in [
        "内部接口使用独立 service token，公网反代拒绝 /internal/*。",
        "抽取上传默认 50MB；Python 公开批量默认 20 个文件。",
        "契约版本 contract_version=1；Java/Python 双端需保持兼容。",
        "管理 API 使用 JWT；修改类接口要求 REVIEWER/ADMIN。",
    ]:
        add_bullet(doc, item, size=9.8)

    # 9
    add_section_heading(doc, "9", "非功能需求")
    add_subheading(doc, "9.1", "性能")
    for item in [
        "单份处理时间和并发目标【待确认】；OCR 与 LLM 是主要耗时来源。",
        "当前 Java 管理端为单文件同步抽取；批量/异步任务编排【待确认】。",
        "重建按 visit 串行加锁，避免并发覆盖。",
        "批量处理需给出窗口、峰值量和失败重试要求。",
    ]:
        add_bullet(doc, item, size=9.8)
    add_subheading(doc, "9.2", "安全")
    for item in [
        "JWT HS256；BCrypt 12；refresh token 只存 SHA-256 哈希并轮换。",
        "VIEWER/REVIEWER/ADMIN 角色隔离；修改类接口限制角色。",
        "列表默认只返回脱敏姓名/住院号；原文和结果文件限制 REVIEWER/ADMIN。",
        "SQL 参数化；排序字段白名单；CORS 白名单；生产 HTTPS 反代。",
        "所有审核、修正、重建和用户管理操作写审计日志。",
    ]:
        add_bullet(doc, item, size=9.8)
    add_subheading(doc, "9.3", "隐私与合规（待确认）")
    for item in [
        "脱敏规则是否满足院内要求；是否需要额外去标识化标准。",
        "是否允许调用外部大模型；如不允许，需私有化模型或关闭 LLM。",
        "全文/JSON 存档保留 7 天是否接受；原始 PDF 保存责任方。",
        "等保、个人信息保护法、医疗数据管理办法和安全评审要求。",
        "数据所有权、使用范围、能否用于模型优化。",
    ]:
        add_bullet(doc, item, size=9.8)
    add_subheading(doc, "9.4", "可靠性与可维护性")
    for item in [
        "抽取/重建按事务落库；失败不留下半成品。",
        "重建幂等；归档过期返回 409；修正保持 ACTIVE。",
        "配置通过环境变量集中管理；Alembic 管临床表，Flyway 管管理表。",
        "报表统一走 report_rows，避免 CSV/DB 两套逻辑。",
        "备份、监控、告警和容灾方案【待确认】。",
    ]:
        add_bullet(doc, item, size=9.8)

    # 10
    add_section_heading(doc, "10", "验收标准")
    add_subheading(doc, "10.1", "当前样例基线")
    add_body(
        doc,
        "以下为 2026-11-18 在 10 份样例病例上的实测基线，用于回归和差异比对；"
        "新增病例后需重新建立基线。",
        size=9.5,
        color=MUTED,
    )
    add_table(
        doc,
        ["数据表", "行数", "说明"],
        [
            ["patient_info", "10", "10 份样例患者"],
            ["visit", "10", "每个患者 1 次住院"],
            ["source_document", "10", "来源 PDF"],
            ["medical_event", "375", "医疗事件"],
            ["blood_pressure", "20", "事实层；报表 19 行（同值全天/日间合并）"],
            ["diagnosis", "278", "事实层；报表 47 行"],
            ["clinical_indicator", "19", "血压报表行"],
            ["diagnosis_info", "47", "诊断报表行"],
            ["lab_info", "406", "检验报表行"],
            ["medical_record", "10", "归档快照"],
        ],
        widths=[5.2, 2.4, 9.4],
        font_size=8.8,
        bold_indexes=(0,),
    )
    add_subheading(doc, "10.2", "验收指标")
    for item in [
        "行数与基线一致；JSON、CSV、MySQL、接口数据零差异。",
        "关键字段准确率/召回率【待确认】；需甲方提供标注和阈值。",
        "术语自动通过 + 医护确认流程可用；审核结论可复用。",
        "修正 → 重建 → 恢复闭环可用；审计完整。",
        "权限、脱敏、留存和外部依赖满足合规要求。",
        "验收集建议 20–50 份脱敏病例【待确认】。",
    ]:
        add_bullet(doc, item, size=9.8)
    add_subheading(doc, "10.3", "验收方式")
    add_body(
        doc,
        "建议按“演示 → 样例跑批 → UAT → 问题清单关闭 → 双方签字”的流程验收。"
        "本期已知限制（见第 12 节）需在验收前确认是否接受，或转为遗留问题。",
    )

    # 11
    add_section_heading(doc, "11", "状态矩阵：已确认 / 待确认 / 已实现 / 待开发")
    add_table(
        doc,
        ["类别", "事项", "状态", "说明"],
        [
            ["业务规则", "血压只收动态四类值", "已确认", "原始值保留在 JSON。"],
            ["业务规则", "检验跨入院保留多行", "已确认", "不按值合并。"],
            ["业务规则", "诊断两层噪声口径", "已确认", "报表严、事实层保留并标记。"],
            ["业务规则", "自动通过术语仍需医护确认", "待确认", "已按业务要求调整，进入 pending_confirmation；待甲方书面确认。"],
            ["业务规则", "人工修正两层共用", "已确认", "事实层保留 original_*。"],
            ["业务规则", "report_rows 统一出口", "已确认", "JSON/CSV/DB 同源。"],
            ["数据保留", "全文归档 7 天", "待确认", "可由配置调整。"],
            ["功能", "抽取/术语/报表", "已实现", "Python 服务。"],
            ["功能", "审核/修正/重建/查询/审计", "已实现", "Java 管理后端。"],
            ["功能", "artifact、refresh/logout、审计查询", "已实现", "后端 API。"],
            ["功能", "审核前端", "待开发", "当前只有 API。"],
            ["功能", "用户/角色管理", "待开发", "当前只有初始管理员。"],
            ["功能", "直接编辑接口", "待开发", "当前走修正层。"],
            ["功能", "CSV artifact", "待开发", "当前 JSON artifact。"],
            ["功能", "HIS/EMR/LIS/PACS/SSO", "待确认", "需接口文档和排期。"],
            ["功能", "患者身份合并", "待开发", "表已建，无接口；后续阶段。"],
            ["权限", "查看/审核/管理分账号", "待确认", "角色已支持，用户管理待开发。"],
            ["权限", "科室/患者数据范围", "待确认", "当前全局角色。"],
            ["审核", "审核责任人/SLA/双人复核", "待确认", "需甲方指定。"],
            ["验收", "验收集/指标/金标准", "待确认", "需甲方提供。"],
            ["合规", "外部 LLM / 留存 / 等保", "待确认", "上线前必须确认。"],
        ],
        widths=[2.2, 6.4, 3.2, 5.2],
        font_size=8.4,
        status_index=2,
        status_colors=STATUS_COLORS,
    )

    # 12
    add_section_heading(doc, "12", "已知限制与风险")
    add_subheading(doc, "12.1", "当前已知限制")
    for item in [
        "样例库有 3 条不确定术语 + 62 条自动通过术语待医护确认。",
        "8 行检验没有可定位的检测时间（test7 5 行、test8 3 行）。",
        "3 个病名暂无可靠 ICD-11 编码：心肌损害、肝功能异常、急性感染相关性脑病。",
        "审核前端、用户管理、直接编辑接口、院内系统对接尚未完成。",
        "全文归档默认 7 天；跨入院重复检验保留多行。",
        "报表表按 patient 重建；同一患者多 visit 时，重建一个 visit 会重算该患者报表行。",
        "外部依赖：ICD-11 服务、LLM API、OCR/Tesseract；不可用时部分能力降级。",
    ]:
        add_bullet(doc, item, size=9.8)
    add_subheading(doc, "12.2", "主要风险")
    add_table(
        doc,
        ["风险", "影响", "缓解措施"],
        [
            ["样例不具代表性", "规则覆盖不足、验收返工", "甲方提供 20–50 份多模板/扫描件样例。"],
            ["OCR 质量差", "字段漏抽/错抽", "页级 LLM 兜底、人工审核、质量指标。"],
            ["术语/编码不准确", "数据可信度下降", "ICD-11/LOINC 核验、人工审核、learned 复用。"],
            ["合规未确认", "无法上线", "提前确认外部 LLM、留存、脱敏和等保要求。"],
            ["数据量/并发超预期", "处理时间不可控", "批量任务、队列、性能测试和扩容方案。"],
            ["范围蔓延", "工期和验收失控", "变更管理、版本基线和本期边界。"],
        ],
        widths=[4.2, 6.0, 6.8],
        font_size=8.8,
        bold_indexes=(0,),
    )

    # 13
    add_section_heading(doc, "13", "假设、依赖与变更管理")
    add_subheading(doc, "13.1", "假设")
    for item in [
        "甲方提供脱敏样例、字段/报表模板和验收标注。",
        "甲方指定审核责任人、术语/编码负责人和试点用户。",
        "甲方提供合规要求、部署环境和院内接口文档。",
        "医院网络允许访问必要的 ICD-11/LLM/OCR 服务。",
    ]:
        add_bullet(doc, item, size=9.8)
    add_subheading(doc, "13.2", "依赖")
    add_table(
        doc,
        ["依赖", "用途", "备注"],
        [
            ["MySQL 8.4", "临床和管理数据", "Docker 数据卷；需备份策略。"],
            ["ICD-11 服务", "疾病编码核验", "不可用时疾病类不自动通过。"],
            ["SiliconFlow LLM", "动态血压兜底/抽取辅助", "需 API Key；合规需确认。"],
            ["Tesseract + chi_sim", "扫描件 OCR", "需安装本体和中文语言包。"],
            ["Docker / 院内网络", "部署和访问", "端口 3306/8000/8080/8081。"],
        ],
        widths=[4.2, 6.0, 6.8],
        font_size=8.8,
        bold_indexes=(0,),
    )
    add_subheading(doc, "13.3", "变更管理")
    for item in [
        "需求变更需提交变更单，说明范围、影响、工期和验收方式。",
        "变更经双方确认后升级文档版本；影响已验收内容的需重新验收。",
        "未确认事项不默认进入本期；按“建议默认”推进的需在纪要中记录。",
    ]:
        add_bullet(doc, item, size=9.8)

    # 14
    add_section_heading(doc, "14", "待甲方确认问题")
    add_table(
        doc,
        ["#", "需要确认的问题", "影响", "负责人", "截止时间"],
        [
            ["01", "谁使用系统？查看、审核、管理是否分账号？", "角色模型和前端设计", "", ""],
            ["02", "谁负责审核术语/诊断/血压/检验？多久一次？", "审核流程和上线运营", "", ""],
            ["03", "能否提供更多病例？数量和标注由谁负责？", "规则覆盖和验收可信度", "", ""],
            ["04", "术语和编码的最终权威是谁？ICD-11/LOINC 口径？", "术语审核和验收标准", "", ""],
            ["05", "是否需要科室/患者数据范围？是否接入 SSO/LDAP？", "权限模型和账号管理", "", ""],
            ["06", "是否允许外部 LLM？留存、脱敏、等保要求？", "合规与架构", "", ""],
            ["07", "审核前端是否必须上线前提供？", "前端排期和上线范围", "", ""],
            ["08", "是否需要 HIS/EMR/LIS/PACS 对接？标准是什么？", "集成工期和接口设计", "", ""],
            ["09", "本期字段是否新增用药/手术/过敏/生命体征？", "数据模型和抽取范围", "", ""],
        ],
        widths=[0.9, 8.2, 4.6, 1.7, 1.6],
        font_size=8.6,
        bold_indexes=(1,),
    )
    add_callout(
        doc,
        "未形成结论的事项按《病例项目甲方确认清单》中的建议默认方案推进，"
        "并在会议纪要中记录负责人和截止时间。",
        warn=True,
    )

    # 15
    doc.add_page_break()
    add_section_heading(doc, "15", "签署")
    add_body(
        doc,
        "双方确认本文件 v0.1 作为本期需求基线；标记【待确认】的内容在后续版本补充，"
        "标记【待开发】的内容按项目计划推进。",
    )
    add_table(
        doc,
        ["角色", "姓名/职务", "签字", "日期"],
        [
            ["甲方项目负责人", "", "", ""],
            ["甲方临床/病案", "", "", ""],
            ["甲方信息科", "", "", ""],
            ["乙方项目负责人", "", "", ""],
        ],
        widths=[4.0, 5.2, 4.6, 3.2],
        font_size=9.2,
    )

    # Appendix
    add_section_heading(doc, "附录 A", "参考资料")
    for item in [
        "HANDOFF.md：Python 抽取系统交接文档。",
        "docs/管理后端实施方案.md：Java 管理后端实施方案与进度。",
        "docs/api.md：Python FastAPI 接口说明。",
        "docs/数据库表说明.md：临床表逐字段说明。",
        "docs/待办事项.md：未解决问题清单。",
        "docs/病例项目甲方确认清单.docx：需求/权限/术语确认清单。",
        "NOTICE.md、docs/loinc/LoincLicense_5.6.txt：LOINC 版权与许可。",
    ]:
        add_bullet(doc, item, size=9.8)

    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(18)
    add_bottom_border(paragraph, color=LINE, size=6, space=4)
    set_run_font(
        paragraph.add_run("本文件为 v0.1 草案，不替代正式合同、详细设计、接口文档和数据库表说明。"),
        size=8.5,
        color=MUTED,
    )

    doc.core_properties.title = "医疗 PDF 病历结构化与管理系统需求规格说明书"
    doc.core_properties.subject = "项目需求规格说明书 v0.1"
    doc.core_properties.author = "项目组"
    doc.core_properties.comments = "草案，待甲方确认"
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUTPUT)
    print(f"generated: {OUTPUT} ({OUTPUT.stat().st_size} bytes)")


if __name__ == "__main__":
    build()
