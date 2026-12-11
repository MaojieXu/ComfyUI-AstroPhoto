# MCP 节点搜索限定 AstroPhoto

## 当前状态
- 活动，业务实现已完成。前端监听构建、类型检查、ESLint、改动 Python 文件的 Ruff 检查和 API 清单生成均通过。8188 开发宿主已重启，状态正常，已确认提供新前端资源。已实测 MCP 在 Siril 关闭时只返回 5 个通用节点，详情和新增拒绝 Siril 节点。闭环测试已执行，独立审查发现 1 项 P1、2 项 P2，三项审查发现按用户决定暂不修复，保留在活动记录中。
- 目标：Agent 搜索 AstroPhoto 节点，每次最多取得 10 个；按需翻页、查看节点详情，并把选定节点添加到画布。
- 实施边界：MCP 不新增其他来源的节点；已有混合工作流仍可读取和编辑。具体工程实现以下述方案为准，实施时核对实际接口。

## 当前需求
- R1（已确认）：`node_search` 只搜索 AstroPhoto 扩展节点；不提供切换到 ComfyUI 或其他扩展节点的兼容配置。
- R2（已确认）：每次最多返回 10 个节点；有更多结果时 Agent 可以继续查询。此限制用于减少每次工具返回的内容和 token。
- R3（已确认）：`node_describe` 只返回 AstroPhoto 节点定义，不提供其他来源的兼容配置。
- R4（已确认）：MCP 只能向画布新增 AstroPhoto 节点；对已有工作流中其他来源的节点及连线，保留现有读取与编辑能力。
- R5（已确认）：不改变 ComfyUI 的节点注册、原生节点库、用户手动添加节点或 MCP 分类渐进式发现。

## 现状与证据
- `mcp/src/astrophoto_mcp/tools/canvas.py` 的 `node_search` 可选传入 `source`，默认搜索所有宿主节点；`node_describe` 可查询任意已注册节点定义。
- 调用经 `mcp/src/astrophoto_mcp/api/canvas.py` 发送到公开 `POST /canvas/commands`，由画布服务经 WebSocket 转给选定的 ComfyUI 页面。多个页面在线时，沿用现有会话选择规则。
- `frontend/src/host/canvasBridge.ts` 从宿主 `getNodeDefs()` 获取节点定义，按 ID、显示名称、分类和别名搜索；当前返回全量匹配数，但最多只给出前 50 个结果，没有下一页。
- `frontend/src/host/canvasActions.ts` 当前只检查待添加节点是否已注册；调用方知道类型名时可直接添加非 AstroPhoto 节点。它先同步预检整批编辑，再按顺序执行；执行期可能返回 `partial`。
- `frontend/src/features/nodes/api.ts` 已从扩展资源路径推导 `python_module` 并精确筛选。复用这一来源规则，不按节点名称或分类猜测来源。
- 2026-12-11 真实 MCP 查询：宿主匹配 1136 种节点，其中 AstroPhoto 搜索匹配 71 种，单次返回前 50 项；数量是当时环境数据，不是固定契约。

## 方案与决策
### 使用流程
1. Agent 通过现有渐进式发现获取 `node_search`，输入节点名称、分类或空查询。
2. MCP 返回最多 10 个 AstroPhoto 节点；结果超过一页时返回下一页入口。Agent 可缩小搜索范围或按需翻页。
3. Agent 用 `node_describe` 查看选中节点的定义，再通过 `canvas_apply` 添加到指定画布。
4. 用户自行打开含其他节点的工作流时，MCP 仍能读取和编辑其中已有节点；不能通过 MCP 新增其他来源节点。

