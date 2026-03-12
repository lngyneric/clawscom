# Tasks
- [x] Task 1: 设计并落地模式B单Bot绑定数据结构
  - [x] SubTask 1.1: 定义单Bot绑定表结构与唯一约束（bot_id 全局唯一）
  - [x] SubTask 1.2: 规划并实现旧双Bot映射到单Bot结构的迁移策略
  - [x] SubTask 1.3: 提供数据字典输出并标注字段用途

- [x] Task 2: 实现企业微信ID验证控件与扫码兜底
  - [x] SubTask 2.1: 增加“获取本机企业微信ID”接口与状态返回
  - [x] SubTask 2.2: 增加“PC未登录时二维码登录验证”接口与回填流程
  - [x] SubTask 2.3: 将企业微信UID写入绑定前置校验链路

- [x] Task 3: 重构模式B管理端自动绑定
  - [x] SubTask 3.1: 管理端自动绑定改为单Bot输入与提交
  - [x] SubTask 3.2: 绑定前校验 UID 与 BotID 占用关系
  - [x] SubTask 3.3: 返回统一绑定结果（wecomUserId、botId、绑定状态、冲突原因）

- [x] Task 4: 完善模式B全局管理界面
  - [x] SubTask 4.1: 展示全局绑定列表与状态摘要
  - [x] SubTask 4.2: 展示企业微信UID验证状态与二维码登录入口
  - [x] SubTask 4.3: 优化界面文案、错误提示和操作反馈

- [x] Task 5: 更新模式A自检与互斥规则
  - [x] SubTask 5.1: 模式A回填后自检返回企业微信UID
  - [x] SubTask 5.2: 增加 BotID 在模式A/模式B的全局互斥校验

- [x] Task 6: 验证与交付
  - [x] SubTask 6.1: 验证本机UID获取与二维码登录兜底
  - [x] SubTask 6.2: 验证单Bot唯一绑定与冲突处理
  - [x] SubTask 6.3: 验证模式B管理页全局信息显示与绑定结果回显

# Task Dependencies
- Task 2 depends on Task 1
- Task 3 depends on Task 1, Task 2
- Task 4 depends on Task 2, Task 3
- Task 5 depends on Task 1, Task 3
- Task 6 depends on Task 1, Task 2, Task 3, Task 4, Task 5
