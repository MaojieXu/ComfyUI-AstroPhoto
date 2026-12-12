# MCP

本文负责 MCP 服务、连接及宿主部署边界；业务工具及结果见[MCP 契约](../api/mcp/contracts.md)，领域规则见[领域文档](../README.md)。客户端兼容、Manager 安装与真实宿主界面验收仍开放，见下方验证边界。

## 部署与生命周期

MCP 是 Extension 的内置组件：源码随单包交付，共用宿主 Python 和 Extension 版本，FastMCP、HTTPX、Uvicorn 等运行依赖与其他 Extension 依赖一起声明安装。没有独立 MCP 包、独立 CLI 或由客户端启动的 MCP 进程，Agent 客户端只配置本机 HTTP 地址。打包与版本见[Extension 发行](../development.md)。

Extension `on_load` 在宿主进程内启动 HTTP 监听，默认地址为 `http://127.0.0.1:8765/mcp`；设置 `ASTROPHOTO_MCP_PORT` 可让同机并行宿主各自监听不同端口。监听器独占所选端口，重复启动复用现有监听，因此同一端口一次只有一个宿主实例提供 MCP。服务绑定启动它的宿主，不提供跨实例发现或切换。宿主应用清理时关闭监听器，之后不再接受请求。

启动失败只记录状态，不阻止其他 Extension 功能加载；错误码区分 `HOST_NOT_LOCAL`（宿主不是受支持的本机直连配置）、`DEPENDENCY_MISSING`、`CODE_MISSING`、`PORT_IN_USE`、`START_FAILED` 和 `SERVER_STOPPED`。`GET /astrophoto/v1/mcp` 报告状态，`POST /astrophoto/v1/mcp/retry` 重试。侧栏“连接 AI”提供客户端配置复制和已登记名称；故障通过宿主通知提供详情与重试。真实宿主界面仍待用户验收，客户端配置兼容性仍待实测。

监听只接受直接本机请求：对端地址与 `Host` 主机名必须是回环地址，`Host` 带用户信息或路径即拒绝；跨源 `Origin`、`Forwarded`、`X-Forwarded-*` 以及非 `same-origin` 的 `Sec-Fetch-Site` 被拒绝（同源 `Origin` 接受）。实现见 [security.py](../../src/astrophoto/api/security.py)。

Extension 更新或卸载不要求运行时立即停止和清理 MCP：更新或卸载后重启宿主生效。MCP 服务状态与素材库就绪状态分别展示，不互相代替。

数据目录由用户打开 AstroPhoto 面板时初始化，MCP 不负责启动数据目录。服务可连接与数据目录就绪是两个状态。

## 工具面

