# 开发入口与标准化检查

本文是新增或修改功能时的路由与核对清单，不重新定义错误、日志、通知或领域行为。权限和具体行为以 [AGENTS.md](../../AGENTS.md)、相关架构页、领域页和 API 契约中的所有者为准；本文只说明从哪里开始、哪些规则适用、哪些检查能证明什么。

只有涉及用户可见行为、HTTP/MCP 契约、节点/Siril 能力、持久化或诊断的变更才需要走完整清单。普通内部重构、纯测试整理和性质相同的同步查询不应被强行改造成长任务，也不要求把内部机器码翻译成用户文案。

## 1. 选择入口

| 变更 | 首先阅读 | 实际落点 |
| --- | --- | --- |
| 新增或修改 HTTP 业务能力 | [http-develop Skill](../../.agents/skills/http-develop/SKILL.md)、[HTTP 参考](../api/http/README.md)、[职责](../architecture/ownership.md) | `RouteSpec`、领域 `routes.py`、`dispatch.py`；修改后重新生成 API 清单和参考页 |
| 新增前端页面、控件或交互 | [comfy-frontend Skill](../../.agents/skills/comfy-frontend/SKILL.md)、[前端架构](../architecture/frontend.md) | `frontend/src/features/`、`host/`、项目已有设计系统适配；用户可见方案先确认 |
| 新增 ComfyUI 节点或 Widget | [node-develop Skill](../../.agents/skills/node-develop/SKILL.md)、[节点接口](node-interface.md)、[节点清单](../domains/node-list.md) | `NodeDefinition`/V3 Schema、节点注册表、DOM Widget 挂载 |
| 新增或修改 Siril 功能 | [Node 开发流程](../../.agents/skills/node-develop/references/development-workflow.md)、[Siril 领域](../domains/siril.md)、[Siril 集成](../integrations/siril.md) | `extension/siril/registry.py`、业务模块、命令表、预览/处理生命周期 |
| 新增或修改 MCP 工具 | [mcp-develop Skill](../../.agents/skills/mcp-develop/SKILL.md)、[MCP 契约](../api/mcp/README.md)、[MCP 集成](../integrations/mcp.md) | `mcp/src/astrophoto_mcp/tools/`，只通过宿主和扩展公开 HTTP；重新生成工具参考 |

节点错误详情入口、任务面板、诊断对话框和通知属于用户可见前端；布局、控件和文案必须按 `comfy-frontend` 和 Feature `UI.md` 的用户确认流程处理。主 Agent 负责设计、实现和复核，不把设计判断委派给子代理。

## 2. 跨边界检查

### 错误与用户文案

1. 领域抛 `StorageError(code)`，生产码登记在 `astrophoto/core/error_catalog.py`；未知码不能伪装成已知业务错误。`message` 只作短英文诊断，不作为前端主文案。
2. 节点包装层使用 `AstroPhoto/<CODE>: <≤200 字符摘要>`，原始外部输出留在诊断路径，不拼接首屏异常。
3. 用户文案统一为 `errors.<CODE>`，中英文同时维护。公共前端只能拥有共享词条；Siril 专属词条由 Siril Bundle 合并到同一命名空间。
4. 真的无法确定文案时回退 `errors.unknown`，不要显示裸键、内部英文或伪造“已停止/未修改”。
5. 同步调用方、HTTP/节点契约、测试和文档；不要把旧的 `storage.errors`、`assetLibrary.errors` 或 `siril.states` 错误词条重新加回。

### 双语

- 新增 `t('literal')` 时同时检查公共字典和适用的 Bundle 字典；新词条必须中英文非空且键对称。
- 动态键（如 `t('storage.phases.' + phase)`、`errorText(t, code)`）不能靠静态扫描证明完整，必须由组件测试、状态矩阵或真实宿主预览覆盖。
- 节点参数、枚举和节点显示名使用 `LocalizedText`/注册表生成；不要在前端硬编码一套节点翻译。
- 语言切换后重新读取；不要缓存某一语言下的最终文案。

### 结构化日志

- 复用 `astrophoto.system.runlog` / MCP `runtime.runlog`。事件名、`source`、`phase`、`outcome` 和关联 ID 按[诊断契约](../architecture/diagnostics.md)选择。
- 只写白名单字段和可关联 ID；不写请求/响应正文、凭据、素材内容、任意异常文本或完整路径。
- 高频成功轮询走 `RouteSpec.quiet`；失败、拒绝和慢请求仍要留下证据。
- 日志字段拼错会被白名单静默丢弃，因此新增字段时同步更新白名单、文档和测试，而不是只写调用点。
- 跨进程不能可靠关联时保留各进程的实际 ID，不伪造同一个 trace。