### 搜索与分页
- 保持工具名 `node_search`、`canvas` 分类及现有 `query` 和 `session_id`；移除可切换来源的 `source` 参数。
- 先按扩展身份过滤，再搜索并按节点类型 ID 稳定排序。建议 `limit` 默认为 10、范围 1–10，返回 `count`、`items`、`next_cursor`；末页为 null。保留现有单项 `node_type`、`title`、`category`、`source`、`addable`，无需为节省少量 token 改动返回字段。
- 复用项目现有 `workflow_list` 的 `limit/cursor/next_cursor` 使用方式；游标记录查询条件、页大小和上一页位置，限制输入长度并校验格式和条件。非法或不匹配时明确提示重新搜索。
- 翻页使用实时节点列表；用户在搜索期间增删节点后可重新搜索，不建立节点清单快照，也不增加清单变更检测或版本绑定。完整遍历期间列表不变时，结果不遗漏、不重复。
- 搜索实现可以提取小型纯函数以便验证过滤、排序和分页；是否独立文件由实现复杂度决定。

### 来源、详情与新增
- 复用天文节点目录现有的扩展身份识别逻辑，以宿主 `python_module` 与扩展身份精确比较；单个节点缺少来源时排除。扩展自身身份无法识别时返回可诊断错误，不退回搜索全部节点。
- Pi 调查指出当前构建输出为单文件 `main.js`，宿主以扩展目录注册 web 资源，适合复用现有基于 `import.meta.url` 的推导；实施时核对当前构建和宿主实际行为，并注明这一依赖。不得硬编码当前安装目录。
- `node_describe` 对非 AstroPhoto 节点拒绝返回定义；节点确实存在但不在范围时，使用明确的来源受限错误，不伪装成未注册。使用 `NODE_SOURCE_RESTRICTED`，并登记在 MCP 契约中。
- `canvas_apply` 的桥接层只在批次包含 `add_node` 时先获取节点定义，将所需来源判定传给同步 `applyEdits`；在现有预检循环中检查所有新增节点的注册和来源。获取定义失败或存在受限节点时，整批在执行前拒绝，不改变画布；保持现有目标、revision、连线检查和执行期 `partial` 语义。
- 限制只作用于 MCP 的新增节点。对用户已打开的混合工作流，`canvas_get`、`canvas_find_nodes` 及已有节点参数修改、删除、连接和断开继续按现行规则工作；工作流打开、导入与运行不因本 Feature 新增来源限制。
- 已知后果：`node_describe` 不能再返回已有原生节点的完整定义。Agent 仍可从画布读取已有参数与端口，但可能不知道下拉框允许值，修改时可能收到参数无效错误；这是已确认详情限制的结果。

### 页面版本与错误
- MCP 接收搜索回执时检查所需字段、条目数上限和续页字段；旧页面返回旧格式时给出可诊断提示，要求刷新页面，不把超量或缺页结果当成功。正常末页可少于 10 项。
- 新页面连接画布 WebSocket 时声明节点来源筛选能力。宿主在下发搜索、详情和含新增节点的命令前检查该能力，旧页面收到 `CANVAS_REFRESH_REQUIRED`。
- 网络、页面断开、来源识别失败及节点不允许添加等错误沿现有命令回执和诊断规则传播，不静默退回旧行为；错误名称按实际错误契约确定。

### 实施与验证顺序
1. 核对并复用扩展身份识别，确认当前构建和宿主资源路径的依赖。
2. 实现 AstroPhoto 搜索、每页最多 10 项、详情限制和必要回执检查。
3. 实现整批新增节点来源预检和旧页面能力检查，保留已有节点的编辑能力。
4. 同步 MCP 工具 Schema、接口契约及生成清单；只修改实际受影响的长期文档。
5. 业务实现阶段不新增、修改或运行测试；用户要求闭环时更新受影响测试、补齐验收并运行项目全量测试和必需检查。

## 验收场景
### S1：搜索和分页（R1、R2）
- 前置：注册 AstroPhoto 公共、Siril、宿主和第三方节点。操作：按名称、分类、别名及空查询搜索；遍历超过 10 项的结果。
- 预期：仅返回 AstroPhoto 节点，每页最多 10 项；静态列表按顺序可完整遍历，count 正确，末页无下一页；空结果明确。旧 `source` 参数不能切换来源。
- 验证：0、10、11 项、来源过滤及不匹配游标用例通过；8188 真实 MCP 分页通过。

