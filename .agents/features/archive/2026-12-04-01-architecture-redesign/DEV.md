# AstroPhoto 全项目架构重设计 — DEV

## 开发进度

| 需求 | 状态 | 下一步 |
| --- | --- | --- |
| R1 模块职责与分层 | 开发中 | 评审主 Agent 编排、逐文件职责、联调隔离和分批合入 |
| R2 数据目录生命周期 | 开发中 | 对齐前端开库、状态查询和缺失反馈的最小闭环 |
| R3 接口契约与业务所有权 | 开发中 | 对照现有路由和调用方列出契约 |
| R4 MCP 工具减重 | 开发中 | 按工具追踪规则、请求和回执的所有者 |
| R5 宿主与外部处理集成 | 开发中 | 拆解画布、队列、文件和处理适配的边界 |

## 实施方案

[初始架构](docs/architecture.md)包含模块关系、端到端流程和候选实施顺序。首轮用数据目录和素材导入验证边界，再展开其余模块。

## 技术决策与重要反馈

- 宿主启动和数据目录打开是两个独立操作。打开动作通过宿主公开接口触发，初始化、锁、恢复和关闭由存储用例负责。
- MCP 是独立进程。前端与 MCP 共用同一套后端业务 API；项目内已有类型化 HTTP 契约可作为起点，业务规则归属逐条核对。
- 本轮明确共用 API 并调整架构图与需求，涉及 `.agents/features/2026-12-04-01-architecture-redesign/docs/architecture.md`、`docs/requirements.md`、`PRD.md`、`DEV.md` 和 `TEST.md`。
- 首版文件记录在本 Feature 的 `PRD.md`、`DEV.md`、`TEST.md`、`docs/requirements.md` 和 `docs/architecture.md`。

- 架构模块图从 `docs/architecture.md` 移至 `docs/module-architecture.md`，原位置保留链接。
- 按已确认的五个一级模块重画调用关系，明确共用 API、持久化与宿主边界。涉及 `docs/module-architecture.md`、`PRD.md`、`DEV.md` 和 `TEST.md`。
- R1 架构模块图增加公共日志记录，标明统一关联规则和独立落盘。涉及 `docs/module-architecture.md`、`PRD.md`、`DEV.md` 和 `TEST.md`。
- R1 增加[公共日志写入设计](docs/logging-design.md)，记录进程内写入、关联编号、轮转和故障处理的候选方案。涉及 `docs/logging-design.md`、`docs/module-architecture.md`、`DEV.md` 和 `TEST.md`。
- R2 新建[数据目录模块设计](docs/storage-design.md)，包含章节骨架、五个样板和编写教程。涉及 `docs/storage-design.md`、`docs/architecture.md`、`DEV.md`。
- R2 确定由前端发起开库，无界面时 MCP 报告库未打开。同步 `PRD.md`、`docs/requirements.md`、`docs/storage-design.md`、`docs/module-architecture.md`、`DEV.md` 和 `TEST.md`。
- R2 确认已有库缺少 `assets.db` 时提示用户恢复，再由前端重试。同步 `docs/product/场景/AstroPhoto 数据目录 生命周期.md`、Feature 的 `docs/storage-design.md`、`docs/requirements.md`、`PRD.md`、`DEV.md` 和 `TEST.md`。
- 首轮范围聚焦单张 FITS 的开库、导入、搭图、处理、入库与导出。已有库缺关键资源时报告缺项并等待处理。涉及 `docs/product/场景/AstroPhoto 数据目录 生命周期.md`、本 Feature 的 `docs/storage-design.md`、`docs/requirements.md`、`TEST.md` 和 `DEV.md`。
- R1、R3 与 R4 完成技术选型和目标文件分层方案，明确统一契约及 MCP 工具职责。涉及 `docs/tech-stack.md`、`docs/architecture.md`、`DEV.md` 和 `TEST.md`。
- R3 确认外部结构化数据使用 Pydantic 运行时契约，内部保留类型注解并按用途选择数据表示。涉及 `PRD.md`, `docs/requirements.md`, `docs/tech-stack.md`, `DEV.md`, `TEST.md`。
- 首轮故事详细描述移至 `docs/first-acceptance-story.md`，`TEST.md` 保留验收状态和入口，`docs/requirements.md` 更新链接。
- R1、R3–R5 开始按源码梳理全项目文件职责，建立[文件组织与职责规划](docs/repository-structure-plan.md)，记录已核对位置和待确认的接口目录规则。涉及 `docs/repository-structure-plan.md` 和 `DEV.md`。
- R1、R3 补充后端路由和契约布局的官方实践、迁移成本及治理方式，记录当前覆盖和候选规则。目录选择待确认。涉及 `docs/repository-structure-plan.md` 和 `DEV.md`。
- R1、R3 已确认业务接口随能力、公共治理集中，记录开库职责示例和后续文件验证。涉及 `docs/repository-structure-plan.md`、`PRD.md`、`docs/requirements.md`、`docs/storage-design.md`、`DEV.md` 和 `TEST.md`。
- R1、R5 确认允许按新节点重连既有画布。用六步验收故事补全目录、旧文件去向和迁移批次，架构与技术栈统一链接到文件规划。涉及 `docs/repository-structure-plan.md`、`docs/architecture.md`、`docs/tech-stack.md`、`docs/requirements.md`、`docs/first-acceptance-story.md`、`PRD.md`、`DEV.md` 和 `TEST.md`。
- R1–R5 全量细化为按模块分窗的迁移任务书，记录文件、函数、依赖、状态与限制，明确联调端口和跨窗合入。新增 `docs/migration-00-coordination.md`、`docs/migration-01-host-api.md`、`docs/migration-02-storage-database.md`、`docs/migration-03-library-equipment.md`、`docs/migration-04-workflow-nodes.md`、`docs/migration-05-siril.md`、`docs/migration-06-frontend.md` 和 `docs/migration-07-mcp.md`。同步 `docs/repository-structure-plan.md`、`docs/requirements.md`、`PRD.md`、`DEV.md` 和 `TEST.md`。
- R1–R5 按用户决定改为由主 Agent 调用子 Agent 迁移。总控与七份模块任务书合并至 `docs/migration-00-coordination.md`，原模块正文和证据并入模块章节。同步 `docs/repository-structure-plan.md`、`docs/requirements.md`、`PRD.md`、`DEV.md` 和 `TEST.md`。

