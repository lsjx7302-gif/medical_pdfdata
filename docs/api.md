# 对外 API（FastAPI）

入口：`api/main.py`，复用 `core.pipeline.run` 和 `main.prepare_result_for_outputs()`，
返回统一出口 `report_rows`，不会另起一套字段。

## 启动

```powershell
# 项目根目录
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8080
```

- Swagger：`http://127.0.0.1:8080/docs`
- OpenAPI：`http://127.0.0.1:8080/openapi.json`
- 也可以用 `python api/main.py`（读取 `MEDICAL_API_HOST/PORT`）。

## 配置项（集中管理）

API 自己的配置全部集中在 [`config/settings.py`](../config/settings.py)，可覆盖项都写在
[`.env.example`](../.env.example) 的「对外 API」段；真实环境变量优先于 `.env`。

| 变量 | 默认值 | 说明 |
|---|---|---|
| `MEDICAL_API_HOST` | `127.0.0.1` | uvicorn 监听地址 |
| `MEDICAL_API_PORT` | `8080` | uvicorn 监听端口 |
| `MEDICAL_API_PUBLIC_BASE_URL` | `http://<host>:<port>` | 对外展示的 Base URL；写入 OpenAPI `servers` 和根路径 |
| `MEDICAL_API_KEY` | 空 | 设置后 `/api/v1/*` 必须带 `X-API-Key` |
| `MEDICAL_API_CORS_ORIGINS` | `*` | 逗号分隔的允许来源 |
| `MEDICAL_API_MAX_UPLOAD_MB` | `50` | 单文件上限 |
| `MEDICAL_API_MAX_BATCH_FILES` | `20` | 单批文件数上限 |
| `MEDICAL_API_VERSION` | `1.0.0` | `/health` 和 OpenAPI 显示的版本 |

其他服务地址也都在 `.env.example` 按段集中：

- `SILICONFLOW_BASE_URL`：大模型接口
- `MEDICAL_DB_HOST` / `MEDICAL_DB_PORT`：MySQL
- `ICD_API_BASE_URL`：ICD-11 服务

修改 host/port/CORS/上限/版本后需要重启 uvicorn；API Key 在每次请求时读取。

## 鉴权

设置 `MEDICAL_API_KEY` 后，所有 `/api/v1/*` 请求必须带：

```http
X-API-Key: your-key
```

`/health` 和 `/health/ready` 不需要鉴权。未设置 `MEDICAL_API_KEY` 时服务开放，
启动日志会打印警告，**不要直接暴露到公网**。

## 端点

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/health` | 存活检查 |
| GET | `/health/ready` | 就绪检查（数据库不可用时 503） |
| POST | `/api/v1/extract` | 上传单个 PDF，抽取并返回 `report_rows` |
| POST | `/api/v1/extract/batch` | 上传多个 PDF，逐个返回结果 |
| GET | `/api/v1/patients` | **已废弃**；请改用 Java 管理后端 |
| GET | `/api/v1/patients/{patient_id}` | **已废弃**；请改用 Java 管理后端 |
| GET | `/api/v1/visits/{visit_id}` | **已废弃**；请改用 Java 管理后端 |

> 部署架构中 **Java 管理后端是临床表的唯一写入方**，也是前端查询接口的归属方。
> Python 侧的三个查询端点仅为兼容旧调用保留，OpenAPI 中标记为 `deprecated`，
> 后续版本会移除。

### POST /api/v1/extract

表单字段：

- `file`：PDF 文件（必填）

查询参数：

| 参数 | 默认 | 说明 |
|---|---|---|
| `save_db` | `false` | 是否写入 MySQL（`medical` 库）。默认 stateless 模式（`MEDICAL_STATELESS=1`）下传 `true` 会返回 400 |
| `include_raw` | `false` | 是否返回 `raw`（默认只返回 `report_rows` 和计数） |
| `bp_llm` | 服务默认 | `true`/`false` 强制开关动态血压 LLM 兜底 |
| `mode` | `accurate` | `accurate`（默认，逐段规则校验并补全）/ `fast`（仅内部兼容） |

示例（curl）：

```bash
curl -X POST "http://127.0.0.1:8080/api/v1/extract" \
  -H "X-API-Key: your-key" \
  -F "file=@data/raw/pdf/test2.pdf"
