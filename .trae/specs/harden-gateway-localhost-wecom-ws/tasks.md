# Tasks
- [x] Task 1: 收紧 Gateway 访问面为本机回环
  - [x] SubTask 1.1: 调整 compose 与网关绑定地址，仅允许 127.0.0.1 访问
  - [x] SubTask 1.2: 调整 nginx/路由，移除对 Gateway 外部可见代理入口
  - [x] SubTask 1.3: 验证本机可达、外部不可达

- [x] Task 2: 重构企微登录后的业务路径
  - [x] SubTask 2.1: 登录回调后落到业务引导页，不暴露 Gateway URL
  - [x] SubTask 2.2: 移除旧“创建个人助手依赖 Gateway 页面”的入口与文案
  - [x] SubTask 2.3: 保留 token 会话并衔接后续凭据绑定

- [x] Task 3: 新增 BotID/Secret 长连接凭据录入能力
  - [x] SubTask 3.1: 新增凭据录入界面（参考你提供的企业微信截图字段）
  - [x] SubTask 3.2: 新增 BotID/Secret 服务端保存与校验接口
  - [x] SubTask 3.3: 新增绑定结果展示与失败提示

- [x] Task 4: 增加仅 WS 代理模式的连通性验证
  - [x] SubTask 4.1: 新增长连接模式校验接口与状态返回
  - [x] SubTask 4.2: 在引导页展示绑定状态与下一步操作

- [x] Task 5: 更新文档与上线操作说明
  - [x] SubTask 5.1: 更新 QUICKSTART 的安全边界与新流程步骤
  - [x] SubTask 5.2: 更新 README 的架构说明（Gateway 内部化）
  - [x] SubTask 5.3: 增加迁移说明（旧流程下线提示）

- [x] Task 6: 完成回归验证与交付确认
  - [x] SubTask 6.1: 验证登录、凭据录入、绑定、WS 校验全链路
  - [x] SubTask 6.2: 验证 Gateway 外部不可访问
  - [x] SubTask 6.3: 记录验证结果并关闭清单项

# Task Dependencies
- Task 2 depends on Task 1
- Task 3 depends on Task 2
- Task 4 depends on Task 3
- Task 5 depends on Task 1, Task 2, Task 3, Task 4
- Task 6 depends on Task 1, Task 2, Task 3, Task 4, Task 5
