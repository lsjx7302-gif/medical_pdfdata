# 医疗管理前端

Vue 3 + Vite + TypeScript + Element Plus + Pinia + Vue Router。

> 完整范围、权限矩阵与任务分工见
> [`docs/管理前端实施任务书_v0.2.md`](../docs/管理前端实施任务书_v0.2.md)。

## 启动

```powershell
cd frontend
npm install
npm run dev
```

默认地址 `http://127.0.0.1:5173`，开发服务器把 `/api` 代理到
`http://127.0.0.1:8081`（Java 管理后端）。

生产使用 Nginx 同源配置：

```nginx
location / {
    root /srv/medical/frontend/dist;
    try_files $uri $uri/ /index.html;
}
location /api/ {
    proxy_pass http://127.0.0.1:8081;
}
location /internal/ {
    return 404;
}
```

## 环境变量

复制 `.env.example` 为 `.env.local`（不要提交）：

```text
VITE_API_BASE_URL=/api/v1
VITE_FEATURE_ARTIFACT_VIEWER=false
VITE_FEATURE_PATIENT_EDIT_REVIEWER=true
VITE_FEATURE_EXTRACTION_UPLOAD=true
VITE_FEATURE_SYSTEM_STATUS=true
```

权限未定期间，不确定的页面/按钮用 feature flag 控制；确认后只改环境变量，
不改页面代码。

## 权限设计

**唯一权限判断点**：`src/auth/permissions.ts`。

- 页面/组件使用 `can('review.write')`（或 `usePermission().can`），禁止直接比较角色。
- 后端 `@PreAuthorize` 是唯一权威；前端隐藏按钮只是体验。
- 角色变更/停用对已签发 access token 不是立即生效（默认 1 小时或刷新后）。
- 未来引入细粒度 `permission`/`role_permission` 时，只替换 `roleCan` 内部实现。

当前临时矩阵（按后端代码推导，待业务确认）：

| 动作 | VIEWER | REVIEWER | ADMIN |
|---|---:|---:|---:|
| 查询患者/住院/审核/术语 | ✅ | ✅ | ✅ |
| 审核操作 / 直接 CRUD | ❌ | ✅ | ✅ |
| 抽取上传 / 重建 | ❌ | ✅ | ✅ |
| JSON/CSV artifact | ❌ | ✅ | ✅ |
| 审核同步 / 用户管理 / 审计 / catalog 导入 | ❌ | ❌ | ✅ |

## 页面状态

| 模块 | 状态 |
|---|---|
| 登录/刷新/登出、角色菜单、权限守卫 | ✅ |
| 工作台基础统计 | ✅ |
| 患者列表/详情/报表行 | ✅ 搜索（姓名/住院号/患者编号）+ 临床首页 |
| 患者信息编辑 | ✅ REVIEWER/ADMIN |
| 住院列表/详情/临床数据 | ✅ 住院临床视图：KPI、事件时间线、诊断摘要、异常检验、最近审核；数据明细折叠 |
| 直接 CRUD（血压/诊断/检验/事件） | ✅ REVIEWER/ADMIN |
| 住院归档下载（JSON/CSV） | ✅ REVIEWER/ADMIN |
| 审核工作台 | ✅ 队列（姓名/住院号）/详情（原文高亮、当前值 vs 审核建议、一键确认、修正抽屉）/认领/驳回/重开/评论/修正+rebuild |
| 用户管理 | ✅ 列表/搜索/新建/编辑/启停/重置密码（ADMIN） |
| 修正管理 | ✅ 列表/筛选/详情/孤儿/退役/恢复 |
| 重建管理 | ✅ 历史/详情/手动重建 |
| 审计日志 | ✅ 筛选/详情/before-after（ADMIN） |
| 术语审核 | ✅ 队列/统计/详情/概念搜索/提交（auto_approved 直接确认，不入队） |
| 概念库 | ✅ 概念搜索/复制 ID |
| 术语目录导入 | API/运维执行（`POST /terminology/catalog/import`），前端不提供菜单 |
| 临床可读性 / 编码降级 | ✅ Phase 1：中文临床表格、日期格式化、隐藏技术字段、诊断噪声默认隐藏；Phase 2 P0-1/2/3：患者搜索 + 临床首页、住院临床视图、表格筛选/分页/行详情/异常高亮 |
| 抽取管理 | ✅ 上传 PDF（固定精确模式）、结果摘要、历史列表、任务详情、失败原因 |
| 系统状态 | ✅ Java/MySQL/Python/ICD-11 状态、版本、运行配置、刷新（ADMIN） |
| 报告预览/打印 | ✅ 住院报告（血压/诊断/检验）、打印/另存 PDF |
| 原文/PDF 对照 | ✅ PDF 内嵌预览、归档原文高亮、抽取片段定位（REVIEWER/ADMIN） |

## 临床可读性约定

医护页面优先使用业务名称和临床结论，不直接把数据库字段暴露为表格列。

- 临床表格使用 `ClinicalTable.vue`，字段标签/日期/编码翻译集中在 `domain/display.ts`；
- 默认隐藏 ID、来源位置、置信度等技术字段；
- ICD-11/LOINC 编码不放在主表格，保留在编辑弹窗、详情和 artifact 中；
- 诊断事实表默认隐藏 `is_noise` 行，可通过“显示噪声诊断”恢复；
- 医护可用性问题与 Phase 2 计划见
  [`docs/管理前端UX改进计划.md`](../docs/管理前端UX改进计划.md)。

## 样式

统一使用 **Element Plus 组件 + CSS 变量**，不引入其他 UI 库。

- 主题色、圆角、布局尺寸集中在 `src/styles.css` 的 `:root`；
- 页面优先使用 Element Plus 组件（`el-card`、`el-statistic`、`el-table` 等）和 `styles.css` 里的既有类名；
- 不在页面里散落硬编码品牌色，后续换肤只改 CSS 变量。

## 脚本

```powershell
npm run dev        # 开发
npm run build      # 类型检查 + 构建
npm run test       # Vitest
npm run typecheck  # vue-tsc
```
