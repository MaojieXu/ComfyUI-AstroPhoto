# AstroPhoto Python 结构量化报告

范围：`astrophoto/`、`extension/`、`mcp/src/astrophoto_mcp/`（排除 `__pycache__`）。命令：`find`/`wc -l`/`rg`/`git log`。只读，未修改任何文件。

规模汇总：`astrophoto` 174 个 py / 21871 行；`extension` 104 个 py / 14497 行（另有 1 个 ts）；`mcp/src/astrophoto_mcp` 69 个 py / 4244 行；三者共 347 个 py / 40612 行。参考量级：`tests/` + `mcp/tests/` 174 个 py / 29431 行；`frontend/src` 86 个 ts + 28 个 vue / 9624 行。

## 1) 目录职责表

### 1.1 包与目录（职责取自各文件首行 module docstring，已抽样打开确认）

| 路径 | 职责 | py/ts 文件数 | 行数 |
| --- | --- | ---: | ---: |
| `astrophoto/__init__.py`, `astrophoto/app.py` | 组合根：`AstroPhotoRuntime` 在存储运行时上绑定素材/设备/导入服务（`astrophoto/app.py:1`） | 2 | 86 |
| `astrophoto/api/` | `contract.py` 公共 HTTP 契约、`dispatch.py` 绑定 aiohttp、`routes.py` 注册与鉴权、`security.py` 单用户回环边界 | 6 | 929 |
| `astrophoto/assets/`（直接） | `fits.py` FITS 读取、`change_log.py` 变更记录、`library_rules.py` 标识符规则、`pagination.py` 分页 | 5 | 313 |
| `astrophoto/assets/catalog/` | 分类、校准与子帧；`queries`/`writes`/`service`/`schemas`/`routes`/`rules`/`planning`/`selections` | 9 | 1771 |
| `astrophoto/assets/direct_imports/` | 浏览器直传租约、检查点与文件发布 | 6 | 1053 |
| `astrophoto/assets/groups/` | 导入组与成员链接、跨工作区分布；无独立路由 | 3 | 52 |
| `astrophoto/assets/imports/` | 宿主路径导入规划、发布与作业恢复 | 7 | 1147 |
| `astrophoto/assets/library/` | 文件登记、定位、受管删除/改名、正式结果收录 | 19 | 2264 |
| `astrophoto/assets/projects/` | 项目树、逻辑节点、引用 | 7 | 794 |
| `astrophoto/core/` | `config`/`paths`/`errors`/`error_catalog`/`clock`，与传输和 ComfyUI 无关 | 6 | 333 |
| `astrophoto/database/` | SQLite 表、会话、健康检查（SQLAlchemy） | 6 | 609 |
| `astrophoto/equipment/` | 设备与光学组合；`devices/`、`trains/` 各自 `queries`/`writes`/`service`/`schemas`/`routes` | 23 | 1089 |
| `astrophoto/host/` | V3 装配、Bundle 契约、扩展开关、事件、画布桥、MCP 监听器、队列读取、节点宿主适配 | 15 | 1124 |
| `astrophoto/storage/` | 数据根开库/关闭状态机、工作区、容量、路径校验、缓存、作业租约、节点结果、重置/重建 | 24 | 6202 |
| `astrophoto/system/` | 宿主状态、能力、诊断事件与 SQLite 写入线程、会话运行日志、启动日志 | 9 | 1465 |
| `astrophoto/workflow/`（直接） | `node_definition.py` 节点声明、`results.py` 提示词内结果持有 | 3 | 440 |
| `astrophoto/workflow/canvas/` | 在线画布命令与回执 | 5 | 462 |
| `astrophoto/workflow/execution/` | 工作流文件命令、任务回执、输入/输出收集与失败提取 | 7 | 686 |
| `astrophoto/workflow/preview/` | 预览声明、渲染、文件缓存、拉伸 | 12 | 1052 |
| `astrophoto/software/` | 空目录（仅 `__pycache__`），`git ls-files` 无内容 | 0 | 0 |
| `extension/__init__.py` | 一行 docstring（"product bundles assembled by the extension entry point"） | 1 | 1 |
| `extension/core/` | 内置节点 Bundle、`_dependencies.py` 双包根解析 | 3 | 41 |
| `extension/core/nodes/` | 5 个通用节点声明 + `registry.py` 显示顺序 | 7 | 262 |
| `extension/siril/` | Siril 软件探测、CLI 会话、命令表、预览、处理、结果发布 | 26 | 5078 |
| `extension/siril/nodes/` | 67 个业务节点，每文件一节点（83–392 行） | 67 | 9115 |
| `extension/frontend-entry.ts` | 前端 Bundle 装配（1 个 ts） | 1 | — |
| `mcp/src/astrophoto_mcp/`（直接） | `server.py` 唯一 FastMCP 工厂、`config.py`、`discovery.py` 渐进发现 | 4 | 225 |
| `mcp/.../api/` | HTTP 客户端与视图（`http`/`errors`/`canvas`/`status`/`workflow`），下含 `equipment`/`library`/`projects` | 20 | 1497 |
| `mcp/.../operations/` | 只组合协议与 API 调用；下含 `equipment`/`library`/`projects` | 16 | 980 |
| `mcp/.../protocol/` | 分页句柄、会话、确认状态机、错误、命名、注解 | 8 | 218 |
| `mcp/.../runtime/` | 连接注册、MCP 事件 sink、任务来源索引 | 4 | 518 |
| `mcp/.../tools/` | 工具声明（`canvas`/`equipment`/`projects`/`workflow`/`node_tuning`），下含 `library`/`schemas` | 17 | 806 |

