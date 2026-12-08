# 项目交接文档

交接日期：2026-07-24　最后更新：2026-12-02

> **目录变更（2026-11-09）**：Python 抽取代码已移到 `python-service/`。本文中的相对路径（`main.py`、`core/`、`db/`、`config/`、`output/`、`data/`、`tests/` 等）均相对 `python-service/`。仓库根目录还有 `java-backend/`（Spring Boot 管理后端）、`docs/` 和 `docker-compose.yml`。

这份文档写给完全没有上下文的新对话。请先读完再继续改项目，尤其是“绝对不要踩的坑”部分。

## 1. 我们在做什么任务

项目目录：`D:\all_project\medical\pdf_medical_v4_qwen`

这个项目是在做“医疗 PDF 病历结构化抽取与术语标准化”。目标不是简单把 PDF 文字识别出来，而是把病历里的关键信息稳定抽成结构化数据，并同步保存到：

- JSON 运行结果：`output/json/*.json`
- 四个 CSV 表：`output/tables/当前结果_总览表.csv`
- 四个 CSV 表：`output/tables/当前结果_血压记录表.csv`
- 四个 CSV 表：`output/tables/当前结果_诊断表.csv`
- 四个 CSV 表：`output/tables/当前结果_检验记录表.csv`
- MySQL 数据库：`medical` 库中的患者、诊断、血压指标、术语映射等表

重点业务要求：

- 每个 PDF 系统运行时就要尽量抽出正确结果，不能依赖用户一张图一张图手工指出。
- JSON、数据库、四个 CSV 必须同步，不能出现“CSV 对了但数据库错了”。
- 患者身份要脱敏：脱敏姓名来自姓名，脱敏住院号来自住院号，不能混用。
- 血压时间不能空；病程记录中的血压优先用病程记录时间，入院情况中的血压用入院时间，其他情况取最近合理时间。
- “建议监测后的血压”“目标血压”“参考血压”不是实测值，不能写入血压结果。
- 诊断内容不能把签名、页眉、乱码、检查描述当成疾病诊断。
- 医学术语映射要走本地标准概念库、同义词库、规则、置信度、版本和人工审核，不要让大模型直接编标准编码。

## 2. 当前关键流程

主入口：`main.py`

现在输出流程已经改成统一出口：

1. `core.pipeline.run()` 抽取 PDF。
2. `main.prepare_result_for_outputs()` 给每个结果补患者内部编号、本次住院编号，并生成统一标准行 `report_rows`。
3. JSON 保存的是带 `report_rows` 的结构化结果。
4. CSV 由 `core.reporting.report.save_readable_reports()` 从同一份 `report_rows` 写出。
5. MySQL 由 `db.mysql_client.MySQLClient.insert_structured_tables()` 优先使用 `structured_json["report_rows"]` 写入。

这点非常重要：以后如果要改血压、诊断、身份字段，优先改 `core.reporting.report` 里生成 `report_rows` 的逻辑，保证 JSON、CSV、数据库一起变。

## 3. 已经完成了什么

### 3.1 统一 JSON、CSV、数据库输出

相关文件：

- `main.py`
- `core/reporting/report.py`
- `db/mysql_client.py`

已经做的事：

- 增加 `prepare_result_for_outputs()`。
- 增加 `attach_report_rows()`。
- 增加 `build_readable_report_rows()`。
- 数据库写入改为优先使用 `report_rows`。
- 四个 CSV 也使用同一份 `report_rows`。

当前校验结果（2026-10-16 复核，血压口径收窄之后）：

- 总览表：10 条
- 血压记录表：19 条（只含动态血压报告的全天/日间/夜间平均值，见 3.8；同口径的事实表 20 行，
  差的 1 行是 test.pdf 同值不同时段的两条记录）
- 诊断表：47 条
- JSON 标准行数和 CSV 行数一致
- 数据库写入成功
- 数据库血压时间空值：0 条

### 3.2 患者身份脱敏与编号修复

相关文件：

- `core/extraction/`
- `tests/test_privacy.py`

已经做的事：

- 住院号 OCR 变形也能识别，例如 `8#tt9`、`8##*##9`、`8#stt:t9` 会统一成 `8****9`。
- 脱敏姓名来自姓名：源文件已经脱敏的 `卢#齐` 保留为 `卢*齐`（首字 + `*` + 末字）；
  未脱敏的完整姓名 `卢齐` 仍只保留首字 `卢*`。
- 脱敏住院号来自住院号，例如 `8#tt9` 输出 `8****9`。
- 患者内部编号和本次住院编号仍是内部 ID，不能替代脱敏姓名或脱敏住院号。

典型修复：

- `test4.pdf` 原来脱敏住院号显示“未提及”，现在是 `8****9`。
- `test4.pdf` 和 `test3.pdf` 不能再被当作同一个人。之前 `config/manual/duplicate_medical_records.json` 里有错误映射，已经清空为 `{}`。

### 3.3 血压时间和血压过滤规则

相关文件：

- `core/extraction/`
- `core/reporting/report.py`
- `config/manual/blood_pressure_corrections.json`
- `config/manual/blood_pressure_additions.json`
- `tests/test_mysql_client.py`

已经做的事：

- 病程记录、首次病程记录、主治医师查房记录、主任医师查房记录中的血压优先使用病程记录页眉时间。
- 入院情况/入院查体里的血压优先使用入院时间。
- 支持 OCR 漏空格时间，例如 `2026-05-0208:21` 会识别为 `2026-05-02 08:21:00`。
- 过滤建议值、目标值、参考值，例如“目标血压”“建议监测血压”“如血压超过”等。
- 四肢血压保留部位，例如 `左上：141/88mmHg`，测量类型为 `四肢血压（左上）`（只在 `output/json` 原始结果里，报表和事实表不收，见 3.8）。
- 动态血压区分全天、日间、夜间平均值。
- 同一个血压在诊断依据、诊疗经过中重复出现时，要降低优先级，不要覆盖真正查房记录的时间。

典型修复：

- `test4.pdf` 中 `右上：148/73mmHg` 现在是 `2026-04-29 11:07:00`，时间来源是 `首次病程记录`（抽取层结果，报表层按 3.8 不收该值）。

### 3.4 诊断乱码清洗

相关文件：

- `core/reporting/diagnosis_rows.py`（`_doctor_diagnoses()` / `_looks_like_ocr_noise()` 都在这里）
- `tests/test_mysql_client.py`

已经做的事：

- `_doctor_diagnoses()` 增加常见疾病候选词。
- `_looks_like_ocr_noise()` 用于过滤签名、医师名、乱码符号串。
- 会诊意见如果只是检查描述，例如眼科视力、眼压、眼底检查，且没有疾病词，不进入诊断表。
- 常见 OCR 错字做归一，例如“肥胖疳”按“肥胖症”，“脂肢肝/脂股肚”按“脂肪肝”。

典型修复：

`test9.pdf` 原来诊断表里有类似：

```text
(')7f】 主孛台医师夕」畜壬名:菩翼′6翼_…i〉《谱『譬】签名
```

现在 `test9.pdf` 诊断表只保留：

- 心内科：`高血压、短阵室性心动过速、儿童青少年代谢综合征、肥胖症、脂肪肝、胰岛素抵抗、糖耐量受损`
- 内分泌遗传代谢科：`高血压、肥胖症、脂肪肝`

### 3.5 医学术语服务

相关文件：

- `core/knowledge/terminology.py`
- `assets/terminology/concepts.json`
- `assets/terminology/catalog_v1_priority.json`
- `assets/terminology/catalog_v1_units.json`
- `docs/terminology_service.md`
- `db/mysql_client.py`

已经建立的思路：

- 本地标准概念库：每个标准含义有本地概念编号。
- 同义词和别名库：原始名称、简称、OCR 错字都作为描述保存，不直接覆盖成同一个词。
- 规则库：文本预处理、单位归一、术语归一。
- 六级匹配：
  1. 完全匹配
  2. 标准化后匹配
  3. 同义词/缩写匹配
  4. 规则匹配
  5. 模糊匹配
  6. 语义模型/大模型辅助排序
- 大模型只能辅助拆分、判断、解释、候选排序，不能直接创造标准编码。
- 置信度用于判断自动通过还是进入人工审核。
- `terminology_review` 中只保留真正需要审核、且具备医学术语特征的 unmapped/needs_review 结果。

### 3.6 输出确定性修复（2026-09-12）

**问题**：同一份 PDF 跑两次，JSON 里 `normalized_terms[].decomposition.attributes` 的顺序会变，例如 `["急性","慢性"]` 和 `["慢性","急性"]` 交替出现。原因是 `sorted(set(hits), key=len)` 只按长度排序，等长元素的先后取决于 set 迭代顺序，而 **Python 字符串哈希是随机化的（PYTHONHASHSEED），每个进程都不同**。

**影响**：JSON 结果和数据库 `terminology_mapping.match_evidence` 在两次运行间会有顺序差异。不影响 CSV、血压/诊断表的内容和条数，但破坏了"可复现"这条基本要求。

**修复**：两处都补上确定的次级排序键。

- `core/knowledge/terminology.py::decompose_medical_term` — `key=lambda item: (-len(item), item)`
- `core/knowledge/terminology.py` 的 L5 模糊检索位置排序 — `key=lambda item: (-item[1], item[0])`

**验证方式**：连跑两次完整批处理，比对全部 10 个文件的 `raw` + `report_rows`，MD5 完全一致。修复前两次指纹是不同的。

> 排查类似问题时，不要用"跑两次结果一样"来判断管线是否确定——先确认没有 set 迭代顺序进入输出。项目里 `sorted(set(...))` 这种写法要特别小心。

### 3.7 诊断过滤修复：非疾病片段、OCR 错字、两层标记（2026-09-19）

**问题**：`test9.pdf` 诊断内容尾部混入 `标准,可`、`进一步完善相关`、`鉴别`，
第 3.4 节记录的"心内科只保留 7 个病名"目标未达成。

**根因**：`core/reporting/diagnosis_rows.py::_complete_diagnosis_content()` 的回退路径
**只有反面条件**（不含 OCR 噪声符号、不以黑名单词开头），从不要求结果"像病名"。
实测 10 份病历：词表命中 231 条，回退保留 42 条——其中 38 条是垃圾，
**4 条是真诊断，只是被 OCR 打坏了字**（`低钙血疳`/`上呼吸道感梢`/`脑肪肝`）。

**关键发现**：那 4 条的正确写法**本来就在 `diagnosis_terms` 里**，只是纠错发生在
认词**之后**。而仓库里唯一一个正面校验器 `is_valid_disease_name` 被埋在
`db/mysql_client.py` 一段 `return` 之后的不可达代码里，从未执行。

**修复**（四处）：

1. **OCR 纠错外置并前置**：新增 `assets/rules/domain_rules.json::diagnosis_ocr_corrections`，
   在 `_doctor_diagnoses()` **之前**应用。原先散在 3 处的纠正表合并成一份——
   其中"肥胖疳→肥胖症"原有两份实现且已不一致（一份用区间 `疠-痿`，
   另一份另列 `肥胖疟`/`肥胖疙`，因为这两个字落在区间外）。
2. **校验器迁移并补强**：`is_valid_disease_name()` / `clean_disease_name()` 迁到
   `core/extraction/diagnosis.py`（`core/` 本就不依赖 `db/`），回退路径加上正面要求；
   新增"行动计划前缀"判定（`^(进一步|完善|建议|…)`），否则
   `进一步查心脏彩超、血管炎五项协助` 会因含"血管炎"的"炎"字漏过。
3. **事实层打标记不删行**：`diagnosis` 事实表加 `is_noise` 列（镜像 `is_duplicate` 的写法），
   由 `core/knowledge/facts.py::build_diagnosis_facts()` 计算。判据比报表层**宽容**
   （只标记"没有任何疾病信号"的行），因为事实行保留着周围的临床散文。
4. 删除 `db/mysql_client.py` 中 `insert_structured_tables()` 里不可达的遗留块
   （77 行）及仅供它使用的 4 个函数。

**验证方式**：87 个测试全过；整批重跑后 CSV 诊断表 48 → 47 行、`test9` 恢复 7 个病名；
事实表仍 278 行、42 行 `is_noise=1`；报表表零碎片；连跑两次 `raw`+`report_rows` 逐字节一致。

> **两层口径是有意不同的**：报表层严（CSV / `diagnosis_info`，给人看），
> 事实层宽（`diagnosis`，归档用）。事实层的 `normalized_diagnosis` 仍保留 OCR 原样
> （如 `1. 低钙血疳`），只有 `is_noise` 判定用了纠错后的文本——所以按正确写法
> 直接查事实层会查不到，需要按标记或模糊匹配。
> 另：`1. 头痛待查` 被标记为噪声，它是唯一有争议的一条，理由见第 8 节。

### 3.8 血压口径：只保留动态血压报告里的四类值（2026-10-16）

相关文件：

- `core/extraction/blood_pressure.py`（`KEPT_BP_MEASUREMENT_TYPES` / `is_kept_bp_measurement_type` / `dynamic_bp_measurement_type_near` / `_bp_label_context`）
- `core/reporting/bp_rows.py`（报表层过滤）
- `core/knowledge/facts.py`（事实表过滤）
- `core/knowledge/manual_records.py`（人工补充记录，两层共用）
- `tests/test_bp_scope.py`

- 报表层（CSV、`clinical_indicator`）和事实表（`blood_pressure`）**同一口径**，只保留：
  `动态血压值`、`全天血压平均值`、`日间血压平均值`、`夜间血压平均值`。
- 单次实测、血压范围、四肢血压、入院查体血压、起床后清醒平均、白天/夜间血压最大值
  都不进这两层，只留在 `output/json` 的原始抽取结果里（抽取层不做过滤，保证原始结果完整）。
- 时段标签只认数值**前面**就近的那个（同一句、40 字以内）：病程里
  “最高可达140/98mmHg，……查24小时动态血压示白天血压最大值144/94mmHg”这种引用别处
  动态血压的写法，前面的数值不会被算成动态血压平均值。最大值另起
  `白天血压最大值` / `夜间血压最大值` 等类型，同样被口径过滤掉。
- 同一天的 全天 和 日间 可能同值（test.pdf 的 `163/80`）：抽取层判重键和事实层判重键
  都带上了测量类型，两条都留；报表层把同值同时段的两条合成一行，测量类型写成
  「全天血压平均值、日间血压平均值」。**所以两层比的是数值集合，行数可以差**：
  样例病历 10 份重跑后事实表 20 行、报表 19 行，数值集合逐文件一致
  （`tests/test_bp_scope.py::SampleCorpusScopeTests` 守着这条）。
- 值的写法不求「动态血压值」这几个字，认的是语义：`ABPM` 缩写算动态血压；
  收缩压、舒张压分开写
  （`收缩压平均125mmHg，波动于103-168mmHg；舒张压平均78mmHgs，波动于57-113mmHg`，
  test1.pdf 的真实写法）会合成一条；没有 X/Y 对的 `收缩压115mmHg，舒张压64mmHg`
  只要同一句里有动态血压字样也会合成。分句写的平均值跟报告抬头定类型
  （`24小时动态血压监测：…。收缩压平均…` → 全天血压平均值），抬头没有时段词的写成
  `动态血压值`。普通病程里分开提到的收缩压/舒张压不会被合成，`tests/test_bp_scope.py`
  有反例测试。
- test1.pdf 的 `125/78` 原先只能靠人工补录，现在抽取层也能认出来；两层都让
  **人工确认的记录优先**（同值、同测量类型时丢弃自动抽取的那条），所以日期仍是人工核对的
  `2024-05-09`，行数不变。
- 报表层判重（复述副本）不受影响：它比的是原文相似度和来源优先级，同值的不同时段
  会被合成一行而不是丢弃。
- 动态血压的时间绑定规则与复核状态分层见 **3.12**。3.8 只负责值的口径：收哪四类值、
  同值不同时段怎么判重。
- 「同一口径」只指**数值集合**：人工修正表（`config/manual/blood_pressure_corrections.json`）从
  2026-11-05 起同时作用于报表层和事实层（见 3.20）；事实层把修正前的时间/来源/类型/值
  保存在 `original_*` 列。test.pdf 的 163/80 两层日期现在都是 `2026-05-10`；事实层仍是
  2 行（全天/日间）、报表合成 1 行。

