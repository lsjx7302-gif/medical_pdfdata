# 医疗 PDF 病历结构化抽取

把医疗 PDF 病历（含扫描件）自动整理成可查询、可统计的结构化数据：抽取**患者信息（脱敏）、血压记录、诊断、检验项目**，并同步输出到 JSON、四张中文 CSV 和 MySQL。

**首次接手请先读 [`HANDOFF.md`](../HANDOFF.md)** —— 里面有项目背景、已完成的修复，以及一份"绝对不要踩的坑"清单。面向非技术读者的说明见 [`docs/项目说明文档_普通人版.md`](../docs/项目说明文档_普通人版.md)。

> 本目录是 Python 抽取服务。仓库根目录还有 `java-backend/`（Spring Boot 管理后端）、`docs/` 和 `docker-compose.yml`。

---

## 快速开始

```powershell
# 1. 建虚拟环境并装依赖（虚拟环境放在仓库根目录）
python -m venv ..\.venv
..\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. 配置密钥（复制模板后填入）
copy .env.example .env
#    编辑 .env，填写 SILICONFLOW_API_KEY

# 3. 启动 MySQL 和 ICD-11 编码服务（compose 文件在仓库根目录）
docker compose -f ..\docker-compose.yml up -d

# 4. 应用临床表结构（首次/升级必做；运行期不会自动建表）
..\.venv\Scripts\python.exe -m alembic upgrade head

# 5. 跑批量处理（默认读 data/raw/pdf，结果写 output）
$env:PYTHONPATH='.'
..\.venv\Scripts\python.exe -u main.py data/raw/pdf --output-dir output
```

> 表结构由 Alembic 管理。`MySQLClient` 默认不再运行期建表；仅本地开发可设
> `MEDICAL_DB_AUTO_MIGRATE=1` 临时兜底。

`requirements.txt` 里记录了三个**非 pip 依赖**的安装方式：Tesseract OCR 本体（含中文语言包 `chi_sim`）、MySQL、ICD-11 服务。

## 配置

所有可调参数走环境变量，本地开发时写在 `python-service/.env` 里即可（已在 `.gitignore` 中，不会被提交）。

```powershell
copy .env.example .env
```

**必填**：

