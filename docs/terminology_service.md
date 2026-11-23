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

## catalog 导入（Java 管理后端）

- Python 内部接口 `GET /internal/v1/terminology/catalog` 返回合并后的概念库：
  `version` / `system_versions` / `concepts`（含 `concept_codes`、`descriptions`）/
  `rules`。接口使用内部 service token，不写库。
- Java 管理端（`ADMIN`）调用 `POST /api/v1/terminology/catalog/import` 导入：
  - 写入 `terminology_version` / `terminology_concept` /
    `terminology_concept_code` / `terminology_description` / `terminology_rule`；
  - 按 `terminology_version` 做快照：未出现在新目录的概念置 `active=0`，
    编码/描述/规则先清空再写入；
  - 概念行不删除，避免破坏 `terminology_mapping` 外键；
  - 写审计 `TERMINOLOGY_CATALOG_IMPORT`。
- `assets/terminology/concepts.json` 仍是唯一源；Java 只负责导入和只读搜索，
  不提供概念主数据 CRUD。

## 置信度与决策

综合置信度由词面匹配、上下文和类型一致性组成：

`confidence = lexical × 0.65 + context × 0.25 + type × 0.10`

- 高置信度且与第二候选有充分间隔：`auto_approved`
- 中等置信度：`needs_review`
- 低置信度或无可靠候选：`unmapped`

阈值集中定义在 `TerminologyService.map_term`，上线前应使用本机构标注集校准。

`map_term` 当前的自动通过实际条件是：

```python
external_ok = (
    best["icd11_match_verified"]                 # 疾病类：ICD-11 是唯一外部准入
    if inferred_type == "disease"
    else best["external_codes_verified"]         # 非疾病类：仍要求外部编码
         and best["external_mapping_exact"]      # 且必须是 equivalent
)
best["confidence"] >= 0.90 and margin >= 0.08
    and not fuzzy_only and external_ok           # 第五级模糊匹配不能独立触发
```

`icd11_match_verified` 的判定只针对疾病类：

- 先按原词查 ICD-11；原词得分不足时，再用命中的本地概念标准名查一次，取更高分；
- 选中编码的 `score >= 0.90`，或候选标题 / 命中词与查询词、本地标准名完全一致；
- ICD-11 服务不可用、返回空、或得分不足时该字段为 `false`。

因此疾病类只需本地置信度 + ICD-11 相符，不再要求本地外部编码 equivalent；
检验、症状等非疾病类型不做 ICD-11 查询，仍沿用原有外部编码条件。
`ICD_API_ENABLED=false` 或本地 ICD 服务不可用时，疾病类不会自动通过，
而是进入人工审核（fail-closed）。

> **2026-10-29 业务定稿**：ICD-11 是诊断类唯一外部准入。补高频词、检验词表和队列
> 清理后为 141 个概念（检验 70）、76 条外部编码（按 system+code 去重），
> `auto_approved` 105/121（86.8%）；外部编码非 equivalent 已清零。
> 背景见 [`待办事项.md`](待办事项.md) P1-1。
>
> **2026-11-05 首轮人工审核后**：`terminology_learned` 12 条、复用 1 条 mapping；
> pending 从 16 行 / 15 个术语降到 3 行 / 3 个术语（`颅内感染`、`肝功能异常`、
> `急性感染相关性脑病`，保持 pending）。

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
诊断类即使本地匹配很高，也必须通过 `icd11_match_verified` 才会自动通过；
低分或无法查询的 ICD-11 结果只作为审核证据，不会放行。

复合检验术语会保留并拆分 `specimen`、`fasting_state`、`measurement_method`
和 `trend` 等属性。例如“空腹血清葡萄糖定量上升”的基础概念是“葡萄糖”，
属性为血清、空腹、定量和上升。

> **检验结构化第一版（2026-10-31）**：抽取出的 `lab_results` 不进入
> `terminology_review`，否则每个检验指标都会因为没有 LOINC 外部编码而排队。
> 报表层用本地实验室概念库直接解析 `standard_concept_id`。
>
> **LOINC 2.80（2026-11-05）**：70 个检验概念已建立 77 条 LOINC 映射，全部经
> 官方 2.80 `Loinc.csv` 校验为 `ACTIVE`；报表/JSON/MySQL 已输出
> `LOINC编码` / `LOINC名称`。检验术语**仍不进入**审核队列；后续若要恢复自动
> 通过/人工复用，需要打开 `normalize_extraction(include_lab_results=True)`，
> 并确认 `related` 映射不会误自动通过。校验入口：
> `tools/validate_loinc_mappings.py`。

## 诊断表里的 ICD-11 编码

`normalized_terms` 里的 ICD-11 结果会同步到诊断报表行（CSV / JSON `report_rows` /
MySQL `diagnosis_info`）：

