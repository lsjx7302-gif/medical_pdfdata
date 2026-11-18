# Java 管理后端

Spring Boot 3.3 + Java 17 的医疗数据管理后端。当前只有骨架和健康检查，尚未接入 MySQL/Flyway。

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

- `POST /api/v1/auth/login`：`{"username":"admin","password":"..."}`，返回 JWT。
- `GET /api/v1/auth/me`：`Authorization: Bearer <token>`，返回当前用户。
- 角色：`VIEWER` / `REVIEWER` / `ADMIN`。
- 首次启动且 `app_user` 为空时，会创建初始管理员：
  - `MEDICAL_ADMIN_BOOTSTRAP_ENABLED`（默认 true）
  - `MEDICAL_ADMIN_BOOTSTRAP_USERNAME`（默认 `admin`）
  - `MEDICAL_ADMIN_BOOTSTRAP_PASSWORD`（默认 `admin123`，**仅本地开发，生产必须设置**）
- JWT 密钥：`MEDICAL_ADMIN_JWT_SECRET`，至少 32 字节；默认值只用于开发，启动会打警告。

## 只读查询 API

需要登录（`Authorization: Bearer <token>`），角色 `VIEWER` / `REVIEWER` / `ADMIN` 均可读：

```text
GET /api/v1/patients?limit=50&offset=0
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
```

- 事件列表不返回 `raw_text`。
- 日期时间按 `Asia/Shanghai` 的 ISO 字符串输出。
- `lab_info` 在基线 schema 里没有 `visit_id`，所以 `/visits/{id}/labs` 按该 visit 对应患者查询。

## 审核任务 API

```text
GET  /api/v1/reviews?status=&taskType=&patientId=&visitId=&limit=&offset=
GET  /api/v1/reviews/{id}
GET  /api/v1/reviews/stats
POST /api/v1/reviews/sync                  # ADMIN，扫描临床表生成/更新任务
POST /api/v1/reviews/{id}/claim            # REVIEWER/ADMIN
POST /api/v1/reviews/{id}/resolve          # REVIEWER/ADMIN，body: {"resolution":"...","comment":"..."}
POST /api/v1/reviews/{id}/dismiss          # REVIEWER/ADMIN
POST /api/v1/reviews/{id}/reopen           # REVIEWER/ADMIN
POST /api/v1/reviews/{id}/comment          # REVIEWER/ADMIN
```

当前审核动作会写 `review_action` 和 `audit_log`。真正的 `manual_change` 写入与重建在下一阶段接入；所以现在的 `resolve` 只记录审核结论，不修改临床数据。

## 数据库与 Flyway

默认连接 `jdbc:mysql://127.0.0.1:3306/medical`，可用环境变量覆盖：

```text
SPRING_DATASOURCE_URL
SPRING_DATASOURCE_USERNAME
SPRING_DATASOURCE_PASSWORD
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

- Flyway 管理表：用户、审核任务、`manual_change`、审计、重建任务。
- 临床表通过 JdbcTemplate 读写；JPA 只用于查询。
- Python 抽取服务内部接口：`/internal/v1/extract`、`/internal/v1/rebuild`。
- 详见 [`../docs/管理后端实施方案.md`](../docs/管理后端实施方案.md)。