### 1.2 目录深度与文件数分布

深度（相对仓库根，按路径段数）：2 段 3 个、3 段 113 个、4 段 166 个、5 段 38 个、6 段 27 个。最深的 py 位于 `astrophoto/assets/<domain>/` 与 `mcp/src/astrophoto_mcp/<layer>/<domain>/`（5–6 段）。

按目录的 py 文件数（>10）：`extension/siril/nodes` 67、`extension/siril` 26、`astrophoto/storage` 24、`astrophoto/assets/library` 19、`astrophoto/host` 15、`astrophoto/workflow/preview` 12、`astrophoto/equipment` 10。

单文件行数分布：≤50 行 111 个、51–100 行 95 个、101–200 行 88 个、201–300 行 28 个、301–500 行 17 个、>500 行 8 个。

单文件行数 top 20：

| # | 文件 | 行数 |
| ---: | --- | ---: |
| 1 | `extension/siril/previews.py` | 1060 |
| 2 | `astrophoto/storage/reset.py` | 778 |
| 3 | `astrophoto/assets/imports/service.py` | 705 |
| 4 | `astrophoto/storage/lifecycle.py` | 670 |
| 5 | `astrophoto/assets/direct_imports/service.py` | 659 |
| 6 | `extension/siril/processing.py` | 557 |
| 7 | `astrophoto/system/log_events.py` | 552 |
| 8 | `astrophoto/storage/node_results.py` | 509 |
| 9 | `astrophoto/api/dispatch.py` | 498 |
| 10 | `astrophoto/storage/locations.py` | 447 |
| 11 | `astrophoto/assets/catalog/queries.py` | 446 |
| 12 | `astrophoto/assets/catalog/schemas.py` | 426 |
| 13 | `astrophoto/system/runlog.py` | 403 |
| 14 | `astrophoto/storage/operations.py` | 395 |
| 15 | `astrophoto/storage/runtime.py` | 393 |
| 16 | `extension/siril/nodes/light_curve.py` | 392 |
| 17 | `extension/siril/nodes/registration.py` | 372 |
| 18 | `extension/siril/session.py` | 367 |
| 19 | `extension/siril/command_presentation.py` | 366 |
| 20 | `extension/siril/nodes/platesolving.py` | 352 |

