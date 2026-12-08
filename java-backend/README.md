# Java 管理后端

Spring Boot 3.3 + Java 17 的医疗数据管理后端。已接入 MySQL/Flyway 管理表、JWT/RBAC、临床落库、只读查询、审核任务、`manual_change` 修正层和单 visit 重建。

## 启动

```powershell
cd java-backend
mvn spring-boot:run
```

默认端口 `8081`，可用 `MEDICAL_ADMIN_PORT` 覆盖。

## 验证

```powershell
curl http://127.0.0.1:8081/api/v1/health
curl http://127.0.0.1:8081/actuator/health
```

## 登录与权限

- `POST /api/v1/auth/login`：`{"username":"admin","password":"..."}`，返回 access token 和 refresh token。
- `POST /api/v1/auth/refresh`：`{"refreshToken":"..."}`，轮换 refresh token 并返回新的 token 对；旧 token 立即失效。
- `POST /api/v1/auth/logout`：`{"refreshToken":"..."}`，撤销 refresh token；接口不要求 access token，重复调用幂等。
- `GET /api/v1/auth/me`：`Authorization: Bearer <token>`，返回当前用户。
- 角色：`VIEWER` / `REVIEWER` / `ADMIN`。
- refresh token 只存 SHA-256 哈希，有效期由 `MEDICAL_ADMIN_REFRESH_TTL_SECONDS` 控制（默认 30 天）。
- 首次启动且 `app_user` 为空时，会创建初始管理员：
  - `MEDICAL_ADMIN_BOOTSTRAP_ENABLED`（默认 true）
  - `MEDICAL_ADMIN_BOOTSTRAP_USERNAME`（默认 `admin`）
  - `MEDICAL_ADMIN_BOOTSTRAP_PASSWORD`（默认 `admin123`，**仅本地开发，生产必须设置**）
- JWT 密钥：`MEDICAL_ADMIN_JWT_SECRET`，至少 32 字节；默认值只用于开发，启动会打警告。

## 用户管理 API

仅 `ADMIN` 可调用：

```text
GET   /api/v1/users
POST  /api/v1/users
PATCH /api/v1/users/{id}
POST  /api/v1/users/{id}/reset-password
```

创建：

```json
{"username":"alice","password":"secret123","displayName":"Alice","role":"VIEWER"}
```

更新（null 字段保持原值）：

```json
{"displayName":"Alice","role":"REVIEWER","enabled":false}
```

重置密码：

```json
{"newPassword":"newsecret"}
```

规则：

- 角色固定为 `VIEWER` / `REVIEWER` / `ADMIN`；
- 不能停用或降级最后一个启用的 `ADMIN`，不能停用自己的账号；
- 用户名唯一；密码使用 BCrypt，接口不返回密码哈希；
- 所有变更写 `audit_log`：`USER_CREATE` / `USER_UPDATE` / `USER_PASSWORD_RESET`；
- JWT 无状态：角色变更/停用后，已签发的 access token 在过期前仍有效；refresh token 刷新时会重新检查用户状态。

## 工作台 API

```text
GET /api/v1/dashboard/summary   # VIEWER/REVIEWER/ADMIN
```

返回患者数、住院数、待处理审核任务、待确认术语、失败/运行中重建任务、
运行中/失败抽取任务、最近重建和最近抽取记录；`extraction_history_ready` 为 `true`。

## 系统状态 API

```text
GET /api/v1/system/status    # ADMIN
```

聚合 Java 版本/运行时长、MySQL 版本/延迟、Python `/health` + `/health/ready` +
`/internal/v1/health`、ICD-11 状态和运行配置。每个组件独立检查；Python/ICD-11
不可用时返回 `degraded`，数据库不可用时返回 `down`。

## 错误响应与 OpenAPI

错误统一返回：

```json
{"code":"not_found","message":"review task not found","details":{}}
```

常见 `code`：`bad_request`、`unauthorized`、`forbidden`、`not_found`、`conflict`、
`unprocessable_entity`、`bad_gateway`、`validation_failed`、`invalid_credentials`、
`internal_error`。

OpenAPI（开发环境）：

```text
GET /v3/api-docs
GET /swagger-ui/index.html
```

生产环境建议只在内网开放这两个路径。

## 只读查询 API

需要登录（`Authorization: Bearer <token>`），角色 `VIEWER` / `REVIEWER` / `ADMIN` 均可读：