### 3.9 人工审核结论沉淀与复用（2026-10-17）

在此之前 `review_terminology_mapping()` 只改当前患者的 `terminology_review` /
`terminology_mapping`，同一术语换个患者还会重新进 pending，审核量随病历数线性增长。

现在审核结论会写进新表 `terminology_learned`：

- 唯一键 `(term_type, match_key, terminology_version)`，一个术语一个版本只有一条结论；
- `approved` / `corrected` 记住人工确认的本地概念，`rejected` 记住「不应映射」；
- `TerminologyService(learned_terms=...)` 在正常六级匹配之前先查这张表，命中时
  `confidence=1.0`、`decision=human_*`、`match_method=human_learned`，不再创建 pending；
- 只有**类型相同、归一化字面相同、术语库版本相同、概念仍存在**才复用；否则回落到正常匹配；
- `main.py` 在写库模式下每次运行前读取一次；`--no-db` 不读数据库，因此不复用；
  读取失败只打警告，不影响抽取。

审核入口是 `tools/review_terminology.py`（`list` / `approve` / `correct` / `reject` /
`learned` / `concepts`）。`correct` 必须给 `--concept-id`，`reject` 不接受概念。
`terminology_mapping.match_evidence` 里会保存 `learned_from`（审核人、备注、来源 review_id）。

### 3.10 原始存档保留策略（2026-10-17）

下游会以结构化接口数据为准，所以原始全文不再长期保留：

- **原始 PDF**：`data/raw/pdf` 是上游输入箱，不是系统存档。本系统不归档、也不自动删除；
  样例 PDF 继续供测试使用，删了测试会失效。
- **`medical_record`**：每个 `visit_id` 只保留最新 1 行；默认保留 **7 天**
  （`MEDICAL_ARCHIVE_RETENTION_DAYS`）。`0` = 不保存全文/JSON 存档，负数 = 永久保留；
  非法值按「永久保留」处理，避免拼写错误导致提前删除。`created_at` 已加索引。
- **PDF 文本缓存**：`data/interim/cache/pdf_text` 可随时由 PDF 重建，纳入清理工具。
- **长期保留的数据**：拆分后的结构化表（`blood_pressure`、`diagnosis` 等）和
  `output/json`（不含全文）。接口数据不受保留期影响。

清理入口是 `tools/prune_archives.py`，默认 dry-run，只有加 `--apply` 才删除。
原始 PDF 需要显式 `--include-pdfs`，且默认跳过 `test*.pdf`。
旧策略曾留下 240 行；2026-10-29 跑批后已收敛为 10 行（每个 visit 1 行）。

### 3.11 诊断自动通过：ICD-11 是疾病类唯一外部准入（2026-10-17 引入，2026-10-29 定稿）

`auto_approved` 现在分两类判定：

- 通用条件：置信度 ≥ 0.90、与第二候选间隔 ≥ 0.08、非模糊匹配；
- **疾病类只要求 `icd11_match_verified`**，不再要求本地外部编码 verified/equivalent；
- 非疾病类（检验、症状等）仍要求外部编码 verified + equivalent，且不查 ICD-11。

ICD-11 查询逻辑：

- 先按原词查 ICD-11；原词得分不足时，回退到命中的本地概念标准名再查一次，取更高分；
- 选中编码非空，且 `score >= 0.90`，或候选标题/命中词与查询词、本地标准名完全一致；
- ICD-11 服务关闭或不可用时，诊断类不会自动通过，进入人工审核（fail-closed）；
- `selected_concept` 保留 `icd11_match_verified` / `icd11_match_score`，
  可直接看出某条诊断为什么没自动通过。

2026-10-29 业务确认「ICD-11 是诊断类唯一外部准入」后落地：旧的两个外部编码条件只对
非疾病类型生效。叠加后面的术语队列清理后，最终 `auto_approved` 105/121（86.8%），pending 16 行 /
15 个术语；没有术语再因“外部编码非 equivalent”留在队列。`2型糖尿病` 这类本地
ICD-10 映射是 `broader` 的诊断，现在只要 ICD-11 通过且置信度/间隔达标也会自动通过。

### 3.12 动态血压日期认准与复核状态分层（2026-10-21）

动态血压四类值（见 3.8）已在报表/事实层收窄，但每条值该配哪一天还容易认错。
现在日期由 `dynamic_bp_date_resolution()`（`core/extraction/blood_pressure.py`）按
原文能支持的顺序解析：

1. **报告旁边印着的检查日期**：数值前 200 字、同一句内最近的日期
   （test9.pdf 的 `(2026-05-04 赞皇县中医院)`）；
2. **所在病程记录的抬头日期**：`2026-05-03 09:57 主任医师查房记录`（日期在标题前）
   或 `首次病程记录\n2026-05-01 11:25`（日期在标题后）；
3. **所在文书的抬头字段**：`记录日期/记录时间/入院时间/出院时间/检查时间/报告时间`；
4. 都没有 → 时间未识别。

页眉横幅（`病程记录姓名：…`）和 `入院时间：…`/`出院时间：…` 这类字段值不会被当成
“报告旁边的检查日期”；`完成时间` 只在会诊记录里算当前文书字段，其他文书里出现的是
引用的会诊记录。长文书的页眉会重复标题（`出院记录` 每页一次），取字段时跳过重复的
同名标题，保证第一页的 `入院时间/出院时间` 仍在当前文书范围内。

日期 OCR 打坏时（`2O26-O5-O4`）只在日期 token 内把 `O/o→0`、`I/l/|→1`，且修完必须
能解析；长度不变，血压数值不受影响。

复核状态按“时段标签 + 日期是否足够确定”分层：

| 日期来源 | 复核状态 | 置信度 |
|---|---|---|
| 报告旁检查日期 | `已确认` | 0.95 |
| 所在病程记录抬头 | `已确认` | 0.90 |
| 文书抬头字段（只能推定） | `推定时间` | 0.75 |
| 时间未识别 | `时间待确认` | 0.55 |
| 日期或数值经过 OCR 修正 | `OCR修正待复核` | ≤0.70 |
| 时段标签不在四类值里 | `待复核` | ≤0.60 |

样例 10 份重跑：报表 19 行里 13 行从 `待复核` 变成 `已确认`（test4 3、test5 1、
test7 3、test8 3、test9 3），5 行标成 `推定时间`（test3 3、test.pdf 2；test.pdf 的
全天/日间同值在报表合成一行），test1 保留人工确认。事实表 20 行里 13 已确认 +
6 推定时间 + 1 人工确认。test4.pdf 的三条动态血压日期原来是空，现在是 `2026-05-01`。

`core/reporting/bp_rows.py` 的来源优先级同步识别两个新来源：
`dynamic_bp_progress_note_time` 与病程记录同级（4），`dynamic_bp_record_header_time`
与入院/出院/动态血压同级（3）；文书抬头日期不再被当成“明确检查日期”（5）。
`core/reporting/csv_io.py` 补了两个来源的中文显示。测试见
`tests/test_bp_time_resolution.py`。

人工修正表（`config/manual/blood_pressure_corrections.json`）从 2026-11-05 起同时作用于
事实层；修正前的抽取时间/来源保存在 `blood_pressure.original_*` 列，见 3.20。

### 3.13 术语审核队列分诊、OCR 变体复用与失效队列清理（2026-10-21）

这一轮没有替人做审核结论，只是把“队列里在等什么”和“结论能不能复用”先修好：

1. **按原因分诊**。`tools/review_terminology.py stats` 用
   `core/knowledge/terminology_audit.py::pending_reason()` 复刻自动通过门槛，
   给每条 pending 标出第一条未满足的条件。样例库当前：
   - 当前有效 mapping 140 条：`auto_approved` 6（4.3%）、`needs_review` 50、`unmapped` 84；
   - pending 134 行 / 111 个不同术语，同一术语重复排队 23 行；
   - 64 行 / 57 个术语是概念库没有、ICD-11 也无可靠命中；38 行 / 30 个术语概念库没有
     但 ICD-11 有命中；31 行 / 24 个术语置信度低于 0.90；1 个（`心力衰竭`）是本地概念
     没登记外部编码。
   - 结论：102/134 行（76%）的根因是概念库缺词，不是门槛把正确匹配挡住了。
     补 `assets/terminology/concepts.json` 比继续加审核规则更能缩短队列。
2. **同一个病的 OCR 变体共用一条结论**。术语匹配在疾病类上先走诊断同一套
   `diagnosis_ocr_corrections`，`肥胖疙/肥胖疟/肥胖疳` 归一成 `肥胖症`，
   `terminology_learned` 的查表键也用归一后的字面。已有人工结论时这些变体直接命中
   `human_corrected`，不再各自排队。只在疾病类应用，检验/症状的字面不改。
3. **重跑不把失效项留在队列里**。`terminology_mapping` 默认保留历史行；概念库扩充后
   同一术语从 `needs_review` 升级为 `auto_approved` 时会刷新该行并关闭旧 pending（见 3.16）；
   每次 `insert_terminology_mappings()` 结束时由
   `supersede_stale_terminology_reviews()` 把本轮不再产生、或归一化结果已变化的
   pending 审核标成 `superseded`（`reviewer='system'`），不删除 mapping。
   样例重跑后 pending 从 151 收敛到 134，历史/失效 mapping 17 条。
4. **「不应映射」的同形异义检查**。`tools/review_terminology.py audit` 检查四类冲突：
   rejected 字面在概念库里有同名条目、跨患者复用了 rejected 结论、同一字面出现在
   其他术语类型、同一 learned 键结论冲突。逻辑由 `tests/test_terminology_audit.py`
   覆盖。2026-11-05 首轮审核后 learned 12 条，audit 报 1 条
   `rejected_reused_across_patients`（`结缔组织疾病` 跨 2 个患者），已确认是
   同一类别词的预期复用。

> **2026-11-05 首轮人工审核完成**：10 个 OCR 拼接碎片和 2 行类别词
> `结缔组织疾病` 标记为 rejected；`慢性心力衰竭急性发作` corrected 到
> `心力衰竭`（LC-DIS-000007）。pending 从 16 行 / 15 个术语降到 **3 行 / 3 个术语**
> （`颅内感染`、`肝功能异常`、`急性感染相关性脑病`），按业务决定保持 pending，
> 等补本地概念或人工指定编码。`terminology_learned` 12 条，已复用 1 条 mapping。
> 之后同一术语（含 OCR 变体）再出现会直接复用。

注意：术语库版本仍是 `2026.07.1`。如果某个库已经用未纠错的 OCR 字面写过 learned
结论，这次归一化不会自动命中旧键，需要重审一次或做键迁移；当前样例库没有 learned 行，
不受影响。

### 3.14 两层判重统一：事实层标记，报表层丢弃（2026-10-21）

周报定的口径是「事实层标记重复并保留行，报表层丢弃副本，人工修正只影响报表层」。
（2026-11-05 更新：人工修正改为两层共用，事实层用修正值并保留 `original_*` 原始列，
见 3.20；判重口径不变。）
之前事实层的 `_is_duplicate()` 要求测量时间完全相同，而复述副本恰恰时间不同，
结构上抓不到；报表层却用 `_bp_is_copied_narrative()` 直接丢弃，两层对同一行
给出不同答案。

现在：

- `core/extraction/bp_dedupe.py` 提供共享的 `is_copied_narrative()`、
  `measurement_site()` 和 `copy_key()`。报表层与事实层都从这里导入，不再各写一套。
- 事实层在 `build_blood_pressure_facts()` 里记录每条源记录是否为复述、值 + 部位键；
  `_mark_duplicates()` 先按原来的「同值 + 同时 + 同事件 + 原文相似」判重，再把
  复述副本标成 `is_duplicate=1`，挂到同值同部位的非复述正本的
  `duplicate_group_id` 上。行和测量时间都保留。
- 报表层行为不变：只有存在同值同部位的非复述正本时才丢弃副本；如果整份病历只有
  复述（test9 的动态血压值在 context 里带「出院诊断」，但它是唯一来源），仍然保留。
- 人工修正（`config/manual/blood_pressure_corrections.json`）从 2026-11-05 起两层共用：
  事实层写修正值，修正前的抽取值保存在 `original_*` 列；test.pdf 的 163/80
  两层日期现在一致（2026-05-10），事实层仍是 2 行、报表合成 1 行。

样例 10 份重跑后输出不变：报表 19 行、事实 20 行，`blood_pressure.is_duplicate`
目前 0 条（收窄后的四类值里没有“有正本的复述副本”）。新增 2 条口径测试：
有正本时事实标记 / 报表丢弃，只有复述时两层都保留。

### 3.15 动态血压 LLM 兜底（2026-10-23 引入，2026-10-29 起默认开启）

OCR 会把数字粘连（`151 654`）、单位写坏（`mmHgs`/`mmkHg`）、把收缩压/舒张压拆成两句，
规则会漏值或抽错。这一轮加了一条页级模型兜底；最初是 opt-in，2026-10-29 起**默认开启**，
用 `--no-bp-llm` 或 `MEDICAL_BP_LLM=0` 关闭：

- 入口：`core/extraction/bp_llm.py::enrich_dynamic_bp_records()`，在术语归一之后、
  `build_standardized_facts()` 之前注入；默认运行，`--no-bp-llm` / `MEDICAL_BP_LLM=0` 关闭。
- 选页：按 `动态血压/ABPM`、四类时段标签、血压对数、拆分式收缩压/舒张压、邻近完整日期
  打分，最多前 3 页，同文本去重；不按“OCR 质量差”选页。
- 校验：模型只提供候选。数值必须是页内原文出现的 2–3 位数字（`source_text` 必须能定位），
  时段标签必须在四类值内，建议/目标/范围/四肢/起床后/最大值一律拒绝；数值仍以规则为准，
  同页同类型不同值只记 `value_conflict`，不覆盖规则行。
- 合并：规则记录保留原顺序和 `index`；同值同时段匹配后补 `page_number`，
  不新增行；规则完全没有的类型才追加，标 `LLM待复核`（`<=0.70`，OCR 修复 `<=0.60`）。
- 日期：模型日期必须能在血压值前定位、能解析出完整 `20xx` 日期，并排除签名/会诊/
  其他检查/页眉；`explicit_nearby` 和 `progress_note` 可覆盖规则日期，`record_header`
  只在规则日期为空时补位。覆盖后状态标 `LLM待复核`，JSON 保留 `rule_date_candidate`
  和 `date_decision`；日期变化会改变该条 `bp_id`（`bp_id` 含测量时间），这是用户选择的
  “LLM 日期优先”的已知代价。
- 隐私/成本：prompt 只放脱敏后的页文本；缓存键是
  `sha256(版本 + 模型 + 脱敏页文本)`；每份病历最多 3 页，失败只记
  `raw["llm_bp_extraction"]["errors"]`，不中断主流程。

已验证（2026-10-23，当时默认关闭）：

- 默认关闭：10 份样例仍是血压事实 20 行、报表 19 行，状态分布
  `13 已确认 / 6 推定时间 / 1 人工确认`，JSON 无 `llm_bp_extraction` 键，`chunks` 仍为 0。
- test3 页 13：模型返回 3 条，规则值 115/64、117/65、105/58 全部匹配，补了
  `page_number`；`151/54` 和起床后 114/63 没有进入事实（OCR 粘连修复由单测覆盖）。
- test9 页 1/7/13：重复报告页合并为 3 条，日期保持 `2026-05-04`，`page_number=7`。
- test7 页 8/10/6：3 条平均值保持病程记录日期 `2026-05-04`，没有采用签名日期；
  起床后 135/95 仍只留在原始 JSON。
- 全量 10 份：模型返回 37 条、校验通过 36 条、拒绝 1 条（test7 页 10 的
  `source_not_located`），规则匹配 20 条、新增 0 条、日期覆盖 0 条、数值冲突 0 条；
  事实仍 20 行、报表仍 19 行，值/日期/状态与默认关闭基线逐项一致。19 条事实补齐了
  `page_number`；test1 的人工确认行不走 LLM，页码仍为空。
