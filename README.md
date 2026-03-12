# wecom-oc

## 当前交付范围

当前仓库已形成阶段1+2+3+5闭环基础，并保持阶段4已优先实现的 WS 长连接能力：

- `openclaw-gateway`
- `user-service`
- `postgres`
- `nginx`

当前不包含以下能力：

- Nginx 页面定制
- 网关高级策略控制

## 快速启动

1. 复制环境变量模板

```bash
cp .env.example .env
```

1. 修改 `.env` 中至少以下敏感项

- `OPENCLAW_GATEWAY_TOKEN`
- `POSTGRES_PASSWORD`
- `WECOM_CORP_ID`
- `WECOM_AGENT_ID`
- `WECOM_SECRET`
- `WECOM_STATE_SECRET`

1. 启动并构建四服务

```bash
docker compose up -d --build
```

1. 查看服务状态

```bash
docker compose ps
```

## 企业微信登录与自助建 Bot

1. 发起登录

```bash
curl -i "http://127.0.0.1:18080/auth/login"
```

1. 本地联调可使用 mock 用户回调

```bash
curl "http://127.0.0.1:18080/auth/login?mock_user_id=user-a" -L
```

返回结果中 `authToken` 用于后续接口。

1. 创建个人 Bot

```bash
curl -X POST "http://127.0.0.1:18080/api/create-bot" \
  -H "Authorization: Bearer <authToken>" \
  -H "Content-Type: application/json" \
  -d "{\"botName\":\"assistant-a\"}"
```

1. 验证首次消息通道可达

```bash
curl -X POST "http://127.0.0.1:18080/api/verify-bot-channel" \
  -H "Authorization: Bearer <authToken>"
```

## 闭环验证步骤

1. 校验 Compose 配置

```bash
docker compose config
```

1. 验证基础路由

```bash
curl http://127.0.0.1:18080/healthz
curl http://127.0.0.1:18080/api/v1/ping
```

1. 验证网关端口监听

```bash
curl http://127.0.0.1:18789/healthz
```

1. 验证登录与建 Bot 闭环

```bash
curl "http://127.0.0.1:18080/auth/login?mock_user_id=user-a" -L
curl "http://127.0.0.1:18080/auth/login?mock_user_id=user-b" -L
```

分别使用两个用户的 `authToken` 创建 Bot，并调用 `/api/bots` 验证互相不可见。

## WS 长连接接入参数

- 地址：`ws://<你的主机IP>:18789`
- 认证方式：token 鉴权
- 连接参数：`connect.params.auth.token=<OPENCLAW_GATEWAY_TOKEN>`

## 企业微信插件安装

本地 OpenClaw 需要安装企业微信插件：

```bash
openclaw plugins install @wecom/wecom-openclaw-plugin
```

仓库已提供自动化脚本（容器内安装）：

```bash
powershell -File scripts/install-wecom-plugin.ps1
```

## 版本与升级

- OpenClaw 来源：`OPENCLAW_REPO=https://github.com/openclaw/openclaw.git`
- 固定版本：`OPENCLAW_REF=v2026.3.8`
- 升级脚本：`scripts/upgrade-openclaw.ps1 -TargetRef <新版本>`
- 回滚脚本：`scripts/rollback-openclaw.ps1 -BackupEnvFile <备份文件>`

## 阶段承接关系

- 已完成：阶段4 WS 优先接入、阶段1容器骨架、阶段2版本策略、阶段3登录建Bot、阶段5闭环验证
- 下一步：接入真实企业微信凭据并推进页面/策略增强

## 租户化架构（新增）

当前已补充租户化运行模板与绑定自动化脚本，目标是“每租户独立配置 + 独立端口 + 独立进程”：

- 租户模板目录：`templates/tenant/`
  - `tenant.template.yaml`
  - `tenant.env.template`
  - `tenant.compose.template.yaml`
- 租户实例目录：`workspaces/tenants/<tenantCode>/`
  - `tenant.yaml`
  - `tenant.env`
  - `tenant.compose.yaml`
  - `profile/binding.json`

## 租户自动化脚本（新增）

- 初始化租户配置：

```bash
powershell -File scripts/tenant-init.ps1 -TenantCode t001 -WecomUserId wecom-u001 -UserKey uk001 -UserServicePort 28080 -GatewayPort 28789 -SystemUser tenant_u001 -ModelProvider openai -ModelApiBase https://api.openai.com/v1 -ModelName gpt-4o-mini -ModelApiKey sk-xxx -WecomCorpId wxcorp -WecomAgentId 1000001 -WecomSecret sec-xxx -BotId bot-xxx -BotSecret botsec-xxx
```

- 部署租户容器（基于租户 compose）：

```bash
powershell -File scripts/tenant-deploy.ps1 -TenantCode t001
```

- 执行模式B自动绑定：

```bash
powershell -File scripts/tenant-bind.ps1 -TenantCode t001 -AdminKey <ADMIN_KEY>
```

- 租户隔离健康检查（双租户）：

```bash
powershell -File scripts/tenant-health.ps1 -TenantCodeA t001 -TenantCodeB t002 -AdminKey <ADMIN_KEY>
```

- 一键 MOC 隔离验证：

```bash
powershell -File scripts/tenant-moc-isolation.ps1 -AdminKey <ADMIN_KEY>
```

## 运维说明

详见根目录 [OPS.md](./OPS.md)。 

## 教程

详见根目录 [TUTORIAL.md](./TUTORIAL.md)（包含管理员与用户操作指南）。
超简版请看 [QUICKSTART.md](./QUICKSTART.md)（管理员 10 分钟上线 + 用户 3 步上手）。
在线引导页入口：`/auth/guide`（可完成登录、建 Bot、通道验证与进入个人助理）。

## 停止服务

```bash
docker compose down
```
