# 企业微信ID验证与模式B单Bot绑定 Spec

## Why
当前模式B管理界面已具备映射与自检能力，但缺少“本机企业微信ID验证控件/扫码兜底登录”与“单Bot唯一绑定”强约束。  
需要补齐身份确认与绑定约束，降低误绑风险并满足“Bot ID 仅可绑定一次”的运营规则。

## What Changes
- 新增企业微信验证控件入口：优先获取本机已登录企业微信身份；未登录时提供二维码登录验证路径
- 新增企业微信UID主键校验流程：绑定前必须先确认 UID，再检查 BotID 绑定关系
- 将模式B绑定规则收敛为“单Bot唯一绑定”，移除多Bot映射依赖
- 更新模式B管理界面：展示全局绑定状态、UID验证状态、单Bot绑定结果
- **BREAKING**：模式B不再支持 `primary_bot_id/secondary_bot_id` 双Bot映射语义

## Impact
- Affected specs: 模式B管理端自动绑定、企业微信身份验证、绑定自检、Bot唯一性约束
- Affected code: `docker/user-service/app.py`、引导页管理端UI、数据库表结构（`bot_mappings` / 相关迁移）、文档与接口返回模型

## ADDED Requirements
### Requirement: 企业微信身份验证控件
系统 SHALL 在管理端提供企业微信身份验证控件，优先读取本机已登录企业微信身份，若不可用则提供二维码登录验证。

#### Scenario: 本机企业微信已登录
- **WHEN** 管理员触发“获取企业微信ID”
- **THEN** 系统返回可用于绑定的 `wecomUserId`，并标记验证状态为已通过

#### Scenario: 本机企业微信未登录
- **WHEN** 管理员触发“获取企业微信ID”且本机无登录态
- **THEN** 系统返回二维码登录入口并在登录后回填 `wecomUserId`

### Requirement: Bot ID 单次唯一绑定
系统 SHALL 强制 `Bot ID` 在系统内仅能绑定一次，且必须与目标企业微信UID一致。

#### Scenario: 绑定成功
- **WHEN** 管理员提交 `wecomUserId + botId + secret` 且 botId 未被占用
- **THEN** 系统完成绑定并返回绑定结果、自检状态与企业微信UID

#### Scenario: Bot ID 已被占用
- **WHEN** 管理员提交已绑定给其他UID的 botId
- **THEN** 系统拒绝绑定并返回冲突信息

### Requirement: 模式B管理端全局视图
系统 SHALL 提供模式B管理视图，展示全局绑定信息、UID验证状态、单Bot绑定结果。

#### Scenario: 全局信息可读
- **WHEN** 管理员打开模式B管理页并授权通过
- **THEN** 系统返回全局用户、Bot、绑定关系与异常状态摘要

## MODIFIED Requirements
### Requirement: 模式B绑定数据模型
现有模式B数据模型 SHALL 从双Bot映射（primary/secondary）调整为单Bot绑定模型，并在接口返回中明确唯一绑定状态。

## REMOVED Requirements
### Requirement: 模式B双Bot映射依赖
**Reason**: 与“Bot ID只绑定一次且不支持多Bot”的新规则冲突。  
**Migration**: 将已有模式B映射迁移为单Bot记录；无法自动判定的记录标记为待人工处理并在管理页提示。