### S2：查看节点详情（R3）
- 前置：存在 AstroPhoto、宿主、第三方及无来源节点。操作：分别查询详情。
- 预期：只返回 AstroPhoto 定义；其他来源和未知来源不返回定义，错误可诊断。
- 验证：8188 实测通用节点可读，原生节点详情返回 NODE_SOURCE_RESTRICTED。关闭的 Siril 详情返回 NODE_SOFTWARE_UNAVAILABLE。

### S3：添加与整批预检（R4）
- 前置：可编辑画布，已读取 target 和 revision。操作：添加 AstroPhoto 节点；尝试直接添加宿主、第三方及来源不明节点；提交前面有合法编辑、后面含受限新增的批次。
- 预期：允许 AstroPhoto 新增；受限批次在任何画布修改前拒绝，revision 不变。其他执行期失败仍保持原有 partial 语义。
- 验证：前端预检及 8188 真实 MCP 均通过。受限新增整批拒绝且画布修订不变。

### S4：已有混合工作流（R4、R5）
- 前置：真实宿主测试在独立浏览器中创建临时工作流，通过宿主原生画布接口放入原生节点，再由 MCP 读取和编辑。
- 操作：用 MCP 读取并修改已有原生节点、连接和断开，再验证工作流打开及受控环境中的运行。
- 预期：已有节点操作延续现有行为；`node_describe` 不能获取原生节点完整定义，且 MCP 不能新增原生节点。
- 验证：前端有序编辑用例通过，8188 的真实混合图参数修改和连线通过。完整工作流打开与执行未在本轮真实宿主脚本中执行。

### S5：来源识别与旧页面（R1–R5）
- 前置：当前宿主、新桥接及模拟旧桥接；来源信息缺失或身份解析失败的测试数据。
- 操作：校验不同扩展目录身份、旧页面搜索回执与新增命令、正常分类发现和多会话选择。
- 预期：扩展身份准确，身份不明时明确失败；旧页面不能悄悄绕过每页上限或新增限制，给出刷新提示；原有分类发现与会话选择不变。
- 验证：编码及重命名目录解析测试、旧版页面 HTTP 与 WebSocket 验证、MCP 选择及发现测试均通过。真实宿主验证了当前目录。

### S6：软件可用性（R1–R4）
- 搜索、详情和新增共用天文节点目录的 Bundle 判定。Siril 需要启用且就绪，已有节点按原有画布规则处理。
- 实测：8188 新会话，空查询返回 5 个通用节点、无下一页，Siril 查询返回 0 个。查看 AutoStretch 详情返回 NODE_SOFTWARE_UNAVAILABLE；先添加通用节点再添加 AutoStretch 的混合批次同样被拒绝，重读后节点数为 0，画布修订保持一致。
- 前端监听构建、类型检查和 ESLint 通过。启用状态和完整回归待闭环。

### 闭环验收记录
- 基线为 `0cacc7e05e8bc1aa099351697c411c4bfdbae8a0`。本 Feature 审查范围按影响文件和专属测试限定，工作树中已有的节点树图标、主题样式和外部软件生命周期 Feature 属于其他改动。
- 前端 Vitest 全量 51 个文件、424 项通过。覆盖来源过滤、0/10/11 项、查询条件或页大小变化、错误游标、扩展目录重命名、软件状态变化与编辑预检。前端类型、lint、构建产物和代理路径检查均通过。
- 8188 的真实宿主状态用例通过，`canvas-bridge.mjs --node-discovery-only` 通过。当前会话为 5 个节点，使用每页 1 项验证续页。通用节点详情与添加成功，原生节点详情和混合新增批次被拒绝。真实混合图中已有原生节点可读、可改参数和连线。首次宿主脚本运行使用字符串 ID 触发 MCP 参数校验，改用画布回执中的整数 ID 后复测通过。
- 此前真实客户端在 Siril 可用时读到 71 项，首页按 10 项返回。关闭时读到 5 项且 Siril 详情及新增被拒绝。本轮未切换共享宿主的 Siril 配置。真实脚本执行了节点发现范围，未在该共享宿主跑包含文件重命名和完整工作流队列的其余场景。
- Python 全量含 MCP 通过 1,573 项，跳过 58 项（55 项需显式提供 Siril CLI，3 项需要第二本地卷），另有 1 项真实宿主测试分开通过。出现 1 条 Astropy 时间字段修正警告。独立审查已完成，结论见下方。