```text
GET /api/v1/patients?limit=50&offset=0&q=...
GET /api/v1/patients/{patientId}
GET /api/v1/patients/{patientId}/visits
GET /api/v1/patients/{patientId}/report-rows

GET /api/v1/visits?limit=50&offset=0&patientId=...
GET /api/v1/visits/{visitId}
GET /api/v1/visits/{visitId}/events
GET /api/v1/visits/{visitId}/blood-pressure
GET /api/v1/visits/{visitId}/diagnoses
GET /api/v1/visits/{visitId}/labs
GET /api/v1/visits/{visitId}/report-rows
GET /api/v1/visits/{visitId}/source-documents
GET /api/v1/visits/{visitId}/archive-status
GET /api/v1/visits/{visitId}/source-text   # REVIEWER/ADMIN
GET /api/v1/visits/{visitId}/source-pdf    # REVIEWER/ADMIN
```

- `source-text` 返回 `medical_record.raw_text` 归档（默认保留 7 天）；归档过期或未生成时 `available=false`。
- `source-pdf` 从 `source_document.pdf_path` 读取原始 PDF，路径必须位于
  `MEDICAL_SOURCE_PDF_ROOT`（默认 `../python-service`）内；文件不存在返回 404。
  原始 PDF 属于上游输入，不作为长期归档。
- `q` 按脱敏姓名、脱敏住院号或患者内部编号模糊搜索；为空时返回全部患者。
- 患者详情里的住院记录会附带首次/最近事件时间、科室和事件/血压/诊断计数，供临床首页时间线使用。
- 事件列表不返回 `raw_text`。
- 日期时间按 `Asia/Shanghai` 的 ISO 字符串输出。
- `lab_info` 在基线 schema 里没有 `visit_id`，所以 `/visits/{id}/labs` 按该 visit 对应患者查询。

## 审核任务 API

```text
GET  /api/v1/reviews?status=&taskType=&patientId=&visitId=&limit=&offset=
GET  /api/v1/reviews/{id}
GET  /api/v1/reviews/{id}/context          # 任务 + 临床行 + 患者/visit + 归档状态
GET  /api/v1/reviews/stats
POST /api/v1/reviews/sync                  # ADMIN，扫描临床表生成/更新任务
POST /api/v1/reviews/{id}/claim            # REVIEWER/ADMIN
POST /api/v1/reviews/{id}/resolve          # REVIEWER/ADMIN，body: {"resolution":"...","comment":"..."}
POST /api/v1/reviews/{id}/dismiss          # REVIEWER/ADMIN
POST /api/v1/reviews/{id}/reopen           # REVIEWER/ADMIN
POST /api/v1/reviews/{id}/comment          # REVIEWER/ADMIN
```

当前审核动作会写 `review_action` 和 `audit_log`。`resolve` 可以只记录结论，也可以带 `correction` 走完整闭环：

```json
{
  "resolution": "CORRECTED",
  "comment": "把时间改成病程记录时间",
  "correction": {
    "operation": "UPSERT",
    "payload": {"measurement_time": "2026-05-01 09:30:00", "review_status": "人工确认"},
    "identity": {"originalTime": "2026-05-01"}
  }
}
```

带 `correction` 时，Java 先写 `manual_change`，再调用 Python 重建该 visit，成功落库后才把任务标记 `RESOLVED`。重建失败时任务保持未解决、修正保持 `ACTIVE`；如果修正匹配不到任何记录，修正会被标成 `ORPHANED` 并返回 409。

## 直接 CRUD API（底层仍写 manual_change）

面向业务页面的增删改。所有写操作都会落一条 `manual_change`，默认同步重建该 visit，让报表立即可见；不会直接修改 `clinical_indicator` / `diagnosis_info` / `lab_info`。

```text
PATCH  /api/v1/clinical/blood-pressures/{bpId}     # REVIEWER/ADMIN
DELETE /api/v1/clinical/blood-pressures/{bpId}
POST   /api/v1/visits/{visitId}/blood-pressures    # 补录 APPEND

PATCH  /api/v1/clinical/diagnoses/{diagnosisId}
DELETE /api/v1/clinical/diagnoses/{diagnosisId}
POST   /api/v1/visits/{visitId}/diagnoses

PATCH  /api/v1/clinical/labs/{labId}
DELETE /api/v1/clinical/labs/{labId}
POST   /api/v1/visits/{visitId}/labs

PATCH  /api/v1/clinical/events/{eventId}
DELETE /api/v1/clinical/events/{eventId}

PATCH  /api/v1/clinical/patients/{patientId}?visitId=...
```