- R1–R5 本轮由主 Agent 协调子 Agent 完成全仓迁移与跨端对接：
  - `astrophoto/bootstrap.py`、`astrophoto/bundles.py`、`astrophoto/api/status.py` 分别迁入 `astrophoto/host/`、`astrophoto/host/`、`astrophoto/system/`；存储 HTTP 路由、输入输出模型与生命周期归 `astrophoto/storage/`，由面板调用开库 API。
  - 素材、设备、项目的路由、模型、名称解析、任务状态和受管文件操作归各自能力；`astrophoto/api/scientific.py` 拆至 `astrophoto/assets/library/fits_routes.py` 和 `astrophoto/workflow/preview/`。
  - 画布、队列状态、定向取消、产物查询与正式结果租约归 `astrophoto/workflow/`；`nodes/collect_result.py` 与 `extension/siril/nodes/autostretch.py` 接入用户确认的正式结果端口。
  - Siril 66 个节点迁入 `extension/siril/nodes/`，软件配置、CLI、路由和预览职责拆分；MCP 的旧 `api/`、`client.py`、`target.py` 与 `tools/catalog_client.py` 分别迁入 `clients/` 和 `runtime/`；前端业务客户端迁至各 `frontend/src/features/`。
  - 同步 `scripts/` 发布与 API 清单、`tests/`、`mcp/tests/`、`frontend/tests/`、`locales/`、`js/` 和受影响长期文档；旧路径删除，无兼容层。
- 真实宿主和 MCP 的自动化验证结果与范围见 `TEST.md`。真实界面和完整手动/MCP 画布故事仍待用户预览和验收。

- R5 将 `nodes/scientific.py` 和 `nodes/collect_result.py` 的通用节点统一归入 `AstroPhoto/Common Nodes`；同步 `locales/{zh,en}/main.json`、`docs/domains/node-list.md`、`tests/nodes/test_registration.py` 与前端构建产物 `js/`。

- R6 已实现：`extension/siril/frontend/SirilNodes.tsx` 在节点尚未加入画布时不提前读取连线，确保背景提取预览正常挂载；`frontend/tests/components/ScientificNodes.test.ts` 增加真实宿主创建时序的回归，`js/` 更新构建产物。

- R7 已实现：`extension/siril/frontend/CommonNodePreview.tsx` 和 `frontend/src/host/fitsSource.tsx` 接入节点预览，复用 Siril 显示拉伸；`nodes/collect_result.py` 输出素材身份给前端，源文件和节点输出不变。同步 `frontend/tests/components/CommonNodePreview.test.ts`、`SourceSync.test.ts`、`tests/integration/test_siril_api.py` 与 `js/`。

- R7 修复预览上游执行失效、切换旧图、Siril 错误提示、Blob 释放、大图单图模式及子图结果定位。变更 `extension/siril/frontend/CommonNodePreview.tsx`、`Inspector.tsx`、`frontend/src/host/runFileNode.ts`、`frontend/tests/host.ts`、`frontend/tests/components/CommonNodePreview.test.ts` 和 `js/`。独立审查的相邻子图复制按钮 P2 见 `REVIEW.md`，未在本轮修复。

- 收尾：将公用节点中依赖 Siril 的预览移动到 `extension/siril/frontend/CommonNodePreview.tsx`，由处理插件注册；同步 `frontend/tests/components/CommonNodePreview.test.ts`、`frontend/tests/components/RunFileNode.test.ts` 和 `js/`。
