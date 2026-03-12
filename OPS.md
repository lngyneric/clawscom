# wecom-oc 阶段2/3/5 运维说明

## 1. 目标

- 阶段2：固定 OpenClaw 版本并提供可回滚升级流程
- 阶段3：企业微信 OAuth 登录与用户自助创建个人 Bot
- 阶段5：完成登录→建 Bot→通道可达→隔离验证闭环

## 2. 服务清单

- `openclaw-gateway`：OpenClaw 网关与 WS 接入，端口 `18789`
- `user-service`：OAuth 与 Bot 自助服务，端口 `8080`
- `postgres`：用户与 Bot 元数据存储，端口 `5432`
- `nginx`：统一入口代理，端口 `18080`

## 3. 启停操作

```bash
cp .env.example .env
docker compose up -d --build
docker compose ps
```

停止：

```bash
docker compose down
```

## 4. 关键配置

- 固定版本：`.env` 中 `OPENCLAW_REF=v2026.3.8`
- 鉴权：`OPENCLAW_GATEWAY_TOKEN` 必填
- 企业微信：`WECOM_CORP_ID`、`WECOM_AGENT_ID`、`WECOM_SECRET`、`WECOM_STATE_SECRET`
- 本地联调：`WECOM_MOCK_MODE=true`

## 5. 升级与回滚

1. 执行升级（会备份当前 `.env` 并切换 `OPENCLAW_REF`）

```bash
powershell -File scripts/upgrade-openclaw.ps1 -TargetRef v2026.3.9
```

2. 升级后确认

```bash
docker compose ps openclaw-gateway
curl http://127.0.0.1:18789/healthz
```

3. 回滚

```bash
powershell -File scripts/rollback-openclaw.ps1 -BackupEnvFile .env.backup.<timestamp>
```

## 6. 备份与恢复

备份：

```bash
docker compose exec -T postgres pg_dump -U ${POSTGRES_USER} ${POSTGRES_DB} > backup.sql
```

恢复：

```bash
cat backup.sql | docker compose exec -T postgres psql -U ${POSTGRES_USER} -d ${POSTGRES_DB}
```

工作空间目录备份：

```bash
tar -czf workspaces-backup.tgz workspaces templates
```

## 7. 闭环验证流程

1. 登录

```bash
curl "http://127.0.0.1:18080/auth/login?mock_user_id=user-a" -L
```

2. 创建 Bot

```bash
curl -X POST "http://127.0.0.1:18080/api/create-bot" \
  -H "Authorization: Bearer <authToken>" \
  -H "Content-Type: application/json" \
  -d "{\"botName\":\"assistant-a\"}"
```

3. 验证首次消息通道可达

```bash
curl -X POST "http://127.0.0.1:18080/api/verify-bot-channel" \
  -H "Authorization: Bearer <authToken>"
```

4. 验证隔离

```bash
curl "http://127.0.0.1:18080/auth/login?mock_user_id=user-b" -L
curl "http://127.0.0.1:18080/api/bots" -H "Authorization: Bearer <user-a-token>"
curl "http://127.0.0.1:18080/api/bots" -H "Authorization: Bearer <user-b-token>"
```

期望：两个用户仅能看到各自 Bot，工作空间路径分别位于 `workspaces/user-a` 与 `workspaces/user-b`。

## 8. 常见故障排查

- 登录失败：检查 `WECOM_*` 变量与 `WECOM_REDIRECT_URI` 是否可访问
- 建 Bot 失败：检查 `postgres` 健康状态与 `DATABASE_URL`
- 通道验证失败：检查网关端口 `18789` 与 `OPENCLAW_GATEWAY_TOKEN`
- 反向代理异常：检查 `docker/nginx/default.conf` 与 nginx 容器日志

常用日志命令：

```bash
docker compose logs -f user-service
docker compose logs -f openclaw-gateway
docker compose logs -f nginx
docker compose logs -f postgres
```