`def` 最密集：`astrophoto/storage/reset.py` 50、`extension/siril/previews.py` 42、`astrophoto/storage/node_results.py` 33、`astrophoto/storage/lifecycle.py` 33、`astrophoto/assets/catalog/queries.py` 32。

### 1.3 跨包 import 邻接表

外部绝对导入 `from astrophoto.<x>`：仅出现在 `extension/` 的 17 处，全部集中在 `extension/core/_dependencies.py`（5 条）与 `extension/siril/_dependencies.py`（12 条）；`extension/siril/nodes/*`、`extension/core/nodes/*` 一律经 `from .._dependencies import ...`（例：`extension/siril/nodes/asinh.py:6`）。计数：workflow 6、host 3、storage 2、core 2、assets 2、system 1、api 1。

`mcp/src/astrophoto_mcp` 内 `from astrophoto` / `import astrophoto` 计数为 0；唯一跨向是 `astrophoto/host/mcp_runtime.py:154-155` 在函数体内 `from astrophoto_mcp.server import create_http_app` 与 `from astrophoto_mcp.runtime.connections import ConnectionRegistry`，并在 `:180` 用 `ModuleNotFoundError.name.startswith("astrophoto_mcp")` 区分缺依赖。

包内相对导入（按点号层级解析顶层包归属；含 `import` 行多次导入同一模块的重复计数）：

| 源 → 目标 | 次数 | 证据示例 |
| --- | ---: | --- |
| `assets → assets` | 68 | `astrophoto/assets/library/result_intake.py:5-9` |
| `assets → core` | 47 | `astrophoto/assets/library/locations.py:6` |
| `assets → database` | 39 | — |
| `assets → storage` | 34 | `astrophoto/assets/library/result_intake.py:5-9` 引 `storage.import_planner/manager/paths` |
| `assets → api` | 14 | 全部为 `...api.contract`（`astrophoto/assets/catalog/schemas.py:12` 等） |
| `assets → system` | 8 | — |
| `assets → equipment` | 5 | — |
| `storage → core` | 34 | `astrophoto/storage/node_results.py:16` |
| `storage → database` | 14 | — |
| `storage → system` | 4 | — |
| `storage → api` | 2 | `astrophoto/storage/routes.py:5`, `astrophoto/storage/schemas.py:7` |
| `storage → host` | 1 | `astrophoto/storage/routes.py:6` (`..host.native_dialog`) |
| `workflow → core` | 20 | `astrophoto/workflow/node_definition.py:7` |
| `workflow → storage` | 13 | — |
| `workflow → api` | 11 | — |
| `workflow → assets` | 6 | — |
| `workflow → host` | 4 | `astrophoto/workflow/execution/routes.py:13` (`HostQueue`) |
| `workflow → system` | 2 | — |
| `equipment → equipment` | 23 | — |
| `equipment → core` | 12 | — |
| `equipment → api` | 6 | — |
| `equipment → database` | 6 | — |
| `equipment → assets` | 2 | — |
| `equipment → system` | 2 | — |
| `host → core` | 7 | — |
| `host → api` | 6 | `astrophoto/host/extension.py:11` |
| `host → system` | 5 | `astrophoto/host/extension.py:12-13` |
| `host → storage` | 4 | — |
| `host → workflow` | 2 | — |
| `host → assets` | 1 | — |
| `host → extension` | 1 | `astrophoto/host/extension.py:10` (`...extension.core.bundle`) |
| `system → core` | 7 | `astrophoto/system/status.py:5` |
| `system → api` | 2 | `astrophoto/system/routes.py:6` |
| `system → host` | 1 | `astrophoto/system/status.py:6` (`..host.compatibility`) |
| `system → storage` | 1 | `astrophoto/system/schemas.py:8` |
| `database → core` | 6 | — |
| `database → assets` | 1 | `astrophoto/database/manager.py:23` (`..assets.change_log`) |
| `database → equipment` | 1 | `astrophoto/database/manager.py:24` |
| `api → core` | 5 | — |
| `api → system` | 4 | `astrophoto/api/routes.py:14` |
| `api → workflow` | 2 | `astrophoto/api/routes.py:15-16` |
| `api → storage` | 1 | `astrophoto/api/routes.py:13` |
| `api → api` | 1 | — |
| `core → *` | 0 | `astrophoto/core/*` 只依赖自身 |

