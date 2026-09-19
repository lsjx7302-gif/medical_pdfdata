# 医学术语服务

## 处理链路

`原始术语 → 文本规范化 → 类型识别 → 候选检索 → 上下文消歧 → 标准编码 → 置信度 → 自动通过/人工审核`

术语映射不会覆盖原始抽取值，而是在结果的 `raw.normalized_terms` 中追加可追溯结果。
每项结果均保存原词、规范化词、类型、候选、分项评分、命中规则、标准编码、术语版本和决策。
诊断类术语会额外查询本地 WHO ICD-API，返回 ICD-11 MMS 候选编码、标题、URI 和匹配分数。

## 知识库

知识库位于 `assets/terminology/concepts.json`。本地 `local_concept_id` 是概念唯一身份，
不使用 ICD、LOINC 或 SNOMED CT 编码拼接生成。外部编码只保存在 `external_mappings`：

- `version`：内部术语包版本；
- `system_versions`：ICD、LOINC、SNOMED CT 等外部标准版本；
- `mapping_rules`：按术语类型执行的规范化规则；
- `concepts`：本地概念编号、唯一语义定义、同义词、消歧关键词及外部编码映射。

当前文件是用于验证服务架构的种子集。生产环境应导入机构依法取得、版本明确的完整标准词库，
不能把种子集视为完整 ICD、LOINC 或 SNOMED CT 发布包。

发布新版本时复制并更新知识库版本号；不要原地修改已经处理过历史数据所引用的版本号。
数据库用 `(concept_id, terminology_version)` 保存概念快照，历史映射继续指向原版本。

## 置信度与决策

综合置信度由词面匹配、上下文和类型一致性组成：

`confidence = lexical × 0.65 + context × 0.25 + type × 0.10`

- 高置信度且与第二候选有充分间隔：`auto_approved`
- 中等置信度：`needs_review`
- 低置信度或无可靠候选：`unmapped`

阈值集中定义在 `TerminologyService.map_term`，上线前应使用本机构标注集校准。

`map_term` 当前的自动通过实际条件是：

```python
best["confidence"] >= 0.90 and margin >= 0.08
    and not fuzzy_only                       # 第五级模糊匹配不能独立触发
    and best["external_codes_verified"]      # 必须有外部编码
    and best["external_mapping_exact"]       # 且必须是 equivalent
```

> ⚠️ **后两个条件与「本地概念编号才是概念唯一身份」的设计相冲突**：
> 种子集里 46 个概念只有 7 个登记了外部编码，导致本地完全匹配也进不了自动通过。
> 这是已登记的待办 **P1-1**，详见 [`待办事项.md`](待办事项.md)，此处记录的是**现状**而非目标。

## 六级匹配

候选查询严格按以下级别依次执行，并最多向语义重排器提供十个数据库候选：

1. 原文与本地标准名称完全匹配；
2. 保守预处理后与本地标准名称匹配；
3. 与同义词、简称、缩写或口语描述匹配；
4. 将复合术语拆成基础概念及属性后匹配；
5. n-gram 召回加字符串模糊评分；
6. 可选语义模型对数据库候选重排。

第五级模糊匹配不能独立触发自动编码。第六级接口只能返回候选中的
`local_concept_id` 排序，候选集外编号会被程序丢弃。最终外部编码重新从本地
`terminology_concept_code` 读取，并检查编码体系、编码值和版本是否齐全。

ICD-11 接入不替代本地概念库。系统先完成本地概念映射，再调用本地 ICD-API
补充 `icd11_selected` 和 `icd11_candidates`。如果本地概念库未命中，但 ICD-API
给出较高分候选，则结果进入 `needs_review`，由人工复核后再决定是否沉淀为本地概念。
这样既能自动带出 ICD-11 编码，也避免把外部候选直接当作已审核的本地标准概念。

