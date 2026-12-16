# Step 08 审查整改与 Step 09 衔接开发计划

依据[综合审查](evidence/implementation/step-00-08-review.md)和[最新决策](log.md)。状态为方案已确认、待实施。编号沿用审查后的对话。本文覆盖旧计划中冲突的实例校验和路径变化处理要求。

| 决策 | 用户可观察的交付结果 | 验收依据 |
| --- | --- | --- |
| P1-01 选 A | 锁定已选项目节点的 ID，返回写事务中的真实逻辑路径 | 祖先改名后操作原节点，原路径后来出现的同名节点不受影响 |
| P1-03 选 C | 单用户、单 Agent、单宿主。59 个工具使用当前注入服务，取消 MCP 运行实例与存储实例身份校验 | 导入只需完整操作号查询，开库前后的任务取消记录连续 |
| P1-04 同意测试整改 | 全部 Workflow 工具完成适配，保留独立 HTTP 覆盖 | 29 个失败用例的原始业务断言逐项有去向，59 个工具具备零扩展内部 HTTP 证据 |

## 1. 起点和交付顺序

实施前记录实际 HEAD、分支、暂存区和未跟踪文件。计划编写时为 main 的 `cbabb1d1231e23f89afe14a98b514e07408a1cc0` 加 Step 08 首轮实现，包含未跟踪的 `src/astrophoto/host/services/workflow.py`。Step 00–08 审查基线为 `49e3b5ba`。保护其他 Feature 和用户对 AGENTS.md 的并行修改。

1. 在 Step 08 内完成第 2 节的项目路径修正，先固定修改和删除的行为。
2. 在同一步完成第 3 节的 D3 直连简化。统一更新调用签名和测试替身，再处理导入、分页与确认。第 2 节的新回归用例随之适配。
3. 按第 4 节补 Workflow 测试和门禁，执行第 5 节回归与独立复核。记录各项差异，按原规则经用户授权后提交 Step 08。
4. Step 09 按第 6 节清理旧传输、完成全阶段验证。上述工作包沿用现有 Step 编号及提交节奏。

以下生产路径默认相对 `src/astrophoto/`。测试、脚本、文档与前端路径从仓库根开始。新函数名和内部回执形状为实施建议，以同一事务取得真实数据和保持公开契约为准。

## 2. P1-01　项目节点按 ID 操作

### 2.1 行为

假设预检时 `/A/X` 对应节点 N，之后用户把祖先目录 A 改名为 B。

| 操作 | 应有结果 |
| --- | --- |
| 已解析 N，随后把 X 改名为 Y | 返回 `/B/Y`，实际读回同一路径 |
| 已确认删除 N | 返回删除前的 `/B/X`，项目引用移除，库中素材和原件仍可读取 |
| 已确认 N，原路径又出现另一个 X | 仅处理 N，另一个 X 和其引用保持原状 |
| N 被删除、移出所属项目、对象自身修订冲突或删除影响变化 | 沿用原缺失或冲突错误，有需要时重新预检。禁止按旧名称改选对象 |
| 仅知道路径，首次查询前路径已变化 | 正常按当前路径解析。ID 优先从首次成功解析或影响预检开始 |
| 改名或移动已提交，路径回执缺失或损坏 | 返回对应写入未确认错误，提示回读项目树，禁止自动重发 |

### 2.2 文件和函数

| 路径 | 计划修改 |
| --- | --- |
| `assets/projects/service.py` | 在 `_project_view` 的 impact 分支一次取出目标 ID、已有影响令牌和计数。让 `save_node` 更新成功后从事务内的节点索引算新路径，`remove` 在 `writes.remove` 前算旧路径。根项目删除用 `/`。路径随本次结果一起返回，提交成功后才对调用者可见 |
| `assets/projects/tree.py` | 复用 `existing_path(index, row)` 从真实父链生成路径，沿用其断链和循环检查。复用已读节点集合，避免额外查询 |
| `assets/projects/schemas.py`、`host/services/projects.py` | 直连 impact 结果含目标 ID，更新和删除结果含真实路径。建议用独立的内部结果类型承接新增字段。核对 `project_read`、`project_update_node`、`project_remove` 的输出模型，避免新增字段被丢弃或被严格模型拒绝 |
| `assets/projects/routes.py` | 复核 `get_project`、`update_node`、`delete_node`、`delete_project` 及 list 的具名查询。内部扩展字段在 HTTP 投影前明确取出，公开响应沿用原形状。当前 `ProjectResult` 禁止额外字段，不能直接把内部字典交给旧模型 |
| `mcp/operations/projects/tree.py` | `update_node` 保留节点 ID、自身 revision、目标父 ID、项目与资源归属检查。用事务返回路径构造结果，校验路径末段与实际名称，移除旧请求路径拼接 |
| `mcp/operations/projects/deletion.py` | `impact/project_impact` 将服务返回的目标 ID 存入确认记录；`_confirmed` 保留确认句柄、用户确认、项目、原选择和范围检查；`remove` 使用记录的 ID，不再在确认后按原路径二次查找。回执核对 ID、影响令牌和计数，返回删除前实际路径。根项目和节点仍分别处理 |
| `mcp/api/projects/views.py` | 核对 `node_view` 对根路径和父路径的投影。避免重命名结果重复拼接末段 |

