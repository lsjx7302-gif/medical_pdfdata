# 项目交接文档

交接日期：2026-07-24　最后更新：2026-09-19

这份文档写给完全没有上下文的新对话。请先读完再继续改项目，尤其是“绝对不要踩的坑”部分。

## 1. 我们在做什么任务

项目目录：`D:\all_project\medical\pdf_medical_v4_qwen`

这个项目是在做“医疗 PDF 病历结构化抽取与术语标准化”。目标不是简单把 PDF 文字识别出来，而是把病历里的关键信息稳定抽成结构化数据，并同步保存到：

- JSON 运行结果：`output/json/*.json`
- 三个 CSV 表：`output/tables/当前结果_总览表.csv`
- 三个 CSV 表：`output/tables/当前结果_血压记录表.csv`
- 三个 CSV 表：`output/tables/当前结果_诊断表.csv`
- MySQL 数据库：`medical` 库中的患者、诊断、血压指标、术语映射等表

重点业务要求：

- 每个 PDF 系统运行时就要尽量抽出正确结果，不能依赖用户一张图一张图手工指出。
- JSON、数据库、三个 CSV 必须同步，不能出现“CSV 对了但数据库错了”。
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
- 三个 CSV 也使用同一份 `report_rows`。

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
- 脱敏姓名来自姓名，例如 `卢齐` 输出 `卢*`。
- 脱敏住院号来自住院号，例如 `8#tt9` 输出 `8****9`。
- 患者内部编号和本次住院编号仍是内部 ID，不能替代脱敏姓名或脱敏住院号。

典型修复：

- `test4.pdf` 原来脱敏住院号显示“未提及”，现在是 `8****9`。
- `test4.pdf` 和 `test3.pdf` 不能再被当作同一个人。之前 `config/duplicate_medical_records.json` 里有错误映射，已经清空为 `{}`。

### 3.3 血压时间和血压过滤规则

相关文件：

- `core/extraction/`
- `core/reporting/report.py`
- `config/blood_pressure_corrections.json`
- `config/blood_pressure_additions.json`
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
- 动态血压的时间优先绑定**报告旁边印着的检查日期**：取数值前 200 字内最近的日期
  （test9.pdf 的 `(2026-05-04 赞皇县中医院)`），跨过句号或带「入院记录/记录/病史」的
  抬头日期不算（那是病历本身的日期）。同一句里列了全天、日间、夜间三个值时，
  三个值都绑同一个检查日期；抽出来带明确日期的副本在判重时优先于没日期的副本。
  test9.pdf 的事实表现在三条都是 `2026-05-04`。
- 「同一口径」只指**数值集合**：人工修正表（`config/blood_pressure_corrections.json`）只在
  报表层生效，事实层仍用抽取出来的时间，所以同一行的时间两层可能不同。
  test.pdf 原文没有检查日期，报表仍是 `2026-05-10`（人工修正）、事实表 `2026-05-25`，
  这是遗留问题，见 `docs/待办事项.md` P0-2。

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
存量 240 行是旧策略留下的，下一次跑批或 `--apply` 后按新策略收敛。

### 3.11 诊断自动通过必须带 ICD-11 相符（2026-10-17）

`auto_approved` 原有条件（置信度 ≥ 0.90、与第二候选间隔 ≥ 0.08、非模糊匹配、
外部编码 verified + equivalent）全部保留，诊断类再叠加 `icd11_match_verified`：

- 先按原词查 ICD-11；原词得分不足时，回退到命中的本地概念标准名再查一次，取更高分；
- 选中编码非空，且 `score >= 0.90`，或候选标题/命中词与查询词、本地标准名完全一致；
- 非诊断类型（检验、症状等）不查 ICD-11，规则不变；
- ICD-11 服务关闭或不可用时，诊断类不会自动通过，进入人工审核（fail-closed）；
- `selected_concept` 新增 `icd11_match_verified` / `icd11_match_score`，
  可直接看出某条诊断为什么没自动通过。

注意：原有两个外部编码条件**没有删除**。像 `2型糖尿病` 的 ICD-11 能匹配到 5A11（score 1.0），
但本地 ICD-10 映射是 `broader`，仍会进入审核。如果业务确认「ICD-11 是诊断类唯一外部准入」，
再把旧条件改为仅对非诊断类型生效。

## 4. 当前卡在哪

目前没有明显运行级 blocker，最近一次状态是：

- 全部测试 137 个：`test_mysql_client` 61 / `test_terminology` 22 / `test_terminology_learned` 9 / `test_bp_scope` 19 / `test_privacy` 10 / `test_bp_time_resolution` 11 / `test_v5_facts` 5。
- 语法检查的模块已随目录拆分更新，见第 5 节的命令。
- `tools\verify_db_save.py`：数据库写入成功。
- 当前 CSV 已重新生成。

但项目仍有几个需要继续加强的方向：

1. 诊断词库还不够完整。现在主要靠候选疾病词和规则过滤，遇到新病种或新 OCR 错字，可能需要补词库或规则。
   > 补词种改 `assets/rules/domain_rules.json` 的 `diagnosis_terms`；
   > **OCR 错字不要加到词表里**，加到 `diagnosis_ocr_corrections`。