| 变量 | 说明 |
|---|---|
| `SILICONFLOW_API_KEY` | 大模型接口密钥。规则抽不到目标字段时使用；开启动态血压兜底后也会使用。[申请地址](https://cloud.siliconflow.cn/account/ak) |

**选填**（都有默认值，见 `.env.example`）：

| 变量 | 默认值 |
|---|---|
| `SILICONFLOW_BASE_URL` | `https://api.siliconflow.cn/v1` |
| `SILICONFLOW_MODEL` | `Qwen/Qwen3.6-35B-A3B` |
| `MEDICAL_DB_HOST` / `_PORT` / `_USER` / `_PASSWORD` | `localhost` / `3306` / `root` / `root` |
| `ICD_API_BASE_URL` | `http://localhost:8000` |
| `ICD_API_ENABLED` | `true`（设为 `false` 可跳过 ICD-11 查询；诊断类将不会自动通过） |
| `TESSERACT_CMD` | 自动按候选路径查找 |
| `MEDICAL_EXTRACT_MODE` | `accurate` |
| `MEDICAL_ARCHIVE_RETENTION_DAYS` | `7`（全文存档保留天数；`0`=不存档，负数=永久） |
| `MEDICAL_BP_LLM` | `1`（默认开启动态血压页级大模型兜底；设为 `0` 或运行时加 `--no-bp-llm` 关闭） |
| `MEDICAL_BP_LLM_MAX_PAGES` | `3`（每份病历最多送几页；`0` 表示不送） |
| `MEDICAL_BP_LLM_MAX_TOKENS` | `8192` |
| `MEDICAL_BP_LLM_DISABLE_THINKING` | `0`（供应商不支持 thinking 参数时保持 `0`） |
| `MEDICAL_BP_LLM_CACHE` | `1`（缓存已成功的页级响应） |
| `MEDICAL_API_HOST` / `_PORT` | `127.0.0.1` / `8080` |
| `MEDICAL_API_PUBLIC_BASE_URL` | `http://127.0.0.1:8080`（Swagger servers 和根路径展示） |
| `MEDICAL_API_KEY` | 空（不鉴权；生产环境必填） |
| `MEDICAL_API_CORS_ORIGINS` | `*` |
| `MEDICAL_API_MAX_UPLOAD_MB` | `50` |
| `MEDICAL_API_MAX_BATCH_FILES` | `20` |
| `MEDICAL_API_VERSION` | `1.0.0` |
| `MEDICAL_STATELESS` | `1`（Python 不写临床表；公开 API 传 `save_db=true` 返回 400） |
| `MEDICAL_DB_AUTO_MIGRATE` | `0`（仅开发可设 `1`，允许运行期建表/补列） |

> **不要把密钥写进源码。** 所有配置集中在 `config/settings.py`；
> 优先级：真实环境变量 > `.env` 文件 > 代码默认值。

## 常用命令

```powershell
# 单个 PDF
python main.py data/raw/pdf/test3.pdf --output-dir output

# 只出 JSON，不写数据库
python main.py data/raw/pdf --output-dir output --no-db

# 关闭动态血压页级大模型兜底（默认开启）
python main.py data/raw/pdf --output-dir output --no-db --no-bp-llm

# 启动对外 API（Swagger: http://127.0.0.1:8080/docs）
python -m uvicorn api.main:app --host 127.0.0.1 --port 8080

# 初始化/升级数据库结构（Alembic）
python -m alembic upgrade head
python -m alembic current

# 跑测试
$env:PYTHONPATH='.'
python -m unittest discover -s tests -p "test_*.py"

# 校验数据库写入结果
python tools/verify_db_save.py

# 首次部署导入官方 LOINC 2.80 全量表（导入后可删除 raw 目录）
python tools/import_loinc.py --dir data/raw/lonic2.80

# 校验本地 LOINC 映射（默认读 MySQL，CSV 兜底）
python tools/validate_loinc_mappings.py

# 迁移打包/恢复 LOINC 5 张表
python tools/loinc_dump.py export --output backups/loinc_2.80.sql.gz
python tools/loinc_dump.py restore --input backups/loinc_2.80.sql.gz

# 人工审核术语映射（结论自动沉淀，后续同术语直接复用）
python tools/review_terminology.py list
python tools/review_terminology.py stats   # 自动通过/人工审核比例、队列构成
python tools/review_terminology.py audit   # 「不应映射」是否误伤同形词

# 预览超过保留期的全文存档 / PDF 文本缓存（默认不删除）
python tools/prune_archives.py
# 确认后真正删除
python tools/prune_archives.py --apply
```

抽取模式：`--mode accurate`（默认，逐段规则校验并补全，医疗数据必须）/ `--mode fast`（规则优先少调模型，仅内部兼容/排障）。

动态血压兜底：**默认开启**，只对评分最高的几页动态血压报告调用模型，用来补 OCR 粘连、
单位损坏导致的漏值。即使规则已抽到血压，也会对候选页调用模型，**会额外产生耗时和 API
费用**；用 `--no-bp-llm` 或 `MEDICAL_BP_LLM=0` 关闭。模型只提供候选，数值/时段仍以规则
为准；规则没抽到、只有模型抽到的记录会标 `LLM待复核`。

## 输出

| 位置 | 内容 |
|---|---|
| `output/json/*.json` | 每个 PDF 的结构化结果（不含全文，长期保留） |
| `output/tables/*.csv` | 总览表 / 血压记录表 / 诊断表 / 检验记录表（诊断表含 ICD-11，检验表含 LOINC 编码/名称） |
| MySQL `medical` 库 | 24 张表，首次运行自动建库建表；LOINC 全量表由 `tools/import_loinc.py` 导入 |
| MySQL `medical_record` | 脱敏全文 + 完整 JSON 快照，排障用，默认只留 7 天 |

原始 PDF 是**输入箱，不是系统存档**：处理完成后由上游/调用方决定是否删除。
本系统不会自动删除 `data/raw/pdf/`，样例 PDF 还要供测试使用。

检验项目使用 **LOINC 2.80** 作为外部标准编码。官方 LOINC 发布包不随仓库分发
（`data/raw/lonic2.80/` 已 gitignore），版权、许可和版本声明见
[`NOTICE.md`](NOTICE.md)；完整 LOINC License 见
[`docs/loinc/LoincLicense_5.6.txt`](docs/loinc/LoincLicense_5.6.txt)。

## 对外 API

FastAPI 服务入口 `api/main.py`，复用 CLI 同一条流水线和 `report_rows`：

```powershell
..\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8080
```

- Swagger：`http://127.0.0.1:8080/docs`
- 上传抽取：`POST /api/v1/extract`（单个 PDF）、`POST /api/v1/extract/batch`
- 查询：`GET /api/v1/patients`、`/api/v1/patients/{id}`、`/api/v1/visits/{id}`
- 健康检查：`GET /health`、`GET /health/ready`
- 设置 `MEDICAL_API_KEY` 后需带 `X-API-Key`；不设置则开放（仅限内网开发）
- API 默认只返回 `report_rows`，不写 MySQL；临床表由 Java 管理后端统一写入。
  仅旧单体模式（`MEDICAL_STATELESS=0`）允许 `save_db=true`
- 患者/住院查询端点已废弃，OpenAPI 标记 `deprecated`，请改用 Java 管理后端

完整参数、响应示例和限制见 [`docs/api.md`](docs/api.md)。

## 代码结构

按数据流分层，每层只依赖下层：

```
main.py                    程序入口：单文件/批量运行、保存 JSON、生成表格、写数据库

api/                       对外 HTTP API（FastAPI）
  main.py                  路由、鉴权、文件上传、健康检查
  service.py               抽取/批量/查询服务，复用 core.pipeline 与 report_rows
  auth.py                  X-API-Key 可选鉴权
  schemas.py               响应模型

config/                    应用配置 + 人工校正数据
  settings.py              所有配置集中处（.env + pydantic-settings）
  manual/                  人工修正 JSON（血压、补录、重复病历）

core/
  pipeline.py              主流程编排
  perf.py                  耗时统计

  ingest/                  PDF → 文本
    pdf_parser.py          PDF 文本解析 + OCR（含动态血压页局部 OCR）+ 结果缓存
    chunker.py             长文本切块

  extraction/              文本 → 结构化字段
    text.py                文本清洗工具（OCR 空格、空白、字段裁剪）
    identity.py            患者身份识别与脱敏
    time_binding.py        时间解析，以及血压时间归属规则
    sections.py            章节、科室、第几次入院的定位
    blood_pressure.py      血压解析、过滤、时间分类、记录抽取
    bp_llm.py              动态血压页级大模型兜底（默认开启，可关闭：选页、校验、合并）
    diagnosis.py           诊断抽取（含会诊）
    lab_results.py         检验项目抽取（指标、数值、单位、样本、时间、异常标记）
    rules.py               规则抽取入口 + 大模型兜底
    fusion.py              多来源抽取结果合并
    llm.py                 SiliconFlow 模型接口（规则抽不到时才调用）

  knowledge/               事实与术语标准化
    facts.py               建立医疗事件与事实（source_document / medical_event / 血压 / 诊断）
    terminology.py         医学术语标准化（六级匹配 + 置信度）
    icd_api.py             本地 ICD-11 接口客户端（服务不可用时自动熔断，不影响主流程）

  reporting/               结构化字段 → 报表行（JSON / CSV / 数据库共用同一份）
    report.py              总装出口：summary / 血压 / 诊断 / 检验四类行的组装
    bp_rows.py             血压报表行（去重与来源优先级）
    diagnosis_rows.py      诊断报表行（乱码与会诊检查过滤）
    lab_rows.py            检验报表行（标准概念、单位、样本、异常标记）
    corrections.py         人工修正表、补录表、重复病历映射的加载与应用
    labels.py              显示标签：治疗阶段、科室、脱敏身份
    csv_io.py              CSV 写出与中文显示映射

db/                        MySQL 持久层
  mysql_client.py         MySQLClient facade（mixin 组合）
  schema.py               24 张表建表/兼容迁移 DDL
  helpers.py              时间、数值、血压辅助函数
  base_repository.py      患者/住院/连接
  archive_repository.py   全文存档
  fact_repository.py      V5 事实表
  report_repository.py    报表表
  terminology_repository.py 术语映射与审核

migrations/                Alembic 迁移（0001_baseline + 后续版本）
alembic.ini
pyproject.toml             打包、依赖、ruff/mypy/pytest 配置
config/                    人工校正规则、血压补录、重复病历映射
assets/terminology/        标准概念库、同义词库、单位表（源数据，不是输出）
docs/                      说明文档
tests/                     自动测试
tools/                     辅助脚本（数据库校验、术语审核、存档清理、ICD 健康检查、文档生成）
```

改一个字段时，通常只需要动 `extraction/` 里的抽取逻辑和 `reporting/` 里对应的报表行；`knowledge/` 只在术语规则变化时才需要动。

**改血压、诊断、身份字段时，优先改 `core/reporting/report.py` 里生成 `report_rows` 的逻辑** —— JSON、CSV、数据库三处都从它取值，改一处即可保证同步。
