# AstroPhoto 文档导航

本目录服务开发 Agent：从任务进入模块规则、代码入口和验证方法。工程规则与常用命令以 [AGENTS.md](../AGENTS.md) 为准；需求、决策、过程与验收证据在 [.agents/features](../.agents/features/) 的 Feature 记录中，历史材料不自动成为现行设计。

## 按任务进入

| 任务 | 首先阅读 | 主要落点与验证 |
| --- | --- | --- |
| 修改素材、导入、项目或校准 | [素材模块](modules/assets.md) | `src/astrophoto/assets/`；`tests/integration/test_photography_library.py`、`test_direct_import.py` |
| 修改设备、设备组合或拍摄预设 | [设备模块](modules/equipment.md) | `src/astrophoto/equipment/`；`tests/integration/test_equipment_api.py` |
| 修改数据根、工作区或任务 | [存储模块](modules/storage.md) | `src/astrophoto/storage/`；`tests/backend/test_storage_init.py`、`tests/integration/test_storage_api.py` |
| 新增或修改节点、路径端口、预览倍率 | [工作流模块](modules/workflow.md)、[节点清单](modules/nodes.md) | `src/astrophoto/nodes/`、`src/astrophoto_software/siril/nodes/`、`src/astrophoto/workflow/`、`src/frontend/src/node_components/`；`tests/nodes/`、`src/frontend/tests/components/` |
| 修改 Siril 处理、预览或结果收录 | [Siril 模块](modules/siril.md) | `src/astrophoto_software/siril/`；`tests/backend/test_siril*.py`、`tests/integration/test_siril_api.py` |
| 修改前端界面、宿主适配或交互 | [前端模块](modules/frontend.md)、[宿主视觉基线](modules/frontend-design.md)、[组件选型](modules/frontend-components.md) | `src/frontend/src/`；方案先确认，按 [comfy-frontend](../.agents/skills/comfy-frontend/SKILL.md) 复核 |
| 修改错误码、日志、诊断或版本提示 | [诊断模块](modules/diagnostics.md) | `src/astrophoto/core/error_catalog.py`、`src/astrophoto/system/`；`tests/backend/test_runlog.py`、`tests/integration/test_diagnostics.py` |
| 修改 MCP 工具、部署或 Skills | [MCP 模块](modules/mcp.md)、[MCP 契约](api/mcp/contracts.md) | `src/astrophoto/mcp/`；`tests/mcp/`、`tests/packaging/test_library_architecture.py` |
| 新增或修改 HTTP 业务接口 | [接口参考](api/README.md)、[HTTP 契约](api/http/contracts.md) | `src/astrophoto/api/`、各领域 `routes.py`；`tests/integration/`、`tests/packaging/test_api_inventory.py` |
| 新增或修改功能、评估规则与验收 | [开发指南](development.md#新增或修改功能) | 选择入口、跨边界检查与门禁 |
| 准备发行、安装或验证环境 | [开发指南](development.md) | `scripts/release.py`、`tests/packaging/` |
| 了解系统组成、依赖方向或数据流 | [架构总览](architecture.md) | `src/astrophoto/`、`src/astrophoto_software/`、`src/astrophoto/mcp/` |

## 知识所有者

| 范围 | 文档 | 更新条件 |
| --- | --- | --- |
| 组成、模块职责、依赖方向、生命周期与数据流 | [architecture.md](architecture.md) | 模块边界、数据流或生命周期变化 |
| 环境、命令、测试分层、发行与新增功能流程 | [development.md](development.md) | 工程入口、门禁或发布边界变化 |
| 业务规则与不变量 | `modules/` 下对应模块 | 领域行为或异常边界变化 |
| 跨边界输入、结果、错误与副作用 | `docs/api/` | 接口或 Schema 变化 |
| 错误码、日志、诊断与版本 | [诊断模块](modules/diagnostics.md) | 错误契约或导出边界变化 |
| 前端宿主边界、状态归属与交互契约 | [前端模块](modules/frontend.md) | 宿主能力或交互规范变化 |
| 字体、字号、间距、控件尺寸、圆角与颜色取值 | [宿主视觉基线](modules/frontend-design.md) | 宿主版本、调色板或基线取值变化 |
| 组件选型、适配例外与禁止项 | [前端组件选型](modules/frontend-components.md) | 已安装设计系统能力或项目适配变化 |
| MCP 部署、工具面与连接 | [MCP 模块](modules/mcp.md) | 进程、注册或连接边界变化 |

同一规则只在一处维护，其他页面链接到该小节；无效输入、状态变化、副作用和清理等跨边界规则由对应模块与接口契约共同覆盖，各自只写本层责任。源码描述实际实现，测试描述覆盖范围，二者都不自动覆盖已确认设计；差异记录在承接 Feature 中。

## 状态约定

| 状态 | 含义 |
| --- | --- |
| 已实现 | 已沿生产入口核对到该行为。 |
| 部分实现 | 模块已有部分能力，其余行为按各自状态标记。 |
| 已确认未实现 | 用户已确认目标，当前版本未交付。 |
| 规划 | 已列入产品目标，依赖或交付未完成。 |
| 候选 | 方向未确认，等待用户选择。 |
| 未验收 | 实现存在，但真实宿主、真实外部软件或用户界面验收未执行。 |

模块页只在状态表列出未实现、候选和未验收项，并给出承接 Feature；详细需求、取舍和证据在 Feature 中。跨模块差异另见[待核对事项](#跨模块待核对项)。

## Feature 与证据

- Feature 按状态保存在 `.agents/features/{active|abandoned|completed|paused}/{工作性质}/{日期_名称}/log.md`，记录需求、决策与验证。工作性质为 `feature`、`bugfix`、`refactor` 或 `research`。生命周期按 [feature-lifespan](../.agents/skills/feature-lifespan/SKILL.md) 管理。
- 下表只列产品级主题入口，用于串联跨领域场景；完整清单以目录为准。表中的业务进度与目录中的活动、暂缓或归档状态分别记录。主题 Feature 可包含多个候选场景，验收仍按场景拆分。

| 主题 | 状态 | 入口 |
| --- | --- | --- |
| 预览倍率与快速预览 | Core 导入文件阶段已归档；跨节点预览链待后续承接 | [log](../.agents/features/completed/feature/2026-12-06_预览倍率与快速预览/log.md) |
| Siril 候选能力 | 候选、待决定 | [log](../.agents/features/completed/research/2026-12-06_Siril候选能力/log.md) |
| 节点双语与命令面 | 候选、待决定 | [log](../.agents/features/completed/feature/2026-12-06_节点双语与命令面/log.md) |
| 节点接口单轨迁移 | 已确认目标、未实施 | [log](../.agents/features/completed/refactor/2026-12-06_节点接口单轨迁移/log.md) |
| 契约治理索引 | 索引；仍有偏差 | [log](../.agents/features/completed/research/2026-12-09_前后端总体验收/sources/2026-12-06_契约治理索引/log.md) |
| 拍摄组合与设备预设 | 已确认目标、未实现 | [log](../.agents/features/completed/research/2026-12-09_前后端总体验收/sources/2026-12-06_拍摄组合与设备预设/log.md) |
| 素材导入与设备表单 | 已确认未实现 | [log](../.agents/features/completed/research/2026-12-09_前后端总体验收/sources/2026-12-06_素材导入与设备表单/log.md) |
| 全业务错误通知与日志接入 | 已归档，部分验收待承接 | [log](../.agents/features/completed/feature/2026-12-09_全业务错误通知与日志接入/log.md) |
| 错误码与契约一致性 | 活动，由全业务错误通知与日志接入承接 | [log](../.agents/features/completed/refactor/2026-12-06_错误码与契约一致性/log.md) |
| 知识检索 | 候选、待决定 | [log](../.agents/features/completed/feature/2026-12-06_知识检索/log.md) |
| 用户记忆与个性化 | 方向已确认、未授权实施 | [log](../.agents/features/completed/feature/2026-12-06_用户记忆与个性化/log.md) |
| 工作流历史版本 | 候选、待决定 | [log](../.agents/features/completed/feature/2026-12-06_工作流历史版本/log.md) |
| V1 遗留收尾 | 1 项已确认未实现 + 4 项候选 | [log](../.agents/features/completed/refactor/2026-12-06_V1遗留收尾/log.md) |

## 接口

[接口参考](api/README.md)说明查询方式和按需生成命令；[HTTP 契约](api/http/contracts.md)、[MCP 契约](api/mcp/contracts.md)与两份示例页手写维护。路由、字段和工具 Schema 以生产代码、`api/inventory.json` 与运行时发现为准。完整参考页不检入仓库：

```sh
uv run python scripts/render_api_reference.py --output .artifact/api-reference
```

## 文档维护

- 结构或责任变化时更新本页；新增模块页先在「知识所有者」登记，再写页面。
- 模块页合计需求不超过 300 行时单页维护，超过后按可独立查阅的职责拆分。
- 只写仓库中真实存在的相对链接；页面或标题改名时同步所有入链，运行 `uv run pytest tests/packaging/test_document_navigation.py`。
- 生成产物写到 `build/api-reference/` 或 `.artifact/`，不检入 `docs/`。

## 产品范围与路线图

AstroPhoto 是面向 ComfyUI 的本地优先天文摄影工作台，服务于深空和行星摄影爱好者、专业用户，以及希望可视化组合 Siril、PixInsight 等专业软件操作的人。产品目标是在同一个工作台里配置处理软件、登记设备、导入 Light 与校准场，再手动或通过 Agent 搭建并运行工作流。

非目标：不保留 ComfyUI 画布、队列、撤销与执行引擎；不分发第三方软件本体或复刻其完整算法；MCP 只使用公开接口，不在 MCP 内部署业务数据库、Agent Runtime 或图像处理执行器；不需要额外安装 LangGraph、云端 LLM、向量服务器或 GPU Embedding 模型；行为采集、定位信息或修改全局 Agent 配置必须遵守实际授权范围。

路线图：P0 工程基础（脚手架兼容、业务 API、模块所有权、版本校验、发行构件检查）；P1 素材与软件基础（素材库、设备档案、校准关系、Siril 发现与验证、节点能力目录）；P2 自动化处理（Canvas Bridge、工作流与实验工具、Siril 核心节点、首批 Skill）；P3 知识与个性化（FTS5 知识检索、显式记忆、可选向量检索与偏好推断）；P4 生态扩展（PixInsight、更多专业节点、天文子领域 Skill）。先验证依赖工具再发布可执行 Skill，先获得可解释反馈再推断偏好，先验证适配器再扩展节点范围。

## 跨模块待核对项

| 差异 | 当前依据 | 待确认事项 |
| --- | --- | --- |
| 素材属性接口允许主帧与图像结果互转，界面只提供用途下拉 | [素材模块](modules/assets.md#状态与未完成项) · [素材导入与设备表单](../.agents/features/completed/research/2026-12-09_前后端总体验收/sources/2026-12-06_素材导入与设备表单/log.md) | 用户已确认入库后类型固定；接口改为拒绝互转需单独实施。 |
| 离线或浏览器不可用时经 MCP 直接提交已保存工作流 | 已放弃（2026-12-06 第二批决定 6） | 不需要独立于在线画布的提交入口；在线画布提交能力另行验收。 |
| 自动校准推荐、知识检索、用户记忆、通用参数实验、PixInsight | 对应主题 Feature 与模块状态表 | 目标行为与依赖未确认，不写成已实现。 |
| 任务级就绪预检与统一的中断后任务回查 | 现有状态、存储和 MCP 诊断入口 | 规划，尚未形成统一结果与阻断说明。 |
| 真实宿主、真实 Siril 界面、各 MCP 客户端与 Manager 装/卸 | 各模块「状态与未完成项」 | 未执行即标未验收，不以自动化测试或历史记录代替。 |