```

响应（节选）：

```json
{
  "status": "success",
  "file_name": "test2.pdf",
  "patient_internal_id": "P-6C89AFF1D8",
  "visit_internal_id": "V-916DB8EC81",
  "summary": {"文件名": "test2.pdf", "...": "..."},
  "report_rows": {
    "summary": [{"...": "..."}],
    "blood_pressure": [],
    "diagnosis": [{"...": "..."}],
    "lab_result": [{"...": "..."}]
  },
  "counts": {
    "blood_pressure_facts": 0,
    "diagnosis_facts": 16,
    "lab_result_facts": 2,
    "blood_pressure_report_rows": 0,
    "diagnosis_report_rows": 3,
    "lab_report_rows": 2
  },
  "db_status": "success",
  "error": ""
}
```

说明：

- 不返回脱敏全文；`include_raw=true` 才返回 `raw`，其中仍只含脱敏片段。
- API 不写 `output/json` / `output/tables`，只返回 JSON 响应。默认不写 MySQL：
  临床表由 Java 管理后端通过 `/internal/v1/extract` 取数后写入。
  仅在旧单体模式下（`MEDICAL_STATELESS=0`）才允许 `save_db=true`。
  需要文件产物请用 CLI `main.py`。
- 抽取在进程内串行执行（共享缓存），单个请求可能耗时几十秒到数分钟；
  想快可加 `bp_llm=false`。
- 表单上传失败：`400`（非 PDF/空文件）、`413`（超限）、`422`（抽取失败）、`500`（内部错误）。

### POST /api/v1/extract/batch

表单字段 `files` 可重复；默认最多 20 个文件。响应：

```json
{
  "total": 2,
  "success": 2,
  "failed": 0,
  "results": [{"status": "success", "...": "..."}]
}
```

### GET /api/v1/patients

`limit`（1–500，默认 50）、`offset`（默认 0）。返回患者脱敏身份字段，
不返回全文。

### GET /api/v1/patients/{patient_id}

返回患者信息、住院列表、最新报表行：

```json
{
  "patient_id": "P-...",
  "patient": {"masked_name": "...", "masked_identifier": "..."},
  "visits": [{"visit_id": "V-...", "created_at": "..."}],
  "report_rows": {
    "blood_pressure": [],
    "diagnosis": [],
    "lab_result": []
  },
  "counts": {"visits": 1, "blood_pressure": 19, "diagnosis": 47, "lab_result": 406}
}
```

> 报表表（`clinical_indicator` / `diagnosis_info` / `lab_info`）是按患者保留最新一次
> 运行的口径；多住院患者的历史明细在事实层（`blood_pressure` / `diagnosis`）。

### GET /api/v1/visits/{visit_id}

返回该次住院的事件、血压事实、诊断事实，以及患者最新报表行：

```json
{
  "visit_id": "V-...",
  "patient": {"masked_name": "..."},
  "events": [{"event_type": "progress_note", "event_title": "病程记录", "...": "..."}],
  "blood_pressure": [{"systolic": "140", "diastolic": "90", "...": "..."}],
  "diagnosis": [{"normalized_diagnosis": "高血压", "...": "..."}],
  "report_rows": {"blood_pressure": [], "diagnosis": [], "lab_result": []},
  "counts": {"events": 50, "blood_pressure": 20, "diagnosis": 278, "lab_result": 406}
}
```

事件列表不返回 `raw_text`，避免一次响应过大；需要原文请查数据库或原始 JSON。

## 限制与注意

- 单文件默认 50MB，单批默认 20 个文件；用 `MEDICAL_API_MAX_UPLOAD_MB` /
  `MEDICAL_API_MAX_BATCH_FILES` 调整。
- PDF 先写入临时目录，请求结束即删除。默认模式不落库；只有旧单体模式
  （`MEDICAL_STATELESS=0` 且 `save_db=true`）才按
  `MEDICAL_ARCHIVE_RETENTION_DAYS` 写入 `medical_record` 存档。
- 不是异步任务队列：大文件/批量请求会占用工作线程；生产环境建议放在反向代理后，
  用 `uvicorn --workers 1`（抽取共享缓存，串行更安全）或后续接任务队列。
- 响应字段沿用项目统一的中文列名（与 CSV/`report_rows` 一致）。
