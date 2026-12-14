# 第一阶段详细开发计划 · 索引

> 综合审查后按[审查整改开发计划](plan-03-review-remediation.md)执行。Step 08 承接项目节点实际路径、单宿主直连简化与 Workflow 测试，Step 09 复核并清理旧传输。与早期计划冲突时以最新用户决策为准。

> [最新 D3](log.md) 已改选 C。单用户、单 Agent、单宿主。Step 01–07 的实例比对和跨实例拒绝用例仅作历史记录，后续交付取消 MCP 运行实例及存储实例身份验证。

本索引编排 Step 00–09 的串行交付。每步的详细内容在同目录 `step-NN.md`，测试全景见 [test-matrix.md](test-matrix.md)。范围与顺序依据 [第一阶段交付提纲](plan-01-delivery-steps.md)，需求见 [R1–R8](log.md#当前需求)。

初稿以 `ff95a297` 为基线。本轮对照 `main@49e3b5ba` 的源码和前一项 Feature 的实测记录修订。这里只制定计划，Step 00 尚未开始。产品范围已确认，实施前另等启动指令。

## 1. 阶段目标与判定方式

- 目标：设备、素材、导入、项目、画布、工作流六类业务能力各有一个公开业务服务实现；HTTP 与 MCP 都是它的调用方。MCP 保留协议适配（工具签名、分页句柄、确认句柄、结果投影、Agent 错误码），不再按 HTTP 方法和路径二次调度，不读写业务库。
- 验收采用同一组场景。Step 00 记录 `equipment_get`、`library_import`、`project_update_node` 当前路径、校验与事务位置。01、05、06 交付时分别对照，09 总复核。只为传参、复制 DTO 或再次分派而增加的一层必须消除。保留有真实所有权的确认、投影、租约与恢复逻辑。

| 调用方 | 共享部分 | 调用后 |
| --- | --- | --- |
| HTTP | 入口准入与解析 → 公开领域服务 | HTTP 响应与请求日志 |
| MCP 管理工具 | 协议校验与服务就绪 → 工作线程内租约 → 同一领域服务 | 受限投影、分页或确认句柄 |
| MCP 画布与工作流 | 会话与目标校验 → 共享 broker 或执行服务 | 页面回执或本机 ComfyUI 公开队列结果 |
- 不判定：MCP 目录的文件个数、后端目录的文件个数。首轮提案的 `252 → 179`、`69 → 20` 与按路由分发的 `bridge`/`invoke` 方案**不执行**，仅作研究材料保留（[log.md](log.md#首轮探查结论与复核) 第 6 条）。

## 2. 基线与核对方式

| 事实 | 数值 | 证据 |
| --- | --- | --- |
| 后端 Python 文件 | 252 | `git ls-files -- "src/astrophoto/*.py"` 统计匹配路径数 |
| MCP 业务工具 | 59（equipment 10、library 16、projects 10、canvas 9、node 2、workflow 12） | `src/astrophoto/mcp/tools/*.py` 注册函数；`docs/api/inventory.json` `mcp.local` 六类合计 |
| MCP 发现入口 | 4（`usage_guide`、`list_tool_categories`、`list_category_tools`、`call_tool`） | `mcp/discovery.py:21,67-94` |
| HTTP 路由 | 127（catalog 28、storage 21、library 17、siril 15、equipment 12、canvas 7、assets 6、workflow_preview 5、diagnostics 5、direct-import 5、workflow 3、mcp 2、status 1） | `docs/api/inventory.json` `http` 分组计数 |
| pytest 收集树 | 6 条 testpaths，170 个 `test_*.py`（backend 42、integration 23、mcp 30、nodes 4、packaging 8、siril 63） | `pyproject.toml` `[tool.pytest.ini_options]` |
| 既有进程内直连 | 1 处（`equipment_get`） | `host/mcp_runtime.py:92-109`、`host/extension.py:93` |

Step 00 第一件事是在实施环境重跑这些统计。任何偏差先解释，再修订工具归属，不按旧数字推进。

## 3. 贯穿全阶段的工程决定

D1–D3、D14、R7、R8 是用户已确认的约束。P-1 至 P-10 是满足约束的工程方案。新增符号均为提案，以同一步中的实际调用者、等价性测试和审查为准。若逐步稿与旧报告有冲突，按本节和逐步稿执行。

### P-1 共享入口的位置与形状

- 组合根只注入一次 `HostServices(runtime, base_url)`。Step 01 在 `src/astrophoto/host/services/__init__.py` 定义它，按步挂载业务能力。禁止同时新建 `host/services.py`，禁止重复创建同名服务、额外的 MCP 服务协议镜像或方法名路由表。
- HTTP 入口处理准入、请求和响应，直连入口处理绑定、线程及租约。两个入口都调用相同的领域服务。领域已提供的方法直接用。若路由包含独立业务规则，先提取到所属领域服务并让两个入口共用，避免在宿主复制一份。每个 Step 记录删除的重复 DTO、减少的跳转，以及仍需保留的协议差异。
- 只给依赖业务库的同步调用使用 `_invoke(work, *, response_model)`。工作线程内取得 `storage_request()`，确认存储就绪，调用 `work(storage)`，按 P-10 校验输出，最后退出租约。取消等候者不会停止线程，测试用事件控制工作线程结束，禁止主线程提前释放租约。画布与队列见 P-8。
- 公共异常分类从 `src/astrophoto/api/dispatch.py` 的 Timeout、OperationalError、OSError 分支抽到 `src/astrophoto/core/errors.py`，两入口复用。保留领域错误、原异常链、阶段、原因及操作编号，HTTP 状态和日志在 HTTP 层处理。取消信号独立传播，绝不吞掉。
- 目标由宿主注入的服务确定。检查本机可信策略与注册状态。工具参数不接受目标地址，禁止访问宿主私有实现。
- 不新增 MCP 侧抽象层：`mcp/protocol/services.py` 只放一个 `Protocol`（提案），描述被注入对象的方法签名，供类型检查与测试替身参照。

### P-2 注入链

`host/extension.py` → `McpRuntime` → `create_http_app` → `create_server` → 已迁移域的注册函数。注入对象由宿主运行时持有，取代 `equipment_lookup`。`services=None` 仅支持离线枚举和未迁移工具原通道，已迁移调用按 P-3 拒绝。`mcp/protocol/binding.py` 在 Step 01 建立，使用固定宿主地址与从存储取得的身份，不能依赖将删除的客户端。

### P-3 每个工具的切换规则

- 已迁移工具只走注入路径。未绑定时 Step 01 起返回协议错误 `HOST_NOT_BOUND`。Step 00 仅记录未来预期。未就绪、调用失败均不得回退或重发。
- 该工具原有的 HTTP 客户端函数、请求/响应模型与视图在其失去最后一个消费者时删除；同域未迁移工具仍可继续使用原通道。
- 用注入替身验证协议，用真实业务服务验证副作用。在迁移工具执行窗口阻断到 AstroPhoto 自身的请求，含状态探针和嵌套调用。保留同实例公开 HTTP 对照，独立运行，不在阻断窗口内构造基准。

### P-4 错误语义

- 业务服务抛 `StorageError`；`HostServices` 只补归一化，不改码。
- 域内错误码映射器留在 MCP（`mcp/api/equipment/client.py:14-28` 一类），因为它是 Agent 面向协议的适配；Step 09 复核是否仍有必要的逐域差异。
- 成功响应由 MCP 用现有视图函数投影（`device_view`、`page_view`、`asset_fields` 等）；后端 Pydantic 模型只提供字段来源，MCP 不重复声明同名字段约束。

### P-5 不启动存储

MCP 调用不触发开库、重置或数据根初始化。`docs/modules/mcp.md:17` 的现有约定保持。未就绪一律以 `INSTANCE_UNAVAILABLE`/`STORAGE_NOT_OPEN` 语义返回，并保留现有 `NEXT_ACTION` 指引文案。

### P-6 文档与 Skill 同步

每步更新受影响文档与 Skill，至少包括 `docs/modules/mcp.md`、`.agents/skills/mcp-develop/SKILL.md`、`docs/api/mcp/contracts.md`（工具说明变化时）与 `docs/architecture.md` 的职责表述。Step 00 统一改写规则条目：把「唯一例外是同实例 `equipment_get`」替换为 R8 的适用范围，并明确「已迁移 / 未迁移」清单。

### P-7 门禁

Step 00 建立完整的「工具名 → 负责步骤」清单，分别核对本地注册集合、六组 inventory 和迁移进度。迁移数按 00–09 累计为 **0、1、10、10、23、26、36、47、59、59**。未迁移集合为差集。每步覆盖四类静态检查及动态工具验证，详见 [Step 00](step-00.md)。

- 只允许 MCP 自身协议、依赖的公共值类型及明确批准的输入契约。不得访问宿主实现、业务库或租约。原 `task_origins.py` 仅在 00–04 有既存 SQLite 和线程例外，05 同步清零。
- 禁止仅凭字符串、日志缺失或同名函数推导零自调用。记录实际传输目标、调用次数和写入次数。公开 HTTP 对照、浏览器通信及 ComfyUI 原生队列请求分别计数。
- 保留 `tests/packaging/test_library_architecture.py`。对写模块改名或合并，先把事务规则绑定至实际函数及其调用者，并用负例验证。

### P-8 画布与工作流所有者的提升

- 【事实】`CanvasBroker`、`NodeTuning`、`WorkflowExecution` 在路由注册时就地构造（`workflow/canvas/routes.py:253-268`、`workflow/execution/routes.py:88-89`），runtime 上无引用，进程内调用方取不到。
- 处置：路由注册时挂到 `runtime.canvas`/`runtime.node_tuning`/`runtime.workflow_execution`，`HostServices.canvas`/`workflow` 从 runtime 取，不另存副本。注册只执行一次（`api/routes.py` 的 `existing_runtime` 提前返回），所以仍是单实例。
- 画布票据与队列异步调用留在宿主事件循环，沿用 native 入口的存储可选语义。文件解析、产物校验等已有工作线程调度继续保留。不得对所有调用统一套用业务开库检查。

### P-9 写入结果按实际阶段判定

已提交后，回执模型校验、Agent 投影或传输仍可能失败。现有反例见 `tests/integration/test_library_mcp.py:204–219`。Step 02 首次引入写操作时建立以下规则，04–06 复用，保留每个工具现有的恢复语义。

| 观测 | 返回与恢复 |
| --- | --- |
| 未绑定、输入或确认失败、已证实回滚且无外部副作用 | 返回具体拒绝原因，断言未写。没有证据时不得宣称已回滚 |
| 已取得有效成功或部分回执 | 保留业务结果、清理待办与计数。`cleanup_pending` 单独出现不能证明写入未知 |
| 已受理但调度失败 | 保留 `IMPORT_SCHEDULING_FAILED` 和同一可查凭据，见 Step 05 |
| 文件已变更而 `catalog_state=unconfirmed`、提交点不明、写后回执校验失败 | 保留对应未确认码、原目标与安全回查指引，禁止根据错误码白名单或消息前缀决定重发 |
| 等待者取消或连接中断 | 继续由持有资源的一方释放租约并记录结果。客户端未收到响应时不能声称凭据一定送达，见 §8 |

### P-10 输出按声明的响应模型归一

- Step 01 将 `src/astrophoto/api/contract.py:115–150` 的公共转换部分提取为同文件函数，HTTP 和直连共用缓存的 `TypeAdapter`。按 path、query、body 顺序传递 `agent` 和已验证上下文，保持缺省、显式 null、别名、查询字符串和领域校验错误映射。
- 输出使用 `validate_python` 后 `dump_python(mode="json", by_alias=True, exclude_unset=True)`，支持联合类型。无响应体的 204 单独验证。模型允许额外字段时仍需 MCP 投影白名单。写后输出异常按 P-9 处理。
- 等价比较分两层。先对齐业务结果，再对齐 Agent 可见字段及错误含义。写入对照用隔离的等价数据，分别回读，不对同一对象重复执行破坏性操作。

## 3.1 子报告交叉核验裁决

| # | 分歧 | 裁决 | 依据 |
| --- | --- | --- | --- |
| X1 | 三个子报告各自建议为所属域新增一个宿主能力工厂（`library_capability`/`project_service`/`library_imports`），与本索引的单一入口不一致 | 统一为 `host/services/` 包 + `HostServices` 外壳；不新增逐域注入参数 | D2「共享入口」；逐域工厂会让 `create_server` 参数继续膨胀（现已有 6 个） |
| X4 | 服务可能多返回字段 | P-10 共用 TypeAdapter，保留 MCP 投影与身份检查 | `api/contract.py:115–150` |
| X3 | s04 建议 Step 04 暂不替换 `target_binding` 探测 | Step 01 已提供 `binding()`，Step 02 起逐域替换；Step 06 验收要求管理工具「及其探针」零内部 HTTP，因此不能拖到 Step 09 | plan-01 Step 06 验收段 |
| X4 | s04 指出直连绕过 `RouteSpec.serialize`，出参可能多字段 | 采纳为 P-10：共享入口按 `response_model` 归一 | `api/contract.py` 的 `strict=True` 序列化 |
| X5 | s03 把 `equipment_get` 描述为「Step 01 已完成」并据此推断「唯一现存直连样板」 | 以源码为准：工作树仍是 `equipment_lookup`，Step 01 尚未实施；s03 的 `app.py:38-46` 行号也偏移（实际 `app.py:32-40`）。凡引用 s03 的行号，实施时重核 | 主 Agent 直接读 `app.py`、`host/mcp_runtime.py` |
| X6 | s06 建议顺手修 `project_delete` 的 `TypeError` | 采纳：属本步明确范围（删除确认链），且不修会导致「未看影响就删」直接抛内部错误 | `operations/projects/deletion.py:57-60` 对 `None` 取键 |
| X7 | s08 指出 12 个工作流工具中 9 个的真正执行者是浏览器 | 采纳：Step 07/08 的目标是「不经内部 HTTP」，不是「不经浏览器」；真实宿主验收必须包含页面在线与离线的两种情形 | `workflow/canvas/service.py`、前端 `workflowActions.ts` |
| X8 | s09 建议新增 `tests/packaging/test_mcp_direct_call_architecture.py` | 采纳但合并进 Step 00 的 `test_mcp_service_boundary.py`，避免两个门禁文件职责重叠 | 本索引 P-7 |

## 4. Step 总表

| Step | 依赖 | 交付结果 | 工具数 | 提交边界 |
| --- | --- | --- | ---: | --- |
| [00](step-00.md) | — | 基线、工具到 Step 映射、新门禁、规则同步 | 基线 | `Add the MCP direct-service baseline and gates` |
| [01](step-01.md) | 00 | `equipment_get` 走共享入口；注入链就位 | 1 | `Call the equipment service directly from MCP` |
| [02](step-02.md) | 01 | 设备与组合 10 个工具全部走业务服务 | 9 | `Move equipment and group tools to the business service` |
| [03](step-03.md) | 02 | 存储、持久任务、诊断归属收拢 | 公共能力 | `Consolidate storage, task and diagnostic ownership` |
| [04](step-04.md) | 03 | 素材、子帧、校准 13 个工具 | 13 | `Move library and calibration tools to the business service` |
| [05](step-05.md) | 04 | 导入、追加、任务回查与来源凭据 | 3 | `Bind import credentials to the source instance` |
| [06](step-06.md) | 05 | 项目 10 个工具；管理类全部完成 | 10 | `Move project tools to the business service` |
| [07](step-07.md) | 06 | 画布 9 + 节点 2 个工具 | 11 | `Route canvas and node tools through host services` |
| [08](step-08.md) | 07 | 工作流 12 个工具；59 个逐一核销 | 12 | `Move workflow execution tools to host services` |
| [09](step-09.md) | 08 | 清理内部传输、发行与真实宿主验证 | 全量复核 | `Remove the MCP internal HTTP transport` |

自 Step 07 起，Pi 只实现指定步骤的业务代码，完成后在聊天中交接。Codex 负责测试编写与适配、全量回归、修复复测、独立审查、文档和验收。提交须经用户授权。详见[单步实施指南](guide_prompt-implementation.md)。

## 5. 工具归属核销表

按注册名逐项核销。「出站」为迁移前形态。

| 类别 | 工具 | Step | 迁移前出站 |
| --- | --- | --- | --- |
| equipment | `equipment_get` | 01 | 进程内直连（`equipment_lookup`）+ `/equipment/resolve` 回退 |
| equipment | `equipment_list` | 02 | `GET /equipment` |
| equipment | `equipment_deletion_impact` | 02 | `POST /equipment/resolve` + `GET /equipment/{id}/deletion-impact` |
| equipment | `equipment_create` | 02 | `POST /equipment` |
| equipment | `equipment_delete` | 02 | `DELETE /equipment/{id}` |
| equipment | `equipment_group_list` | 02 | `GET /optical-trains` |
| equipment | `equipment_group_get` | 02 | `POST /optical-trains/resolve` |
| equipment | `equipment_group_deletion_impact` | 02 | `POST /optical-trains/resolve` + `GET /optical-trains/{id}/deletion-impact` |
| equipment | `equipment_group_create` | 02 | `POST /optical-trains` |
| equipment | `equipment_group_delete` | 02 | `DELETE /optical-trains/{id}` |
| library | `library_list` | 04 | `GET /catalog/assets` |
| library | `library_get` | 04 | `POST /library/resolve` |
| library | `library_update` | 04 | `POST /library/named/update` |
| library | `library_deletion_impact` | 04 | `POST /library/named/deletion-impact` |
| library | `library_remove` | 04 | `POST /library/named/delete` |
| library | `library_remove_subframe` | 04 | `POST /library/named/delete` |
| library | `library_list_subframes` | 04 | `POST /library/named/subframes` |
| library | `library_inspect_folder` | 04 | `POST /catalog/source-folder` |
| library | `library_find_calibration` | 04 | `GET /catalog/calibration_master` |
| library | `library_find_import_calibration` | 04 | `POST /catalog/calibration-candidates` |
| library | `library_bind_calibration` | 04 | `POST /catalog/calibration-bindings/named` |
| library | `library_unbind_calibration` | 04 | `POST /catalog/calibration-bindings/batch` |
| library | `library_batch_calibration` | 04 | `POST /catalog/calibration-bindings/batch` |
| library | `library_import` | 05 | `POST /library/catalog-import` |
| library | `library_add_subframes` | 05 | `POST /library/named/append` |
| library | `library_import_status` | 05 | `GET /library/catalog-import/{id}` |
| projects | `project_list` | 06 | `mcp/api/projects/client.py`（`GET /catalog/projects`） |
| projects | `project_get` | 06 | `GET /catalog/projects?name=…&path=…` |
| projects | `project_create` | 06 | `mcp/api/projects/client.py`（`POST /catalog/projects`） |
| projects | `project_update` | 06 | `mcp/api/projects/client.py`（`PATCH /catalog/projects/{id}`） |
| projects | `project_delete` | 06 | `mcp/api/projects/client.py`（`DELETE /catalog/projects/{id}`） |
| projects | `project_create_folders` | 06 | `mcp/api/projects/client.py`（`POST /catalog/projects/{id}/folders`） |
| projects | `project_add_assets` | 06 | `mcp/api/projects/client.py`（`POST /catalog/projects/{id}/references`） |
| projects | `project_update_node` | 06 | `mcp/api/projects/client.py`（`PATCH /catalog/projects/{id}/nodes/{node_id}`） |
| projects | `project_remove_node` | 06 | `mcp/api/projects/client.py`（`DELETE /catalog/projects/{id}/nodes/{node_id}`） |
| projects | `project_impact` | 06 | `mcp/api/projects/client.py`（树读取 + 影响） |
| canvas | `canvas_list_sessions` | 07 | `GET /canvas/sessions` 后逐页 `POST /canvas/commands` 做摘要检查 |
| canvas | `canvas_get` | 07 | `mcp/api/canvas.py`（`POST /canvas/commands`） |
| canvas | `canvas_find_nodes` | 07 | `mcp/api/canvas.py`（`POST /canvas/commands`） |
| canvas | `node_search` | 07 | `POST /canvas/commands` |
| canvas | `node_describe` | 07 | `POST /canvas/commands` |
| canvas | `canvas_apply` | 07 | `mcp/api/canvas.py`（`POST /canvas/commands`） |
| canvas | `canvas_command_status` | 07 | `mcp/api/canvas.py`（`GET /canvas/commands/{id}`） |
| canvas | `canvas_list_subgraphs` | 07 | `mcp/api/canvas.py`（`POST /canvas/commands`） |
| canvas | `canvas_open_subgraph` | 07 | `mcp/api/canvas.py`（`POST /canvas/commands`） |
| node | `node_inspect` | 07 | `POST /canvas/commands` |
| node | `node_compare` | 07 | `mcp/api/canvas.py`（`POST /canvas/node/compare`） |
| workflow | `workflow_list` | 08 | `POST /canvas/commands` |
| workflow | `workflow_get` | 08 | `POST /canvas/commands` |
| workflow | `workflow_new` | 08 | `POST /canvas/commands` |
| workflow | `workflow_open` | 08 | `POST /canvas/commands` |
| workflow | `workflow_save` | 08 | `POST /canvas/commands` |
| workflow | `workflow_rename` | 08 | `POST /canvas/commands` |
| workflow | `workflow_delete` | 08 | `POST /canvas/commands` |
| workflow | `workflow_import` | 08 | `POST /canvas/commands` |
| workflow | `workflow_run` | 08 | `POST /canvas/commands` |
| workflow | `workflow_status` | 08 | `mcp/api/workflow.py`（`GET /workflow/status`） |
| workflow | `workflow_cancel` | 08 | `mcp/api/workflow.py`（`POST /workflow/jobs/{id}/cancel`） |
| workflow | `artifact_get` | 08 | `mcp/api/workflow.py`（`GET /workflow/artifacts/{id}`） |

表中为主请求。续页、名称解析、目标探测与确认会增加调用。按各 Step 的调用顺序核对。发现、连接、状态探针单独检查。

## 6. 公共资产的成长

| 资产 | 引入 | 后续扩展 |
| --- | --- | --- |
| `host/services/` `HostServices` | 01（`binding`、`equipment.resolve`） | 02 设备与组合，04 素材与校准，05 导入，06 项目，07 画布，08 工作流 |
| `mcp/protocol/binding.py`（提案，`NEXT_ACTION` 与绑定判定） | 01 | 03 补就绪细分 |
| `tests/packaging/test_mcp_service_boundary.py`（提案） | 00 | 每步扩登记表 |
| `tests/mcp/conftest.py` 的注入替身 | 01 | 随业务扩展，真实集成测试另用同宿主对象 |

## 7. 已知风险

| # | 风险 | 证据 | 缓解 |
| --- | --- | --- | --- |
| R1 | 服务器工厂消费者多 | [逐文件基线](test-baseline.md) | 离线枚举、构件装配、未迁移工具保持可用，每步替换已迁移调用者 |
| R2 | 业务服务方法与 HTTP 处理器不是一一对应，部分逻辑写在 `RouteSpec.action` 闭包里 | `api/dispatch.py`、各域 `routes.py` | Step 01–08 逐条核对；需要的公开方法先在域内提出，不在 MCP 里重写 |
| R3 | 迁移工具的用例改写是本阶段最大工作量，容易退化成只测替身 | 每步测试清单 | 每步至少保留一条真实后端集成用例（真实 `AstroPhotoRuntime` + 真实 HTTP），不全部用替身 |
| R4 | 写后投影失败可能误报未写入 | `tests/integration/test_library_mcp.py:204–219` | Step 02 起采用 P-9，保留回查与禁止重发断言 |
| R5 | 去除实例号后，分页和删除确认仍须匹配业务对象 | `mcp/protocol/pagination.py`、`confirmations.py` | 校验工具、查询、对象、有效期和影响令牌，覆盖错误对象、过期和内容变更 |
| R6 | 画布与队列依赖页面和宿主 | `workflow/canvas/routes.py`、`host/queue.py` | 保留原生通信，不能迁移的工具停在当前步骤，不能保留隐藏 HTTP 回退并记为完成 |
| R7 | 计划与其他活动 Feature 存在跨目录链接 | `git status` 与 Git 跟踪文件 | Step 00 验证独立检出，禁止夹带并行工作 |
| R8 | 必需文件检查仅覆盖子集 | `scripts/release.py` | 同时核对候选、实际 ZIP、解压导入和离线发现 |

## 8. 已确认范围与恢复规则

**用户已选 A。导入与追加保持一次提交，必要时人工核对。** `library_import` 和 `library_add_subframes` 不增加预取凭据的调用，沿用 59 个业务工具。

- 收到 `task` 后使用 `library_import_status(task)` 按完整操作号查询当前库。`IMP-…` 短号仅供显示。
- 首次响应完全丢失且 Agent 没有凭据时，停止自动操作。请用户在当前任务面板核对任务记录和导入结果。证据不足时维持“结果未确认”，不能把断线、超时或暂时查不到当作未提交。

本阶段没有待确认的产品选项。原六项的处理如下。

| 编号 | 处理依据 |
| --- | --- |
| Q-P1 | D2 和交付提纲已要求切换后不回退，见 P-3 |
| Q-P2 | 按 D3 方案 C 区分操作号格式错误与任务不存在，禁止自动重提 |
| Q-P3 | 设备错误码映射保留在协议层，业务错误仍由后端产生 |
| Q-P4 | Step 00 说明规则范围，01 起逐步同步已迁移清单和引用锚点 |
| Q-P5 | 撤销加列和清库建议。`catalog_task` 是 `LibraryRecord.kind`，无此独立表，见 [Step 05](step-05.md) |
| Q-P6 | Step 03 记录现有依赖方向，保留日志与状态契约。拆包需独立评估，承接项待定 |

## 9. 交付前复核清单

- 59 个工具按注册名逐项核销，无遗漏、无重复计入。
- 每一步的 `step-NN.md` 具备：业务行为（成功与失败各一条完整链）、文件变化（逐文件 From → To）、函数设计（名字、签名、调用顺序、事务/租约/线程、异常）、测试脚本与业务目标、独立交付（顺序、命令、真实宿主检查、审查重点、复测、停止条件、回退、提交信息）。
- 每个中间提交都能独立加载：后端 `import astrophoto` 与宿主 `on_load` 不被未来 Step 的符号依赖。
- 文档相对链接与锚点可解析；[log.md](log.md) 的进度、影响路径、关键变化、未解决事项同步。

## 10. 证据

| 文件 | 内容 |
| --- | --- |
| [step-00.md](step-00.md) … [step-09.md](step-09.md) | 各步详细计划 |
| [test-matrix.md](test-matrix.md) | 测试矩阵：既有与拟增脚本、覆盖点、命令、判据 |
| `evidence/plan/report-s01..s09.md` | 本轮并行只读探查：工具清单、六类业务链、测试与门禁 |
| [analysis-01](analysis-01-current-architecture.md)、[proposal-01](proposal-01-target-architecture.md)、[proposal-02](proposal-02-file-consolidation.md)、[decision-list](decision-list.md) | 首轮探查，冲突时以本索引与各项当前决策为准 |