- 新增 `tests/test_bp_llm.py` 19 个用例（全部 mock，不跑真实 API）；当时全套 170 个用例。
  2026-10-29 默认开启后增加 1 个开关语义测试，当前 20 个。

2026-10-29 默认开启验证：10 份样例全部走该兜底（JSON 都有 `llm_bp_extraction`），
selected_pages 共 16 页、cache_hits 16、api_calls 0、records_matched 20、added 0、
date_overrides 0、errors 0；血压事实仍 20 行、报表仍 19 行，19 条事实补了 `page_number`
（test1 人工确认行不走 LLM）。`--no-bp-llm` 冒烟测试确认 JSON 不再出现
`llm_bp_extraction`。

配置见 `.env.example` 的 `MEDICAL_BP_LLM*`。历史试点输出目录已清理；需要时可用
`--bp-llm` 重新生成到 `output_bp_llm/`（未写库）。

### 3.16 诊断表输出 ICD-11 编码（2026-10-29）

诊断表（CSV、JSON `report_rows.diagnosis`、MySQL `diagnosis_info`）新增两列：

- `ICD-11编码`：与 `诊断内容` 的病名顺序一一对应，用 `、` 拼接；
- `ICD-11名称`：对应编码的标准标题。

数据来源与口径：

- 优先复用 `raw.normalized_terms[*].icd11_selected`，但只发布**已核验**的编码：
  分数 ≥ 0.90，或标题/命中词与查询词完全一致；`selected_concept.icd11_match_verified`
  为真的也接受。
- 分数不足的 ICD-11 候选仍保留在 JSON/数据库的 `icd11_candidates` / `diagnosis_code_mapping`
  里作为审核证据，但**不写进诊断表**，避免把低分候选当成正式编码。
- 某一行只要有一个病名拿到编码，其余病名用 `未匹配` 占位，保证顺序可对齐；
  整行都没有编码时两列留空（CSV 写表时会自动省略全空列）。ICD 标题自身含 `、` 时
  会替换成 `，`，否则标题列会与病名错位（test4 的 `其他特指的先天性嘌呤、嘧啶…`）。
- 病名是 `高血压`、而术语层只留下 `高血压 2 级` 时，允许借用编码；`贫血` → `中度贫血`、
  `屈光不正` → `双眼屈光不正` 同理。会改变疾病身份的限定前缀（`肾性`、`原发性`、`2型`）
  不借用，避免把肾性高血压编成原发性高血压。
- 术语层没有留下该病名时，报表层会先用同一个 `ICDAPIClient` 直接查一次 ICD-11；
  仍无核验结果时，再用本地概念库把别名换成标准名查一次（`肥胖` → `肥胖症`、
  `胰岛素抵抗` → `代谢综合征`、`双眼屈光不正` → `屈光不正`），
  仍按上面的 0.90/完全一致门槛校验；服务不可用时返回 `未匹配`，不中断报表生成。
  `main.py` 在单文件/批量运行中各创建一个客户端，供同一批病历复用缓存。
- 概念库扩充后重跑，同一患者/术语/版本若从 `needs_review` 升级为 `auto_approved`，
  `insert_terminology_mappings()` 会刷新该 mapping 的决策/概念/证据，并把旧 pending
  审核标成 `superseded`（不覆盖人工结论）。

实现位置：

- `core/reporting/diagnosis_rows.py`：`_icd11_code_index()` / `_lookup_icd11()` /
  `_icd11_columns()`；
- `core/knowledge/terminology.py`：`preferred_name_for_surface()`；
- `core/reporting/report.py`：诊断 CSV 列；
- `db/mysql_client.py`：`diagnosis_info.icd11_code` / `icd11_title` 建表、迁移和写入；
  `update_terminology_mapping_result()` / `supersede_pending_reviews_for_mapping()`；
- `main.py`：把 ICD 客户端传给 `attach_report_rows()`。

样例 10 份完整跑批（MySQL 与 ICD 服务均启动，2026-10-29）：诊断表 47 行，
182 个病名片段中 171 个有编码（94.0%）；47 行**全部**至少有一个编码。
未匹配只剩 11 个片段 / 3 个病名：`心肌损害`（5）、`肝功能异常`（3）、
`急性感染相关性脑病`（3）。这三个在 ICD-11 里没有可靠的高分/完全一致命中，
没有硬塞低分码。

概念库从 46 扩到 81 个（疾病 42 个）；叠加“ICD-11 唯一准入”和术语队列清理后，
`auto_approved` 从 6 条升到 105 条（86.8%），pending 从 134 行 / 111 个术语降到
16 行 / 15 个术语。剩余 pending：11 行置信度不足、3 行概念库缺词但 ICD-11 有命中、
2 行概念库缺词且 ICD-11 无可靠命中；外部编码非 equivalent 已清零。

> 2026-11-05 首轮人工审核后 pending 进一步降到 3 行 / 3 个术语，`terminology_learned`
> 12 条、复用 1 条，详见 3.13 的更新说明。

> 概念库版本仍保持 `2026.07.1`：这次是纯追加（新增概念、别名和外部映射，没有改动
> 既有概念的身份），且 `terminology_learned` 为 0，不存在按旧版本沉淀的人工结论。
> 以后如果要在有人工审核结论之后再改概念库，应升版本并处理 `learned` 键迁移。

数据库已写入并核对：`diagnosis_info` 47 行、47 行 `icd11_code` 均非空，
CSV / JSON `report_rows` / MySQL 逐行比对 0 处不一致；`diagnosis_code_mapping` 124 行
（2026-11-05 首轮术语审核后为 112 行），
`clinical_indicator` 19 行与血压 CSV 一致。`terminology_mapping` 355 行
（121 当前有效 + 234 历史），`terminology_review` 258 行（16 pending + 242 superseded）。

测试新增 7 个（别名→标准名、报表层用标准名补 ICD、重跑升级 mapping 并关闭 pending、
ICD-11 作为疾病类唯一外部准入、队列清洗、同意书过滤、关键通知保留）。
全套当前 234 个用例（`test_mysql_client` 73 / `test_terminology` 25 / `test_bp_llm` 20 / `test_lab_results` 18 / `test_loinc_mappings` 4 / `test_v5_facts` 11 / `test_page_map` 2 / `test_event_doctor` 3 / `test_api` 9 / `test_settings` 7 / `test_migrations` 2），
在项目 `.venv` 下通过。

### 3.17 检验项目结构化第一版（2026-10-31）

新增：

- `core/extraction/lab_results.py`：规则抽取指标名、数值/定性值、单位、样本类型、
  最近日期、异常标记、参考范围和原文位置；
- `core/reporting/lab_rows.py`：检验报表行；
- `core/reporting/report.py`：第四张 CSV `当前结果_检验记录表.csv`；
- `core/knowledge/facts.py`：`lab_result_facts`，挂医疗事件和原文位置；
- `db/mysql_client.py`：`lab_info` 表（报表视图，与 CSV 同源）；
- `tests/test_lab_results.py`：18 个抽取/报表用例（含日期窗口、单位容错、
  特殊项目、LOINC 首选映射），另有 DB 写入用例；`tests/test_loinc_mappings.py`
  守 LOINC 映射结构（4 个用例）。

第一版口径和边界：

- 覆盖常见血常规、肝肾功能、电解质、血脂、血糖、心肌酶、凝血、尿常规，
  以及甲功、肾上腺/肾素-血管紧张素、胰岛素/C 肽、血沉、同型半胱氨酸、
  载脂蛋白、补体、红细胞指数等特殊项目；
- 只收名称后面明确出现数值或定性值（`+`/`+-`/`3+`）的项，不猜单位、不猜参考范围；
- 异常标记优先用原文 `↑/↓` 或参考范围；尿蛋白/白细胞酯酶等定性值输出
  `阳性/弱阳性/阴性`；
- 标本：血细胞默认全血，生化默认血清，凝血默认血浆，尿项目尿液；
- 时间：优先最近日期（800 字内，不跨入院/病程/出院/会诊边界），否则用医疗事件时间；
  事件没有时间时依次回退“事件内日期”和“文书抬头标注日期”（入院/出院/申请/完成），
  后者标为推定；仍没有则留空；
- 合理性窗口过滤 OCR 粘连（例如 `血红蛋白 1628g/L` 会被丢弃）；
- 检验术语**不进入术语审核队列**：报表层直接查本地概念库给标准概念 ID 和
  LOINC 2.80 编码（见 3.18）；人工审核复用后续再接；
- 不做：跨页表格、图片检验单、复杂参考区间、跨入院自动去重。**2026-11-05
  业务确认：跨入院的重复检验保留多行，不按值合并**；需要按次统计时用
  `visit_internal_id` / `本次住院编号` 过滤。

样例 10 份结果（2026-11-05 两轮时间绑定 + 特殊词表重跑）：`lab_info` 406 行；
标准概念 406/406；LOINC 406/406；有单位 371/406；有检测时间 **398/406（98.0%）**；
样本分布为血清 260 / 全血 111 / 尿液 17 / 血浆 18。
已知限制：跨入院记录中的重复检验按业务决定**保留多行、不合并**；8 行没有可定位日期
（test7 5、test8 3，均为病程记录）；规则词表已覆盖
常见项目 + 甲功/肾上腺/胰岛素/C 肽/心肌酶/载脂蛋白/补体/血沉等特殊项目，
仍有少数特殊检验需要继续补。

> **2026-11-05 两轮时间绑定 + 词表扩展**：
> 第一轮把 `_nearest_date()` 的回看窗口从 250 字扩到 800 字，并加边界保护：
> 如果日期与检验项之间出现了新的 `第 N 次入院` / 出院记录 / 会诊记录 / 病程记录 /
> 查房记录 / 手术记录，且日期不紧贴该边界，则丢弃这个日期，避免把上一次住院的
> 日期绑到下一次住院的检验上；绑定率 143/233（61.4%）→ 336/409（82.2%）。
> 第二轮在 `build_lab_result_facts()` 加分层回退：事件没有 `event_start_time` 时，
> 依次取事件文本内的最近日期、事件文本内后 300 字的日期、事件抬头标注日期
> （入院时间/出院时间/申请时间/完成时间），最后一种标为 `医疗事件抬头日期（推定）`；
> 绑定率 → **398/406（98.0%）**，只剩 8 行病程记录（test7 5、test8 3）没有日期。
> 同时把特殊检验词表从 35 项扩到 70 项，并在 `concepts.json` 追加 35 个检验概念
> （检验概念 70 个、去重后概念总数 141），所有识别到的检验行都有标准概念。
> 测试见 `tests/test_lab_results.py` 的日期窗口、单位容错和特殊项目用例，
> 以及 `tests/test_v5_facts.py` 的事件内/抬头日期回退用例。

> **2026-11-05 复核发现并修复**：`tools/verify_db_save.py` 只重放 JSON、不重新抽取，
> 早期版本漏传 `report_rows`，重放时会删掉 `lab_info` 却无行可插（诊断/血压有从
> raw 重算的兜底，检验没有）。现在该工具传入 `report_rows`，`db/mysql_client.py`
> 的检验分支也补了 `result_to_lab_rows(raw)` 兜底；工具不再调用 `insert_record`，
> 避免用空全文覆盖 `medical_record`（JSON 快照本身不含全文）。
> 回归测试：`test_mysql_lab_rows_fall_back_to_facts_without_report_rows`。
> 全量重跑后 CSV 与 MySQL 逐行 0 差异（时间显示归一后），`medical_record` 10 行全文非空。

### 3.18 检验 LOINC 2.80 映射与报表列（2026-11-05）

官方 LOINC 2.80（2025-02-26 发布）已接入本地概念库：

- **70 个检验概念全部有 LOINC 映射**，共 **77 条**编码（部分概念保留质量浓度/
  摩尔浓度两种编码）；
- 所有编码都在官方 2.80 `Loinc.csv` 中存在且 `STATUS=ACTIVE`，标题取
  `LONG_COMMON_NAME`；
- 映射策略：
  - 方法无关、标本/属性/单位一致 → `equivalent`；
  - 方法特定或亚型（红细胞压积自动计数、PTH intact、25-OH-D3+D2、CK-MB 质量、
    LDH 反应法、尿蛋白定量 vs 定性等）→ `related`；
  - 每个概念恰有一个 `preferred=true`，报表取 preferred 映射；
  - `葡萄糖` 首选从质量浓度 `2345-7` 改为摩尔浓度 `14749-6`（与本地 mmol/L 一致），
    `2345-7` 保留为 `related`；`糖化血红蛋白` 保留 `4548-4 related`（本地概念含
    GHb，范围更宽）。
- **输出**：检验 CSV、JSON `report_rows.lab_result` 和 MySQL `lab_info` 新增
  `LOINC编码` / `LOINC名称` 两列（DB 列为 `loinc_code` / `loinc_title`）；
  样例 10 份 **406/406 行**都有 LOINC 编码。
- **校验**：`tools/validate_loinc_mappings.py` 读取官方 `Loinc.csv` 逐条校验编码
  存在、ACTIVE、版本 2.80、标题一致；`tests/test_loinc_mappings.py` 守结构
  （70 个概念、唯一 preferred、编码跨概念唯一、已知编码稳定）。当前实测
  `70 lab concepts / 77 ACTIVE LOINC codes verified`。
- **许可**：官方表放在 `data/raw/lonic2.80/`（已 gitignore，不提交）；LOINC
  版权声明、许可和版本号见 [`NOTICE.md`](NOTICE.md) 与
  [`docs/loinc/LoincLicense_5.6.txt`](docs/loinc/LoincLicense_5.6.txt)。
- **全量表入库（2026-11-05）**：`Loinc.csv` 104,672 行、`MapTo.csv` 4,643 行、
  `zhCN5LinguisticVariant.csv` 91,387 行、Universal Lab Orders 1,519 行已通过
  `tools/import_loinc.py` 导入 MySQL，表为 `loinc_concept` / `loinc_map_to` /
  `loinc_zh_cn` / `loinc_universal_lab_orders` / `loinc_release`。校验工具默认读
  `loinc_concept`，官方 raw 目录导入后可删除。Docker 数据卷
  `medical-mysql-data` 是唯一副本；重建卷后需要重新下载并导入，但报表只依赖
  概念库里的 77 条映射，不受影响。
- **迁移打包**：`python tools/loinc_dump.py export --output backups/loinc_2.80.sql.gz`
  导出 5 张 LOINC 表（实测约 17MB gzip）；新机器启动 MySQL 后
  `python tools/loinc_dump.py restore --input backups/loinc_2.80.sql.gz` 恢复，
  再跑 `python tools/validate_loinc_mappings.py` 验证。dump 是标准 SQL，也可用
  `mysql < dump` 恢复到非 Docker 的 MySQL。dump 含 LOINC 内容，随包附
  `NOTICE.md` 和 `docs/loinc/LoincLicense_5.6.txt`；`backups/` 已 gitignore。
  已实测：恢复临时库后 5 张表行数 104,672 / 4,643 / 91,387 / 1,519 / 1 完全一致。
- 检验术语仍**不进入术语审核队列**：本次只做标准编码输出，不改变匹配/审核流程。
  后续若要启用自动通过/人工复用，需要打开
  `TerminologyService.normalize_extraction(include_lab_results=True)`，并确认
  `related` 映射不会误自动通过。
- 术语服务对 level-4 分解的检验项（如 `空腹血清葡萄糖定量上升`），在基础概念有
  `equivalent` LOINC 时会判 `auto_approved`；分解属性仍保留在结果里。检验抽取管线
  仍把 `lab_results` 排除在审核队列外，报表行为不受影响。后续启用队列时需评估
  LOINC 编码是否覆盖 `空腹`/`上升` 等分解属性。

### 3.19 页码映射与 P2-1 收口（2026-11-05）

新增 `core/extraction/page_map.py`，把规范化文本里的字符位置映射回 PDF 页码：

- `page_ranges(document, normalized_text)`：按页把 compact 文本对回全局位置；
- `page_number_for_position(ranges, position)`：位置 → 页码；
- `bp_llm.py` 改为复用同一份实现，不再各自维护页范围。

`build_standardized_facts(text, raw, pdf_path, document)` 收到 document 后：