### 1.4 `__init__.py` 导出面

40 个 `__init__.py` 共 72 行。38 个只含一行 docstring（1 行）；例外：`astrophoto/storage/__init__.py`（5 行，`__all__ = ["StorageRuntime"]`）、`astrophoto/database/__init__.py`（5 行，`__all__ = ["DatabaseManager"]`）、`astrophoto/assets/imports/__init__.py`（3 行，常量 `MAX_FILES = 10_000`）、`mcp/src/astrophoto_mcp/__init__.py`（7 行，从 `pyproject.toml` 读 `__version__`）、`mcp/.../tools/library/__init__.py`（17 行，`register_library()` 依次调用 5 个注册函数）。

`__all__` 共 7 个文件：`astrophoto/storage/__init__.py`(1)、`astrophoto/database/__init__.py`(1)、`astrophoto/storage/paths.py`(11)、`astrophoto/workflow/node_definition.py`(5)、`extension/core/_dependencies.py`(16)、`extension/siril/_dependencies.py`(18)、`extension/siril/node.py`。其余模块靠直接 import 具体符号使用。

### 1.5 同名概念分散（按文件名统计）

同 basename 出现次数：`__init__` 40、`schemas` 14、`routes` 14、`writes` 9、`service` 9、`queries` 9、`errors` 5、`deletion` 4、`views` 3、`pagination` 3、`models` 3、`config` 3、`client` 3、`calibration` 3、`workflow` 2、`tree` 2、`subframes` 2、`status` 2、`session` 2、`selections` 2、`runlog` 2、`rules` 2、`registry` 2、`projects` 2、`payloads` 2。

实际打开的职责差异：

| 名称 | 位置 | 实际职责 |
| --- | --- | --- |
| `paths` | `astrophoto/core/paths.py:1` | `data_home()`、`checked_path()`、`rename_noreplace`、`retry_windows_file_operation` |
| `paths` | `astrophoto/storage/paths.py:1-16` | 卷/重叠/`safe_join_workspace`，并 re-export `core.paths` 的 3 个函数（`__all__` 11 项） |
| `config` | `astrophoto/core/config.py` | `AppConfig`、JSON 原子读写、预览倍率校验 |
| `config` | `astrophoto/storage/config.py` | Pydantic 化的 `StorageSettings` 校验与带修订号写入 |
| `config` | `mcp/src/astrophoto_mcp/config.py` | MCP CLI/HTTP 地址解析 |
| `locations` | `astrophoto/storage/locations.py:1` | 工作区身份、登记、写入协调（含 `FileLock`、SQLAlchemy） |
| `locations` | `astrophoto/assets/library/locations.py:1` | 已登记文件的解析与保持身份的迁移（`AssetService`） |
| `runlog` | `astrophoto/system/runlog.py:1` | 宿主侧会话诊断事件、关联与 `Correlation` |
| `runlog` | `mcp/.../runtime/runlog.py:1-6` | MCP 事件经 `event_sink` 交给宿主，自身不写文件 |
| `errors` | `astrophoto/core/errors.py`、`astrophoto/api/errors.py`、`astrophoto/equipment/http_errors.py`、`mcp/.../api/errors.py`、`mcp/.../api/library/errors.py`、`mcp/.../protocol/errors.py` | 分别为异常类型、HTTP 信封、校验错误翻译、客户端安全错误、库错误映射、工具错误 |
| `status` | `astrophoto/system/status.py:1`、`mcp/.../api/status.py` | 能力探测（不按目录推断可用性）/ MCP 侧状态 HTTP 探测 |
| `pagination` | `astrophoto/assets/pagination.py`、`astrophoto/equipment/pagination.py`、`mcp/.../protocol/pagination.py` | 领域分页 / 领域 keyset 分页 / 会话级分页句柄 |
| `rules` | `astrophoto/assets/catalog/rules.py`、`astrophoto/assets/library_rules.py`、`astrophoto/equipment/rules.py` | 分类比较规则 / 标识符 / 名称同一性 |
| `session` | `extension/siril/session.py`、`mcp/.../protocol/session.py` | Siril 命令会话 / MCP 连接作用域状态 |