- Body 是只包含要改字段的 JSON 对象，例如 `PATCH /clinical/blood-pressures/BP-1` + `{"systolic":"120"}`。
- `rebuild` 查询参数默认 `true`；`false` 时只写 `manual_change`，等下次抽取/重建生效。
- 同一实体已有 ACTIVE 修正时，CRUD 会合并 payload 并更新该修正，不会重复创建。
- 删除写 `DELETE`（抑制），补录写 `APPEND`；事件不支持补录。
- 检验按 `lab_info.lab_id` 定位，底层用 `source_fact_id` 作为 `entityKey`；缺失时返回 422。
- 患者修改默认重建该患者的全部 visit；可用 `?visitId=` 只重建一个。
- 归档过期导致重建失败时返回 409，`manual_change` 保持 ACTIVE，下次抽取会生效。
- 响应包含 `change`（manual_change）和 `rebuild`（或患者场景的 `rebuilds`）。

## 抽取与修正/重建 API

抽取（`multipart/form-data`，字段名 `file`；可选查询参数 `mode=accurate|fast`、`bpLlm=true|false`）。
`mode` 省略或为空时固定使用 `accurate`（医疗数据默认）；`fast` 仅保留内部兼容，管理前端不提供该选项：

```text
POST /api/v1/extractions                     # REVIEWER/ADMIN
GET  /api/v1/extractions?status=&patientId=&visitId=&q=&limit=&offset=
GET  /api/v1/extractions/{jobId}
```

Java 会把 `terminology_learned` 和该文件名下的 `ACTIVE` 修正一起传给 Python `/internal/v1/extract`，成功后在单事务内落库、标记 applied/orphan 修正并写审计。
每次上传都会写 `extraction_job`（RUNNING → SUCCEEDED/FAILED），保存文件信息、患者/住院、
结果摘要、失败原因、请求人和起止时间；历史接口默认按创建时间倒序返回。

```text
GET  /api/v1/manual-changes?status=&entityType=&patientId=&visitId=&limit=&offset=
GET  /api/v1/manual-changes/orphans
GET  /api/v1/manual-changes/{id}
POST /api/v1/manual-changes                  # REVIEWER/ADMIN
PATCH /api/v1/manual-changes/{id}            # REVIEWER/ADMIN
POST /api/v1/manual-changes/{id}/retire      # REVIEWER/ADMIN
POST /api/v1/manual-changes/{id}/reapply     # REVIEWER/ADMIN

POST /api/v1/visits/{visitId}/rebuild        # REVIEWER/ADMIN
GET  /api/v1/rebuild-jobs/{jobId}
```

修正层规则：

- `entityType`：`BP` / `DIAGNOSIS` / `LAB` / `EVENT` / `PATIENT`；
- `operation`：`UPSERT` / `DELETE` / `APPEND`；`EVENT` 只支持 `UPSERT`/`DELETE`，`PATIENT` 只支持 `UPSERT`；
- `targetLayer`：当前只支持 `BOTH`（`REPORT` 预留给后续版本）；
- 同一 `(entityType, entityKey)` 同时只能有一条 `ACTIVE`，重复创建返回 409；
- 人工修正按 `entityKey` 匹配，匹配不到时标为 `ORPHANED`，不会被静默丢弃。

重建输入是 `medical_record` 里的 `structured_json.raw_original`、当前 visit 的 `ACTIVE` 修正和 `terminology_learned`，通过 Python `/internal/v1/rebuild` 生成 effective payload，再由 Java 事务落库。归档过期时返回 409，修正保持 `ACTIVE`，等下次抽取生效。

> 报表表（`clinical_indicator` / `diagnosis_info` / `lab_info`）按 patient 重建；同一 patient 有多个 visit 时，重建其中一个 visit 会重算该 patient 的报表行（与 Python CLI 口径一致）。样例库每个患者一个 visit。

## 术语审核 API

```text
GET  /api/v1/terminology/reviews?status=&limit=&offset=
GET  /api/v1/terminology/reviews/stats
GET  /api/v1/terminology/reviews/{reviewId}
POST /api/v1/terminology/reviews/{reviewId}/resolve   # REVIEWER/ADMIN
GET  /api/v1/terminology/concepts?keyword=&limit=     # 只读概念搜索
POST /api/v1/terminology/catalog/import               # ADMIN，从 Python 导入完整目录
```

审核队列只包含 `pending`：抽取时置信度不足或概念库缺词，需要人工判断。
`auto_approved` 是最终结论，不再生成待确认任务；`mapping_decision` 字段会标明来源是
`needs_review` / `unmapped`。历史库中的 `pending_confirmation` 行由 Alembic
`0003_auto_confirm_terms` 转为 `approved`，`reviewer` 记为
`system:auto_approved`。