- `medical_event.page_start` / `page_end`：按 `source_start` / `source_end` 填；
- `diagnosis.page_number`：由所属事件的 `page_start` 回填；
- `blood_pressure.page_number`：规则路径和 LLM 路径都填（LLM 已有的不覆盖）；
- `lab_result_facts.page_number`：按 `source_start` 填。

当前样例覆盖：`medical_event` **375/375**、`diagnosis` **278/278**、
`blood_pressure` **19/20**；唯一空值是 test1 的人工确认血压行，没有源位置，属预期。
`pipeline.py` 把 `document` 传给 `build_standardized_facts()`。
测试见 `tests/test_page_map.py`（页范围 + 事实页码，2 个用例）。

P2-1 剩余字段：`diagnosis.diagnosis_code`（废弃）、`medical_event.doctor`、
`medical_event.event_end_time`、`clinical_indicator.time_end`，需要业务决定补/删/保留。

### 3.20 人工修正进事实层（P0-2，2026-11-05）

按方案 B 落地：人工修正表同时作用于报表层和事实层，事实层保留原始抽取。

- `core/knowledge/manual_corrections.py` 统一加载 `config/manual/blood_pressure_corrections.json`；
  `core/reporting/corrections.py` 和 `core/knowledge/facts.py` 共用，避免两套匹配逻辑。
- `build_blood_pressure_facts()` 先按原始值匹配修正，再按修正后的测量类型做四类值过滤
  和判重；修正字段包括日期、时间来源、时间精度、事件类型、测量类型、复核状态、
  收缩压/舒张压。
- 事实表新增原始列：
  `original_measurement_time`、`original_value`、`original_time_source`、
  `original_time_precision`、`original_measurement_type`、`original_event_type`、
  `original_review_status`，以及 `correction_source`、`is_manually_corrected`。
- 样例 20 条事实中 6 条带修正：test.pdf `163/80`（2 行）、`160/82` 日期由
  `2026-05-25` 改为 `2026-05-10`；test9 `141/77`、`145/80`、`127/65` 时间来源由
  `dynamic_bp_explicit_nearby_time` 改为 `辅助检查日期`。原始值都在 `original_*` 列。
- 两层日期现在一致；报表 19 行 vs 事实 20 行仍是 `163/80` 的全天/日间合并，属已知口径。
- 回归测试：`ManualBpCorrectionFactTests` 2 个用例（修正生效 + 原始列保留）。

### 3.21 P2-1 剩余字段收口（2026-11-05）

- **`medical_event.doctor`**：新增 `core/extraction/doctor.py`，只从明确的
  `会诊医师` / `申请医师` / `医师签名` 标签，或“科室 + 姓名 + 职称”格式提取；
  要求常见姓氏，去掉尾部“会/签/名”，并过滤查房、治疗、血压等临床词。
  当前 **74/375** 个事件有值，其余 301 个为 NULL（不猜 OCR 噪声）。
- **`medical_event.event_end_time`**：保留 NULL。没有可靠的临床结束时间，
  不拿下一章节起点冒充。
- **`clinical_indicator.time_end`**：保留 NULL。收窄后的动态血压是点/日测量，
  没有“结束时间”这个概念；时间段血压才需要。
- **`diagnosis.diagnosis_code`**：废弃字段，保留空串；实际 ICD 编码在
  `diagnosis_code_mapping`。
- 回归测试：`tests/test_event_doctor.py` 3 个用例；全套当前 234 个用例。

### 3.22 对外 FastAPI 服务（2026-11-05）

新增 `api/`，复用 CLI 同一条流水线和 `report_rows`，不另写一套字段：

- `api/main.py`：路由、文件上传、鉴权、CORS、健康检查；
- `api/service.py`：单文件/批量抽取、患者/住院查询；抽取用进程内锁串行，
  避免共享缓存竞争；
- `config/settings.py`：集中 host/port/公开 Base URL/API Key/CORS/上传上限/版本；
  环境变量见 `.env.example` 的「对外 API」段；
- `api/auth.py`：配置 `MEDICAL_API_KEY` 后要求 `X-API-Key`；
- `api/schemas.py`：响应模型。

端点：

- `POST /api/v1/extract`：上传单个 PDF；`save_db`（默认 true）写 MySQL，
  `include_raw`（默认 false）才返回 raw；不写 `output/` 文件。
- `POST /api/v1/extract/batch`：多文件上传，逐个返回；默认最多 20 个。
- `GET /api/v1/patients`、`/api/v1/patients/{id}`、`/api/v1/visits/{id}`：
  查询患者/住院；报表表是最新一次运行口径，事实表按 visit 过滤。
- `GET /health`、`GET /health/ready`：存活/就绪；数据库不可用时 ready 返回 503。

上传先落临时目录，请求结束删除；单文件默认 50MB。API 不返回脱敏全文，
`include_raw=true` 也只返回 `raw`（不含顶层 `raw_text`）。

启动：

```powershell
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8080
```

Swagger `/docs`；参数、示例和限制见 [`docs/api.md`](docs/api.md)。
测试 `tests/test_api.py` 9 个用例；全套当前 234 个用例。

### 3.23 配置集中与 config/manual 重构（2026-11-08）

- 新增 `config/settings.py`：pydantic-settings 的 `Settings`，集中 LLM、MySQL、
  ICD-11、OCR、抽取模式、存档、BP LLM、API 全部环境变量；优先级仍是
  “真实环境变量 > `.env` > 默认值”。
- `core/settings.py` 只保留兼容 shim，旧导入继续可用；新代码直接导入
  `config.settings`。
- 原 `api/config.py` 合并进 `config/settings.py`，`api/main.py` / `api/auth.py`
  改为从统一配置读取。
- 人工修正 JSON 移到 `config/manual/`：`blood_pressure_corrections.json`、
  `blood_pressure_additions.json`、`duplicate_medical_records.json`；
  三个加载器统一使用 `config.settings.MANUAL_CONFIG_DIR`。
- 新增 `tests/test_settings.py` 7 个用例；全套当前 234 个用例。
- 重构后全量跑批 10/10 成功，MySQL 同步恢复；`correction_source` 已指向
  `config/manual/blood_pressure_corrections.json`，检验 406 行 / 诊断 47 行 /
  ICD-11 47 行不变。

### 3.24 db 拆分、pyproject 与 Alembic（2026-11-08）

- `db/mysql_client.py` 从 86KB 单文件拆成职责模块：
  `schema.py`（24 张表 DDL）、`terminology_repository.py`（术语同步/审核）、
  `report_repository.py`（报表表）、`fact_repository.py`（V5 事实表）、
  `archive_repository.py`（全文存档）、`base_repository.py`（患者/住院/连接）、
  `helpers.py`（时间/数值/血压辅助），`mysql_client.py` 只保留 `MySQLClient`
  组合门面和 `__init__`；对外方法名不变。
- 新增 `pyproject.toml`：项目元数据、依赖、`ruff` / `mypy` / `pytest` 配置；
  `requirements.txt` 同步加入 `alembic` / `SQLAlchemy`。
- 新增 Alembic：`alembic.ini`、`migrations/env.py`、`migrations/versions/0001_baseline.py`。
  baseline 由 `db/schema.py` 自动提取：24 张 CREATE TABLE + 44 条 ALTER；
  对已有库可重复执行（`IF NOT EXISTS` + 忽略重复列/索引错误）。
- 已验证：临时库 `upgrade head` 建出 24 张表 + `alembic_version`，
  `downgrade base` 可完整回退；正式库已到 `0001_baseline (head)`，
  10 个患者 / 406 检验 / 47 诊断 / 20 血压事实不变。
- 以后改表：新增 Alembic 迁移并 `alembic upgrade head`，不要再往
  `db/schema.py` 的 ALTER 列表里追加；`MySQLClient.ensure_tables()` 仅保留
  作为首次运行兜底。
- 新增 `tests/test_migrations.py` 2 个用例；全套当前 234 个用例。

## 4. 当前卡在哪

目前没有明显运行级 blocker，最近一次状态是：

- 全部测试 234 个：`test_mysql_client` 73 / `test_terminology` 25 / `test_lab_results` 18 / `test_loinc_mappings` 4 / `test_page_map` 2 / `test_event_doctor` 3 / `test_api` 9 / `test_settings` 7 / `test_migrations` 2 / `test_bp_llm` 20 / `test_bp_scope` 19 / `test_bp_time_resolution` 16 / `test_terminology_learned` 10 / `test_privacy` 10 / `test_v5_facts` 11 / `test_terminology_audit` 5。
- 语法检查的模块已随目录拆分更新，见第 5 节的命令。
- `tools\verify_db_save.py`：数据库写入成功。
- 当前 CSV 已重新生成。

但项目仍有几个需要继续加强的方向：

1. 诊断词库还不够完整。现在主要靠候选疾病词和规则过滤，遇到新病种或新 OCR 错字，可能需要补词库或规则。
   > 补词种改 `assets/rules/domain_rules.json` 的 `diagnosis_terms`；
   > **OCR 错字不要加到词表里**，加到 `diagnosis_ocr_corrections`。
2. 检验项目结构化第一版已完成（见 3.17）：常见项目已进 `lab_info` / CSV / JSON。
   后续重点是提高检测时间绑定率、补特殊检验词表。LOINC 2.80 已于 2026-11-05
   接入报表和 `lab_info`（见 3.18）；跨入院重复检验按业务决定保留，不做去重合并。
3. 术语审核队列 pending 3 行（3 个术语）：`颅内感染`、`肝功能异常`、
   `急性感染相关性脑病`。2026-11-05 已完成首轮人工审核：12 行 OCR 碎片/类别词
   标记 rejected，`慢性心力衰竭急性发作` corrected 到 `心力衰竭`；
   `terminology_learned` 12 条、已复用 1 条。剩余 3 个真实病名没有可靠本地概念/编码，
   按业务决定保持 pending，等补概念或人工指定编码；诊断表的 `心肌损害` 同样接受未匹配。
4. MySQL 已改为 Docker 容器（`docker-compose.yml` 里的 `mysql` 服务）：host `localhost`，port `3306`，user `root`，password `root`，database `medical`。启动命令：

   ```powershell
   docker compose up -d
   ```

   首次连接时 `MySQLClient()` 会通过 `db/schema.py` 自动建库建表，无需手工初始化；
   已有库的结构升级用 `python -m alembic upgrade head`。数据存在命名卷
   `medical-mysql-data` 里，`docker compose down` 不会丢，只有 `down -v` 才会删除。

5. ICD-11 编码依赖 `docker-compose.yml` 里的 `icd-api` 服务。**服务不可用时流程照常运行**（`core/knowledge/icd_api.py` 有熔断，不会拖慢），但 `diagnosis_code_mapping` 会写 0 条、`terminology_mapping` 的 `icd11_*` 字段为空、`terminology_review` 待审数量会明显减少。

   首次启动该容器可能卡在加载数据（进程活着但 80 端口不通、日志停在 `ICDServiceSerializer Added`），`docker restart medical-icd-api` 一次即可恢复。

6. 换机器部署时按 `requirements.txt` 装依赖：

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

   该文件同时记录了三个**非 pip 依赖**（Tesseract 本体及中文语言包 `chi_sim`、MySQL、ICD-11 服务）的安装与排错方式。模型接口已从本地 Ollama 切换为 SiliconFlow（`core/extraction/llm.py`）。

## 5. 下一步计划

建议按这个顺序继续：

1. 先不要大改架构，继续保持“统一出口 `report_rows`”。
2. 检验指标第一版标准行已完成（3.17）。后续：
   - 提高检测时间绑定率（当前 398/406；剩余 8 行病程记录，test7 5、test8 3）
   - 扩充特殊检验词表，减少未识别项目
   - LOINC 2.80 已接到报表（3.18）；后续评估把检验项纳入术语审核队列，
     让 `equivalent` 映射走自动通过、`related` 映射进人工审核
   - 跨入院记录保留多行（2026-11-05 业务确认，不合并）；按次统计时用
     `visit_internal_id` / `本次住院编号` 过滤
   - 继续补单位归一，例如 `mg·dL-1` 到 `mg/dL`
3. 增加检验项目过滤：不要把病历段落、医嘱、治疗计划当检验结果。
4. 继续扩充诊断词库：
   - 先从 `output/json/*.json` 中人工抽高频疾病词
   - 加入 `assets/terminology/concepts.json`
   - 同步到 `core/reporting/diagnosis_rows.py::_doctor_diagnoses()` 或更好的统一术语服务
5. 给每个新规则补测试。不要只看 Excel 截图手工改一行。
6. 每次改完都跑：

```powershell
python -m unittest tests.test_privacy tests.test_mysql_client tests.test_terminology tests.test_terminology_learned tests.test_terminology_audit tests.test_v5_facts tests.test_page_map tests.test_event_doctor tests.test_bp_time_resolution tests.test_bp_scope tests.test_bp_llm tests.test_lab_results tests.test_loinc_mappings tests.test_api tests.test_settings tests.test_migrations
python -m py_compile main.py core\pipeline.py core\extraction\bp_llm.py core\extraction\lab_results.py core\knowledge\terminology.py core\knowledge\terminology_audit.py core\reporting\report.py core\reporting\lab_rows.py db\mysql_client.py db\schema.py db\helpers.py db\base_repository.py db\archive_repository.py db\fact_repository.py db\report_repository.py db\terminology_repository.py migrations\env.py migrations\versions\0001_baseline.py tools\review_terminology.py tools\import_loinc.py tools\validate_loinc_mappings.py
$env:PYTHONPATH='.'; python tools\verify_db_save.py
python tools\validate_loinc_mappings.py
```

## 6. 绝对不要再踩的坑

### 6.1 不要只改 CSV

用户非常明确要求：数据库、运行结果 JSON、四个 CSV 必须同步。

如果只改 `output/tables/*.csv`，下一次运行一定会被覆盖，而且数据库不会同步。

正确做法：

- 改抽取/报表/数据库统一逻辑。
- 刷新 JSON 的 `report_rows`。
- 重建 CSV。
- 写回数据库。

### 6.2 不要让数据库和 CSV 走两套逻辑

之前的坑：CSV 走 `core.reporting.report`，数据库直接读 raw，导致结果不一致。

现在数据库必须优先用：

```python
structured_json["report_rows"]
```

不要回到直接遍历 `raw["blood_pressure_records"]` 或 `raw["diagnoses"]` 的老逻辑。

### 6.3 不要把 test3 和 test4 当同一个人

之前 `config/manual/duplicate_medical_records.json` 里曾有错误映射：

```json
{"test4.pdf": "test3.pdf"}
```

这个已经清空。不要再加回来。

### 6.4 不要把“建议/目标血压”当实测血压

以下都不能进血压记录表：

- 建议监测血压
- 目标血压
- 理想血压
- 若血压超过多少及时复诊
- 出院医嘱里的控制目标

### 6.5 不要把诊断依据中的复述血压覆盖真正病程记录

同一个血压可能在诊断依据、出院记录、诊疗经过里反复出现。这通常是历史复述，不代表新的测量时间。

在 `_bp_source_priority()` 中，诊断依据/诊疗经过/治疗经过要降优先级。

### 6.6 不要把会诊检查描述当诊断

例如眼科会诊里：

- 视力
- 眼压
- 眼底照相
- 屈光筛查
- 双眼外眼未见异常

这些不是疾病诊断，除非里面明确出现疾病名称，否则不要写入诊断表。

### 6.7 不要过度清洗医学术语

术语预处理可以归一格式，但不能删掉关键限定词：

- 左/右侧
- 急性/慢性
- 原发性/继发性
- 有/无
- 血清/血浆/全血
- 空腹/餐后
- 定性/定量
- 疑似/确诊/排除
- 术前/术后
- 上升/下降

这些信息是医学含义的一部分。

### 6.8 不要让大模型直接生成标准编码

正确流程是：

```text
原始术语
↓
数据库检索候选
↓
大模型只做拆分/解释/排序
↓
程序核验候选编码真实存在
↓
输出最高分候选或进入人工审核
```

### 6.9 不要信 Windows 控制台里的中文显示

PowerShell 输出有时会把中文显示成乱码或奇怪符号，但文件本身可能是 UTF-8 正常的。

看文件时尽量用：

```powershell
Get-Content -Encoding UTF8
```

或者用 Python 打印 `unicode_escape` 辅助判断。