### 通知、局部反馈与去重

- 成功 4 秒、警告 8 秒、需要用户处理的错误持续到关闭；`info` 默认 4 秒。调用 `notifyHost`；只有持续进度或待用户确认的 `info` 可显式使用 `Infinity`，并必须由拥有者清除。
- 同任务/页面同错误只保留一条；成功清除同任务旧错误；同一条件由多个控件报告时合并为一条。
- 普通表单保存优先原处反馈；后台任务、跨页面操作和重要不可逆操作才发成功通知。
- Agent 导入只在任务面板已打开且已观察到该任务时发送成功通知；重开页面不补发。
- 错误详情先给可执行动作；没有真实重试时不要伪造重试按钮。

### 长任务、进度、取消与历史

- 只有实际异步、可恢复或需要回查的操作才建模为任务；同步查询和短请求不要套任务框架。
- 进度只来自服务端回执的 `processed/total` 或明确阶段；没有总量就显示阶段，不显示假百分比。
- 只有后端提供真实取消能力时才显示取消；`cancel_requested` 不等于终态，终态 `cancelled` 才能说已取消。
- 任务面板、业务页局部进度和持久摘要读同一回执；清除面板展示不删除持久摘要。
- 成功详情 30 天、失败/部分成功 90 天；仍需恢复、重试、清理或结果未确认的任务不精简。改历史规则时同步 [存储领域](../domains/storage.md) 和隔离数据根测试。

### 诊断与隐私

- 默认诊断导出不包含完整路径、请求/响应正文、素材内容、业务数据库或工作流 JSON；新增日志字段要核对是否会被导出。
- 原始外部工具输出必须用户显式勾选并确认，默认关闭；提示可能包含路径和文件名。不要用“默认脱敏”误导用户认为所有自由文本都已清除。
- 单次导出 25 MiB 上限；服务端完成整个归档后才下载，失败不产生半文件。
- ComfyUI 自带 “Show report” 是另一项功能，可能包含服务器日志、启动参数和工作流；扩展不能控制或宣称其已脱敏。

### 资源与文件

- 打开/创建的进程、线程、WebSocket、AbortController、Blob URL、DOM 监听器和临时目录由创建者释放；节点 Widget 的 `onRemove`/Vue `onUnmounted` 必须覆盖正常关闭和异常路径。
- 受管文件、源文件和节点结果的所有权按[工作流](../domains/workflow.md)和[存储](../domains/storage.md)处理；不要把完整路径写入默认错误首屏或普通日志。
- 不要把临时状态放进全局长期缓存；需要跨调用复用的状态必须有明确所有者和失效方式。

## 3. 可直接参考的现有例子

### 例 1：新增一个用户可见错误

以 Siril 运行失败为例：

- 后端在抛出点使用稳定码，例如 `StorageError("SIRIL_RUN_FAILED", "Siril reported an error while running this step.")`；码由 `astrophoto/core/error_catalog.py` 分类，HTTP/日志级别由表驱动。
- 节点包装层自动加 `AstroPhoto/SIRIL_RUN_FAILED: …` 前缀；不要把原始输出拼进消息。
- 前端通过 `errorText(t, code)` 取 `errors.SIRIL_RUN_FAILED`；公共前端只在共享字典有该码时维护，Siril 专属码放在 Siril Bundle。
- 为错误码、两种语言的非空值、节点短消息和真实调用方补测试；如果错误码是动态拼接，额外写行为测试，不能只依赖静态码表。

入口：[错误目录](../../astrophoto/core/error_catalog.py)、[节点包装](../../astrophoto/workflow/node_definition.py)、[错误文案](../../frontend/src/i18n/errorText.ts)、[词条测试](../../tests/packaging/test_error_catalog_translations.py)。

### 例 2：新增一次长任务

以导入/迁移任务为现有参照：

- 持久任务拥有 `operation_id`、`phase`、`receipt.processed/total`、`created_ns`、`finished_ns`、`cancel_requested`；失败保留 `error.code`，部分完成用真实计数。
- 后端只声明真实具备的能力；前端 `canCancelTask`/重试/继续入口按回执显示，不根据业务名称猜测。
- 任务面板读服务端回执；成功通知 4 秒，失败/部分按错误矩阵处理；面板清除只影响当前会话显示。
- 如果操作同步完成且无需回查，直接返回结果并原处反馈，不要为了统一 UI 建一个空任务。

入口：[任务面板](../../frontend/src/features/tasks/TaskPanel.vue)、[任务状态](../../frontend/src/features/tasks/taskState.ts)、[操作调度](../../astrophoto/storage/operations.py)、[历史精简](../../astrophoto/storage/history.py)。