职责重叠的实际观察（数据，不含判断）：`storage/import_planner.py`（规划导入目标）与 `assets/imports/service.py`（导入用例+发布）；`storage/node_results.py`（节点输出目录）与 `assets/library/result_intake.py:5-9`（把租约结果拷入受管工作区，直接消费 4 个 storage 模块）；`storage/aggregation.py:4`（汇集文件集合）与 `workflow/execution/inputs.py`；`system/` 与 `core/` 均有错误/状态相关模块，但 `core` 无 aiohttp/SQLAlchemy，`system` 依赖 `api.contract`、`host.compatibility`、`storage.schemas`。

## 2) 分层与边界规则

规则文件与原文要点（本仓库 `AGENTS.md` 139 行；宿主 `../AGENTS.md`（ComfyUI 根）另有全局工程规则）：

- `AGENTS.md`「架构与数据边界」：复用 ComfyUI 工作流/画布/节点注册/执行/模型路径；持久化由扩展业务服务管理；"V3 `on_load` 注册路由并装配生命周期，打开 AstroPhoto 面板后由前端调用开库 API，后端初始化存储。模块导入和节点执行不得初始化存储"；"MCP 只使用宿主和扩展的公开接口，不访问宿主内部实现或扩展业务库"。
- `AGENTS.md`「Python 开发」：`astrophoto/` 按领域与服务职责组织，"HTTP、节点及 MCP 入口负责各自的协议适配，不把领域规则散落到适配层"；边界校验、异常分层处理；独立 uv 环境。
- `AGENTS.md`「Feature 测试阶段」：业务实现阶段不写/不跑测试，Feature 闭环阶段补齐并跑全量。
- `docs/architecture.md:40-64`「模块职责与依赖方向」：开篇即"依赖只能指向下表「责任和可依赖的边界」列所描述的能力；跨层调用经公开接口"，逐行给出提供方/责任与边界/主要消费者（如 `astrophoto/core/`、`astrophoto/system/`：核心配置和错误类型归 core；宿主状态、能力与诊断记录归 system；`astrophoto/storage/`："存储不导入素材、设备模块"；`astrophoto/app.py`："唯一组合根"）。
- `docs/architecture.md:66-68`「素材与设备的调用边界」：`imports/` 宿主来源、`direct_imports/` 浏览器直传、`library/` 登记与定位、`catalog/` 分类与校准、`projects/` 项目树、`groups/` 导入组"没有独立路由"；"业务包的 `routes.py` 将方法、路径与适用的 Pydantic 模型绑定到处理函数……用例确定事务范围和失败后的处理"。
- `docs/architecture.md:72-76`「状态与数据所有权」、`:78-84`「校验、异常与资源责任」：宿主持有工作流/队列/画布；扩展持有业务库与工作区登记；"预期错误在知道其语义的边界转换，无恢复责任的层传播错误"；创建者释放自己持有的资源。
- `docs/README.md`「知识所有者」：同一规则只在一处维护，其他页面链接到该小节；架构/工程入口/模块/接口/诊断各有唯一所有者。
- `.agents/skills/mcp-develop/SKILL.md`「边界」：MCP 不得导入 `astrophoto` 或 `extension`、不得直接读写业务 SQLite/SQLAlchemy，"`tests/packaging/test_mcp_boundary.py` 会阻断"；不在 MCP 复制业务规则。
- `.agents/skills/http-develop/SKILL.md`「开发流程」：写清用户流程、HTTP 契约、事务与恢复责任；对写入同时核对回执与回读。
- `docs/modules/diagnostics.md:5-8`「错误契约」与「结构化日志」：`StorageError` 稳定 code + 结构化 details，`astrophoto/core/error_catalog.py` 登记类别/HTTP/日志级别；会话 JSONL 六字段（`timestamp/severity_text/source/event_name/body/attributes`），以 `astrophoto.system.runlog` 为唯一事件入口。

