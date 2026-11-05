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
| GET | `/api/v1/patients` | 患者列表（`limit` / `offset`） |
| GET | `/api/v1/patients/{patient_id}` | 患者详情 + 最新报表行 |
| GET | `/api/v1/visits/{visit_id}` | 住院详情 + 事件/血压/诊断事实 |

### POST /api/v1/extract

表单字段：

- `file`：PDF 文件（必填）

查询参数：

| 参数 | 默认 | 说明 |
|---|---|---|
| `save_db` | `true` | 是否写入 MySQL（`medical` 库） |
| `include_raw` | `false` | 是否返回 `raw`（默认只返回 `report_rows` 和计数） |
| `bp_llm` | 服务默认 | `true`/`false` 强制开关动态血压 LLM 兜底 |
| `mode` | 服务默认 | `fast` / `accurate` |

示例（curl）：

```bash
curl -X POST "http://127.0.0.1:8080/api/v1/extract?save_db=true" \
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
- API 不写 `output/json` / `output/tables`，只返回 JSON 响应并按 `save_db` 写 MySQL；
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
- PDF 先写入临时目录，请求结束即删除；`save_db=true` 时全文只按
  `MEDICAL_ARCHIVE_RETENTION_DAYS` 进入 `medical_record` 存档。
- 不是异步任务队列：大文件/批量请求会占用工作线程；生产环境建议放在反向代理后，
  用 `uvicorn --workers 1`（抽取共享缓存，串行更安全）或后续接任务队列。
- 响应字段沿用项目统一的中文列名（与 CSV/`report_rows` 一致）。
