# 阶段1 容器编排骨架 Spec

## Why
阶段4（网关 WS 优先接入）已先行落地，现在需要回到阶段1补齐完整容器编排骨架。  
先完成四服务编排与卷隔离，才能承接后续企业微信接入、自助服务与验证交付。

## What Changes
- 补齐 `docker-compose.yml` 四服务骨架：`openclaw-gateway`、`user-service`、`postgres`、`nginx`
- 落地持久化卷与目录约定：`workspaces/`、`templates/`、`postgres-data/`
- 统一 `.env` 注入，避免凭据写死在仓库文件
- 保持阶段4已实现能力：WS 长连接优先可用，Nginx 页面与高级策略控制后置

## Impact
- Affected specs: 容器编排能力、部署运行能力、网关接入能力、配置管理能力
- Affected code: docker-compose 配置、网关与用户服务镜像构建文件、Nginx 配置、环境变量模板、运行文档

## ADDED Requirements
### Requirement: 四服务容器编排骨架
系统 SHALL 提供可在本地运行的四服务 Docker Compose 基础编排。

#### Scenario: 成功拉起四服务
- **WHEN** 用户执行容器启动命令
- **THEN** 四服务均可按依赖顺序启动并进入可用状态

### Requirement: WS 长连接优先接入
系统 SHALL 保持已落地的 WS 长连接能力，并确保与阶段1骨架兼容。

#### Scenario: WS 可连接
- **WHEN** 客户端连接网关 WS 地址
- **THEN** 连接握手成功并保持可用状态

### Requirement: 阶段性范围约束
系统 SHALL 在阶段1交付容器骨架与 WS 可用能力，不实现 Nginx 页面与网关高级策略控制。

#### Scenario: 功能边界明确
- **WHEN** 用户查看阶段1交付内容
- **THEN** 仅包含网关基础、环境配置与连接验证结果

## MODIFIED Requirements
### Requirement: 执行顺序回顾
当前执行策略为“阶段4已优先实施，随后补齐阶段1骨架，再推进阶段2/3/5”。

## REMOVED Requirements
### Requirement: 阶段1内完成 Nginx 页面与策略控制
**Reason**: 为保证阶段1快速落地最小可用链路，降低耦合与实施风险。  
**Migration**: 将相关能力延后到阶段2/后续迭代，在阶段1完成后基于已验证网关继续实施。