复用当前删除令牌对目标及后代的保护。仅祖先改名时允许继续，目标自身版本和删除影响变化仍走冲突逻辑。避免新增全树版本、全局锁和提交后补查。

### 2.3 测试

- 修改 `tests/integration/test_direct_services.py`，在原节点解析后、写入前用真实项目服务改名祖先，覆盖改名、移动、目的父目录改名、删除、旧路径复用、目标缺失和影响变化。回读树与素材，断言一次写入及实际路径。使用事件或明确调用顺序控制时机。
- 修改 `tests/mcp/domains/projects/test_deletion.py`、`test_writes.py`、`test_reads.py` 及 `tests/mcp/support.py`，检查目标 ID 从预检传到删除，错误 ID、缺失路径和损坏回执不能误报成功。保留无确认拒绝、根删除、空更新及写入未确认断言。
- 核对 `tests/integration/test_library_mcp.py`、`tests/integration/test_photography_library.py` 和 `tests/packaging/test_api_inventory.py`，验证公开项目 HTTP、MCP 路径及受管素材内容，确保内部字段不会意外改变 HTTP 契约。

## 3. P1-03　单宿主简化

### 3.1 直连入口和调用方统一迁移

| 路径 | From → To |
| --- | --- |
| `host/services/__init__.py` | `HostServices.binding/_binding` 返回 URL 和实例号 → 仅返回调用方实际需要的注册和就绪信息。`_invoke(instance_id, work, *, response_model)` → `_invoke(work, *, response_model)`。移除实例比较，工作线程内取租约、检查可用性、执行、输出校验、写入阶段分类和释放资源 |
| `mcp/protocol/binding.py` | `target_binding` 返回二元素列表 → 服务可用性检查。保留未注入、未注册、开库中、关闭及失败提示。核对 `storage/lifecycle.py` 的其他消费者，仅为 MCP 获取实例号的请求可以删除 |
| `host/services/equipment.py`、`library.py`、`imports.py`、`projects.py` | 去掉全部管理域方法及内部调用的 `instance_id/source_instance_id`。包括导入提交失败后的只读核对。同步更新所有生产调用方，不留占位参数 |
| `mcp/operations/equipment/{records,groups,deletion}.py` | 去除 `target[1]` 传参。保留名称解析、设备类型、成员校验、删除 ID 与影响令牌 |
| `mcp/operations/library/{assets,subframes,calibration,deletion,imports}.py` | 删除实例传参及提交前二次目标比对。保留素材、子帧与校准对象 ID、原始选择、预检令牌及部分成功结果 |
| `mcp/operations/projects/{tree,references,deletion}.py` | 移除管理域目标列表和中间函数传递的实例参数，沿用第 2 节确认的业务对象 ID |
| `mcp/protocol/{pagination,confirmations}.py` | `load_page/save_page/preview/confirm` 签名和记录移除实例 target。保留工具、查询、业务对象、确认范围、有效期与现有协议的状态存取。不得误删项目结果中的同名 target 字段 |
| `host/services/canvas.py`、`mcp/server.py` | 移除运行 ID 副本和装配时的 ID 比较。保留可信本机准入、服务注入、注册和能力检查，沿用当前 broker |
| `host/services/workflow.py`、`workflow/execution/{routes,service}.py` | `queue_for` 只用宿主配置的可信本地 origin，取消重复实例比对。保留地址格式、协议、回环、端口和禁止重定向。HTTP 与直连均调整 `status/cancel`，`cancelled_pending` 在当前执行服务内用任务号作为键，按原上限淘汰 |
| `mcp/tools/library/imports.py`、`mcp/operations/library/imports.py`、`mcp/api/errors.py` | `v1.<存储 UUID>.<操作 UUID>` → 完整操作 UUID。删除 `encode_task` 的实例拼接，`parse_task` 复用规范 UUID 校验。同步成功、调度失败、未确认消息、任务查询和恢复提示 |

### 3.2 任务及存储行为