`resolve` 请求：

```json
{"status": "corrected", "conceptId": "LC-DIS-000007", "comment": "纠正到心力衰竭"}
```

- `status`：`approved` / `corrected` / `rejected`；
- `corrected` 必须带 `conceptId`，`rejected` 不允许带概念；
- Java 把审核快照发给 Python `/internal/v1/terminology/decision-plan`，Python 校验规则并返回落库计划（含归一化后的 `match_key`）；
- Java 在单事务内更新 `terminology_review`、`terminology_mapping`，upsert `terminology_learned`，写 `audit_log`；
- 审核结论沉淀后，同一术语（含 OCR 变体）在后续抽取中直接复用，不再进入 pending。

> 当前样例库：只剩 3 条 `pending`（概念库缺词或置信度不足）；61 条 `auto_approved` 已由迁移直接确认。审核前端已实现（`frontend/` 术语审核/概念库/目录导入），也可继续通过 API/CLI 操作。

`POST /terminology/catalog/import` 调用 Python `/internal/v1/terminology/catalog`，把完整概念库导入 Java 管理的 MySQL 表：

- 写入 `terminology_version` / `terminology_concept` / `terminology_concept_code` / `terminology_description` / `terminology_rule`；
- 按 `terminology_version` 做快照同步：未出现在新目录的概念置 `active=0`，编码/描述/规则先清空再写入；
- 概念行不删除，避免破坏 `terminology_mapping` 外键；
- 写审计 `TERMINOLOGY_CATALOG_IMPORT`。

`assets/terminology/concepts.json` 仍是唯一源；Java 只负责导入和只读搜索，不提供概念主数据 CRUD。

## Artifact 与审计

```text
GET /api/v1/visits/{visitId}/artifacts/{name}   # REVIEWER/ADMIN
GET /api/v1/visits/{visitId}/artifacts/csv      # REVIEWER/ADMIN，ZIP
GET /api/v1/audit-logs?actorId=&action=&entityType=&entityKey=&patientId=&visitId=&limit=&offset=  # ADMIN
```

Artifact 直接读取 `medical_record.structured_json`，支持：

- `json`：完整归档结构；
- `raw`：抽取层原始结果；
- `raw_original`：应用人工修正前的原始结果；
- `report_rows`：报表标准行；
- `csv`：ZIP，内含总览/血压/诊断/检验四张 CSV（UTF-8 BOM、CRLF、空列剔除，列名与中文化映射和 Python CLI 一致）。

归档不存在或 artifact 不存在返回 404。
审计查询把 `before_json` / `after_json` 解析为 `before` / `after` 返回。

## 数据库与 Flyway

默认连接 `jdbc:mysql://127.0.0.1:3306/medical`，可用环境变量覆盖：

```text
SPRING_DATASOURCE_URL
SPRING_DATASOURCE_USERNAME
SPRING_DATASOURCE_PASSWORD

MEDICAL_PYTHON_BASE_URL               # 默认 http://127.0.0.1:8080
MEDICAL_PYTHON_SERVICE_TOKEN          # 与 Python MEDICAL_INTERNAL_SERVICE_TOKEN 一致
MEDICAL_REBUILD_TIMEOUT_SECONDS       # 默认 300
MEDICAL_API_MAX_UPLOAD_MB             # multipart 单文件上限，默认 50
MEDICAL_ADMIN_REFRESH_TTL_SECONDS     # refresh token 有效期，默认 2592000（30 天）
```

Flyway 只管理新的管理表（`app_user`、`review_task`、`manual_change`、`audit_log`、`rebuild_job` 等）；现有 24 张临床表仍由 Python/Alembic 管理。`SchemaGuardTests` 会阻止 Flyway 对临床表做 DDL。

## 测试

普通测试不需要 MySQL（Flyway 和 DB 健康检查在测试配置里关闭）：

```powershell
mvn test
```

Flyway 集成测试需要临时库，默认跳过：

```powershell
$env:MEDICAL_FLYWAY_TEST='true'
$env:SPRING_FLYWAY_ENABLED='true'
$env:SPRING_DATASOURCE_URL='jdbc:mysql://127.0.0.1:3306/medical_flyway_test?characterEncoding=UTF-8&serverTimezone=Asia/Shanghai&connectionCollation=utf8mb4_unicode_ci&allowPublicKeyRetrieval=true&useSSL=false'
$env:SPRING_DATASOURCE_USERNAME='root'
$env:SPRING_DATASOURCE_PASSWORD='root'
mvn test -Dtest=FlywayMigrationTests
```

