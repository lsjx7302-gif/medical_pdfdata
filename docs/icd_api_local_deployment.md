# ICD-API 本地部署说明

本项目使用 WHO ICD-API Docker 容器作为本地 ICD-11 服务。项目内已提供
`docker-compose.yml`，服务启动后访问地址如下：

- ICD-API: `http://localhost:8000/icd`
- Swagger: `http://localhost:8000/swagger/index.html`
- Coding Tool: `http://localhost:8000/ct11`
- Browser: `http://localhost:8000/browse11`

## 启动

在项目根目录运行：

```powershell
.\tools\start_icd_api.ps1
```

首次启动会下载 ICD-11 数据，耗时较长。当前配置使用 ICD-11 MMS 2026 中文和英文：

```yaml
include: "2026-01_zh-en"
```

## 健康检查

容器启动完成后运行：

```powershell
python .\tools\check_icd_api.py
```

如果输出 `ICD-API local service is reachable.`，说明本地 ICD-API 可访问。

## 当前部署状态

2026-07-27 已完成本地部署。当前状态：

- Docker Desktop 已恢复；
- WHO ICD-API Docker 镜像已拉取；
- 容器 `medical-icd-api` 已启动；
- 本地 Swagger 和 ICD-11 浏览器均返回 `200 OK`；
- 健康检查返回标题：`用于死因与疾病统计的ICD-11`。

验证命令：

```powershell
python .\tools\check_icd_api.py
```

## Docker/WSL 故障恢复记录

部署过程中 Docker Desktop 曾出现 `Unexpected WSL error`。当时检查到：

- `com.docker.service`: stopped
- `vmcompute`: stopped
- `LxssManager`: stopped 或 running

已通过重新打开 Docker Desktop、执行 `wsl --update`、`wsl --shutdown` 并再次启动
Docker Desktop 恢复。

若以后再次出现类似问题，建议以管理员身份打开 PowerShell，依次尝试：


```powershell
wsl --shutdown
net start vmcompute
net start com.docker.service
```

然后重新打开 Docker Desktop。若仍出现 `Unexpected WSL error`，继续尝试：

```powershell
wsl --update
```

更新后重启电脑，再打开 Docker Desktop。

不要优先点击 Docker Desktop 的 `Reset Docker to factory defaults`，除非确认不需要
保留现有 Docker 镜像、容器和配置。
