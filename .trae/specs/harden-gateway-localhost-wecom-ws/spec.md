# 网关本机化与企微 WS 凭据流程 Spec

## Why
当前个人助手注册流程会暴露 OpenClaw Gateway 访问面，和 Web 安全访问要求冲突。  
需要改为仅允许本机访问 Gateway，并将企业微信接入改成仅依赖长连接模式的 BotID/Secret 凭据流程。

## What Changes
- 将 Gateway 对外访问策略收紧为仅 `127.0.0.1` 可访问，不再暴露公网/局域网可直连入口
- 重构企业微信登录后流程：不再引导用户进入 Gateway 页面操作
- 新增“企业微信长连接凭据录入”界面，用于录入 BotID 与 Secret
- 新增凭据校验与绑定流程，仅产出代理 WS 长连接所需信息
- 引导文档改为“企微登录 -> 获取 BotID/Secret -> 绑定 -> 验证 WS”
- **BREAKING**：移除或下线依赖 Gateway 公网访问的旧引导路径

## Impact
- Affected specs: 安全访问边界、企业微信登录接入、Bot 凭据绑定流程、WS 连接配置流程
- Affected code: `docker-compose.yml`、`docker/user-service/app.py`、`docker/nginx/default.conf`、引导页路由与前端脚本、相关文档

## ADDED Requirements
### Requirement: Gateway 仅本机访问
系统 SHALL 将 Gateway 的 Web/UI 访问范围限制为本机回环地址，不提供外部可达入口。

#### Scenario: 本机访问成功
- **WHEN** 用户在服务器本机访问 Gateway 健康检查或控制入口
- **THEN** 请求可达并返回正常结果

#### Scenario: 外部访问被拒绝
- **WHEN** 用户通过公网或局域网地址访问 Gateway
- **THEN** 请求被拒绝或不可达

### Requirement: 企微长连接凭据录入界面
系统 SHALL 提供一个凭据录入界面，指导用户按企业微信“使用长连接”模式填写 BotID 与 Secret。

#### Scenario: 凭据录入成功
- **WHEN** 用户在界面填写 BotID 与 Secret 并提交
- **THEN** 系统保存凭据并返回可用于代理 WS 的绑定结果

#### Scenario: 凭据缺失或格式非法
- **WHEN** 用户提交空值或明显非法的 BotID/Secret
- **THEN** 系统拒绝保存并返回明确错误提示

### Requirement: 登录后不暴露 Gateway 页面
系统 SHALL 在企业微信登录成功后停留在业务引导页，不跳转、不暴露 Gateway 控制页面 URL。

#### Scenario: 登录后停留业务流
- **WHEN** 用户完成企业微信登录回调
- **THEN** 页面继续在凭据绑定/验证流程，不出现 Gateway 访问入口

## MODIFIED Requirements
### Requirement: 用户上线引导流程
现有引导流程 SHALL 从“登录后创建 Bot 并验证通道”修改为“登录后录入 BotID/Secret 并验证 WS 长连接绑定”，且不依赖 Gateway Web 可见性。

## REMOVED Requirements
### Requirement: Gateway 对外可访问引导
**Reason**: 不满足最小暴露面与 Web 安全设计要求。  
**Migration**: 将外部用户操作统一迁移到 user-service 引导页，Gateway 保持本机内部组件角色。
