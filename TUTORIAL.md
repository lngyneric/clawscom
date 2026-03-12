# wecom-oc 配置与使用教程（管理员 + 用户）

## 1. 适用范围

本教程覆盖两类角色：

- 管理员：负责部署、配置、升级、回滚、备份恢复
- 用户：通过企业微信登录并自助创建个人 Bot

当前系统能力基于四服务：

- `openclaw-gateway`
- `user-service`
- `postgres`
- `nginx`

---

## 2. 管理员教程

### 2.1 前置要求

- 主机已安装 Docker 与 Docker Compose
- 主机可访问外网（用于拉取镜像与访问企业微信接口）
- 端口可用：`18080`、`18789`、`8080`、`5432`

### 2.2 初始化部署

1. 复制环境变量模板：

```bash
cp .env.example .env
```

2. 编辑 `.env`，至少填写以下关键项：

- 网关与数据库：
  - `OPENCLAW_GATEWAY_TOKEN`
  - `POSTGRES_PASSWORD`
- 企业微信：
  - `WECOM_CORP_ID`
  - `WECOM_AGENT_ID`
  - `WECOM_SECRET`
  - `WECOM_STATE_SECRET`
  - `WECOM_REDIRECT_URI`

3. 启动服务：

```bash
docker compose up -d --build
docker compose ps
```

4. 基础健康检查：

```bash
curl http://127.0.0.1:18080/healthz
curl http://127.0.0.1:18080/api/v1/ping
curl http://127.0.0.1:18789/healthz
```

### 2.3 企业微信配置建议（生产）

- 回调地址配置为：`<你的域名或入口>/auth/callback`
- `.env` 中 `WECOM_REDIRECT_URI` 与企业微信后台配置保持一致
- 生产环境将 `WECOM_MOCK_MODE=false`
- 不要将任何 `WECOM_*` 凭据提交到仓库

### 2.4 本地联调模式（无真实企业微信）

用于开发调试：

- 设置 `.env`：
  - `WECOM_MOCK_MODE=true`
  - `WECOM_MOCK_USER_ID=demo-user`

可直接用 `mock_user_id` 进行登录回调联调。

### 2.5 版本升级与回滚

1. 升级网关到指定版本：

```bash
powershell -File scripts/upgrade-openclaw.ps1 -TargetRef v2026.3.9
```

说明：

- 脚本会自动备份当前 `.env` 为 `.env.backup.<timestamp>`
- 切换 `OPENCLAW_REF`
- 重建并重启 `openclaw-gateway`
- 健康检查失败会自动回滚

2. 手动回滚：

```bash
powershell -File scripts/rollback-openclaw.ps1 -BackupEnvFile .env.backup.<timestamp>
```

### 2.6 备份与恢复

数据库备份：

```bash
docker compose exec -T postgres pg_dump -U ${POSTGRES_USER} ${POSTGRES_DB} > backup.sql
```

数据库恢复：

```bash
cat backup.sql | docker compose exec -T postgres psql -U ${POSTGRES_USER} -d ${POSTGRES_DB}
```

用户工作空间备份：

```bash
tar -czf workspaces-backup.tgz workspaces templates
```

### 2.7 常见运维命令

```bash
docker compose logs -f user-service
docker compose logs -f openclaw-gateway
docker compose logs -f nginx
docker compose logs -f postgres
```

---

## 3. 用户教程（个人助理）

### 3.1 登录引导页

用户访问引导入口：

- 浏览器入口：`https://<你的入口地址>/auth/guide`

### 3.2 在企业微信创建个人助理机器人

1. 进入企业微信后台创建智能机器人

- 路径：应用管理 -> 创建智能机器人
- 连接方式：选择“使用长连接”

2. 设置可见范围

- 在“可见范围”中仅添加当前用户本人
- 不建议默认开放给多人，避免个人助理权限扩散

3. 补全机器人信息并保存

- 名称：自定义，例如“张三个人助理”
- 简介：填写用途，例如“我的日程与问答助理”
- 点击“保存”

### 3.3 获取 BotID 与 Secret

在企业微信机器人“API 配置”区域：

- 复制 `Bot ID`
- 点击获取并复制 `Secret`
- 确认配置页已保存

### 3.4 回填凭据并绑定

回到系统引导页：

- 粘贴 `Bot ID` 与 `Secret`
- 点击“绑定并验证”
- 页面返回成功状态后进入个人助理

### 3.5 本地联调说明

仅本地开发调试时，可使用 mock 登录：

```bash
curl "http://127.0.0.1:18080/auth/login?mock_user_id=user-a" -L
```

---

## 4. 闭环验收（管理员执行）

目标链路：

- 企业微信登录（或 mock 登录）
- 用户在企微后台保存机器人并获取 `Bot ID`、`Secret`
- 用户在引导页完成绑定与验证
- 首次通道可达
- 用户隔离成立

隔离检查示例：

1. 使用 `user-a` 登录并绑定 `Bot ID`、`Secret`
2. 使用 `user-b` 登录并绑定 `Bot ID`、`Secret`
3. 分别执行绑定验证接口
4. 确认两边数据互不可见，且工作空间分别落在 `workspaces/user-a`、`workspaces/user-b`

---

## 5. 故障定位建议

- `/auth/login` 不通：优先检查 nginx 路由与 `user-service` 健康状态
- OAuth 失败：检查企业微信配置与 `WECOM_REDIRECT_URI` 一致性
- 绑定失败：检查 `Bot ID`、`Secret` 是否最新且已在企微后台点击保存
- 通道验证失败：检查网关健康、`OPENCLAW_GATEWAY_TOKEN`、端口 `18789`