### 独立审查结果
- 结论：无 P0，1 项 P1，2 项 P2。审查为只读，基线与证据见验收记录。以下为源码发现，未在真实宿主注入挂起请求或复现冷启动。
- **P1｜Siril 状态查询失败时，通用节点搜索也被拒绝。** `frontend/src/host/canvasBridge.ts:36`、`:96` 等待全部 Bundle 状态。宿主冷启动且尚未打开天文侧栏时，画布已经在线，但 `extension/siril/routes.py:109` 的状态接口要求已开库，`astrophoto/api/dispatch.py:381` 会返回 STORAGE_NOT_OPEN。触发条件下直接搜索通用节点或空查询均失败。实际使用频率未知。建议隔离对应 Bundle 的状态失败，返回可用通用节点并补冷启动回归，区别已知未开库和其他意外错误。
- **P2｜读取节点定义超时可能持续占用页面写入。** `frontend/src/host/canvasBridge.ts:185` 在写入保护内等待 getNodeDefs，命令期限约束发生在等待之后。节点定义请求挂起时，宿主先超时，后续其他画布写入仍收到 CANVAS_BUSY，直至请求结束或页面重连。频率未知。建议让读取也受命令期限约束，增加超时后写入恢复测试。
- **P2｜旧页面的刷新提示未传到 MCP。** `astrophoto/workflow/canvas/routes.py:39` 生成刷新提示，`mcp/src/astrophoto_mcp/api/errors.py:117` 的安全错误格式未传递该说明。每次旧页面触发拦截都会出现错误码和 HTTP 409 而没有刷新指引。建议按 CANVAS_REFRESH_REQUIRED 添加固定的 MCP 恢复提示，保留请求编号等现有证据。
- 处理状态：用户决定本次不修复三项发现，保留问题及影响；后续承接 Feature 待确定。本 Feature 保持活动状态。

## 影响文件
- 2026-12-11｜新增｜.agents/features/active/feature/2026-12-11_MCP节点搜索限定AstroPhoto/log.md｜记录需求、设计和验收。
- 2026-12-11｜修改｜.agents/features/active/feature/2026-12-11_MCP节点搜索限定AstroPhoto/log.md｜补充用户选择和技术方案。
- 2026-12-11｜修改｜.agents/features/active/feature/2026-12-11_MCP节点搜索限定AstroPhoto/log.md｜按简单流程及 Pi 审查收敛方案。
- 候选修改｜`frontend/tests/host/api.test.ts`、`frontend/tests/host/canvas-bridge.mjs`、`frontend/tests/components/CanvasReview.test.ts`、`mcp/tests/domains/canvas/` 及相关发现测试｜闭环阶段适配测试和准备混合工作流素材。

- 2026-12-11｜新增｜frontend/src/host/extensionIdentity.ts｜共享扩展身份解析。
- 2026-12-11｜新增｜frontend/src/host/nodeSearch.ts｜由实时节点定义筛选、排序和分页。
- 2026-12-11｜修改｜frontend/src/features/nodes/api.ts｜复用扩展身份解析。
- 2026-12-11｜修改｜frontend/src/host/canvasBridge.ts｜限制搜索和详情，为新增节点查询定义并在等待后重查画布。
- 2026-12-11｜修改｜frontend/src/host/canvasActions.ts｜同步预检整批新增节点。
- 2026-12-11｜修改｜astrophoto/host/canvas_bridge.py｜记录页面连接声明的节点筛选能力。
- 2026-12-11｜修改｜astrophoto/workflow/canvas/service.py｜阻止向旧页面发送受影响的命令。
- 2026-12-11｜修改｜astrophoto/workflow/canvas/routes.py｜在旧页面错误中返回刷新提示。
- 2026-12-11｜修改｜mcp/src/astrophoto_mcp/api/canvas.py｜校验节点搜索回执。
- 2026-12-11｜修改｜mcp/src/astrophoto_mcp/tools/canvas.py｜更新搜索和详情的工具契约。
- 2026-12-11｜修改｜docs/api/mcp/contracts.md｜记录分页、来源范围与错误。
- 2026-12-11｜修改｜docs/api/inventory.json｜重新生成接口清单。
- 2026-12-11｜修改｜docs/modules/workflow.md｜更新工作流模块的画布能力说明。
- 2026-12-11｜修改｜js/main.js｜监听构建更新画布桥接代码，产物也包含工作树此前的前端改动。
- 2026-12-11｜修改｜.agents/features/active/feature/2026-12-11_MCP节点搜索限定AstroPhoto/log.md｜记录实施和验证进度。