### 6.10 不要用破坏性 git 命令

项目已是 git 仓库（`master` 分支），但 `output/`、`data/raw/pdf/`、`.env` 都在 `.gitignore` 里，
**删掉就找不回来**。不要用：

```powershell
git reset --hard
git checkout --
```

除非用户明确要求。

## 7. 当前重要文件清单

`core/` 已按数据流分层，新模块不要再往 `core/` 根目录直接加：

```text
core/ingest/        PDF → 文本
core/extraction/    文本 → 结构化字段（原 core/extractor.py 按职责拆分而来）
core/knowledge/     事实与术语标准化
core/reporting/     结构化字段 → 报表
```

原 `core/extractor.py`（1742 行）已拆成 `extraction/` 下的 text / identity / time_binding / sections / blood_pressure / diagnosis / rules 七个模块，**函数内容逐字未变，只是换了位置**，按名字找即可。

原 `core/report.py`（1047 行）同样拆成 `reporting/` 下的 report（总装）/ bp_rows / diagnosis_rows / corrections / labels / csv_io 六个模块。改血压报表逻辑看 `bp_rows.py`，改诊断报表看 `diagnosis_rows.py`，人工修正表相关看 `corrections.py`。

两处拆分都是**纯搬运，没有改过任何一行逻辑**，拆分当时 84 个测试和端到端结果与拆分前逐项一致
（此后只有血压口径收窄（见 3.8）、审核结论复用（见 3.9）、存档保留策略（见 3.10）、
ICD-11 自动通过条件（见 3.11）、动态血压日期/复核状态（见 3.12）、术语审核队列
（见 3.13）、两层判重口径（见 3.14）、动态血压 LLM 兜底（见 3.15）和诊断表
ICD-11 编码列（见 3.16）、检验 LOINC 列（见 3.18）改过行为，当前 234 个用例）。

核心代码：

- `main.py`
- `api/main.py`、`api/service.py`（FastAPI 对外接口，复用同一流水线）
- `core/pipeline.py`
- `core/extraction/`（动态血压 LLM 兜底在 `core/extraction/bp_llm.py`）
- `core/reporting/report.py`
- `core/knowledge/terminology.py`
- `db/mysql_client.py`（组合门面）+ `db/schema.py` / `db/*_repository.py` / `db/helpers.py`
- `migrations/`（Alembic 迁移）、`alembic.ini`

配置：

- `config/manual/duplicate_medical_records.json`
- `config/manual/blood_pressure_corrections.json`
- `config/manual/blood_pressure_additions.json`

结果：

- `output/json/*.json`
- `output/tables/当前结果_总览表.csv`
- `output/tables/当前结果_血压记录表.csv`
- `output/tables/当前结果_诊断表.csv`
- `output/tables/当前结果_检验记录表.csv`

文档（都在 `docs/`）：

- `README.md` —— 新人入口
- `HANDOFF.md` —— 本文档
- `docs/项目目录结构.md` —— 目录树与领域规则表说明
- `docs/项目说明文档_普通人版.md` —— 面向非程序员
- `docs/terminology_service.md` —— 术语服务设计
- `docs/api.md` —— 对外 FastAPI 接口
- `docs/数据库表说明.md` —— 24 张表逐字段说明
- `docs/待办事项.md` —— 未解决问题清单

`output/` 是运行产物（已在 `.gitignore` 中），里面的 `*_总览表.csv` 等由 `main.py` 生成；
那几份 `.docx` / `.pptx` 说明书是 **`tools/` 下脚本生成的临时产物，不在仓库里**：

```powershell
python tools\docs\generate_project_docx.py       # 项目说明 docx
python tools\docs\generate_detailed_manual.py    # 详细说明书 docx
python tools\docs\build_project_qa_docx.py       # 项目问答 docx
```

测试（234 个用例）：

- `tests/test_privacy.py`
- `tests/test_mysql_client.py`
- `tests/test_terminology.py`
- `tests/test_terminology_learned.py`
- `tests/test_terminology_audit.py`
- `tests/test_v5_facts.py`
- `tests/test_bp_time_resolution.py`
- `tests/test_bp_scope.py`
- `tests/test_bp_llm.py`
- `tests/test_lab_results.py`
- `tests/test_loinc_mappings.py`
- `tests/test_page_map.py`
- `tests/test_event_doctor.py`
- `tests/test_api.py`
- `tests/test_settings.py`
- `tests/test_migrations.py`

## 8. 当前样例结果快照

以下数值于 2026-10-31 从 `output/` 实际读取，**不是期望值**。

当前 CSV 行数：

- 总览：10
- 血压：19（2026-10 口径收窄后；收窄前为 104，见 3.8。事实表 20 行，多出的 1 行来自 test.pdf 的 163/80）
- 诊断：47
- 检验：406（2026-11-05 两轮时间绑定 + 特殊词表后；第一版为 233）

`test9.pdf` 诊断实际输出（4 行）：

| 科室 | 诊断内容 | 类型 |
|---|---|---|
| 心内科 | `高血压、肥胖症、脂肪肝、短阵室性心动过速、儿童青少年代谢综合征、胰岛素抵抗、糖耐量受损` | confirmed |
| 心内科 | `高血压、肥胖症、脂肪肝` | confirmed（确定性 suspected） |
| 内分泌遗传代谢科 | `高血压、肥胖症、脂肪肝、儿童青少年代谢综合征、胰岛素抵抗、糖耐量受损` | confirmed |
| 内分泌遗传代谢科 | `儿童青少年代谢综合征、胰岛素抵抗、糖耐量受损` | consultation_diagnosis |

第 1 行即第 3.4 节记录的 7 个病名目标，已达成（2026-09-19 修复，见 3.7 节）。

**事实层的噪声标记**（`diagnosis.is_noise`）：278 行事实全部保留，其中 42 行标记为噪声：

```
12x  鉴别                          10x  标准 , 可
 4x  具体原因未明确 , 完善检查协诊     3x  1. 头痛待查      ← 唯一有争议的
 2x  血压升高原因尚不明确 , 进一步完善相关
 2x  进一步完善相关                   1x  上级 / 1 / 进一步查心脏彩超协助
 其余为 OCR 乱码与「今日查房…」类临床散文
```

> `1. 头痛待查` 是唯一有争议的：它是病历里合法的「待查」诊断，但没有疾病词根、
> 也不在 `diagnosis_terms` 里，所以被标记。要让它不算噪声，把 `头痛待查` 加进
> `diagnosis_terms` 即可——注意那会同时让它进入报表诊断表。

`test4.pdf` 当前身份：

- 脱敏住院号：`8****9`
- 脱敏姓名：`卢*齐`

`test5.pdf` 报表血压（口径收窄后只剩一条）：

- `127/64mmHg`　`全天血压平均值`
- 时间：`2026-05-03`（精确到日期）
- 时间来源：`动态血压所在病程记录日期`（`2026-05-03 09:57 主任医师查房记录`），
  复核状态 `已确认`；原文片段来自「动态血压监测：24 小时平均血压 127/64mmHg」

> 收窄前报表打的是 `116/62mmHg`（单次实测，时间 `2026-05-02 08:21:00`，来源「主治医师查房记录」）。
> 该值仍保留在 `output/json` 的原始抽取结果里，只是不再进报表和事实表。

## 9. 给下一位 Codex 的一句话

用户最在意的是：不要只会“按截图修一行”。要把每个问题沉淀成规则和测试，让系统下次运行就自动给出正确结果，并保证 JSON、数据库、CSV 完全同步。

## 10. 架构收口记录（2026-11-20）

本轮按「先收边界、再理依赖、最后清理」处理了目录架构评审中的问题。历史章节
（尤其 3.22/3.23 中「`save_db` 默认 true」「`ensure_tables()` 首次运行兜底」）
描述的是当时状态，已被本节取代。

### 10.1 单一写库方

- `POST /api/v1/extract` 与 `/batch` 的 `save_db` 默认改为 `false`。
- 默认 `MEDICAL_STATELESS=1` 时，公开 API 传 `save_db=true` 返回 400；
  只有显式设置 `MEDICAL_STATELESS=0` 的旧单体模式才允许 Python 写库。
- 患者/住院查询端点（`/api/v1/patients*`、`/api/v1/visits/{id}`）在 OpenAPI 中
  标记 `deprecated`，前端应改用 Java 管理后端。
- 旧写库逻辑从 `main.py` 移到 `db/legacy_writer.py`，CLI 仍可显式写库
  （`main.py` 默认行为不变；`--no-db` 关闭）。

### 10.2 单一 DDL 真相源

- 新增 `MEDICAL_DB_AUTO_MIGRATE`（默认 `0`）。`MySQLClient` 默认不再调用
  `ensure_tables()`；表不存在时直接报错并提示 `alembic upgrade head`。
- `db/schema.py` 的 DDL 仅作为开发兜底保留；`test_migrations.py` 新增
  「schema.py 建表清单 == Alembic baseline TABLES」的防漂移测试。
- 管理表仍归 Flyway，`SchemaGuardTests` 继续禁止其触碰临床表。

### 10.3 Python 依赖方向

- 新增 `core/orchestration.py`：记录 ID、`report_rows` 等抽取后处理，
  CLI 与 HTTP 共用，不依赖数据库。
- `api/service.py`、`api/stateless_service.py` 不再 `import main as cli`。
- 裸 SQL 从 `api/service.py` 移到 `db/query_repository.py`。
- `core/settings.py` 兼容 shim 已删除；`core/rules.py` 更名为
  `core/domain_rules.py`，避免与 `core/extraction/rules.py` 混淆。

### 10.4 Java 包约定

- 统一为扁平 feature 包：`clinical/` 下不再有 `web|query|persistence|artifact`
  子包；`TerminologyPersistenceService` 归入 `terminology/`。
- 测试同步移到 `clinical/`，包名与主代码一致。

### 10.5 契约与 CI

- `/internal/v1` 全部响应改为 Pydantic `response_model`
  （`api/internal_schemas.py`）。
- 新增 `docs/contracts/internal-openapi.json` 快照，由
  `tools/export_internal_openapi.py` 生成/校验；Java 侧
  `ContractSchemaTests` 反射比对 DTO 字段，字段缺失会直接失败。
- 新增 `.github/workflows/ci.yml`：Python 单测 + 契约快照检查 + Java 单测。
- 文档工具移到 `tools/docs/`；`docs/` 保持为共享文档目录。

### 10.6 验证

- Python：`PYTHONPATH=. python -m unittest discover -s tests -p "test_*.py"`
  282 个用例通过。
- Java：`mvn test` 96 个用例通过（8 个需要外部数据库的集成测试按环境变量跳过）。
- 契约快照：`PYTHONPATH=. python tools/export_internal_openapi.py --check` 通过。

## 11. MyBatis 迁移（2026-11-22）

- Java 侧引入 `mybatis-spring-boot-starter 3.0.5`，全部主代码模块已完成迁移：
  `AuditLogMapper`、`ClinicalQueryMapper`、`ClinicalPersistenceMapper`、
  `ArchiveMapper`、`ManualChangeMapper`、`ReviewTaskMapper`、`ReviewSyncMapper`、
  `TerminologyPersistenceMapper`、`TerminologyReviewMapper`、`RebuildMapper`、
  `UserMapper`、`RefreshTokenMapper`，SQL 放在
  `resources/mapper/{audit,clinical,manualchange,review,terminology,rebuild,user}/`。
- 所有 Service 不再持有 `JdbcTemplate`；`UserRepository` /
  `RefreshTokenRepository` 已被 `UserMapper` / `RefreshTokenMapper` 取代。
  `ReviewTaskService`、`TerminologyReviewService` 的审计统一复用 `AuditService`。
- 查询结果映射为 record 或 `LinkedHashMap`，对外 snake_case / JSON 解析行为不变；
  MyBatis 3.5.19 直接支持 record accessor。需要自增主键的插入使用可变 POJO
  （`ManualChangeInsert`、`TerminologyMappingInsert`），其余参数用 record。
  constructor resultMap 要使用包装类型（`Long` / `Boolean`），MyBatis 传入的是
  包装类型，record 用原始类型会找不到构造函数。
- `AuditLogMapperTests`、`ClinicalMapperTests`、`ManualChangeMapperTests`、
  `ReviewMapperTests`、`TerminologyMapperTests`、`RebuildMapperTests`、
  `UserMapperTests` 用 H2（MySQL 模式）执行 XML，CI 没有 MySQL 也能覆盖 SQL；
  归档保留期改用 `TIMESTAMPADD`，MySQL/H2 都支持。注意
  `src/test/resources/application.yml` 会完全遮蔽主配置，MyBatis 配置必须在
  两处都写。
- manual_change 的 `active_unique_key` 是 MySQL 生成列，H2 测试表不建该列；
  重复 ACTIVE 的冲突由服务单测覆盖。review_task 的去重键、terminology_learned
  的术语唯一键在 H2 测试表建了普通唯一约束，用来验证 `ON DUPLICATE KEY UPDATE`。
- 连接级 SQL（`VisitLockService` 的 `GET_LOCK/RELEASE_LOCK`）保持原生 JDBC。
- 验证：`mvn test` 168 个用例通过（11 个需要外部数据库/Python 服务的集成测试
  按环境变量跳过）。

## 12. 真实 MySQL 验证（2026-11-22）

在本地 MySQL 8.4 上分别用临时库跑完 11 个 `@EnabledIfEnvironmentVariable` 集成测试，
全部通过。`medical` 是业务库，未在其上跑破坏性测试。

| 测试 | 数据库 | 环境变量 |
|---|---|---|
| `ClinicalPersistenceParityTests` | `medical_parity_test_20261112` | `MEDICAL_PARITY_TEST=true` |
| `ClinicalQueryIntegrationTests` | 同上 | `MEDICAL_QUERY_TEST=true` |
| `ManualChangeServiceIntegrationTests` | 同上 | `MEDICAL_MANUAL_CHANGE_TEST=true` |
| `ReviewSyncIntegrationTests` | 同上 | `MEDICAL_REVIEW_TEST=true` |
| `FlywayMigrationTests` | `medical_flyway_test`（空库） | `MEDICAL_FLYWAY_TEST=true` + `SPRING_FLYWAY_ENABLED=true` |
| `AuthBootstrapIntegrationTests` | `medical_auth_test`（空库） | `MEDICAL_AUTH_TEST=true` + bootstrap 开启 |
| `RebuildIntegrationTests` | `medical_parity_test_20261112` + Python 8080 | `MEDICAL_REBUILD_TEST=true` + `MEDICAL_PYTHON_SERVICE_TOKEN` |
| `UserAdminIntegrationTests` | `medical_auth_test` + bootstrap | `MEDICAL_USER_ADMIN_TEST=true` + bootstrap 开启 |
| `ClinicalCrudIntegrationTests` | `medical_parity_test_20261112` + Python 8080 | `MEDICAL_CRUD_TEST=true` + `MEDICAL_PYTHON_SERVICE_TOKEN` |
| `TerminologyCatalogIntegrationTests` | `medical_parity_test_20261112` + Python 8080 | `MEDICAL_CATALOG_TEST=true` + `MEDICAL_PYTHON_SERVICE_TOKEN` |
| `CsvArtifactIntegrationTests` | `medical_parity_test_20261112` | `MEDICAL_CSV_TEST=true` |

- 跑法：`SPRING_DATASOURCE_URL` 指向对应库，用户名/密码按本地配置设置，
  再按上表加环境变量后 `mvn -Dtest=<类名> test`。
- 真实库覆盖了 H2 覆盖不到的部分：MySQL JSON 列、真实
  `ON DUPLICATE KEY UPDATE`、字符集/连接池、Flyway 空库迁移、登录/刷新/登出全链路。
- `AuthBootstrapIntegrationTests` 最后一步「复用已轮换 refresh token 应返回 401」
  原先用 `TestRestTemplate`（底层 `HttpURLConnection`），会在流式 POST + 401 +
  `WWW-Authenticate` 时抛 `HttpRetryException`；已改用 JDK `HttpClient` 直接断言 401。