- 保留现有工具参数 `task`，提交回执中 `task` 和 `operation_id` 表示同一完整 UUID，`task_number` 仅供显示。旧复合凭据和短号按无效输入处理。实施时同步工具说明与调用示例。
- 已获得操作号时只读查询当前库。首次响应丢失且没有操作号时，人工核对任务面板和实际结果。任务不存在、压缩历史、调度失败、回执损坏单独覆盖。禁止自动重复提交。
- 存储租约处理关闭和重置。画布修订、请求号、任务号、产物索引及删除确认各自约束具体对象。存储文件一致性、数据库内部标识和日志关联号保留原有用途。
- `AGENTS.md` 的旧 R8 表述仍要求保留实例校验。后续实施时按已确认 D3 同步这个条款及项目 MCP Skill，只更新冲突文字，保留其他并行修改。

### 3.3 测试承接

- `tests/mcp/support.py` 同步服务替身、记录参数和调用次数。逐一核对 `tests/mcp/domains/{equipment,library,projects,pagination}/` 中旧实例参数及断言，保留数量、业务身份、过期、确认与错误检查。
- `tests/integration/test_{direct_services,equipment_direct,library_direct,import_direct,library_mcp,mcp_runtime}.py`、`tests/mcp/runtime/host_binding/{test_instance_guard,test_target_discovery}.py` 的错实例测试改为当前服务可用性、关闭竞争、取消等待、任务号格式与任务不存在。保留同库重启回查、正常写入和回执损坏场景。
- `tests/integration/test_canvas_binding.py` 移除错运行 ID 的旧预期，覆盖缺服务、撤销信任、未注册、合法未开库画布和重启票据隔离。同步 `test_canvas_direct.py`、`test_canvas_receipts.py` 和 `tests/mcp/protocol/connection/test_http_sessions.py` 的装配参数。
- 新增单宿主开库前取消排队任务、开库后同号查询仍为 cancelled。另测后续真实任务状态优先、未知任务和取消记录容量。禁止为原生任务查询增加开库依赖。

## 4. P1-04　Workflow 测试、门禁与交接

### 4.1 旧断言迁移

| 文件 | 基线失败 | 实施要求 |
| --- | ---: | --- |
| `tests/mcp/domains/workflow/test_workflow_tools.py` | 27 | 把旧 HTTP MockTransport 成功响应改为注入 canvas 和 workflow 服务。保留文件部分成功、未确认、同号提交、请求号错配、任务状态、取消回显、产物归属与可用性。非法宿主 JSON 移至实际 HostQueue 解析边界测，原协议测试继续断言错误码 |
| `tests/integration/test_canvas_direct.py` | 1 | 替换 `test_workflow_selection_and_dispatch_still_use_http`。省略 session 时走 sessions 和摘要 inspect，唯一目标才执行，断开、未确认和多页面歧义分别拒绝。多页面是同一用户的浏览器页面 |
| `tests/mcp/runtime/logging/test_log_handover.py` | 1 | 直连验证工具事件、失败阶段、调用关联与无内部探针。原 HTTP 传输日志断言迁到仍有消费者的传输层测试，Step 09 再随旧传输清理。保留真实错误和敏感信息的原有断言 |

每个旧用例在实施报告中记录原测试名、替代测试名、断言与结果。缺少服务时得到 HOST_NOT_BOUND 仅能证明拒绝分支，不能替代成功用例。

### 4.2 新建 `tests/integration/test_workflow_direct.py`

使用真实 FastMCP 工厂、HostServices、画布 broker 和 WorkflowExecution，页面使用 WebSocket 替身，原生队列使用可控的本机测试服务或 HostQueue 替身。下列为拟实现的测试函数和断言。

| 函数 | 工具及目标 |
| --- | --- |
| `test_workflow_page_commands` | 参数化 list、get、new、open、save、rename、delete、import 八个 workflow 工具。对照公开 HTTP 发到页面的动作、路径、分页、修订和请求号。分开覆盖文件冲突、同步失败 partial、非法路径、超限与目标变化 |
| `test_workflow_run_once` | 对 workflow_run 验证 request_id、command_id、prompt_id、task_id 关联。模拟页面收到同号重放只执行一次，同号不同载荷冲突。页面替身验证命令与任务关联，浏览器提交的实际 prompt_id 由前端用例或实机补证 |
| `test_workflow_recover_receipt` | workflow_status 按请求号及任务号回查。测试迟到、丢失、票据淘汰、队列不可达、损坏 JSON、错任务及无页面。所有恢复分支只读 |
| `test_workflow_cancel_one_job` | workflow_cancel 仅取消指定任务，覆盖已完成任务、排队任务消失、运行中取消、开库状态变化及取消接口失效 |
| `test_artifact_ownership` | artifact_get 校验 task_id:index、任务历史、越界索引、缺文件。原生图片允许未开库，登记输出需要存储。分别核对原生 HEAD /view 与已登记文件结果 |
| `test_queue_cleanup` | 三个队列工具覆盖成功、出错、等待取消，断言每次创建的客户端都关闭。未通过本机准入时零出站 |

