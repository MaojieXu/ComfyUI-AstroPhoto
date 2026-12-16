# Step 09 · 清理内部传输并完成阶段验收

> 综合审查后按[审查整改开发计划](plan-03-review-remediation.md)执行。Step 08 承接项目节点实际路径、单宿主直连简化与 Workflow 测试，Step 09 复核并清理旧传输。与早期计划冲突时以最新用户决策为准。

> [最新 D3](log.md) 已改选 C。单用户、单 Agent、单宿主。Step 01–07 的实例比对和跨实例拒绝用例仅作历史记录，后续交付取消 MCP 运行实例及存储实例身份验证。

> 自 Step 07 起，Pi 只实现指定步骤的业务代码，完成后在聊天中交接。Codex 负责测试编写与适配、全量回归、修复复测、独立审查、文档和验收。提交须经用户授权。详见[单步实施指南](guide_prompt-implementation.md)。 §5 中的额外验证、审查、回退和提交说明供 Codex 验收时使用。

- 依赖：[Step 08](step-08.md)。工具：全量复核（59 个逐一核销）。
- 目标：删除「只为 MCP 内部 HTTP 存在」的机制，交付第一阶段的最终清单、对照与验证证据。不发布、不归档。
- 范围为实施 Step 00 之前的 HEAD 到本步拟提交差异。审查时包含新增文件，提交后用实际哈希复核。

## 1. 业务行为

本步结束后保留工具名、公开 API 和已确定的协议。业务自调用应在 08 就已归零，本步删除传输残余。通过拦截和路由计数核验，不能用日志里没有 `http.request` 单独证明。

### 1.1 谁做什么

| 角色 | 操作 | 期望结果 |
| --- | --- | --- |
| 维护者 | 逐个消费者核对镜像路由、前缀、实例头 | 每个被删机制都有「无消费者」证据；每个保留机制都有「仍有消费者」证据 |
| 维护者 | 真实宿主与自动化分别留证 | 59 个工具自动调用核销，真实客户端全发现并按 §5.2 验关键链，不能将抽测报成全量实机执行 |
| 维护者 | 按发行指南验证 | 清单、构件、干净安装、离线发现通过；不发布 |
| 审查者 | 对比第一阶段起止差异 | 九步遗留项逐条核销 |

### 1.2 保留与删除的判定

| 机制 | 当前消费者 | 处置 |
| --- | --- | --- |
| 镜像路由（`api/routes.py` 的 `private_prefix` 注册） | 仅 `mcp/api/http.py` | 删除 |
| 仅镜像使用的 `_private_allowed`、拒绝分支和 `RUNTIME_VERIFIED` 特权 | 私有路由 | 零消费者后删除。`X-AstroPhoto-Agent` 在 `api/security.py`、`workflow/canvas/routes.py`、`host/mcp_runtime.py` 仍有公开用途，保留及测试 |
| `runtime.mcp_route_prefix`（`host/bootstrap.py`） | 同上 | 删除 |
| `mcp/api/http.py` 的 `_PrivateRouteFilter` 日志脱敏 | 只为私有前缀存在 | 随文件删除 |
| `mcp/api/status.py` 的 `inspect_host` | 核对剩余调用者和测试 | 移除仅为回调服务的网络探测。`protocol/binding.py` 已于 01 建立，保留仍在用的协议状态 |
| `X-AstroPhoto-Instance-ID` / `X-AstroPhoto-Runtime-ID` 请求头校验（`dispatch.py`、`native_handler`） | 公开 HTTP 与浏览器仍使用；外部脚本可能依赖 | **保留**，文档说明其面向公开入口 |
| 公开 HTTP 路由（127 条中的业务路由） | 浏览器、节点、预览、Siril | **保留** |
| `mcp/api/` 的模型、视图与协议校验 | 各域仍在使用 | 按符号删除 HTTP 专属实现，不以目录清空为验收条件 |
| `mcp/config.py` 的 `direct_url` | 工具注册分支 | 保留（决定是否注册业务工具） |

### 1.3 失败与恢复

| 场景 | 处理 |
| --- | --- |
| 发现某机制仍有消费者 | 不删；记录消费者与新归属，列入遗留项 |
| 公开 HTTP 冒烟失败 | 停在本步，修复后重跑；不得用「MCP 能用」代替 |
| 构件/安装验证失败 | 停在本步；按发行指南的失败恢复处理，不改业务代码掩盖 |
| 真实客户端不可用 | 记录阻塞项与已覆盖的替身范围；不得标记为通过 |

## 2. 文件变化

### 2.1 复核与交付物

| 文件 | 内容 |
| --- | --- |
| `mcp/protocol/binding.py` 及管理域调用方 | 复核 Step 08 已完成的实例号移除、操作号查询及业务对象确认，清除旧传输残留 |
| `docs/modules/mcp.md` 的「第一阶段结果」小节 | 最终工具清单、通道说明、公开能力清单 |
| `.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/implementation-report.md` | 本步证据及前九步实际路径变化、验证、审查和遗留项 |

### 2.2 修改