- Rebuild 端到端已覆盖：Python 服务用
  `PYTHONPATH=. MEDICAL_INTERNAL_SERVICE_TOKEN=<token> uvicorn api.main:app --host 127.0.0.1 --port 8080`
  启动，Java 侧设置相同的 `MEDICAL_PYTHON_SERVICE_TOKEN` 后跑
  `RebuildIntegrationTests`。该测试验证了 Java → Python `/internal/v1/rebuild` →
  `ClinicalPersistenceService` 落库 → `rebuild_job` SUCCESS，同时经过
  `VisitLockService` 的真实 `GET_LOCK/RELEASE_LOCK`。
- 本次 rebuild 验证使用归档数据，不包含 PDF 上传/OCR/LLM 抽取路径；ICD-11 服务
  在 8000 端口开启。

## 13. Phase C：用户/角色管理（2026-11-23）

- 新增 `UserAdminController` / `UserAdminService`；`UserMapper` 增加用户列表、
  摘要查询、改资料/角色/启停、改密码、启用管理员计数。
- `ADMIN` 可创建用户、分配 `VIEWER/REVIEWER/ADMIN`、启停、重置密码。
- 保护：不能停用/降级最后一个启用的 `ADMIN`；不能停用自己的账号；用户名唯一；
  接口不返回 `password_hash`；所有变更写 `USER_CREATE` / `USER_UPDATE` /
  `USER_PASSWORD_RESET` 审计。
- JWT 无状态：角色变更/停用在 access token 过期或 refresh 后生效。
- 测试：`UserAdminServiceTests`、`UserAdminControllerTests`、`UserMapperTests`，
  以及真实 MySQL `UserAdminIntegrationTests`（`MEDICAL_USER_ADMIN_TEST=true`）。
- 当前总测试：`mvn test` 168 个用例，0 失败，11 个条件集成测试默认跳过。

## 14. Phase C：直接 CRUD（2026-11-23）

- 新增 `ClinicalCrudController` / `ClinicalCrudService`，覆盖血压/诊断/检验/事件/患者。
- 写操作统一落 `manual_change`：更新=UPSERT、删除=DELETE、补录=APPEND；不直接改
  `clinical_indicator` / `diagnosis_info` / `lab_info`。
- 同一实体已有 ACTIVE 修正时，合并 payload 并更新该修正，不重复创建。
- 默认同步重建该 visit；`rebuild=false` 只落修正。患者修改默认重建全部 visit，
  可用 `?visitId=` 只重建一个。
- 检验用 `lab_info.lab_id` 定位、`source_fact_id` 作为 `entityKey`；缺失返回 422。
- 归档过期时 rebuild 返回 409，修正保持 ACTIVE，下次抽取生效。
- 测试：`ClinicalCrudServiceTests`、`ClinicalCrudControllerTests`、H2 映射测试，
  以及真实 MySQL + Python 的 `ClinicalCrudIntegrationTests`（`MEDICAL_CRUD_TEST=true`）。
- 当前总测试：`mvn test` 168 个用例，0 失败，11 个条件集成测试默认跳过。

## 15. Phase C：术语 catalog 导入（2026-11-23）

- Python 新增 `GET /internal/v1/terminology/catalog`，返回合并后的概念/编码/描述/规则
  （含 v1 priority/unit 目录），使用内部 service token，不写库。
- Java 新增 `POST /api/v1/terminology/catalog/import`（ADMIN），调用 Python 后在一个事务内写入
  `terminology_version` / `terminology_concept` / `terminology_concept_code` /
  `terminology_description` / `terminology_rule`。
- 按版本快照同步：同版本下未出现在新目录的概念置 `active=0`；编码/描述/规则先清空再写入；
  概念行不删除，避免破坏 `terminology_mapping` 外键。
- 写审计 `TERMINOLOGY_CATALOG_IMPORT`。
- 契约：`docs/contracts/internal-openapi.json` 已重新生成，Java `ContractSchemaTests`
  覆盖 `InternalCatalogResponse` 及各嵌套 schema。
- 测试：Python 285 个用例；Java 新增服务/控制器/H2/契约测试，以及真实 Python + MySQL 的
  `TerminologyCatalogIntegrationTests`（`MEDICAL_CATALOG_TEST=true`）。
- 当前总测试：Python 285；Java `mvn test` 168 个用例，0 失败，11 个条件集成测试默认跳过。

## 16. Phase C：CSV artifact（2026-11-23）

- 新增 `GET /api/v1/visits/{visitId}/artifacts/csv`，从归档 `report_rows` 生成
  总览/血压/诊断/检验四张 CSV，打包 ZIP。
- 对齐 Python CLI：UTF-8 BOM、CRLF、空列剔除（时间字段始终保留）、列顺序和
  中文化映射（状态/时间精度/时间来源/事件类型/诊断类型/确定性/复核状态）。
- 测试：`CsvExporterTests`、`ArtifactServiceTests`、`ArtifactControllerTests`，
  以及真实归档库 `CsvArtifactIntegrationTests`（`MEDICAL_CSV_TEST=true`）。
- 当前总测试：`mvn test` 168 个用例，0 失败，11 个条件集成测试默认跳过。

## 17. 管理前端 M0 + 后端支撑（2026-11-23）

- 新增 `frontend/`：Vue 3 + Vite + TypeScript + Element Plus + Pinia + Router；
  登录/刷新/登出、路由守卫、角色菜单、工作台、患者/住院只读页已可用；
  抽取/修正/重建/术语/用户/审计/系统页已建导航与权限占位；审核工作台在 M2 实现。
- 权限集中在 `frontend/src/auth/permissions.ts` 的 `can()` + feature flags；
  页面禁止散落角色判断；5 个 Vitest 覆盖临时矩阵和 flag。
- 后端新增：
  - `GET /api/v1/dashboard/summary`：患者/住院/待处理审核/待确认术语/重建任务汇总；
  - `GET /api/v1/reviews/{id}/context`：任务 + 匹配临床行 + 患者/visit + 归档状态，
    `DIAGNOSIS_ICD11` 附带 `diagnosis_infos`；
  - 统一错误响应 `{code,message,details}`；
  - springdoc 2.6.0：`/v3/api-docs`、`/swagger-ui/index.html`。
- Mapper 增加 dashboard 聚合、审核上下文、重建 job 历史查询。
- 验证：Java `mvn test` 168 个用例，0 失败（11 个条件集成测试跳过）；前端
  `npm run build` 通过、5 个 Vitest 通过；冒烟 dashboard summary、review context、
  OpenAPI 均 200。
- 未完成：抽取管理、修正/重建、术语、用户、审计页面；BE-10~BE-15 支撑接口。

## 18. M2 审核工作台基础（2026-11-24）

- 审核队列：状态/任务类型/患者/住院筛选、统计卡片、分页、ADMIN 同步任务。
- 审核详情：任务证据/rule_codes、患者/visit、归档状态、匹配临床行、诊断 ICD 患者级列表。
- 审核动作：认领、提交结论、驳回、重开、备注；带修正审核支持
  BP/诊断/检验/事件/患者字段和 UPSERT/DELETE/APPEND，提交后走
  `manual_change` + rebuild。
- 修正字段/操作集中在 `frontend/src/domain/correction.ts`（2026-12-01 从
  `views/reviews/correction.ts` 移入 domain）；前端 16 个单测。
- 真实 API 冒烟：OPEN → CLAIMED → RESOLVED → context → OPEN。
- 仍未完成：直接 CRUD 弹窗、artifact 下载；抽取/术语/审计/系统页面。

## 19. Element Plus 样式统一 + M2 用户管理（2026-12-01）

- 样式统一（仅 Element Plus + CSS 变量，未引入新依赖）：
  医疗蓝主题 `#1677ff`、统一圆角/卡片/表格样式、可折叠侧边栏、面包屑、
  用户头像下拉、工作台渐变横幅与统计卡片、登录页品牌化，新增 `favicon.svg`。
- FE-14 用户管理：列表/搜索/角色筛选、新建用户、编辑显示名/角色、
  启用/停用、重置密码；仅 ADMIN 可见，权限仍由后端 `@PreAuthorize` 强制。
- 验证：`npm run build` 通过、11 个 Vitest 通过；无头 Edge 实测
  创建 → 编辑 → 重置密码（新密码可登录）→ 停用（登录 401），控制台无报错。
- 仍未完成：直接 CRUD 弹窗、artifact 下载；抽取/修正/重建/术语/审计/系统页面。

## 20. M2 artifact 下载（2026-12-01）

- 住院详情新增「下载归档」下拉：完整 JSON、报表行 JSON、原始抽取 JSON、
  修正前原始 JSON、CSV 压缩包（Excel）。
- 新增 `downloadVisitArtifact` / `downloadVisitCsv`（`responseType: 'blob'`）、
  `fileNameFromDisposition`（支持 RFC 5987 UTF-8 文件名）和 `saveBlob`。
- Blob 错误响应单独解析后端 `{code,message,details}`，避免下载失败只显示通用错误。
- 权限：按钮受 `can('artifact.download')` 控制，后端仍为 REVIEWER/ADMIN。
- 验证：`npm run build` 通过、16 个 Vitest 通过；真实 API 下载
  `V-99D2E0C1EB-json.json`（581,923 字节）与 `V-99D2E0C1EB-csv.zip`
  （5,377 字节，ZIP 魔数 PK）成功，控制台无报错。
- 仍未完成：直接 CRUD 弹窗；抽取/修正/重建/术语/审计/系统页面。

## 21. M2 直接 CRUD（2026-12-01）

- 字段/表单复用：`frontend/src/domain/correction.ts`（从 reviews 移入）、
  `ClinicalCrudDialog.vue`、`api/crud.ts`。
- 住院详情：血压/诊断/检验支持新增、编辑、删除；事件支持编辑、删除；
  患者详情支持编辑患者信息。所有写操作走 `manual_change`，默认同步 rebuild。
- 管理查询过滤 `is_suppressed=1` 的临床行（blood_pressure / diagnosis /
  lab_info / medical_event），删除后不再出现在管理列表；报表层原本已排除。
- H2 测试 schema 同步补 `is_suppressed INT NOT NULL DEFAULT 0`。
- 验证：前端 `npm run build` 通过、16 个 Vitest；真实 API 冒烟
  BP 199/88 新增 → 编辑科室 → 删除，三次 rebuild 均 SUCCESS，控制台无报错；
  删除后 management API 不再返回该行。患者编辑对话框预填与保存重建通过。
  Java `mvn test` 168 个用例通过（11 个条件集成测试跳过）。
- 本地联调：Java `MEDICAL_PYTHON_SERVICE_TOKEN` 与 Python
  `MEDICAL_INTERNAL_SERVICE_TOKEN` 必须一致；具体值只放本地 `.env`，不提交。
- 仍未完成：抽取/修正/重建/术语/审计/系统页面。

## 22. M3 修正管理 / 重建管理 / 审计日志（2026-12-01）

- 修正管理 FE-17：列表按状态/类型/患者/住院筛选，详情抽屉展示 payload/identity，
  支持孤儿筛选、退役/恢复；写操作仍以 `manual_change` 为准，重建后生效。
- 重建管理 FE-18 + BE-11：新增 `GET /api/v1/rebuild-jobs`
  （visitId/status/limit/offset）；前端历史列表、详情抽屉、手动重建对话框；
  重建请求超时放宽到 300 秒。
- 审计日志 FE-21：按动作/实体/患者/住院筛选，详情抽屉展示 before/after JSON。
- 审核同步 FE-22 标记完成（审核队列已有 ADMIN 同步按钮）。
- 验证：前端 `npm run build` 通过、16 个 Vitest；Playwright 修正列表 6 行、详情、退役→恢复；
  审计列表 20 行、详情、动作筛选；重建列表 11→12 行、详情、手动重建 SUCCESS。
  `RebuildMapperTests` 2 个通过；完整 Java 测试 168 个通过（11 个条件集成测试跳过）。
- 仍未完成：抽取管理（BE-10）、术语管理（BE-12/15）、系统状态、CI/部署。

## 23. M3 术语管理（2026-12-01）

- 术语审核 FE-19：队列/统计/状态筛选、详情抽屉、候选/ICD-11 展示；
  审核结论通过/纠正/拒绝，概念远程搜索；ADMIN 入队自动通过术语。
- 概念库 FE-20：概念名称/ID 搜索、复制概念 ID；learned 列表待 BE-12。
- 术语目录导入 FE-20：ADMIN 执行导入，结果 JSON 展示；catalog 版本状态待 BE-15。
- 修复侧边栏嵌套子菜单背景：Element Plus 二级菜单默认白底导致其他子项不可见，
  `styles.css` 增加透明背景和文字色。
- 验证：typecheck/build 通过；Playwright 队列 20 行、详情、概念搜索、审核 391
  「高胰岛素血症」通过（learned 12→13，pending_confirmation 62→61）、
  enqueue 0 条、概念库 50 行/搜索 3 行、目录导入按钮可见；控制台无报错。
- 仍未完成：抽取管理（BE-10）、learned 列表（BE-12）、catalog 状态（BE-15）、
  系统状态。

## 24. 修复审核修正 ICD-11 字段（2026-12-01）

- 根因：前端 `domain/correction.ts` 的诊断字段 key 是 `diagnosis_code`，
  而 Python `core/manual_overlay.py` 实际读取 `icd11_code`，导致审核修正中的
  ICD-11 编码被静默忽略。
- 修复：字段 key 改为 `icd11_code`；`ClinicalCrudDialog` 移除临时的 key 映射；
  新增前端回归测试，直接校验 `correctionFields('DIAGNOSIS')` 和
  `buildCorrectionPayload` 的输出。
- 验证：前端 `npm run build` 通过、17 个 Vitest 通过；Python
  `test_diagnosis_icd_override_reaches_report_row` 通过。

## 25. 临床表格可读性（2026-12-01）

- 新增 `frontend/src/domain/display.ts`：中文字段/编码标签、日期格式化、
  布尔字段转换、技术字段识别。
- 新增 `ClinicalTable.vue`：事件、血压、诊断、检验、报表行专用列定义，
  隐藏 ID/来源位置/置信度等技术字段，中文表头，日期统一为
  `YYYY-MM-DD HH:mm`，操作列固定在右侧。
- 患者详情、住院详情和报表行从原始 JSON 表格切换为临床表格；
  患者/住院/审核列表的创建时间格式化；审核列表任务类型、状态、严重度中文化。
- 诊断默认隐藏 `is_noise` 行，可勾选「显示噪声诊断」恢复；
  住院详情增加「查看患者」快捷入口。
- 验证：`npm run build` 通过、17 个 Vitest；Playwright 截图检查
  事件/血压/诊断/检验/患者详情/审核列表，无控制台报错。

## 26. 医护可用性反馈记录（2026-12-01）

- 用户反馈：管理前端“数据管理展示有点乱，完全不方便医护人员观看”。
- 进一步澄清：核心问题是界面上编码太多（患者/住院编号、实体键、LOINC、
  ICD-11 编码等），不是单纯排版乱；业务名称应优先，编码降到详情/复制/技术信息。
- 判断：数据层正确，问题在信息架构和展示层；部分“怪数据”是抽取层问题，
  不是前端显示错误。
- Phase 1 已完成：中文临床表格、日期格式化、技术字段隐藏、诊断噪声默认隐藏、
  审核列表标签中文化。
- 编码降级已完成：住院列表补充患者姓名/住院号（后端 `selectVisits` 关联
  `patient_info`）；患者列表姓名/住院号前置；临床表格移除 LOINC 和 ICD-11
  编码列；审核队列移除 ID/实体键，实体类型中文化。
- Phase 2 计划（患者搜索、患者临床首页、住院时间线、审核工作台重做、
  报告预览/打印、角色化首页）见 `docs/管理前端UX改进计划.md`。
- 文档同步：`README.md`、`docs/项目目录结构.md`、任务书附录 D、
  `frontend/README.md`、`docs/管理前端UX改进计划.md` 已同步当前进度。
- 后续 UI 改版以此计划为基线，先医护主路径，再补管理视图。

## 27. 患者搜索与临床首页（2026-12-02）

**BE-14 患者搜索**
- `GET /api/v1/patients?q=` 支持按脱敏姓名、脱敏住院号、患者内部编号模糊搜索；
  空关键词仍返回全部患者。SQL 参数绑定，无字符串拼接。