只读查询 API 的集成测试也需要一个有数据的临时库（默认跳过）：

```powershell
$env:MEDICAL_QUERY_TEST='true'
$env:SPRING_DATASOURCE_URL='jdbc:mysql://127.0.0.1:3306/medical_parity_test?characterEncoding=UTF-8&serverTimezone=Asia/Shanghai&connectionCollation=utf8mb4_unicode_ci&allowPublicKeyRetrieval=true&useSSL=false'
$env:SPRING_DATASOURCE_USERNAME='root'
$env:SPRING_DATASOURCE_PASSWORD='root'
mvn test -Dtest=ClinicalQueryIntegrationTests
```

初始管理员 + 登录的端到端测试也需要临时库：

```powershell
$env:MEDICAL_AUTH_TEST='true'
$env:SPRING_FLYWAY_ENABLED='true'
$env:SPRING_DATASOURCE_URL='jdbc:mysql://127.0.0.1:3306/medical_auth_test?characterEncoding=UTF-8&serverTimezone=Asia/Shanghai&connectionCollation=utf8mb4_unicode_ci&allowPublicKeyRetrieval=true&useSSL=false'
$env:SPRING_DATASOURCE_USERNAME='root'
$env:SPRING_DATASOURCE_PASSWORD='root'
$env:MEDICAL_ADMIN_BOOTSTRAP_ENABLED='true'
$env:MEDICAL_ADMIN_BOOTSTRAP_PASSWORD='secret123'
mvn test -Dtest=AuthBootstrapIntegrationTests
```

`manual_change` 生命周期集成测试同样需要临时库：

```powershell
$env:MEDICAL_MANUAL_CHANGE_TEST='true'
$env:SPRING_FLYWAY_ENABLED='true'
$env:SPRING_DATASOURCE_URL='jdbc:mysql://127.0.0.1:3306/medical_manual_test?characterEncoding=UTF-8&serverTimezone=Asia/Shanghai&connectionCollation=utf8mb4_unicode_ci&allowPublicKeyRetrieval=true&useSSL=false'
$env:SPRING_DATASOURCE_USERNAME='root'
$env:SPRING_DATASOURCE_PASSWORD='root'
mvn test -Dtest=ManualChangeServiceIntegrationTests
```

## 临床落库 parity

Parity 测试会把 fixture 写入一个专用临时库，并清空其中的临床表。**只能指向名字里包含 `parity` 的测试库**，测试代码也会校验 URL。运行前要先启动 MySQL（仓库根目录 `docker compose up -d`）。

Java 写术语映射前，会按 payload 里的 `selected_concept` 做最小概念 upsert，所以 parity 临时库不需要预先导入完整术语目录；完整的 Python 术语目录同步后续再接。

1. 生成 fixture（从 `python-service/output/json`）：

```powershell
cd python-service
..\.venv\Scripts\python.exe tools\export_parity_payloads.py
```

2. 建临时库并应用 Alembic 临床表结构：

```powershell
# 用 MySQL 客户端或 pymysql 建库
CREATE DATABASE medical_parity_test CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

cd python-service
$env:MEDICAL_DB_NAME='medical_parity_test'
..\.venv\Scripts\python.exe -m alembic upgrade head
```

3. 运行 parity：

```powershell
cd java-backend
$env:MEDICAL_PARITY_TEST='true'
$env:SPRING_DATASOURCE_URL='jdbc:mysql://127.0.0.1:3306/medical_parity_test?characterEncoding=UTF-8&serverTimezone=Asia/Shanghai&connectionCollation=utf8mb4_unicode_ci&allowPublicKeyRetrieval=true&useSSL=false'
$env:SPRING_DATASOURCE_USERNAME='root'
$env:SPRING_DATASOURCE_PASSWORD='root'
mvn test -Dtest=ClinicalPersistenceParityTests
```

期望行数：

```text
patient_info 10 / visit 10 / source_document 10
medical_event 375 / blood_pressure 20 / diagnosis 278
clinical_indicator 19 / diagnosis_info 47 / lab_info 406
```

完成后删除临时库。

## 规划

- 抽取管理前端（需 BE-10 抽取历史接口）。
- 术语概念主数据维护（增删改；当前只有导入和只读搜索）。
- 系统状态聚合与生产硬化。
- 详见 [`../docs/管理后端实施方案.md`](../docs/管理后端实施方案.md)。
