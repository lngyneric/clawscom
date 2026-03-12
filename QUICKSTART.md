# wecom-oc 超简版说明（一页）

## 管理员 10 分钟上线清单

1. 复制环境文件

```bash
cp .env.example .env
```

2. 只改这 6 个关键项

- `OPENCLAW_GATEWAY_TOKEN`
- `POSTGRES_PASSWORD`
- `WECOM_CORP_ID`
- `WECOM_AGENT_ID`
- `WECOM_SECRET`
- `WECOM_STATE_SECRET`

3. 本地联调建议先开 mock

- `WECOM_MOCK_MODE=true`
- `WECOM_MOCK_USER_ID=demo-user`

4. 一键启动

```bash
docker compose up -d --build
docker compose ps
```

5. 三条健康检查

```bash
curl http://127.0.0.1:18080/healthz
curl http://127.0.0.1:18080/api/v1/ping
curl http://127.0.0.1:18789/healthz
```

6. 线上必须切换公网 HTTPS 入口

- `127.0.0.1` 仅本机可访问，外部用户无法直接使用
- 将 `.env` 中 `APP_BASE_URL` 改为 `https://<你的公网域名>`
- 将 `.env` 中 `WECOM_REDIRECT_URI` 改为 `https://<你的公网域名>/auth/callback`
- 将 `.env` 中 `WECOM_MOCK_MODE` 设为 `false`
- 企业微信应用回调地址与 `WECOM_REDIRECT_URI` 保持一致

7. 临时公网可用可使用 ngrok

```bash
powershell -File scripts/setup-ngrok.ps1 -NgrokAuthtoken <你的ngrok_token>
docker compose up -d
```

脚本会自动写入 `.env` 的 `APP_BASE_URL` 与 `WECOM_REDIRECT_URI`。

---

## 用户上手（个人助理模式）

1. 登录你的引导页并进入“个人助理绑定”

```text
https://<你的公网域名>/auth/guide
```

2. 在企业微信后台创建智能机器人

- 路径：应用管理 -> 创建智能机器人
- 连接方式：选择“使用长连接”
- 可见范围：建议仅添加当前用户本人

3. 完善机器人基础信息并保存

- 名称：自定义个人助理名称
- 简介：填写用途说明
- 点击“保存”

4. 在 API 配置区获取凭据

- 复制 `Bot ID`
- 点击获取并复制 `Secret`
- 再次确认已点击“保存”

5. 回到引导页录入凭据并绑定

- 粘贴 `Bot ID` 与 `Secret`
- 点击“绑定并验证”

6. 验证成功后开始使用

- 页面显示“长连接可用/绑定成功”
- 打开个人助理控制台开始使用

---

## 租户化快速上手（管理员）

1. 生成某个租户配置模板实例

```bash
powershell -File scripts/tenant-init.ps1 -TenantCode t001 -WecomUserId wecom-u001 -UserKey uk001 -UserServicePort 28080 -GatewayPort 28789 -SystemUser tenant_u001 -ModelProvider openai -ModelApiBase https://api.openai.com/v1 -ModelName gpt-4o-mini -ModelApiKey sk-xxx -WecomCorpId wxcorp -WecomAgentId 1000001 -WecomSecret sec-xxx -BotId bot-xxx -BotSecret botsec-xxx
```

2. 部署租户进程（独立端口）

```bash
powershell -File scripts/tenant-deploy.ps1 -TenantCode t001
```

3. 执行绑定并校验

```bash
powershell -File scripts/tenant-bind.ps1 -TenantCode t001 -AdminKey <ADMIN_KEY>
powershell -File scripts/tenant-health.ps1 -TenantCodeA t001 -TenantCodeB t002 -AdminKey <ADMIN_KEY>
```

4. 一键隔离 MOC 验证

```bash
powershell -File scripts/tenant-moc-isolation.ps1 -AdminKey <ADMIN_KEY>
```

---

## 升级与回滚（管理员）

升级网关版本：

```bash
powershell -File scripts/upgrade-openclaw.ps1 -TargetRef v2026.3.9
```

按备份回滚：

```bash
powershell -File scripts/rollback-openclaw.ps1 -BackupEnvFile .env.backup.<timestamp>
```

---

## 常见问题

- 登录不通：先看 `docker compose ps`，确认 `nginx`、`user-service` 为 healthy
- 建 Bot 失败：检查 `postgres` healthy 与 `.env` 中数据库密码
- 通道失败：检查 `openclaw-gateway` healthy 与 `OPENCLAW_GATEWAY_TOKEN`

完整文档请看：

- 详细教程：`TUTORIAL.md`
- 运维手册：`OPS.md`