- 2026-12-11｜新增｜frontend/src/bundles/nodeAvailability.ts｜共享节点可用性检查与筛选规则。
- 2026-12-11｜修改｜frontend/src/features/nodes/NodeCatalogView.tsx｜复用共享检查。
- 2026-12-11｜修改｜frontend/src/host/nodeSearch.ts｜搜索结果过滤不可用节点。
- 2026-12-11｜修改｜frontend/src/host/canvasBridge.ts｜按当前软件状态限制详情和新增，并更新页面能力版本。
- 2026-12-11｜修改｜frontend/src/host/canvasActions.ts｜在整批预检中报告节点软件不可用。
- 2026-12-11｜修改｜astrophoto/host/canvas_bridge.py｜要求新版页面能力。
- 2026-12-11｜修改｜docs/api/mcp/contracts.md｜记录软件可用性契约。
- 2026-12-11｜修改｜js/main.js｜重新生成前端构建。
- 2026-12-11｜修改｜.agents/features/active/feature/2026-12-11_MCP节点搜索限定AstroPhoto/log.md｜记录 Siril 关闭时的真实 MCP 验证。

- 2026-12-11｜新增｜frontend/tests/components/NodeSearch.test.ts｜覆盖筛选、分页、扩展身份和当前软件状态。
- 2026-12-11｜修改｜frontend/tests/components/CanvasReview.test.ts｜验证不允许添加原生节点时整批预检不会执行前面的编辑。
- 2026-12-11｜修改｜frontend/tests/host/canvas-bridge.mjs｜适配真实 MCP 节点发现、来源限制和混合工作流场景。
- 2026-12-11｜修改｜mcp/tests/domains/canvas/test_canvas_selection.py｜验证节点搜索回执边界。
- 2026-12-11｜修改｜tests/integration/test_canvas_api.py｜验证旧页面拦截和已有节点编辑仍可下发。
- 2026-12-11｜修改｜.agents/features/active/feature/2026-12-11_MCP节点搜索限定AstroPhoto/log.md｜记录闭环验证。

## 关键变化
- 2026-12-11：创建 Feature；现有节点搜索默认覆盖宿主全部来源。
- 2026-12-11：用户确认搜索及详情限定 AstroPhoto、每页最多 10 项，新增节点限定 AstroPhoto；保留已有混合工作流的读取和编辑。
- 2026-12-11：结合 Pi 审查与用户说明，明确目标是按需搜索和节省 token；简化分页，记录旧页面、批量预检和受影响测试。业务实现和验收尚未进行。
- 2026-12-11：完成业务实现，验证构建、静态检查和宿主启动。分页、旧页面及混合工作流回归仍待 Feature 闭环。
- 2026-12-11：按用户要求让 MCP 与天文节点目录共用节点可用性规则，完成 Siril 关闭场景的真实 MCP 验证。
- 2026-12-11：完成闭环自动化、真实宿主与独立审查。发现 1 项 P1、2 项 P2，等待用户决定，尚未归档。
- 2026-12-11：用户决定本次不修复三项审查发现，要求提交推送；后续承接待确定，Feature 保持活动状态。