复合检验术语会保留并拆分 `specimen`、`fasting_state`、`measurement_method`
和 `trend` 等属性。例如“空腹血清葡萄糖定量上升”的基础概念是“葡萄糖”，
属性为血清、空腹、定量和上升。

## 数据库表

- `terminology_version`：术语包及外部标准版本；
- `terminology_concept`：带版本的本地概念及唯一语义定义；
- `terminology_concept_code`：本地概念到多个外部编码体系的版本化映射；
- `terminology_description`：标准名、同义词、简称、口语别名等独立描述实体；
- `terminology_rule`：版本化映射规则；
- `terminology_mapping`：每次真实映射及完整评分证据；
- `terminology_review`：人工审核任务、人员、结论与时间。
- `diagnosis_code_mapping`：诊断术语到 ICD-11 MMS 的结构化编码结果，支持按
  `icd11_code`、患者和审核状态查询。

`MySQLClient` 初始化时同步知识库。低置信度和未映射结果自动进入审核队列。
写入 MySQL 时，诊断类 `normalized_terms` 中的 ICD-11 结果会同步保存到两处：
`terminology_mapping` 回填 `icd11_code`、`icd11_title`、`icd11_uri` 和版本；
`diagnosis_code_mapping` 单独保存原始诊断、本地概念 ID、ICD-11 编码、标题、URI、
匹配分数、置信度、决策和完整证据 JSON。

## 使用示例

```python
from core.knowledge.terminology import TerminologyService

service = TerminologyService()
result = service.map_term(
    "诊断为高血压病",
    context="入院血压160/95mmHg，给予降压治疗",
    term_type="disease",
)
```

本地 ICD-API 部署完成后，诊断结果会自动附带 ICD-11 信息：

```python
result = service.map_term("冠心病", context="冠脉造影提示狭窄", term_type="disease")
result["icd11_selected"]["code"]   # 例如 BA5Z
result["icd11_selected"]["title"]  # 例如 未特指的慢性缺血性心脏病
```

可通过环境变量调整 ICD-API 地址和版本：

```powershell
$env:ICD_API_BASE_URL="http://localhost:8000"
$env:ICD_API_RELEASE_ID="2026-01"
$env:ICD_API_LANGUAGE="zh"
```

查询待审核项：

```python
client.list_pending_terminology_reviews(limit=100)
```

提交审核：

```python
client.review_terminology_mapping(
    review_id=12,
    reviewer="doctor_001",
    status="corrected",
    selected_concept_id="LC-DIS-000001",
    comment="结合血压记录确认为原发性高血压",
)
```

审核状态只允许 `approved`、`rejected` 或 `corrected`。原始候选和评分证据不会删除。

## 术语预处理

`preprocess_medical_term` 只执行保守、可逆向追踪的字符和格式规范化。输出同时保存：

- `original`：输入原文；
- `normalized`：供后续类型识别和候选检索的保守规范化文本；
- `steps`：实际执行过的规则；
- `protected_qualifiers`：检测到的临床限定词。

罗马数字、全角数字、OCR 拆字、拆分缩写及常见单位写法会统一。左右侧、急慢性、
原发/继发、肯定/否定、样本类型、空腹/餐后、定性/定量、诊断状态、术前/术后和
趋势方向不会删除。用于索引的 `match_key` 可以压缩空白，但不会覆盖 `raw_term`
或 `normalized_term`。

## 同义词与别名

同义词不会覆盖成标准名称。每条描述独立保存：

- `description_id`：描述自身的唯一编号；
- `concept_id`：共同指向的本地概念；
- `term_text`：原始描述文本；
- `description_type`：`preferred`、`synonym`、`common_name`、`abbreviation` 或 `colloquial`；
- `language_code`、`source_name`、`status` 和术语版本。

例如“原发性高血压”“高血压病”“高血压”“HTN”“EH”“血压高”“essential hypertension”
是七条不同描述，但共同指向 `LC-DIS-000001`。映射输出同时保留输入原词、命中的
`description_id` 和本地标准概念，不执行破坏性的字符串替换。