- `ICD-11编码`、`ICD-11名称` 两列与 `诊断内容` 的病名顺序一致，用 `、` 拼接；
- 只发布**已核验**的编码：分数 ≥ 0.90，或标题/命中词与查询词完全一致；
  低分候选仍保存在 `icd11_candidates` / `diagnosis_code_mapping` 作为审核证据；
- 病名缺失时，报表层可用同一个 `ICDAPIClient` 直接查询一次，门槛不变；服务不可用时
  标 `未匹配`，不阻断报表；
- `高血压` → `高血压 2 级`、`贫血` → `中度贫血` 这类不改变疾病身份的限定词允许借用编码；
  `肾性`、`原发性`、`2型` 等会改变疾病身份的限定词不借用。

## 数据库表

- `terminology_version`：术语包及外部标准版本；
- `terminology_concept`：带版本的本地概念及唯一语义定义；
- `terminology_concept_code`：本地概念到多个外部编码体系的版本化映射；
- `terminology_description`：标准名、同义词、简称、口语别名等独立描述实体；
- `terminology_rule`：版本化映射规则；
- `terminology_mapping`：每次真实映射及完整评分证据；
- `terminology_review`：人工审核任务、人员、结论与时间；
- `terminology_learned`：人工审核结论的全局沉淀，按术语复用；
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

人工审核状态只允许 `approved`、`rejected` 或 `corrected`。原始候选和评分证据不会删除。
另有系统状态 `superseded`：重跑后某条 pending 对应的术语不再由当前抽取结果产生，
或归一化结果已变化时，`supersede_stale_terminology_reviews()` 把它标成失效，
不删除记录，保留追溯。队列统计只应看 `status='pending'`。

## 人工审核成果复用

审核不只是改一条记录：`review_terminology_mapping()` 会在同一事务里把结论写入
`terminology_learned`，唯一键为 `(term_type, match_key, terminology_version)`。
`TerminologyService(learned_terms=...)` 在建索引时只接收当前术语库版本的结论，
`map_term()` 在正常匹配之前先查这张索引：

| 审核结论 | 后续匹配行为 |
|---|---|
| `approved` | 直接使用审核后的概念，`confidence=1.0`，不再入审核队列 |
| `corrected` | 直接使用人工改选的概念，`confidence=1.0`，不再入审核队列 |
| `rejected` | 返回 `human_rejected`、无概念，不再入审核队列 |

复用条件很严格：**术语类型相同、归一化字面相同、术语库版本相同、概念仍存在且类型一致**。
任何一条不满足就回到正常的六级匹配，不会把旧结论套到新语境上。命中复用时，
结果里会多一个 `learned_from`（审核人、备注、来源 `review_id`），
`match_evidence` 也会保存它，便于追溯。

疾病类在计算查找键前会先应用 `diagnosis_ocr_corrections`（与诊断抽取同一套规则），
所以 `肥胖疙` / `肥胖疟` / `肥胖疳` 与 `肥胖症` 共用一条 `match_key`。
只在疾病类应用：检验、症状的字面保持原样，避免把同形字改坏。
如果库中已有按未纠错字面写下的 learned 行，新键不会自动命中，需要重审或迁移。

`main.py` 在写数据库的模式下每次运行前读取一次 `terminology_learned`；
`--no-db` 模式不读数据库，因此不会复用。读取失败只会打印警告，不影响抽取。

**存量 pending**：仍然会产生审核任务的术语需要审核员处理一次；重跑后不再产生、
或归一化结果已变化的 pending 会被系统标成 `superseded`，不会永远堆在队列里。
同一术语跨患者重复排队时，审一次即可覆盖后续患者。

命令行入口：

```powershell
python tools/review_terminology.py list
python tools/review_terminology.py stats   # 自动通过/人工审核比例、队列按原因分诊、复用情况
python tools/review_terminology.py audit   # 「不应映射」是否误伤同形词/跨语境
python tools/review_terminology.py approve 12 --reviewer doctor_001
python tools/review_terminology.py correct 12 --reviewer doctor_001 --concept-id LC-DIS-000001
python tools/review_terminology.py reject 12 --reviewer doctor_001 --comment "不是诊断"
python tools/review_terminology.py learned
python tools/review_terminology.py concepts 高血压
```

`stats` 复刻自动通过门槛，按“第一条未满足的条件”给每条 pending 分类
（`core/knowledge/terminology_audit.py`）：概念库缺词、置信度不足、候选间隔不足、
仅模糊匹配、外部编码缺失、ICD-11 未验证。2026-10-29 补高频词后样例库为 112 条
pending：59 条置信度不足、40 条概念库缺词、9 条外部编码非 equivalent、4 条概念库缺词
但 ICD-11 有命中；最大头已从“缺词”转为“置信度/等价性”。

`correct` 必须给出 `--concept-id`；`approve` 省略时沿用映射已有概念；
`reject` 不接受概念。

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