- `selectVisitsForPatient` 补充 `first_event_time` / `last_event_time` / `department` /
  `event_count` / `blood_pressure_count` / `diagnosis_count`，供住院时间线使用。
- 测试：Controller 搜索参数、Mapper 三种关键词和住院时间线字段；集成测试按
  `patient_id` 搜索。

**前端 Phase 2 P0-1**
- 患者列表增加搜索框（姓名/住院号/患者编号）、重置、空结果提示。
- 患者详情改为临床首页：身份区、KPI（住院/血压/诊断/异常检验/待处理审核）、
  住院时间线、血压趋势、异常检验、诊断问题列表、最近审核；报表行和技术信息
  收进“数据明细”折叠区，患者编号不在主视图展示。
- 新增 `frontend/src/domain/patientSummary.ts`（血压解析、异常检验、诊断问题）和
  `frontend/src/domain/review.ts`（审核标签复用，ReviewListView 同步改用）。
- 新增 `frontend/src/components/BloodPressureTrend.vue`：双线 SVG 趋势图，
  颜色 `#257de0` / `#f47230` 经 dataviz 校验（CVD/亮度/色度通过；橙色对比度
  2.88:1 通过直接标注 + 图例 + 数据表补足）；含十字准线、键盘左右切换、
  最新值直接标注和数据表。
- 验证：Java 183 项测试（13 跳过）、前端 23 项 Vitest、`npm run build` 通过；
  Edge headless 截图检查患者首页和血压趋势图布局。

> 当前分支仍为 `feature/management-frontend`，未合 `master`。下一步按 UX 计划
> 推进住院详情临床视图（P0-2）。

## 28. 住院详情临床视图（2026-12-02）

- 重做 `frontend/src/views/visits/VisitDetailView.vue`：
  - 身份区显示患者姓名/性别/年龄/住院号、科室、记录跨度、归档状态；
  - KPI：医疗事件、血压记录、诊断（默认排除噪声）、异常检验、待处理审核；
  - 事件时间线：按记录时间排序，支持事件类型/关键节点筛选、默认 6 条可展开；
    事件标题与类型重复时只显示一次；
  - 诊断摘要、异常检验、最近审核（按 visit 过滤）；
  - “数据明细”折叠区保留事实层 CRUD、报表行和技术信息；事实层可修正，
    报表行标注患者维度。
- 新增 `getVisitArchiveStatus` API 客户端；归档不可用时禁用下载入口。
- `domain/patientSummary.ts` 增加 `visitDiagnoses`、`labDisplayName`、
  `labDisplayValue`、`labFlagTone`、`labValueClass`；患者首页与住院详情共用。
- 临床首页样式从 `PatientDetailView.vue` 收敛到 `styles.css`，
  事件时间线标题支持标签 + 标题并排。
- 验证：前端 25 项 Vitest、`npm run build` 通过；Edge headless 截图检查
  住院临床视图。后端无改动。
- P0-3 表格体验已由第 30 节完成。

## 29. 审核工作台重做（2026-12-02）

**队列**
- `ReviewTaskMapper.selectPage` 关联 `patient_info` / `visit`，返回 `masked_name`、
  `masked_identifier`、`visit_created_at`；H2 测试库补两张表并断言关联字段。
- 审核队列改为显示患者姓名/住院号，状态/任务类型筛选中文化，标题单行省略 + tooltip。

**详情**
- 左侧“原文证据”：`source_text` / `evidence_text` / 事件 `raw_text` 提取原文，
  命中血压值、诊断名、检验项目/数值、事件标题时用 `<mark>` 高亮；
  ICD-11 任务展示去重后的待匹配病名和诊断报表行。
- 右侧“当前值 vs 审核建议”：按任务类型生成对比行，需关注项高亮；
  审核原因用中文规则标签展示，原始 `rule_codes` 收进技术信息。
- 一键“确认无误”、修正抽屉（按实体类型生成字段，DELETE 免填）、驳回（必填理由）、
  重新打开、备注；处理结论/时间/备注保留追溯。
- `detail_json`、临床行、诊断报表行原始 JSON 收进“技术信息”折叠区。
- 新增 `domain/reviewWorkbench.ts`（原文分段高亮、对比行、病名/置信度解析）和
  `domain/review.ts` 规则标签；新增 12 项 Vitest。
- 验证：Java 183 项测试（13 跳过）、前端 37 项 Vitest、`npm run build` 通过；
  Edge headless 截图检查审核队列和血压/诊断/检验/ICD-11 任务详情。

## 30. 临床表格体验（2026-12-02）

- `ClinicalTable.vue` 统一增加：
  - 关键词搜索；
  - 检验/检验报表“只看异常”，血压报表“只看异常”，
    血压复查状态、诊断状态/确定性、事件类型筛选；
  - 超过 20 行自动分页；全空列自动隐藏；
  - 异常值高亮：红色（危急/阳性/上升）、橙色（偏低/需复核/疑似），空值弱化；
  - 点击行打开详情抽屉：主要字段、原文片段、技术字段分区展示；
  - 事件表把“类型 + 标题”合并为一列，标题与类型重复时只显示一次。
- `main.ts` 将 Element Plus locale 切换为 `zh-cn`，分页/空态等文案统一中文。
- 验证：前端 37 项 Vitest、`npm run build` 通过；Edge headless 截图检查
  检验表/事件表、筛选工具栏和行详情抽屉。

## 31. 抽取上传与历史（2026-12-02）

**后端 BE-10**
- 新增 Flyway `V2__extraction_job.sql`：`extraction_job` 管理表
  （RUNNING/SUCCEEDED/FAILED、文件信息、患者/住院、摘要 JSON、失败原因、
  请求人、起止时间）。
- `ExtractionService` 每次上传写 job：Python 调用前 insert RUNNING，
  成功后与临床落库同事务 markSucceeded，异常 markFailed；
  摘要增加 `job_id`、`masked_name`、`masked_identifier`。
- 新增 `GET /api/v1/extractions`（状态/患者/住院/文件名筛选、分页）和
  `GET /api/v1/extractions/{jobId}`；列表关联 `patient_info` 返回脱敏姓名/住院号。
- 工作台 summary 增加运行中/失败抽取任务计数和最近抽取记录。
- 测试：新增 `ExtractionJobMapperTests`，扩展 Service/Controller/Dashboard 测试；
  H2 测试库新增 `extraction_job_h2.sql`。

**前端 FE-15/16**
- 新增 `ExtractionListView.vue`：上传 PDF 对话框（固定精确模式，见第 34 节）、结果摘要、
  历史列表（状态/文件筛选、分页、患者姓名/住院号、结果计数、耗时）、任务详情入口。
- 新增 `ExtractionDetailView.vue`：状态、失败原因、报表行计数、任务信息、
  技术信息折叠（任务 ID、患者/住院编号、结果摘要 JSON）。
- 新增 `api/extractions.ts`、`domain/extraction.ts`（状态、计数、文件大小、耗时）
  及 4 项 Vitest。
- 工作台移除“抽取历史待接入”，改为运行中/失败抽取任务计数。
- 验证：Java 187 项测试（13 跳过）、前端 41 项 Vitest、`npm run build` 通过；
  用无效 PDF 实测失败任务落库；Edge headless 截图检查列表/详情/上传对话框。

## 32. 系统状态页（2026-12-02）

**后端**
- `PythonServiceClient` 增加 `health()`、`readiness()`、`internalHealth()`；
  readiness 用 `exchange` 保留 503 响应体，便于展示数据库降级原因。
- 新增 `SystemStatusService` / `SystemStatusController`：
  - `GET /api/v1/system/status`，仅 ADMIN；
  - 聚合 Java 版本/运行时长/时区、MySQL 版本/延迟、Python 版本/契约版本/
    stateless/数据库/ICD-11、ICD-11 检查方式、归档保留/JWT TTL；
  - 整体状态：数据库不可用 `down`，Python/ICD-11 异常 `degraded`，全部正常 `ok`。
- 新增 `SystemStatusServiceTests`、`SystemStatusControllerTests`（ADMIN 200、VIEWER 403、未认证 401）。

**前端**
- 新增 `SystemStatusView.vue`、`api/system.ts`、`domain/system.ts`：
  - 整体状态横幅、组件卡片（Java/MySQL/Python/ICD-11/运行配置）、手动刷新；
  - 状态/运行时长/延迟中文展示；Python/ICD 错误可见；
  - `system.read` 仍只给 ADMIN；`VITE_FEATURE_SYSTEM_STATUS` 默认改为 true
    （设为 false 可关闭）。
- `/system` 路由从占位页切换到系统状态页，删除未使用的 `PlaceholderView.vue`。
- 验证：Java 194 项测试（13 跳过）、前端 44 项 Vitest、`npm run build` 通过；
  实测 `/api/v1/system/status` 返回 Java 0.1.0、MySQL 8.4.10、Python 1.0.0、
  ICD-11 正常；Edge headless 截图检查页面。

## 33. 报告预览/打印与原文/PDF 对照（2026-12-02）

**后端**
- 新增 `GET /api/v1/visits/{id}/source-text`：返回归档 `raw_text`、
  生成时间、保留天数；无归档时 `available=false`。
- 新增 `GET /api/v1/visits/{id}/source-pdf`：从 `source_document.pdf_path`
  读取 PDF，路径限制在 `MEDICAL_SOURCE_PDF_ROOT`（默认 `../python-service`）内，
  防目录穿越；文件不存在返回 404。
- `ArchiveMapper` 增加 `selectLatestArchive`；新增 `SourcePreviewService` /
  `SourcePreviewController`，仅 REVIEWER/ADMIN。
- 测试：SourcePreviewService（原文、PDF、目录穿越、缺失文件）、
  SourcePreviewController（角色权限、PDF 响应）。

**前端**
- 新增 `/visits/:visitId/report`：病历摘要报告（血压/诊断/检验），
  列宽固定、打印样式隐藏导航和操作区，支持浏览器打印/另存 PDF。
- 新增 `/visits/:visitId/source`：
  - 抽取片段列表（血压/诊断/检验），点击后在归档原文中定位并高亮；
  - PDF 内嵌预览、新窗口打开、下载；PDF 不可用时给出说明；
  - 归档原文全文 + 搜索高亮；
  - 仅 REVIEWER/ADMIN 可见。
- 住院详情增加“报告预览”和“原文/PDF 对照”入口。
- 新增 `domain/sourcePreview.ts` 抽取片段整理 + 3 项 Vitest。
- 验证：Java 202 项测试（13 跳过）、前端 47 项 Vitest、`npm run build` 通过；
  实测 source-text（17,390 字）和 source-pdf（1.4MB PDF）正常；
  Edge headless 检查报告/对照页；浏览器打印生成 2 页 PDF 检查布局。
- 下一步：工作台统计/报表概览（FE-24）或 P2 角色化首页。

## 34. 医疗场景固定精确抽取模式（2026-12-07）

业务决定：医疗数据不提供「快速」选项，上传抽取固定使用 `accurate`（精确）模式。

- 前端 `ExtractionListView.vue`：移除「快速/精确」下拉，上传固定传 `mode=accurate`，
  对话框显示静态说明「医疗数据固定使用精确模式」。
- Java `ExtractionService`：`mode` 省略或为空时默认 `accurate`（原为 null，由 Python
  回落到 fast）；管理 API 的调用方不传 mode 也不会退回快速模式。
- Python `normalize_mode()` / `config.settings.MEDICAL_EXTRACT_MODE` 默认改为
  `accurate`；`fast` 仅保留给 CLI/内部排障和兼容，不再是默认值。
- 动态血压页级 LLM 兜底仍由 `MEDICAL_BP_LLM` 单独控制，默认开启，不随模式变化。
- 测试：新增 `tests/test_pipeline_mode.py` 5 个用例（默认/空值/非法值 → accurate，
  显式 fast 仍兼容）；Java 新增 `blankModeDefaultsToAccurate`。
- 文档同步：`python-service/README.md`、`.env.example`、`docs/api.md`、
  `frontend/README.md`、`java-backend/README.md`、任务书 FE-15、UX 计划 3.5。
- 历史抽取任务（如 2026-12-07 冒烟上传的 test2.pdf）仍显示当时的 `fast`，属真实历史记录。

## 35. 血压展示改为同日列表（2026-12-07）

用户反馈：同一份动态血压报告的全天 / 日间 / 夜间三个平均值用折线图展示，容易被误认为按时间先后测量了三次。

- 患者首页：同一天有多条血压记录、或只有一条记录时，改为列表展示
  （时间、测量类型标签、血压值、异常等级、复核状态）；标题显示
  「同日血压」/「血压记录」，列表上方说明「同一天的全天 / 日间 / 夜间
  平均值来自同一次动态血压监测，不是重复识别」。
- 多日数据仍保留收缩压/舒张压趋势图；同一天有多个类型时，趋势图按日期
  只取全天平均值，完整记录在数据表/列表中查看。
- 新增 `frontend/src/components/BloodPressureList.vue`；
  `BloodPressureTrend.vue` 保留给多日趋势；`ClinicalTable` 的血压表把
  「测量类型」提前到时间列之后并渲染为标签。
- 日精度时间只显示日期，不再显示 `00:00`。
- 验证：`npm run build` 通过，48 项 Vitest 通过；尚*帆 页面实测为列表，
  141/77（全天）、145/80（日间）、127/65（夜间）三条类型标签和说明正常。
- 数据未改动：三个值均来自同一份 2026-05-04 动态血压报告。

## 36. 患者姓名保留 PDF 的「姓*名」脱敏格式（2026-12-07）

用户反馈：PDF 上的姓名是「一个字 + 掩码 + 一个字」（如 `尚#帆`），系统却显示成
`尚*`，和 PDF 对不上。

根因：`clean_name()` 把 `#` 转成 `*` 后，`mask_patient_name()` 只取首字，
丢弃了源文件已经保留的末字。

- `mask_patient_name()` 改为：源名称已经带掩码（`董*瑜` / `董#瑜` / OCR 把 `#`
  读成 `4` 的 `尚4帆`）时，保留「首字*末字」；未脱敏的完整姓名仍只保留
  首字（`张三` → `张*`），不放宽隐私口径。
- `clean_name()` 继续把 `#` 归一为 `*`；全角 `＃`、`×`、`✕` 也归一为 `*`。
- 已同步现有样例库：10 位患者的 `patient_info.masked_name` 更新为
  `陈*鸿`、`董*瑜`、`曹*轩`、`王*国`、`卢*齐`、`赵*琳`、`商*宇`、`高*佑`、
  `孙*源`、`尚*帆`；`medical_record.structured_json`、`extraction_job.summary_json`、
  相关 JSON 字段和 `output/json` / `output/tables` 中的旧姓名一并替换。
  `audit_log` 保持原样，不改历史审计。
- 测试：`test_privacy.py` 增加 `董#瑜`、`尚4帆`、`尚*帆` 和 `extract_by_rules`
  用例；`test_mysql_client.py` 的样例姓名期望改为 `王*国` / `卢*齐`。
- 验证：`tests.test_privacy` 11 项、相关 Python 测试 131 项通过。

## 37. OCR 引擎对比结论：保持 Tesseract（2026-12-07）

对 3 份样例 PDF、6 个关键页（test9 p1/p7/p9、test7 p1/p8、test2 p1）做了本地 CPU
对比：Tesseract（当前链路）、PP-OCRv5 mobile、PP-OCRv6 small、PP-OCRv5 server。

| 引擎 | 关键字段命中 | 单位错误 | 6 页耗时 | 备注 |
|---|---:|---:|---:|---|
| Tesseract | 38/38 | 0 | 76.9s | 单位最稳；漏 4 个糖耐量葡萄糖值，test7 胰岛素丢 `.5` |
| PP-OCRv5 mobile | 38/38 | 25 | 93.2s | 多抓到 4 个葡萄糖值；`nmol/L` 常成 `nmo1/L` |
| PP-OCRv6 small | 38/38 | 17 | 49.0s | 最快；检验召回更好；仍有 `l/1` 混淆 |
| PP-OCRv5 server | 未完成 | — | — | CPU 上过慢，已停止 |