可机械执行的边界约束（`tests/packaging/`）：`test_mcp_boundary.py` 用 `ast` 断言 MCP 全部 py 不出现 `astrophoto`/`extension` 前缀导入，且 `sqlite3`/`sqlalchemy` 只允许出现在 `runtime/task_origins.py`；`test_library_architecture.py` 有 4 条断言：注册的 typed handler 不 import `astrophoto.database`/`sqlalchemy`/`sqlite3` 及领域 `*queries`/`*writes` 且不调用 `.session`、业务模块（非 `routes.py`）不 import `aiohttp`、`sqlalchemy.insert/update/delete` 与 `session.add/delete/merge/flush` 只在 `*writes.py`、`*writes.py` 不调用 `session/begin/commit/rollback`。另有 `test_api_inventory.py`、`test_error_catalog_translations.py`、`test_frontend_translation_keys.py`、`test_document_navigation.py`。

宿主侧约束（`../AGENTS.md`）：`comfy/` 只放模型与推理基础设施，产品级逻辑不得进入；接口契约不得为单一实现扩展返回形状；状态与能力标志由使用它的对象持有，不用 `getattr(child, ...)` 探测；禁止新增 `torch.no_grad`/冻结开关；禁止核心代码发起网络请求；节点用 V3 schema、`io.Autogrow`、可选输入按真实执行路径标记。

## 3) 代码风格要点