本机直连部署的工具数量见[接口参考](../api/README.md#数量口径)。初始工具列表只提供 `usage_guide`、`list_tool_categories`、`list_category_tools` 和 `call_tool` 四个入口。设备与设备组合统一在 `equipment` 分类发现。分类页由 `docs/api/inventory.json` 生成；工具名、输入 Schema 和可用性以运行时 `list_category_tools` 与[工具契约](../api/mcp/contracts.md)为准。渐进式发现只是调用方式，分类不是权限边界；产品 Skill 由 `SkillsDirectoryProvider` 从随包的 `astrophoto-management` 目录提供。

诊断搜索与详情 MCP 工具已移除，错误详情提供当前宿主会话日志。

服务分四层：`tools/` 只声明工具，`operations/` 组合协议与 API 调用，`api/` 适配宿主和扩展的公开 HTTP 接口并校验回执，`protocol/` 持有分页、会话、目标绑定、确认、命名和错误码，唯一装配点是 `server.py`。MCP 与业务核心同在 `src/astrophoto/` 包内，除下述例外仍经扩展的公开 HTTP API 取得能力，不读业务数据库或宿主内部实现；依赖方向见[职责](../architecture.md)。自动门禁为 `tests/packaging/test_library_architecture.py`（MCP 直接使用 SQLite/SQLAlchemy）和 `tests/packaging/test_mcp_service_boundary.py`（业务实现导入、已迁移工具的旧 HTTP 客户端、MCP 自有租约与线程、工具登记与迁移计划一致性）。

## 同实例只读服务例外

本机直连的 `equipment_get` 在目标为启动 MCP 的同一实例时，经宿主注入的共享入口 `HostServices` 调用 `EquipmentService.resolve_name`，不经 HTTP；设备与组合的列表、创建、删除影响和删除同样经 `HostServices.equipment`。注入点在 `host/services/`，由 `host/extension.py` 在组装 `McpRuntime` 时传入，服务对象由宿主运行时持有。约束：查询按 `storage.workspaces.instance_id` 绑定，实例不匹配返回 `TARGET_INSTANCE_MISMATCH`，不回退 HTTP、不转查其他实例；查询在工作线程内持有当前存储租约，关库和重置会等待读取结束；设备名与 HTTP 路径共用 `NameLookup` 校验与 `equipment/http_errors.py` 的 `validation_error`，输出经同一 `DeviceDetail` 契约归一。读路径不写修订、绑定关系或变更事件；创建与删除只经领域服务自己的事务提交。返回值与 HTTP `/equipment/resolve` 经同一 `device_view` 投影，`tests/integration/test_equipment_api.py`、`tests/integration/test_direct_services.py` 与 `tests/mcp/domains/equipment/test_equipment.py` 覆盖等价性、租约和零 HTTP 调用。

**迁移中的适用范围（仅限 `2026-12-12_后端架构精简与MCP深度整合`，见 R8）**：该 Feature 按 Step 把业务工具从“经公开 HTTP 二次调度”改为“调用宿主注入的公开业务服务”。已迁移工具使用 `HostServices`，保留实例校验、就绪检查、租约、确认与错误语义；未迁移工具仍走公开 HTTP。已迁移集合由 `tests/packaging/test_mcp_service_boundary.py` 的迁移计划表逐步扩大，最终为 59 个业务工具；当前为 `equipment`、`library`、`projects`、`canvas` 和 `node` 五域的 47 个工具。设备域 10 个：`equipment_get`、`equipment_list`、`equipment_create`、`equipment_deletion_impact`、`equipment_delete`，以及 5 个组合工具（列表、详情、创建、删除影响、删除）。素材域 16 个：`library_list`、`library_get`、`library_update`、`library_deletion_impact`、`library_remove`、`library_remove_subframe`、`library_list_subframes`、`library_inspect_folder`、`library_find_calibration`、`library_find_import_calibration`、`library_bind_calibration`、`library_unbind_calibration`、`library_batch_calibration`、`library_import`、`library_add_subframes`、`library_import_status`。素材域经 `HostServices.library` 调用 `catalog.service.list_resources`（列表与校准候选）、`library.resolution.resolve`、`library.named`（更新、子帧、删除影响、删除）、`catalog.service.inspect_folder`、`catalog.service.import_calibration_candidates`、`catalog.service.named_binding` 与 `catalog.service.batch_bindings`；列表类固定走 `catalog` 的资源投影而不是文件记录列表，两个校准候选查询分别对应已绑定候选与导入前置候选。导入、追加与任务回查经 `HostServices.imports` 调用 `storage.imports` 的 `import_catalog`、`append_named_subframes` 与 `catalog_status`；返回的 `task` 是携带存储实例与完整操作号的凭据，查询时先核对来源再读取任务。项目域 10 个工具（列表、读取、创建、更新、删除、批量建目录、添加引用、节点改名或移动、节点删除、删除影响）经 `HostServices.projects` 调用 `assets.projects.service` 的 `read_projects`、`read_project`、`save_project`、`add_folders`、`add_references`、`save_node` 与 `remove`，沿用后端事务、乐观并发、影响令牌与逻辑树规则；项目创建同样先绑定实例再写入，删除缺少确认句柄时返回 `CONFIRMATION_REQUIRED`。管理类 HTTP 客户端已退出。

9 个画布工具和 2 个节点观测工具经 `HostServices.canvas` 访问本运行实例，复用公开 HTTP 和 WebSocket 的页面、命令票据及输入引用。监听器实例与服务不匹配时拒绝装配。服务逐次复核运行实例、可信部署和注册状态。只读画布无需开库，比较素材需要可用的输入。其余 12 个工作流工具继续经 HTTP 调用。已迁移工具在没有注入服务时返回 `HOST_NOT_BOUND`，不回退 HTTP；该例外不适用于其他 Feature，也不允许访问宿主私有实现或业务数据库。

## 连接与会话

支持 Streamable HTTP 的客户端连接上述地址；各客户端的具体配置语法需按实际版本验证。服务说明要求 Agent 首次业务调用前调用 `usage_guide` 获取模块清单、发现路径和操作规则；不调用不影响普通业务调用。模块清单只列当前实际注册的类别，与 `list_tool_categories` 同源。服务不提供身份登记，只记录可可靠识别的协议会话及其活跃操作，不按地址猜测归属。

成功改变画布的 `canvas_apply` 会记录当前页面目标的最近变更；记录只供当前页面和画布目标使用，页面刷新或切换目标后不复用；同一页面会话只保留最近目标，画布页面 WebSocket 断开时清除该页面记录。侧栏不展示画布变更归属。连接 AI 面板按界面语言生成包含所选客户端参考配置和重启指引的提示词，并要求 Agent 先调用 `usage_guide`。

当前实现对 2026-07-28 及更新的协议请求不关联会话；续页和删除确认使用随机能力句柄，并绑定目标、操作对象及有效期；持有句柄即可使用，不能据此识别或归属连接。实际客户端的会话协议和断开行为须分别验证。

## 诊断与验证边界

内置服务由宿主注入事件回调。工具回执的状态与逐项状态用于记录结果。当前会话 JSONL 通过错误详情查看和下载。

若 MCP 不可用，检查 Extension、宿主直连配置、依赖及固定端口，再使用现有重试接口。面板的面向用户故障指引尚未验收。

构件清单、从解压构件导入及部分回环 HTTP 会话行为已通过自动化测试；它们不能替代真实 ComfyUI 宿主、Manager 安装或用户预览。Codex、Pi、DeepSeek Harness、OpenCode 和腾讯 WorkBuddy 的各自 HTTP 配置、连接、断开和角色兼容尚需逐项实测。

服务端实现以 `src/astrophoto/host/mcp_runtime.py`、`src/astrophoto/mcp/server.py` 和 `runtime/connections.py` 为准。

## 产品 Skills

管理 Skill `astrophoto-management` 随包交付，描述查询、导入与回查、校准绑定、设备与组合管理、项目组织；FastMCP 从包内 `skills/` 目录加载并提供 `skill://astrophoto-management/SKILL.md`，支持 Skills 扩展的客户端可通过 `skills/list` 发现。仓库 `.agents/skills/` 与用户目录不参加扫描；包内 Skill 内容无效时启动失败。

候选目录（均加 `astrophoto-` 前缀，共 32 项）：系统与设备 3、资产管理 6、工作流管理 5、天文图像处理 12、知识与记忆 3、自动调参 3。优先 `import-session`、`match-calibration`、`plan-workflow`、`compose-workflow`，随后 `register-stack`、`optimize-node`、`knowledge-guide`、`personalize-processing`。只在相应工具与能力就绪后才发布可执行 Skill；仅能从磁盘读取 Skill 的客户端安装方式尚未交付。

## 状态与未完成项

| 项 | 状态 | 承接 |
| --- | --- | --- |
| Codex、Pi、DeepSeek Harness、OpenCode、腾讯 WorkBuddy 的配置与连接兼容 | 未验收 | 自动化只覆盖构件清单、解压导入与部分回环 HTTP 会话 |
| Manager 安装、升级、卸载与真实宿主界面 | 未验收 | 连接 AI 配置复制与故障通知重试已实现 |
| 面板故障指引、无身份/多 Agent/断线后的状态展示细节 | 部分实现，细节待确认 | 场景要求见[文档导航](../README.md#跨模块待核对项) |
| 各类 Skill 客户端激活与安装方式 | 管理 Skill 已随包交付；仅磁盘读取的客户端方式未实现 | [产品 Skills 候选与分发](../README.md) |

## 代码与测试入口

| 范围 | 入口 |
| --- | --- |
| 业务模块 | `src/astrophoto/mcp/{server.py,protocol/,api/,operations/,tools/,runtime/}` |
| 运行时装配 | `src/astrophoto/host/mcp_runtime.py`、`src/astrophoto/api/security.py` |
| 测试 | `tests/mcp/`、`tests/packaging/test_library_architecture.py`、`tests/packaging/test_contents.py` |
| 相关 Skill | [mcp-develop](../../.agents/skills/mcp-develop/SKILL.md) |

MCP 测试与其他扩展测试共用根 pytest 配置和同一个开发环境，从仓库根执行 `uv run pytest tests/mcp` 运行回归；真实宿主与具体 Agent 客户端仍需单独验证，见[开发指南](../development.md)。