| 文件 | From → To |
| --- | --- |
| `src/astrophoto/api/routes.py` | 删除 `private_prefix` 注册分支、`_private_allowed`、`_private_rejection`、`_private_rejections`、`_PRIVATE_REJECTED`；`register_routes` 只注册公开路径 |
| `src/astrophoto/api/security.py` | 删除 `RUNTIME_VERIFIED`（若仅私有入口使用） |
| `src/astrophoto/host/bootstrap.py` | 删除 `mcp_route_prefix` 生成与字段 |
| `src/astrophoto/mcp/server.py` | 去除 `route_prefix`、`HTTPSession` 及失去消费者的出站 transport，保留日志、连接中间件和服务注入。同步修改 `create_server` 和 `create_http_app` 及构件内嵌脚本 |
| `src/astrophoto/host/mcp_runtime.py`、`src/astrophoto/host/extension.py` | 同步删除构造参数和前缀透传，保留监听器准入、宿主地址、诊断关联及状态接口 |
| `scripts/release.py`、`tests/packaging/test_contents.py` | `required` 是最小必需集。核对新必需入口、打包候选和实际 ZIP。更新隔离加载脚本中的 `route_prefix` 参数 |
| `docs/api/inventory.json`、`scripts/api_inventory.py` | 复核离线工厂，核对公开 HTTP 路由与授权前选择的工具基线，存在契约差异时解释并重生成 |
| `tests/integration/test_mcp_runtime.py`、`tests/integration/test_diagnostics.py`、`tests/integration/test_http_dispatch.py` | 更新前缀、镜像拒绝断言。保留公开准入、未授权拒绝、路径脱敏和直接 HTTP 验证。不改 `tests/library_http_report.py` 分组或失败条件 |
| `docs/README.md`、`docs/architecture.md`、`docs/modules/mcp.md`、`.agents/skills/mcp-develop/SKILL.md` | 规则与实现一致性：不得再有「仅 equipment_get 例外」「走公开 HTTP」的过时表述 |
| `tests/mcp/protocol/connection/test_http_sessions.py`、`test_entry_handshake.py` | 私有前缀相关断言删除或改为公开入口断言 |

### 2.3 逐项决定去留

| 文件 | 原因 |
| --- | --- |
| `src/astrophoto/mcp/api/comfy.py`、`tests/mcp/runtime/host_binding/test_client.py` | `diagnose` 仍依赖 `PublicHTTP` 请求 ComfyUI 原生端点。保留诊断行为、前缀处理与测试，只从实现中剥离 AstroPhoto 自调用，不能连同 `http.py` 一起删掉 |
| `src/astrophoto/mcp/api/http.py`、`src/astrophoto/mcp/api/status.py` 的自调用部分 | 消费者归零后删除。剩余分页校验、协议状态和脱敏各按使用点保留 |
| `src/astrophoto/mcp/api/contracts.py`、`src/astrophoto/mcp/protocol/errors.py` | 保留仍使用的模型、确认和错误构造。删除前须有零入边与替代测试 |
| `src/astrophoto/mcp/discovery.py` 的 `diagnostics` 选项 | 没有工具不足以授权更改 Category 输入契约。保留，明确不计入六个有工具的分类 |

### 2.4 必须保留

`api/dispatch.py`（公开 HTTP 的唯一分派）、`api/security.py`（公开入口准入）、`mcp/server.py`（FastMCP 装配）、`host/mcp_runtime.py`（监听器）、`workflow/canvas/routes.py` 的 WebSocket、`storage/lifecycle.py` 的租约与相位、`system/runlog.py` 的日志写入。

## 3. 函数设计

| 符号 | 变化 |
| --- | --- |
| `mcp/protocol/binding.py` 及管理域调用方 | 去除实例号传参和比对，仅检查服务可用性。导入任务按完整操作号查询，分页及确认保留操作与业务对象约束 |
| `binding._unavailable(status)` | 保持现有 5 段文案 |
| `api/routes.py:register_routes` | 只保留 `registrations = [(spec, BASE + spec.path, False)]` 一条路径；删除 `private` 包装 |
| `host/bootstrap.py` | 删除 `mcp_route_prefix` 及其实例化 |
| `mcp/server.py:create_server` | 退出旧 HTTP 客户端生命周期，保留 `runlog.lifespan()`、连接观察、断连清理与离线发现 |

## 4. 测试脚本与业务目标

| 脚本 | 用例 | 业务目标 | 断言 | 命令 |
| --- | --- | --- | --- | --- |
| `tests/packaging/*`（含 Step 00 新门禁） | 全部 | 清单、构件、文档、错误码、版本 | 全部通过；白名单与 inventory 一致 | `uv run pytest tests/packaging -q` |
| `tests/mcp/**`（含改写及新增脚本） | 全部 | MCP 协议与工具 | 无私有前缀依赖；握手与断连可用 | `uv run pytest tests/mcp -q` |
| `tests/integration/` 与 Siril 集成组 | 全部非 host | 公开 HTTP 与端到端 | 运行观察器并检查退出码 | 见 §5.2 |
| `tests/backend/**`（42 文件 390 函数） | 全部 | 后端规则 | 全部通过 | `uv run pytest tests/backend -q` |
| `tests/nodes/**`（4 文件 12 函数） | 全部 | 节点注册 | 全部通过 | `uv run pytest tests/nodes -q` |
| `src/astrophoto_software/siril/tests/**`（63 文件 247 函数） | 全部 | 软件树不受影响 | 收集数不变；CLI 守卫跳过数记录 | `uv run pytest src/astrophoto_software/siril/tests -q` |
| `tests/library_http_report.py` | 插件 | 5 组公开路由 | 参照 68/68，逐条检查实际成功响应，未覆盖集合为空 | 见 §5.2 |
| 真实宿主冒烟 | 手工 | 端到端 | 见 §5.2 | — |