- **模块首行单行 docstring**：347 个 py 中 346 个第一条语句是 `"""..."""`；唯一例外 `astrophoto/assets/catalog/schemas.py`（首行 `from __future__ import annotations`）。docstring 描述职责与不变量，例：`astrophoto/storage/cache.py:1`"One active identity-checked cache. Only reserved cache entries can be cleared."。
- **按职责后缀切分模块**：领域内固定出现 `queries.py`（SQLAlchemy 读与投影）、`writes.py`（调用方事务内的写）、`service.py`（用例与事务边界）、`routes.py`（RouteSpec/Pydantic 绑定）、`schemas.py`（线缆契约）、`rules.py`/`selections.py`/`planning.py`（规则与解析）。`astrophoto/assets` 与 `equipment` 完全遵守该切分（见 1.1）。
- **命名**：目录=领域名词（`assets`/`equipment`/`storage`/`system`/`workflow`）；错误码 UPPER_SNAKE 集中在 `astrophoto/core/error_catalog.py`（`DENIED`/`NOT_FOUND` 等 frozenset + `spec_for`）；双语文本用 `LocalizedText(en, zh)`（`astrophoto/workflow/node_definition.py:17`）而非散落字符串；节点常量如 `DEFAULT_STRENGTH`/`CLIP_MODES` 置模块顶部（`extension/siril/nodes/asinh.py:10-16`）。
- **单文件规模**：实操上多为小文件（111 个 ≤50 行、95 个 51–100 行），但无硬上限：8 个文件 >500 行，最大 `extension/siril/previews.py` 1060 行、`astrophoto/storage/reset.py` 778 行。
- **单函数规模**：`AGENTS.md` P1 草稿条款写"函数只做一件事；约 40 行需要理由"，并声明"现有代码不一定符合，历史代码迁移方式待确认"。观察到的密集文件在 1.2 列出。
- **注释**：注释解释原因而非复述代码，例 `astrophoto/storage/import_planner.py` 的 Windows 名称长度分支、`astrophoto/core/paths.py:13`"neither branch creates, scans or opens the database"。无 TODO 堆积。
- **类型**：`Any` 仅出现在 7 个文件（`astrophoto/api/contract.py` 8 次、`astrophoto/system/log_events.py` 5 次等）；`from __future__ import annotations` 仅 15/347 个文件；`pyproject.toml` 配 `[tool.mypy] strict = true` 但未在本次运行验证。
- **格式**：`pyproject.toml` `[tool.ruff] line-length = 140`，`select = ["S102","S307","W293","F"]`，`inline-quotes = "double"`。实测 >140 字符行分布在约 80 个文件，最多为 `extension/siril/nodes/stacking.py` 33 行、`extension/siril/command_table.py` 29 行、`extension/siril/nodes/light_curve.py` 29 行、`extension/siril/nodes/registration.py` 26 行——即表格/元数据行不换行。
- **双包根适配**：`extension/core/_dependencies.py`、`extension/siril/_dependencies.py` 用 `if __package__ == "extension.siril": ... else: from ...astrophoto...` 两套 import，注释说明"never supports publishing Siril as a separate package"，并集中声明 `__all__`。
- **组合与注册**：`astrophoto/app.py` 是唯一组合根；节点注册靠显式元组：`extension/core/nodes/registry.py` `NODE_DEFINITIONS = (FILE_SOURCE, FOLDER_SOURCE, AGGREGATE, EXTRACT_FILES, COLLECT_RESULT)`、`extension/siril/registry.py` 逐条 import `DEFINITION` 形成 allowlist；HTTP 注册靠声明：`astrophoto/api/routes.py:41-60` 汇总各域 `routes()` 再 `contributed_routes(...)`。

## 4) 可迁移到 AstroPhoto 的做法

说明：本次只给出 AstroPhoto 与宿主规则两个参考面；下列均为已在局部成立、可向其他层推广的做法。成本按"改动文件数与回归面"估。

1. **用 `ast` 守卫测试固化 import 方向与写操作位置**（`tests/packaging/test_mcp_boundary.py`、`test_library_architecture.py`）。可把 1.3 表中的反向边（`database → assets`、`storage → host`、`system → host`）纳入断言集。
   成本：中（需定义允许边清单）；风险：断言过宽需维护、过窄会误报，重构时先改断言再改代码可能与"业务实现阶段不写测试"的规则冲突。
2. **单点组合根 + 运行时继承**（`astrophoto/app.py:19-48`：`AstroPhotoRuntime` 继承 `StorageRuntime`，在 `initialize` 里装配业务服务与恢复钩子）。
   成本：低（已有）；风险：组合根随领域增加变胖，现有 85 行已含 4 个服务 + 3 段恢复顺序。
3. **声明式路由 + 由注册结果生成接口清单**（`RouteSpec` + `tests/packaging/test_api_inventory.py`）。
   成本：低；风险：生成物与源码不一致时需重新生成步骤，`docs/api/` 漂移不报错。
4. **`__init__.py` 保持极薄、按需 re-export 单个门面类型**（38/40 个空包，仅 `StorageRuntime`、`DatabaseManager` 两个 re-export）。
   成本：低；风险：调用方需写全路径，跨包重定位时修改面更大。
5. **双包根解析集中到一个 `_dependencies.py`**（`extension/siril/_dependencies.py:1-30`）。
   成本：低；风险：两套分支需同步，`__all__`（16/18 项）与实际使用不同步时无自动检查。
6. **表格驱动的外部命令元数据**（`extension/siril/command_table.py` 212 行、`command_presentation.py` 366 行、`commands.py` 163 行；节点文件仅 83–392 行引用）。
   成本：中；风险：与 Siril 1.4.5 命令表绑定，升级需整表核对。