保留 `tests/integration/test_workflow_execution_api.py` 和 `test_canvas_api.py` 的公开 HTTP 覆盖。对照双方应各自使用隔离目标，避免重复提交同一真实写操作。

### 4.3 门禁

1. `mcp/tools/workflow.py` 将笼统的 api 别名改为明确的协议函数导入。复核 `mcp/api/{canvas,workflow}.py` 与 `mcp/server.py`，确认已移除两个旧客户端类及装配。
2. `tests/packaging/test_mcp_service_boundary.py` 将 MIGRATED_THROUGH 由 07 推至 08。校验运行时集合、计划登记表和生成清单一致，计数为 59 个业务工具加 4 个发现入口。增加 WorkflowClient、别名与间接调用反例，验证合法协议函数可以通过。
3. 对照各域现有用例逐名建立覆盖表，核销设备 10、素材 16、项目 10、画布和节点 11、Workflow 12。成功调用及关键拒绝分支拦截回调 AstroPhoto 扩展 API 的请求，覆盖公开路径、旧镜像前缀和状态探针。允许原生队列接口、页面 WebSocket 及独立对照请求。
4. `docs/api/inventory.json` 通过 `scripts/api_inventory.py` 重生。核对工具名、参数、说明和 source_line。同步 `docs/architecture.md`、`docs/modules/{mcp,workflow}.md`、`docs/api/mcp/{contracts,examples}.md`、`src/astrophoto/mcp/skills/astrophoto-management/SKILL.md` 和 `.agents/skills/mcp-develop/SKILL.md`。

## 5. 实施后的验证与交付

以下命令供实施阶段使用。先核对根目录、uv 环境及受影响入口。按上文各组定向运行，再执行全量。

```powershell
uv run --frozen pytest -q tests/mcp/domains/projects tests/integration/test_direct_services.py
uv run --frozen pytest -q tests/mcp/domains/library tests/mcp/domains/equipment tests/mcp/domains/pagination tests/integration/test_import_direct.py tests/integration/test_equipment_direct.py tests/integration/test_library_direct.py
uv run --frozen pytest -q tests/mcp/domains/workflow tests/integration/test_workflow_direct.py tests/integration/test_workflow_execution_api.py tests/integration/test_canvas_direct.py tests/mcp/runtime/logging/test_log_handover.py
uv run --frozen pytest -q tests/packaging tests/mcp/runtime/host_binding
uv run --frozen ruff check src tests scripts __init__.py
uv run --frozen pytest -q -rs -p tests.library_http_report --library-http-report .artifact/mcp-integration/08/codex/http.json --junitxml=.artifact/mcp-integration/08/codex/results.xml
```

- 核对最终收集数、新增与退役用例差额、跳过原因和错误。既有 HTTP 观察器覆盖五个管理分组，上轮 68/68。Workflow 和画布路由以独立测试证明。其余前端检查沿用[测试矩阵](test-matrix.md)。
- 按 [Step 08 实机流程](step-08.md)核对并重启目标 8188，验证 8765 握手、文件操作、任务 A 成功和产物、任务 B 取消。用户负责浏览器操作和可见结果确认。Step 06 项目链、Step 07 画布链仍须记录真实验收状态。
- 独立复核优先检查真实事务路径、删除目标与确认、一次提交、任务回查、取消和 59 项覆盖。将测试证据、旧断言承接、失败与未验事项写入 `evidence/implementation/step-08.md`。异常时按工作包核对差异，保留 Step 08 原有工作树及用户并行修改。经用户授权后才提交。

## 6. Step 09 依赖及范围

Step 08 完成业务直连和 D3。Step 09 按[原清理计划](step-09.md)移除无消费者的镜像路由、前缀、传输会话、状态探针及其专用测试。核对 `api/{routes,security,dispatch}.py`、`host/{extension,mcp_runtime,bootstrap}.py`、`mcp/api/{http,status}.py` 和 `mcp/server.py`。公开 HTTP 调用方、本机访问控制和内部数据一致性各自按现行职责核查。

本次计划仅覆盖综合审查 P1-01、03、04。P1-02 的本机路径展示按用户决定允许，异常归一另行处理。其余 P2 见[综合审查](evidence/implementation/step-00-08-review.md)，其中取消状态随 D3 一并承接。其余事项保留待处理状态，后续按原 Step 验收要求复核。