新增断言：

- 确认旧镜像不再注册，私有标记不再放行请求。清除 MCP 专用实例头和验证链，保留本机来源、权限检查以及业务对象校验。单独核对公开 HTTP 的其他消费者。
- 59 个工具在真实 MCP 客户端上可用；`list_category_tools` 的 Schema 与 `docs/api/inventory.json` 一致。
- 公开 HTTP 冒烟按实际准入策略设置来源和请求头。`GET /status`、`POST /equipment/resolve`（提供名称）、`GET /catalog/assets`、`GET /workflow/status`（传本轮 request_id 或 task_id），均带 `/astrophoto/v1` 前缀。

## 5. 独立交付

### 5.1 实施顺序

1. 逐个消费者核对表（§1.2）落成清单，标注证据。
2. 删除镜像路由与私有关卡；跑 `tests/mcp` 与 `tests/integration`。
3. 复核 `protocol/binding.py` 的消费者。仅删除已完成替换的内部 HTTP 实现与前缀传递。
4. 同步 `scripts/release.py` 白名单与 inventory；重生成文档。
5. 全量测试 + 真实宿主冒烟 + 发行验证（不发布）。
6. Codex 独立审查第一阶段起止差异；写 `implementation-report.md`。

### 5.2 验证命令

以下为定向检查，另须完成[全量检查](test-matrix.md#1-全量收集范围)与[统一闭环](plan-01-delivery-steps.md#每个-step-的交付条件)。

```sh
uv run pytest -q
uv run ruff check src tests scripts __init__.py
pnpm -C src/frontend typecheck && pnpm -C src/frontend lint && pnpm -C src/frontend test
uv run python -m pytest tests/integration src/astrophoto_software/siril/tests/integration -m "not host" -p tests.library_http_report --library-http-report .artifact/mcp-integration/http.json -q
pnpm -C src/frontend check:build
pnpm -C src/frontend check:proxy
pnpm -C src/frontend check:design
uv run python scripts/release.py check
uv run python scripts/release.py registry
uv run python scripts/release.py artifacts --registry dist/registry.zip
```

真实宿主（8188）：

1. 启动宿主，打开 AstroPhoto 面板与一个工作流页面；
2. 用绑定的真实 MCP 客户端执行四个发现入口，核对六类、59 个业务名及签名。沿 Step 01–08 的代表场景验证设备、素材、导入凭据、项目、画布、提交回查与产物。分别列出实调、仅发现和未验证名称。破坏性操作只用隔离测试对象并遵循确认流程。
3. 断开客户端后重连，确认会话状态正常；
4. 按 §4 的输入与权限核对四个公开请求及越权拒绝。
5. 比对 `mcp.tool` 记录、传输拦截和路由命中，独立列出原生队列与页面请求。

发行验证仅用本地构件。解压至隔离安装目录，用隔离解释器断言模块路径来自该目录，验证离线发现不打开库。按[发行与安装](../../../../../docs/development.md#发行与安装)核对依赖与宿主装配，不执行版本变更、锁更新或发布。

### 5.3 独立审查重点

- 删除的每一项是否真的没有消费者（含测试、脚本、文档、前端引用）。
- 核对 59 个工具均无运行或存储实例身份比对。覆盖未就绪、操作号错误、目标错配和确认失效。
- `registry_files()` 候选、`check_registry` 的必要文件/排除规则和实包是否一致，隔离进程是否从实包导入。
- 59 个工具是否都具有自动化调用证据，真实发现和各关键链证据是否单列。不得只跑发现或只跑替身。
- 遗留项是否都有原因、影响与承接方（不能只写「后续处理」）。

### 5.4 停止条件与回退

- 停止：任何删除项仍有消费者、公开准入异常、HTTP 漏覆盖、构件缺失或已执行的必要检查失败。外部实机条件缺失按[验收分工](guide_prompt-implementation.md#当前分工)登记待补验，最终报告分列工程结果和未验收项。
- 回退应恢复本步完整配套的注册、装配、协议、清单、门禁和文档。核对 Step 08 的服务仍可独立运行，不得单独恢复旧镜像或开启隐式回退。

### 5.5 提交

- 消息：`Remove the MCP internal HTTP transport`
- §2 逐路径核对，勿直接暂存 `mcp/` 或 Feature 整目录。提交前完成本步复核和阶段整体复核。
- 提交后：等待用户决定后续（第二、三项 Feature 的启动与本 Feature 归档），不推送、不归档。
