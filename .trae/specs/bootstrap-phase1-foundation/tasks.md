# Tasks
- [x] Task 1: 补齐阶段1四服务 compose 骨架
  - [x] SubTask 1.1: 增加 user-service、postgres、nginx 服务定义
  - [x] SubTask 1.2: 补齐服务依赖关系、端口映射与健康检查
  - [x] SubTask 1.3: 规划并接入 workspaces/templates/postgres-data 卷

- [x] Task 2: 固化 OpenClaw 版本与网关配置
  - [x] SubTask 2.1: 固定 OpenClaw 镜像构建来源与版本策略
  - [x] SubTask 2.2: 校准网关启动参数与 token 鉴权配置
  - [x] SubTask 2.3: 保持阶段4已实现 WS 优先接入能力

- [x] Task 3: 落地 user-service 与 nginx 最小骨架
  - [x] SubTask 3.1: 增加 Flask user-service 容器最小可运行入口
  - [x] SubTask 3.2: 增加 nginx 反向代理最小配置文件
  - [x] SubTask 3.3: 接入 .env 环境变量并移除明文敏感配置

- [x] Task 4: 更新阶段1文档与运维说明
  - [x] SubTask 4.1: 更新 README 的四服务启动与验证步骤
  - [x] SubTask 4.2: 写明 WS 连接参数和阶段边界
  - [x] SubTask 4.3: 写明后续阶段2/3/5承接关系

- [x] Task 5: 完成阶段1验证与结果记录
  - [x] SubTask 5.1: 校验 compose 配置有效性
  - [x] SubTask 5.2: 校验镜像构建、容器状态与基础路由可达
  - [x] SubTask 5.3: 校验 WS 连通性并记录结果

# Task Dependencies
- Task 2 depends on Task 1
- Task 3 depends on Task 1
- Task 4 depends on Task 1, Task 2, Task 3
- Task 5 depends on Task 1, Task 2, Task 3, Task 4