### 例 3：新增一次需要诊断的操作

以 Siril 处理为例：

- 在处理开始/结束记录 `siril.run`，只写 `run_id`、`outcome`、`error_code`、`duration_ms`、`source="host.siril"` 等白名单字段；原始输出通过 `store_diagnostic(run_id, text)` 写入独立文件。
- 失败异常只带稳定码、短消息和必要结构化 `details`（例如 `run_id`）；不把 stdout/stderr 或完整路径放进异常。
- 导出时由 `diagnostics.build` 按范围筛选、默认脱敏；`include_raw_output` 必须同时 `raw_acknowledged`。
- 用隔离日志测试验证路径/敏感键、tuple/set、raw 二次确认、无匹配和超限；真实宿主抽查只能证明样本，不证明所有历史格式。

入口：[诊断构建](../../astrophoto/system/diagnostics.py)、[诊断对话框](../../frontend/src/features/diagnostics/DiagnosticsDialog.vue)、[日志写入](../../astrophoto/system/runlog.py)、[诊断测试](../../tests/integration/test_diagnostics.py)。

## 4. 自动检查：阻断与人工

### 当前阻断门禁

在仓库根执行，CI 运行同一组检查：

```sh
uv run ruff check astrophoto extension nodes mcp/src mcp/tests scripts tests __init__.py
uv run pytest tests/nodes tests/backend
uv run pytest tests/integration -m "not host"
uv run pytest tests/packaging
uv run pytest -c mcp/pyproject.toml mcp/tests
pnpm -C frontend typecheck
pnpm -C frontend lint
pnpm -C frontend test
pnpm -C frontend check:build
pnpm -C frontend check:proxy
```

新增的可靠门禁：

- `tests/packaging/test_frontend_translation_keys.py`：公共前端和 Siril Bundle 中**字面量** `t()`/`$t()`/`i18n.global.t()` 键在 en/zh 均存在且非空。它不能证明动态键、运行时拼接或后端返回的未知码。
- `tests/packaging/test_mcp_boundary.py`：整个 `mcp/src` 不导入 `astrophoto`/`extension`；SQLite/SQLAlchemy 只允许 MCP 自有的 `runtime/task_origins.py` 任务来源索引。它不能证明运行时没有绕过或每个工具都正确使用 API。
- `tests/packaging/test_error_catalog_translations.py`：登记的生产错误码都有 en/zh 非空文案，旧命名空间不复活。
- `tests/backend/test_error_catalog.py`：扫描字面量 `StorageError("...")` 首参并校验传输类别；动态码和 `mcp/src` 自有码不在这一证明范围内。
- `tests/backend/test_runlog.py`：未知/敏感字段不写入；它证明当前白名单行为，不证明所有新字段都被人工归类。

### 需要人工审查或真实环境验证

| 内容 | 原因 | 验收方式 |
| --- | --- | --- |
| 通知时长、去重、局部反馈和窄布局 | 交互/产品判断，静态检查会锁定实现细节 | 组件场景测试 + 用户真实宿主预览 |
| 动态翻译键和运行时错误码 | 键由状态/后端数据决定，无法可靠枚举 | 状态矩阵组件测试 + 真实错误路径 |
| 日志新增字段是否属于敏感信息 | 需要理解业务语义和隐私边界 | 变更审查 + 诊断样本抽查 |
| 取消是否真实生效、进度是否真实 | 依赖后端和外部进程 | 隔离集成 + 真实 Siril/任务 |
| 真实宿主节点关联、Widget 布局、焦点 | 宿主运行时行为 | 8188 真实宿主用户预览 |
| MCP 客户端连接/角色/提示词 | 协议实现依客户端版本而异 | 真实 MCP 客户端实测 |
| 非 Windows、7 天日志容量、历史格式 | 当前环境不具备完整条件 | 明确记录未验证，不声称通过 |

## 5. 完成定义

一个新增功能至少应说明：

1. 适用哪些规则，哪些规则不适用及原因。
2. 用户可见行为是否已获得确认，界面是否需要用户预览。
3. 错误码、中英文文案、日志事件、通知/局部反馈和任务状态的归属。
4. 数据/文件所有权、取消/恢复/清理和隐私边界。
5. 运行了哪些源码、单元、组件、隔离集成、真实宿主、真实 Siril 或真实 MCP 检查；未运行什么。
6. 长期契约变化是否同步实现、调用方、测试和权威文档；一次性证据是否留在 Feature。

没有自动检查能证明“全项目文案正确”或“所有真实客户端已兼容”。遇到缺口时先补可靠的行为测试或明确的人工验收项，不用宽泛字符串扫描、固定 sleep、删除断言或跳过测试制造通过。