7. **Feature 记录 + `docs/README.md` 知识所有者表**（"同一规则只在一处维护"）。
   成本：低（流程）；风险：文档与代码差异只能人工核对，`test_document_navigation.py` 只覆盖导航有效性。

## 5) 不适合 AstroPhoto 的做法及原因

1. **宿主 `../AGENTS.md` 的 `comfy/` 专属规则**（ComfyAttention、`AttentionTensorContainer`、`comfy.model_prefetch` 集成、`pad_to_patch_size`、NVFP4/4-bit 检测只看第一维、禁止 `torch.no_grad` 等）：AstroPhoto 三包内无模型定义，`grep` 未见 `comfy_attention`/`pad_to_patch_size` 使用；照搬会引入与实现无关的条款。
2. **宿主"节点必须使用共享优化算子/不得自研内核"的强约束**：AstroPhoto 节点是"外部软件 CLI + 文件路径"契约（`extension/siril/processing.py`），不涉及张量算子，规则无可落地对象。
3. **双包根 `if __package__ == ...` 兼容分支**：`extension/core/_dependencies.py:8-27` 表明它是为"在 ComfyUI 内加载或被隔离测试顶层导入"两用而存在；若固定打包方式，两套 import 与两份 `__all__` 是纯维护成本。
4. **单文件 >500 行的集中式实现**（`extension/siril/previews.py` 1060、`astrophoto/storage/reset.py` 778 + 50 个 def）：与 `AGENTS.md` "一个业务领域可以包含多个职责清晰的文件"取向相反，不宜作为新增代码的模仿对象（观察结论，不作治理判断）。
5. **`astrophoto/software/` 空目录**：`git ls-files astrophoto/software` 为空，仅存 `__pycache__`；目录名与 `astrophoto/host`/`extension/siril` 的"软件适配"职责存在命名竞争，不建议沿用该占位。
6. **宿主 `execution.py` 式的大而全执行层**：AstroPhoto 的执行语义拆在 `astrophoto/workflow/execution/`（7 个文件 686 行）与宿主 `queue.py`+`HostQueue` 两处，合并会破坏 `docs/architecture.md:52` 对 `workflow/` 已声明的所有权。

## 6) 未核实事项

- 任务标题指向"参考项目"，但本次只给了 AstroPhoto 路径；第 4/5 节按"AstroPhoto 自身 + 宿主 `../AGENTS.md`"为参考面理解，若另有参考仓库需重新取证。
- 1.3 的邻接表由 `rg` 匹配 `^from (\.+)(\w+)` 后按点号层级与路径段数推算目标顶层包，未逐个用 Python `ast` 解析；含多符号 import 的行按 1 条计，`if TYPE_CHECKING` 块内的导入未单独区分（全仓 `if TYPE_CHECKING` 仅 7 处：`astrophoto/api/routes.py`、`workflow/results.py`、`host/bundles.py`、`host/bootstrap.py`、`storage/lifecycle.py`、`assets/imports/service.py`、`assets/direct_imports/service.py`）。
- 未运行 `uv run ruff check`、`uv run pytest`、`pnpm typecheck`；第 3 节的行宽与类型统计是文本统计，不代表 Ruff/mypy 通过状态。`.pre-commit-config.yaml` 未展开核对。
- `astrophoto/software/` 为空目录的成因未核实（是否遗留、是否有未提交计划）。
- 前端部分只统计 `frontend/src` 的 ts/vue 文件数与行数，未核对组件职责与 `frontend/src/vendor/` 的宿主适配范围。
- `tests/`+`mcp/tests/` 的 174 个文件、29431 行未按层次（nodes/backend/integration/packaging）拆分统计。
- 工作树存在未提交修改（`README.md`、`docs/development.md`、`js/assets/main.css`、`js/main.js`、`scripts/start_astrophoto_dev_host.ps1`），本次统计基于工作树当前内容，非 `HEAD`。
