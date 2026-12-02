# 医疗 PDF 结构化抽取与数据管理

本仓库包含三个应用，共享 MySQL `medical` 库：

- **`python-service/`**：PDF/OCR/LLM 抽取、术语/ICD-11/LOINC 归一、事实与报表生成、FastAPI 接口。
  默认 **stateless**：只产出 payload，不写临床表。
- **`java-backend/`**：Spring Boot 管理后端，负责用户/角色、人工审核、CRUD、审计和重建编排，
  并且是 **临床表的唯一写入方**。
- **`frontend/`**：Vue 3 + Vite + TypeScript + Element Plus 管理控制台，覆盖工作台、
  患者/住院、审核、修正、重建、术语、用户、审计等页面。

## 目录结构

```
pdf_medical_v4_qwen/
├── python-service/          Python 抽取服务 + FastAPI
│   ├── main.py              程序入口
│   ├── api/                 FastAPI（公开接口 + 内部接口）
│   ├── core/                抽取/术语/事实/报表
│   ├── db/                  数据访问（CLI 旧写库路径 + 只读查询）
│   ├── config/              配置 + 人工修正 JSON
│   ├── migrations/          Alembic 临床表迁移
│   ├── tests/               Python 测试
│   ├── tools/               导入/校验/审核工具
│   ├── assets/              规则、术语概念、目录
│   ├── data/                原始 PDF、缓存（不入库）
│   ├── output/              运行产物（不入库）
│   ├── pyproject.toml
│   ├── requirements.txt
│   ├── alembic.ini
│   ├── .env.example
│   └── README.md            Python 服务详细说明
├── java-backend/            Java Spring Boot 管理后端（Phase C 已完成）
│   ├── pom.xml
│   ├── src/main/java/...
│   └── src/main/resources/
├── frontend/                Vue 3 管理控制台
│   ├── src/api/              API 客户端
│   ├── src/auth/             权限与登录态
│   ├── src/components/       临床表格、CRUD 弹窗等
│   ├── src/domain/           字段映射、显示格式
│   ├── src/views/            业务页面
│   └── README.md             前端说明
├── docs/                    共享文档
├── HANDOFF.md               Python 抽取系统交接文档
├── NOTICE.md                LOINC 版权与许可
├── docker-compose.yml       MySQL + ICD-11
├── .venv/                   共享 Python 虚拟环境（不入库）
└── README.md                本文件
```

## 快速开始

### Python 抽取服务

```powershell
cd python-service

# 依赖（首次）
# 虚拟环境在仓库根目录：..\.venv
..\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 配置
copy .env.example .env
# 编辑 .env，填写 SILICONFLOW_API_KEY

# 启动 MySQL 和 ICD-11（在仓库根目录执行）
cd ..
docker compose up -d
cd python-service

# 应用临床表结构（首次/升级必做；运行期不会自动建表）
..\.venv\Scripts\python.exe -m alembic upgrade head

# 跑样例
..\.venv\Scripts\python.exe -u main.py data/raw/pdf --output-dir output

# 启动 FastAPI（公开 8080，内部 /internal/v1）
..\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8080
```

详细说明见 [`python-service/README.md`](python-service/README.md)。

### Java 管理后端

Java 17 + Maven 3.9+，代码在 `java-backend/`：

```powershell
cd java-backend
$env:MEDICAL_ADMIN_JWT_SECRET='<32+ bytes random>'
$env:MEDICAL_PYTHON_SERVICE_TOKEN='<与 Python 内部 token 一致>'
mvn spring-boot:run
```

启动前确保 MySQL 可用并已应用 Alembic 临床表迁移；Flyway 只创建管理表。接口与权限见 [`java-backend/README.md`](java-backend/README.md)。

### 前端管理控制台

Vue 3 + Vite + TypeScript + Element Plus，代码在 `frontend/`：

```powershell
cd frontend
npm install
npm run dev      # http://127.0.0.1:5173，/api 代理到 8081
npm run build    # 类型检查 + 生产构建
npm run test     # Vitest
```

默认开发账号见后端配置（本地为 `admin / admin123`，仅限开发）。详细说明见 [`frontend/README.md`](frontend/README.md)。

### 数据库迁移

```powershell
cd python-service
..\.venv\Scripts\python.exe -m alembic upgrade head
```

Java 管理表的 Flyway 迁移在 `java-backend/src/main/resources/db/migration/`，与 Alembic 分工：**临床表归 Alembic，管理表归 Flyway**。

## 端口

| 服务 | 端口 |
|---|---|
| MySQL | 3306 |
| ICD-11 | 8000 |
| Python FastAPI | 8080 |
| Java Spring Boot | 8081 |
| 前端 Vite | 5173 |

## 文档

- [`python-service/README.md`](python-service/README.md) — Python 服务快速开始与常用命令
- [`frontend/README.md`](frontend/README.md) — 前端启动、权限与页面状态
- [`HANDOFF.md`](HANDOFF.md) — 项目交接与进度记录
- [`docs/管理前端实施任务书_v0.2.md`](docs/管理前端实施任务书_v0.2.md) — 管理前端范围与任务状态
- [`docs/管理前端UX改进计划.md`](docs/管理前端UX改进计划.md) — 医护可用性问题与 Phase 2 计划
- [`docs/管理后端实施方案.md`](docs/管理后端实施方案.md) — Java 管理后端实施计划
- [`docs/api.md`](docs/api.md) — FastAPI 接口说明
- [`docs/数据库表说明.md`](docs/数据库表说明.md) — 24 张表逐字段说明
- [`docs/待办事项.md`](docs/待办事项.md) — 未解决问题清单
- [`NOTICE.md`](NOTICE.md) — LOINC 版权与许可
