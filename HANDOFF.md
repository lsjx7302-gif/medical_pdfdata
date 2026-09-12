# 项目交接文档

交接日期：2026-07-24

这份文档写给完全没有上下文的新对话。请先读完再继续改项目，尤其是“绝对不要踩的坑”部分。

## 1. 我们在做什么任务

项目目录：`D:\pdf_medical_v4_qwen`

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

当前校验结果：

- 总览表：10 条
- 血压记录表：83 条
- 诊断表：28 条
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
- 四肢血压保留部位，例如 `左上：141/88mmHg`，测量类型为 `四肢血压（左上）`。
- 动态血压区分全天、日间、夜间平均值。
- 同一个血压在诊断依据、诊疗经过中重复出现时，要降低优先级，不要覆盖真正查房记录的时间。

典型修复：

- `test5.pdf` 中 `116/62mmHg` 现在是 `2026-05-02 08:21:00`，时间来源是 `主治医师查房记录`。
- `test4.pdf` 中 `右上：148/73mmHg` 现在是 `2026-04-29 11:07:00`，时间来源是 `首次病程记录`。
- 所有当前血压记录都有时间，数据库空时间为 0。

### 3.4 诊断乱码清洗

相关文件：

- `core/reporting/report.py`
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

## 4. 当前卡在哪

目前没有明显运行级 blocker，最近一次状态是：

- `python -m unittest tests.test_privacy tests.test_mysql_client -v`：42 个测试全部通过。
- `python -m py_compile core\report.py main.py db\mysql_client.py`：通过。
- `tools\verify_db_save.py`：数据库写入成功。
- 当前 CSV 已重新生成。

但项目仍有几个需要继续加强的方向：

1. 诊断词库还不够完整。现在主要靠候选疾病词和规则过滤，遇到新病种或新 OCR 错字，可能需要补词库或规则。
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
   - 同步到 `core/reporting/report.py::_doctor_diagnoses()` 或更好的统一术语服务
5. 给每个新规则补测试。不要只看 Excel 截图手工改一行。
6. 每次改完都跑：

```powershell
python -m unittest tests.test_privacy tests.test_mysql_client -v
python -m py_compile main.py core\extractor.py core\report.py db\mysql_client.py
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

工作区不是干净仓库，而且可能没有 `.git`。不要用：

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

两处拆分都是**纯搬运，没有改过任何一行逻辑**，84 个测试和端到端结果与拆分前逐项一致。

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

文档：

- `docs/terminology_service.md`
- `output/项目说明文档.docx`
- `output/医疗PDF结构化与术语标准化系统_详细说明书.docx`
- `output/医疗病历结构化项目_本周三次周报.docx`
- `output/医疗病历结构化项目介绍.pptx`

测试：

- `tests/test_privacy.py`
- `tests/test_mysql_client.py`
- `tests/test_terminology.py`

## 8. 当前样例结果快照

当前 CSV 行数：

- 总览：10
- 血压：83
- 诊断：28

`test9.pdf` 诊断当前应为：

- 心内科：`高血压、短阵室性心动过速、儿童青少年代谢综合征、肥胖症、脂肪肝、胰岛素抵抗、糖耐量受损`
- 内分泌遗传代谢科：`高血压、肥胖症、脂肪肝`

`test4.pdf` 当前身份：

- 脱敏住院号：`8****9`
- 脱敏姓名：`卢*`

`test5.pdf` 关键血压：

- `116/62mmHg`
- 时间：`2026-05-02 08:21:00`
- 时间来源：`主治医师查房记录`

## 9. 给下一位 Codex 的一句话

用户最在意的是：不要只会“按截图修一行”。要把每个问题沉淀成规则和测试，让系统下次运行就自动给出正确结果，并保证 JSON、数据库、CSV 完全同步。