2. 检验项目结构化还没有像血压一样被系统化打磨。用户之前说“检验项目中所有病历，有错误的更正”，后续要重点做检验指标、单位、时间、样本类型。
3. 数据库审核表 pending 数量仍不少，需要继续优化术语候选过滤，避免无意义审核任务。
4. MySQL 已改为 Docker 容器（`docker-compose.yml` 里的 `mysql` 服务）：host `localhost`，port `3306`，user `root`，password `root`，database `medical`。启动命令：

   ```powershell
   docker compose up -d
   ```

   首次连接时 `db/mysql_client.py` 会自动建库建表，无需手工初始化。数据存在命名卷 `medical-mysql-data` 里，`docker compose down` 不会丢，只有 `down -v` 才会删除。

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
2. 给检验指标做类似血压的标准行：
   - 指标名称
   - 标准概念 ID
   - 原始值
   - 数值
   - 单位
   - 样本类型：血清/血浆/全血/尿液等
   - 检测时间
   - 异常标记
   - 来源片段
   - 置信度
3. 增加检验项目过滤：
   - 不要把病历段落当检验项目
   - 不要把医嘱、治疗计划当检验结果
   - 单位归一，例如 `mg·dL-1` 到 `mg/dL`
4. 继续扩充诊断词库：
   - 先从 `output/json/*.json` 中人工抽高频疾病词
   - 加入 `assets/terminology/concepts.json`
   - 同步到 `core/reporting/diagnosis_rows.py::_doctor_diagnoses()` 或更好的统一术语服务
5. 给每个新规则补测试。不要只看 Excel 截图手工改一行。
6. 每次改完都跑：

```powershell
python -m unittest tests.test_privacy tests.test_mysql_client tests.test_terminology tests.test_terminology_learned tests.test_v5_facts tests.test_bp_time_resolution tests.test_bp_scope
python -m py_compile main.py core\pipeline.py core\knowledge\terminology.py core\reporting\report.py db\mysql_client.py tools\review_terminology.py
$env:PYTHONPATH='.'; python tools\verify_db_save.py
```

## 6. 绝对不要再踩的坑

### 6.1 不要只改 CSV

用户非常明确要求：数据库、运行结果 JSON、三个 CSV 必须同步。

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

之前 `config/duplicate_medical_records.json` 里曾有错误映射：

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
（此后只有血压口径收窄（见 3.8）、审核结论复用（见 3.9）、存档保留策略（见 3.10）和 ICD-11 自动通过条件（见 3.11）改过行为，当前 137 个用例）。

核心代码：

- `main.py`
- `core/pipeline.py`
- `core/extraction/`
- `core/reporting/report.py`
- `core/knowledge/terminology.py`
- `db/mysql_client.py`

配置：

- `config/duplicate_medical_records.json`
- `config/blood_pressure_corrections.json`
- `config/blood_pressure_additions.json`

结果：

- `output/json/*.json`
- `output/tables/当前结果_总览表.csv`
- `output/tables/当前结果_血压记录表.csv`
- `output/tables/当前结果_诊断表.csv`

文档（都在 `docs/`）：

- `README.md` —— 新人入口
- `HANDOFF.md` —— 本文档
- `docs/项目目录结构.md` —— 目录树与领域规则表说明
- `docs/项目说明文档_普通人版.md` —— 面向非程序员
- `docs/terminology_service.md` —— 术语服务设计
- `docs/数据库表说明.md` —— 18 张表逐字段说明
- `docs/待办事项.md` —— 未解决问题清单

`output/` 是运行产物（已在 `.gitignore` 中），里面的 `*_总览表.csv` 等由 `main.py` 生成；
那几份 `.docx` / `.pptx` 说明书是 **`tools/` 下脚本生成的临时产物，不在仓库里**：

```powershell
python tools\generate_project_docx.py       # 项目说明 docx
python tools\generate_detailed_manual.py    # 详细说明书 docx
python tools\build_project_qa_docx.py       # 项目问答 docx
```

测试（137 个用例）：

- `tests/test_privacy.py`
- `tests/test_mysql_client.py`
- `tests/test_terminology.py`
- `tests/test_terminology_learned.py`
- `tests/test_v5_facts.py`
- `tests/test_bp_time_resolution.py`
- `tests/test_bp_scope.py`

## 8. 当前样例结果快照

以下数值于 2026-10-16 从 `output/` 实际读取，**不是期望值**。

当前 CSV 行数：

- 总览：10
- 血压：19（2026-10 口径收窄后；收窄前为 104，见 3.8。事实表 20 行，多出的 1 行来自 test.pdf 的 163/80）
- 诊断：47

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
- 脱敏姓名：`卢*`

`test5.pdf` 报表血压（口径收窄后只剩一条）：

- `127/64mmHg`　`全天血压平均值`
- 时间：`2026-05-03`（精确到日期）
- 时间来源：`按动态血压所在记录日期推定`，原文片段来自「动态血压监测：24 小时平均血压 127/64mmHg」

> 收窄前报表打的是 `116/62mmHg`（单次实测，时间 `2026-05-02 08:21:00`，来源「主治医师查房记录」）。
> 该值仍保留在 `output/json` 的原始抽取结果里，只是不再进报表和事实表。

## 9. 给下一位 Codex 的一句话

用户最在意的是：不要只会“按截图修一行”。要把每个问题沉淀成规则和测试，让系统下次运行就自动给出正确结果，并保证 JSON、数据库、CSV 完全同步。