结论（业务决定 2026-12-07）：**保持现状，继续使用 Tesseract**，暂不切换 OCR 引擎。
后续如果重新评估，优先验证“PP-OCRv6 small + 单位归一化”方案，并用更大标注集覆盖
模糊、旋转、表格页；当前样例只有 6 页，不能代表全部 10 份 PDF。

对比用的临时环境与结果保留在 `C:\Users\sjx\AppData\Local\Temp\medical-ocr-venv` 和
`C:\Users\sjx\AppData\Local\Temp\ocr-compare`，不进入仓库。

## 38. 规则 vs Qwen 文本语义交叉验证 POC（2026-12-07）

用 test9 / test7 / test2 三份样例的**脱敏 OCR 全文**（不发送图片），比较
`core/extraction` 规则抽取与 `Qwen/Qwen3.6-35B-A3B` 结构化抽取，字段级对齐。

| 文档 | 动态血压平均值 | 检验（规则 / Qwen / 共同） | 诊断（报告层 / Qwen） | Qwen 耗时 |
|---|---|---|---|---:|
| test9 | 3/3 一致 | 16 / 21 / 13 | 7 / 7（高血压1级更具体） | 35.0s |
| test7 | 3/3 一致 | 9 / 25 / 7 | 7 / 6（缺肾性高血压） | 49.5s |
| test2 | 无动态血压 | 2 / 4 / 1 | 3 / 4（含重复错字） | 18.2s |

- **血压**：三份报告的动态血压平均值全部一致，无类型冲突；test7 规则层多出
  2 条最大值的记录（138/74、144/94），Qwen 按提示枚举只抽平均值，属口径差异。
- **检验**：Qwen 明显补足时间序列项（皮质醇 3 点、C肽/胰岛素多时间点、OGTT
  5.26/8.32/9.23/5.3 等）；规则层数量少但重复多。两边按“数值+单位”对齐后，
  test9 共同 13 条、test7 共同 7 条、test2 共同 1 条；剩余主要是命名粒度不同
  （规则 `C肽` vs Qwen `空腹 C肽`）和 OCR 数值歧义（`171` vs `1711`、
  `372` vs `372.5`）。
- **诊断**：Qwen 输出更干净（test9 7 条、test7 6 条、test2 4 条），规则层原始
  片段分别 257 / 237 / 211 条；test9 7/7 命中，test7 缺 `肾性高血压`，
  test2 3/3 命中并多一个 OCR 变体 `包皮嗣肿`。
- **来源引用**：Qwen 的 `source_text` 校验，血压 25/25、诊断 54/54 可在 OCR
  原文定位；检验 45/52，剩余差异是标点/空格，不是编造数值。
- **结论**：文本语义交叉验证能有效发现规则漏抽、清洗诊断碎片、提高检验召回；
  但它无法纠正 OCR 字符错误（两边读同一份文本）。适合做“共识层”：
  两边一致且 source_text 可定位 + 规则约束通过 → 高置信；Qwen-only/规则-only/
  冲突 → 审核。自动通过仍不能替代人工金标准校准。
- 本 POC 未改代码；结果文件在 `C:\Users\sjx\AppData\Local\Temp\qwen-crosscheck`。

### 38.1 *备用方案：AI-规则共识降审（默认不启用）

> **\* 默认不启用。** 只有人工审核量确实无法承受、且业务/临床负责人确认后，
> 才按本节启用；未确认前只做影子模式统计，不自动放行任何数据。

**适用场景**：审核队列长期积压（当前样例 233 条临床 + 64 条术语），人工处理不过来，
且业务愿意接受“自动通过 + 抽样审计”的风险模型。

**方法**：规则抽取 vs Qwen 文本语义抽取，字段级一致性判断。

| 条件 | 处理 |
|---|---|
| 两边一致 + `source_text` 可在 OCR 原文定位 + 单位/范围/日期校验通过 | 低风险字段自动通过，保留抽样审计 |
| 两边一致但属于高风险（血压时间、诊断新增/删除、危急值、患者身份） | 仍人工复核 |
| 两边不一致 / 只有一边有值 / 校验不通过 | 进审核，展示两边值和来源 |

**启用前必须做的校准**：

1. 影子模式运行 2–4 周：AI 和规则都跑，但不自动放行，只记录“一致/冲突”，
   与人工结论对比；
2. 按字段统计“一致时正确率”：血压、检验、诊断分别统计；
3. 只有一致时正确率稳定达到约定阈值（例如 ≥99%）的低风险字段才开放自动通过；
4. 自动通过项保留 5%–20% 随机抽样审计；错误率超阈值立即收紧；
5. 所有自动通过写审计，保留规则值、AI 值、`source_text`、规则校验结果。

**风险**：

- AI 和规则读同一份 OCR 文本，`171` vs `1711`、`372` vs `372.5` 这类字符错误
  两边会一起错；字符层仍需图像 VLM 或人工复核；
- 诊断、患者身份、危急值不建议仅凭一致自动通过；
- 没有金标准校准前，不得把“一致”当成“正确”。

**当前状态**：未实现、未启用，仅作为审核量实在降不下来时的备用方案记录。

## 39. 术语自动通过改为直接确认（2026-12-08）

**业务决定**：`auto_approved` 的门槛（置信度 ≥0.90、领先第二候选 ≥0.08、疾病类
必须有 ICD-11 佐证）已经足够严格，自动通过的术语不再要求医护逐条点击确认。

**改动**
- Java 抽取落库 `TerminologyPersistenceService` 不再为 `auto_approved` 创建
  `pending_confirmation` 审核；只有 `needs_review` / `unmapped` 继续生成 `pending`。
- 移除 `POST /api/v1/terminology/reviews/enqueue-auto-approved`、前端“入队自动通过术语”
  按钮及 `terminology.enqueue` 权限。
- 新增 Alembic `0003_auto_confirm_terms`：现有 61 条
  `pending_confirmation` 转为 `approved`，`reviewer='system:auto_approved'`，
  并补齐 `selected_concept_id` / `selected_terminology_version` / `reviewed_at`。
- `terminology_learned` 仍只沉淀人工结论；自动通过每次抽取会按同一套门槛重新判定，
  不写入 learned，避免机器结论变成不可再评估的固定规则。
- 术语审核页统计卡“待确认”改为“已通过”；状态筛选仍保留 `pending_confirmation`
  以查看历史数据。

**结果**：默认队列从 64 条降到 3 条（`颅内感染`、`肝功能异常`、`急性感染相关性脑病`），
这 3 条仍是概念库缺词或置信度不足，保持人工处理。

## 40. 移除前端“目录导入”菜单（2026-12-08）

“术语管理 → 目录导入”只是把 Python `assets/terminology/concepts.json` 全量同步到
Java 概念表的运维动作，不是医护日常功能；页面本身也只是按钮 + 原始 JSON，版本状态
仍待 BE-15。已从前端侧边栏和路由移除，`CatalogView.vue` 与 `catalog.import`
前端权限一并删除。

- 后端接口保留：`POST /api/v1/terminology/catalog/import`（ADMIN），术语库源文件更新后
  由运维/脚本调用。
- 不导入不影响抽取/审核主流程（抽取会按需补概念）；只影响概念库搜索的完整度。
- `frontend/README.md`、实施任务书已同步标注为 API/运维执行。

## 41. 抽取降噪第一版：页面级诊断、诊断清洗、检验单位/日期（2026-12-08）

目标：先不扩大审核规则，直接从抽取层减少噪声，再用 10 份样例对比效果。

**改动**
- 诊断按页抽取：`pdf_to_document` 的页文本传给 `extract_by_rules`，每页单独匹配
  `入院诊断/出院诊断/初步诊断/诊断`，避免整份 PDF 拍平后正则跨页吞下一段病程记录；
  诊断保留 `page_number` 和页码内的 `source_start`。
- 诊断内容清洗：`clean_diagnosis_content` 去掉编号、治疗/检查/签名/叮嘱等尾部文字，
  只保留疾病样短语；疾病校验要求“已知疾病词 + 最多 8 字修饰”或“以疾病后缀结尾”，
  并过滤句子、剂量、检查描述、否定/排除性长文。
- 续页上下文回填：页内找不到科室/日期时，按全局位置回填
  `nearest_department` / `extract_datetime`，避免续页诊断因“未识别科室”被报表丢弃。
- 诊断去重：同一 `(内容, 类型, 科室, 日期, 诊断角色)` 只保留一条。
- 检验单位：原文没有单位时回退到 `LAB_ITEMS` 词表默认单位，标记
  `unit_source=默认词表`，置信度降到 ≤0.75；不再把“单位缺失”全部留给人。
- 检验日期：新增页内日期回退。全局 800 字窗口找不到日期时，在当前页内向前找
  （页边界内可超过 800 字），减少“推定时间”。
- LLM 兜底诊断也走 `clean_merged_diagnoses`，避免 LLM 返回的句子绕开规则清洗。

**对比方法**：10 份样例，`--no-db --no-bp-llm`，关闭 LLM（base URL 指向不可达地址）
和 ICD-11，只比较规则抽取。基线在 `output/baseline_20261208/`，改后在
`output/after_20261208/`。

| 指标 | 基线 | 改后 |
|---|---:|---:|
| 原始诊断行 | 278 | 222 |
| 诊断报表行 | 47 | 40 |
| 诊断状态待审（DX_STATUS） | 101 | 1 |
| 诊断噪声待审（DX_NOISE） | 42 | 0 |
| 诊断重复待审（DX_DUP） | 9 | 6 |
| 检验原始行 | 456 | 453 |
| 检验报表行 | 406 | 400 |
| 检验缺单位 | 37 | 0 |
| 检验缺时间（原始行） | 95 | 45 |
| 检验推定时间待审（LAB_EST） | 51 | 0 |
| 投影审核任务（诊断+检验+血压，不含 ICD-11） | 232 | 20 |

诊断报表行减少的 7 行主要是重复/合并行减少；逐疾病名对比只少了 2 个
“肾性高血压”的鉴别诊断描述（test4/test8），同时新增了 `颅内感染`、
`肠道菌群失调`、`肝功能损伤`、`部分小肠积液`、`结缔组织疾病` 等此前被漏掉/误判的词。

检验处理补充（同日，按业务确认）：
- `医疗事件抬头日期（推定）` 改为 `医疗事件抬头日期`：日期来自 OCR 抬头明确标签
  （入院/出院/申请/完成/应诊时间），与 OCR 文本一致，不再逐条进审核队列；
- 定性结果（尿蛋白、白细胞酯酶等 `+-`/`3+`）单位标为 `定性`，不再要求补单位；
- `阴离子间隙` 补默认单位 `mmol/L`；
- 阻止通用别名 `蛋白` 误匹配 `尿 a1 微球蛋白`（test8 的 12.7/12.71 和 test4 的 13.21
  是误匹配，不是真实尿蛋白）。因此检验原始行 456→453、报表行 406→400，
  减少的是重复行和误匹配行，唯一检验项未丢失。

**验证**：Python 298 项测试通过（新增 `tests/test_diagnosis_extraction.py`、
检验定性单位/阴离子间隙/微球蛋白误匹配测试）。

**审核规则同步（2026-12-08）**
- Java `ReviewSyncService` 不再生成 `LAB_ESTIMATED_TIME`；`selectLabCandidates`
  移除 `time_source LIKE '%推定%'`。报告抬头明确日期标签（入院/出院/申请/完成/应诊）
  视为已核对，不再逐条审。
- `UNIT_NOT_REQUIRED = {尿蛋白, 白细胞酯酶, 阴离子间隙}`：这些项目缺单位时不生成
  `LAB_MISSING_UNIT`；规则列表为空的检验行直接跳过，不创建空任务。
- 新增 `ReviewSyncServiceTests` 覆盖上述规则。

**当前工作台（未重新抽取，旧临床数据）**：执行一次 `POST /reviews/sync` 后，
未结任务 233 → **174**，自动关闭 62 条（46 条推定时间、13 条定性/已知单位、
3 条失效缺时间）。检验任务 89 → 30（22 条仍缺单位的定量项目 + 8 条缺时间）；
诊断 133、血压 6、ICD-11 5 不变。

**重新抽取验证（2026-12-08）**
- 重启 Python 服务加载新代码后，通过 Java `POST /api/v1/extractions?bpLlm=false`
  重新抽取 10 份样例，10 个任务全部 SUCCEEDED。
- 再次 `POST /reviews/sync`：`tasksSeen=21`、`autoResolved=161`、`openTasks=21`。
- 最终未结任务 **21 条**：ICD-11 未匹配 7、检验缺时间 7、血压复核 6、
  诊断状态 1（疑似高血压）。诊断噪声、诊断重复、检验缺单位、检验推定时间均为 0。
- 临床表现状：诊断 222（`is_noise=0`，confirmed 221 / suspected 1）、
  `lab_info` 400（缺单位 0、推定时间 0、缺时间 7）、`diagnosis_info` 40、
  患者/住院各 10；术语队列 pending 2、pending_confirmation 0。
- 审核队列默认筛选改为 `ACTIVE`（OPEN+CLAIMED）。数据库里还有 223 条
  AUTO_RESOLVED 历史任务，若不筛状态会显示 244 条；默认现在只显示 21 条未结任务。

**Finding 规则与 7 条 ICD-11 任务（2026-12-08）**
- 7 个未匹配词经逐患者核对，都是器官/功能描述而非独立疾病：肝功能异常、
  肝功能损伤、心肌损害、肠道菌群失调、部分小肠积液、结缔组织疾病、
  急性感染相关性脑病；底层具体疾病（脂肪肝、高血压、心力衰竭、支原体感染等）
  已抽取并编码。
- `assets/rules/domain_rules.json` 新增 `clinical_finding_terms`；
  `diagnosis.is_clinical_finding()` 同时覆盖“器官 + 功能异常/损害”模式。
- 报表层 `diagnosis_rows.py` 从诊断内容中剔除 finding，只保留具体疾病；
  事实层保留原始诊断并写入 `is_finding=1`，可在归档 JSON 追溯。
- 7 条 `DIAGNOSIS_ICD11` 任务已按“非独立疾病/症状性描述”驳回（DISMISSED）。
- 再次重新抽取 10 份样例并 sync：未结任务 **14 条**（检验缺时间 7、血压复核 6、
  诊断状态 1）；`diagnosis_info` 未匹配行 **0**，7 个 finding 词在 `diagnosis_info`
  中均为 0；诊断事实仍保留 222 条并带 `is_finding` 标记。
- 审核队列当前：OPEN 14、DISMISSED 7、AUTO_RESOLVED 223；工作台默认 ACTIVE=14。

**测试**：Python 302 项、Java 190 项、前端 48 项 Vitest + build 全部通过。

## 42. 审核工作台统计口径（2026-12-08）

`GET /api/v1/reviews/stats` 原先只返回全量 `total/by_status/by_type/by_severity`，
工作台卡片把历史 `AUTO_RESOLVED`/`DISMISSED` 也算进“任务总数/高危/已解决”，
出现“总数 244、待处理 14、高危 71、已解决 0”的误导展示。

- 后端新增 `active`（OPEN+CLAIMED）、`closed`（RESOLVED+DISMISSED+AUTO_RESOLVED）、
  `active_by_type`、`active_by_severity`；保留原有全量字段。
- 前端卡片改为：待处理（未结）8、高危（未结）7、已关闭 236、历史任务 244。
- 数据从 229 AUTO_RESOLVED + 7 DISMISSED + 8 OPEN 得出；不再把历史任务混入
  “高危”或“已解决”。

## 43. 血压日期精度不再生成复核（2026-12-08）

剩余 6 条 `BP_REVIEW_STATUS` 全部是 `review_status=推定时间`、
`time_precision=day`、日期非空的血压记录；业务确认只精确到日期即可，不要求时分。

- `ReviewSyncService.bloodPressureCandidates`：满足
  `推定时间 + day/日精度 + measurement_time 非空` 时不再添加 `BP_REVIEW_STATUS`；
  缺日期、其他复核状态、低置信度和重复仍照常生成。
- 规则为空的血压行直接跳过，不创建空任务。
- 重新 `sync`：`tasksSeen=8`、`autoResolved=6`、`openTasks=8`。
- 当前未结：检验缺时间 7、诊断状态 1（疑似高血压）；工作台统计为
  待处理 8、高危未结 7、已关闭 236、历史任务 244。
