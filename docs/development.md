# 开发指南

本页负责仓库入口、开发环境、常用命令、测试分层、宿主验证、发行和新增功能检查流程；业务规则见 `modules/`，接口见 [接口参考](api/README.md)，系统组成见[架构总览](architecture.md)。环境、脚本、门禁或发布边界变化时更新本页。

## 仓库布局

| 路径 | 开发入口 |
| --- | --- |
| `__init__.py`、`nodes/` | V3 扩展入口；`nodes/` 声明科学数据节点 Schema 并交给宿主执行 |
| `astrophoto/host/` | 宿主运行时装配、处理 Bundle 接口、事件和宿主适配 |
| `astrophoto/core/`、`astrophoto/api/`、`astrophoto/system/` | 核心配置与错误、公共 HTTP 注册和分发、宿主状态与日志 |
| `astrophoto/storage/`、`astrophoto/database/` | 数据根、工作区、缓存和迁移；SQLite 模型、连接及 Schema 版本 |
| `astrophoto/assets/`、`astrophoto/equipment/` | 素材、设备与组合的 HTTP 声明、Pydantic 模型、业务操作、查询和持久写入，另含 FITS 元数据及设备快照 |
| `astrophoto/workflow/` | 在线画布用例、工作流检查、执行输入和节点预览 |
| `extension/frontend-entry.ts`、`extension/siril/` | Vite 统一入口；Siril 命令、处理会话、节点和路由，Bundle 界面位于 `extension/siril/frontend/` |
| `frontend/src/` | `api/` 公共请求与系统接口，`bundles/` 接口，`features/` 业务界面及客户端，`host/` 宿主适配，`i18n/` 翻译，`shared/` 共用组件，`vendor/comfyui/` 复用的宿主组件 |
| `frontend/tests/`、`frontend/scripts/` | Vue 组件与控件、宿主适配及 Playwright 用例，构建产物和代理检查 |
| `js/`、`locales/` | 宿主加载的 JS/CSS 产物和随扩展发布的界面与节点翻译 |
| `mcp/src/astrophoto_mcp/`、`mcp/tests/` | 内置 HTTP 服务工厂：`protocol/` 协议原语、`api/` 公开 API 适配、`operations/` 编排、`tools/` 工具声明、`runtime/` 会话与任务来源 |
| `tests/nodes/`、`tests/backend/`、`tests/integration/`、`tests/packaging/` | 节点、后端、跨组件与可选真实宿主、版本与发行边界 |
| `pyproject.toml`、`scripts/`、`.github/workflows/` | 版本源与 uv 项目，发行、安装验证和 Siril 翻译脚本，CI 与发布流程 |
| `docs/`、`.agents/` | 长期文档与开发 Agent 资料；Feature 生命周期见 [feature-lifespan](../.agents/skills/feature-lifespan/SKILL.md) |

## 环境基准

| 环境 | 当前基准 | 用途 |
| --- | --- | --- |
| uv workspace | Python 3.12、独立根 `.venv` | 开发、单元/HTTP 集成、MCP、打包测试 |
| ComfyUI 宿主 | 隔离 `.venv`：Python 3.12.16、Torch 2.15.0+cpu、Backend 0.46.0、Frontend 1.59.6 | 真实节点加载、执行、UI 与状态路由 |
| CI | Python 3.12，Node 26.13.1，uv 0.13.8，pnpm 11.13.1 | 支持范围与独立自动验证 |

`.python-version` 指定 3.12，Extension 的 `requires-python` 为 `>=3.12,<3.13`，根项目使用一个 `uv.lock`。在仓库独立 `.venv` 内运行 `uv sync`，禁止向 ComfyUI 的 Python 环境同步工作区依赖。节点单元测试使用 V3 替身，宿主依赖及其原生扩展接口由隔离的 ComfyUI 提供。

### 开发宿主初始化与启动

首次在 Windows 上准备宿主时，使用独立的 ComfyUI `v0.46.0` 目录，其 `.venv` 只安装宿主及扩展的运行依赖；已有该版本的宿主可核对后复用。

```powershell
git clone --branch v0.46.0 https://github.com/Comfy-Org/ComfyUI.git ComfyUI-0.46.0
Set-Location ComfyUI-0.46.0
uv venv --python 3.12
uv pip install --python .venv -r requirements.txt

Set-Location custom_nodes
git -c core.longpaths=true clone --branch main https://github.com/MaojieXu/ComfyUI-AstroPhoto.git ComfyUI_AstroPhoto
Set-Location ComfyUI_AstroPhoto
uv pip install --python ..\..\.venv -r requirements.txt
```

在 AstroPhoto 仓库根同步 Python 工作区、安装前端依赖并构建；持续开发前端时另开终端运行 `watch`，等待首次构建完成。随后从宿主根目录指定独立数据根启动，默认端口 `8188`；先核对端口与当前实例，端口占用可能是并行开发，按 [AGENTS.md](../AGENTS.md#命令与验证) 复用或重启目标宿主：

```powershell
Set-Location ..\..
$devHome = Join-Path $PWD 'custom_nodes\ComfyUI_AstroPhoto\.artifact\dev-home'
New-Item -ItemType Directory -Force -Path $devHome | Out-Null
$env:USERPROFILE = $devHome
$env:HOME = $devHome
uv run --no-project --python .venv main.py --cpu --listen 127.0.0.1 --port 8188
```

后台启动日常宿主时使用 [启动脚本](../scripts/start_astrophoto_dev_host.ps1)。脚本先检查 8188，端口已占用时报告监听地址和进程并退出，需另行核实实例与数据根；端口空闲时启动并最多等待 120 秒，直到 ComfyUI 状态接口响应。需要排查启动失败时，使用上方的前台命令查看输出。扩展结构化日志保存在数据根中。

## 常用命令

从仓库根执行。前端使用自己的锁文件，安装 Playwright 时 Linux CI 需额外传 `--with-deps` 安装 Chromium 系统依赖，见 [CI 配置](../.github/workflows/ci.yml)。

```sh
uv sync --frozen
uv run python --version
uv lock --check
uv run ruff check astrophoto extension nodes mcp/src mcp/tests scripts tests __init__.py
pnpm -C frontend install --frozen-lockfile
pnpm -C frontend exec playwright install chromium
pnpm -C frontend typecheck
pnpm -C frontend lint
pnpm -C frontend test
pnpm -C frontend build
pnpm -C frontend check:build
pnpm -C frontend check:proxy
```

`build` 生成 `js/main.js` 和 `js/assets/main.css`；前端开发默认运行 `pnpm -C frontend watch`（`vite build --watch`）。启动前检查是否已有适用于当前工作树的监听进程：有则复用，没有则启动一个，确认首次构建和本次变更的构建成功；监听构建成功后不重复 `build`。只需单项组件测试时用 `pnpm -C frontend exec vitest run tests/components/<file>`，避免重复构建。发布或任务要求验证独立构建产物时才执行 `build`。

## 测试分层与验证责任

按风险选择验证层，标明环境、测试替身、执行范围和实际结果；宿主、Siril、Desktop 或物理卷未参与时不得声称相应实机通过。

| 层次 | 入口 | 可以证明 | 不能单独证明 |
| --- | --- | --- | --- |
| 单元 | `tests/nodes/`、`tests/backend/`、`mcp/tests/` | 节点 Schema、领域规则、失败和资源责任；MCP 使用内存 Client 和 HTTPX 替身 | 实际宿主、网络及外部软件行为 |
| HTTP 集成 | `tests/integration/` 非 host | aiohttp 路由、真实请求解析、状态与数据库/文件副作用 | ComfyUI 实际加载或真实跨进程部署 |
| 浏览器组件 | `frontend/tests/` | Vue 交互、请求失败、组件状态及部分真实构建加载 | 不同宿主版本或真实处理结果 |
| 真实宿主 / 外部软件 | `tests/integration/` 的 host 标记、`frontend/tests/host/` | 指定版本和环境中的注册、工作流、UI 或 CLI 行为 | 其他版本、平台和未执行场景 |
| 打包和契约 | `tests/packaging/`、`scripts/api_inventory.py` | 发行构件内容与版本、MCP 与 Extension 的导入边界、文档入口与归档日志、HTTP 注册与 MCP 声明 Schema 的快照 | 全字段业务语义或实际目标环境运行 |

```sh
uv run pytest tests/nodes tests/backend
uv run pytest tests/integration -m "not host"
uv run pytest tests/packaging
uv run pytest -c mcp/pyproject.toml mcp/tests
```

节点测试核验 V3 entrypoint、节点列表、Schema、输入校验和 `NodeOutput`，使用覆盖宿主 API 的窄 test double（`tests/conftest.py`）。Core 测试验证路径/配置和导入无写入副作用。MCP 测试使用进程内 Client、HTTPX MockTransport 及回环 HTTP。根 pytest 默认收集 nodes/backend/integration/packaging，真实 host 测试默认 skip，不扫描 `reference/` 或 MCP 的测试。

契约变更应验证生产者和真实消费者，以及适用的无效输入、冲突、状态变化、副作用、清理和恢复；不要为过时测试保留废弃行为。Feature 的验收场景与一次性证据留在其 `log.md`，不放入长期规范。

### 素材库与设备库测试入口

先按方法和路径在[接口参考](api/README.md)定位实现，再按下表选取行为测试；每行可独立运行 `uv run pytest -q <文件或节点>`。

| 修改内容 | 测试入口 | 主要断言 |
| --- | --- | --- |
| 本机授权、设备及设备组合 | `tests/integration/test_equipment_api.py` | 状态码、字段错误、归档、组合成员与删除回执，含 MCP 经公开 HTTP 操作设备的用例 |
| 文件登记、宿主导入和设备快照 | `tests/integration/test_photography_library.py` | 来源与受管副本、任务回读、当前关联和绑定快照 |
| 浏览器直传 | `tests/integration/test_direct_import.py` | 上传真实字节，取消、重试、重启恢复及已提交但回执失败时的数据库与磁盘状态 |
| 分类与分页 | `tests/integration/test_catalog_pagination.py` | 列表顺序、变更后的游标、主帧候选及下一页 |
| 项目树、逻辑引用和校准绑定 | `tests/integration/test_photography_library.py::test_typed_catalog_import_calibration_and_project_tree` | 类型化导入、校准和项目查询共用实际素材登记 |
| 受管文件协调 | `tests/backend/test_managed_rename.py` | 临时工作区改名、登记核对与中断点恢复 |
| 公共分派与依赖边界 | `tests/integration/test_http_dispatch.py`、`tests/packaging/test_library_architecture.py` | 分派行为；已注册处理器、业务模块与持久写入的依赖 |
| 路由与文档 | `tests/packaging/test_api_inventory.py`、`tests/packaging/test_document_navigation.py` | 注册表与清单一致、生成页覆盖、示例 Schema；文档入口与归档日志六章节 |

新增或变更路由时给实际 HTTP 请求添加断言。专用路径与动态路径有重叠时请求两种资源，确认响应属于各自处理器。写操作同时检查回执和后续查询，涉及受管文件时检查实际字节或归属。失败时可用相同 pytest 节点重现，并用 `--junitxml=<路径>` 保存该环境的结果。

审计完整 HTTP 覆盖时，在隔离集成测试上启用[路由观察器](../tests/library_http_report.py)，报告按方法和实际匹配的路由模板列出已通过用例观察到的成功响应：

```sh
uv run pytest tests/integration -m "not host" -p tests.library_http_report --library-http-report .artifact/library-http-report.json
```

显式传入 `--library-http-report` 会检查全部目标路由，遗漏任何一条成功路径时返回非零。CI 的非宿主集成步骤启用同一观察器，并按 Python 版本上传覆盖报告。

## 宿主验证

### 本机前端预览

日常宿主的准备与启动见上；需要独立工作区时使用 `.artifact/frontend-preview/`。当前 ComfyUI 0.46.0 源码与 Python 环境位于系统临时目录下的 `astrophoto-http-host-v046-src/` 与 `astrophoto-http-host-v046-env/`，预览工作区的 `custom_nodes/ComfyUI_AstroPhoto` 指向本仓库。

```powershell
Get-NetTCPConnection -LocalPort 8188 -State Listen -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force -Path '.artifact/frontend-preview/input', '.artifact/frontend-preview/output', '.artifact/frontend-preview/temp', '.artifact/frontend-preview/user' | Out-Null
$previewRoot = (Resolve-Path '.artifact/frontend-preview').Path
$comfyHostRoot = (Resolve-Path (Join-Path $env:TEMP 'astrophoto-http-host-v046-src')).Path
$comfyPython = (Resolve-Path (Join-Path $env:TEMP 'astrophoto-http-host-v046-env/Scripts/python.exe')).Path
$env:USERPROFILE = Join-Path $previewRoot 'user'
$env:HOME = $env:USERPROFILE
$launchArgs = @('main.py', '--cpu', '--listen', '127.0.0.1', '--port', '8188', '--disable-all-custom-nodes',
    '--whitelist-custom-nodes', 'ComfyUI_AstroPhoto', '--base-directory', ('"{0}"' -f $previewRoot),
    '--user-directory', ('"{0}\user"' -f $previewRoot), '--offline')
Start-Process -FilePath $comfyPython -WorkingDirectory $comfyHostRoot -ArgumentList $launchArgs -WindowStyle Hidden `
    -RedirectStandardOutput (Join-Path $previewRoot 'comfy-stdout.log') `
    -RedirectStandardError (Join-Path $previewRoot 'comfy-stderr.log') -PassThru
```

等待 `comfy-stderr.log` 出现 `Starting server` 和 GUI 地址后，检查首页与扩展资源返回 200，打开侧栏触发开库，通过 `GET /astrophoto/v1/status` 确认 `storage.status` 为 `ready` 并核对数据根：

```powershell
Get-Content .artifact/frontend-preview/comfy-stderr.log -Tail 20
curl.exe --noproxy '*' -sS -o NUL -w '%{http_code}\n' --max-time 5 http://127.0.0.1:8188/
curl.exe --noproxy '*' -sS -o NUL -w '%{http_code}\n' --max-time 5 http://127.0.0.1:8188/extensions/ComfyUI_AstroPhoto/main.js
.\.venv\Scripts\python.exe scripts/generate_library_test_assets.py .artifact/test-assets
.\.venv\Scripts\python.exe scripts/verify_library_test_assets.py .artifact/test-assets
.\.venv\Scripts\python.exe scripts/import_library_test_assets.py .artifact/test-assets --data-root .artifact/frontend-preview/astrophoto-managed-import --seed-equipment --execute
```

进程 ID、首页 HTTP、扩展资源和数据目录状态分别证明进程已创建、Web 服务可用、构建产物已加载和素材库已就绪；记录本轮实际验证到的层级。沙箱中看不到端口或进程不能证明宿主未运行，应在宿主环境核对监听进程、工作区及 HTTP 状态。

### 宿主回归

迁移验收使用 ComfyUI `v0.46.0` 与 Frontend `1.59.6`，从隔离宿主的 `.venv` 启动 CPU 环境，监听回环，使用独立 Data Root、input、output、temp 及用户目录。本机业务 API 要求直接回环、单用户且未启用 CORS。

```powershell
$env:COMFYUI_TEST_URL = 'http://127.0.0.1:8188'
uv run pytest tests/integration -m host
$env:ASTROPHOTO_BASELINE_WORKFLOW = (Resolve-Path '.artifact/frontend-migration/baseline/workflow.json').Path
$env:ASTROPHOTO_MIGRATION_EVIDENCE = (Resolve-Path '.artifact/frontend-migration').Path
pnpm -C frontend test:host
pnpm -C frontend test:host --nodes-2
```

`test:host` 使用真实浏览器检查侧栏、画布和工作流，脚本位于 `frontend/tests/host/`。

## 新增或修改功能

只有涉及用户可见行为、HTTP/MCP 契约、节点/Siril 能力、持久化或诊断的变更才需要走完整清单；普通内部重构、纯测试整理和性质相同的同步查询不强制改造成长任务。

| 变更 | 首先阅读 | 实际落点 |
| --- | --- | --- |
| HTTP 业务能力 | [http-develop](../.agents/skills/http-develop/SKILL.md)、[接口参考](api/README.md)、[架构总览](architecture.md) | `RouteSpec`、领域 `routes.py`、`dispatch.py`；修改后重新生成清单与参考页 |
| 前端页面、控件或交互 | [comfy-frontend](../.agents/skills/comfy-frontend/SKILL.md)、[前端模块](modules/frontend.md) | `frontend/src/features/`、`host/`、已有设计系统适配；用户可见方案先确认 |
| ComfyUI 节点或 Widget | [comfyui 节点基础](../.agents/skills/comfyui/references/node-basics.md)、[前端扩展](../.agents/skills/comfyui/references/node-frontend.md)、[节点接口](#节点接口)、[节点清单](modules/nodes.md) | `NodeDefinition`/V3 Schema、注册表、DOM Widget 挂载 |
| Siril 功能 | [节点接口](#节点接口)、[Siril 模块](modules/siril.md) | `extension/siril/registry.py`、业务模块、命令表、预览/处理生命周期 |
| MCP 工具 | [mcp-develop](../.agents/skills/mcp-develop/SKILL.md)、[MCP 契约](api/mcp/contracts.md)、[MCP 模块](modules/mcp.md) | `mcp/src/astrophoto_mcp/tools/`，只经宿主和扩展公开 HTTP；重新生成工具参考 |

节点错误详情、任务面板、诊断对话框和通知属于用户可见前端，布局、控件和文案由主 Agent 按 [comfy-frontend](../.agents/skills/comfy-frontend/SKILL.md) 与 [AGENTS.md 的用户可见前端改动流程](../AGENTS.md#用户可见前端改动)处理，不把设计判断委派给子代理。

### 跨边界检查

- **错误与文案。** 领域抛 `StorageError(code)`，生产码登记在 `astrophoto/core/error_catalog.py`；未知码不能伪装成已知业务错误。可选 `message` 只作 `str(error)` 的短英文诊断，不作为前端主文案。节点包装层使用 `AstroPhoto/<CODE>: <≤200 字符摘要>`，原始外部输出留在诊断路径。用户文案统一为 `errors.<CODE>`，中英文同时维护；公共前端只拥有共享词条，Siril 专属词条由 Bundle 合并到同一命名空间；无法确定时回退 `errors.unknown`，不显示裸键或伪造状态。不要恢复旧的 `storage.errors`、`assetLibrary.errors` 或把错误放进 `siril.states`。
- **双语。** 新增 `t('literal')` 时同时检查公共字典和适用的 Bundle 字典；新词条中英文非空且键对称。动态键（如 `t('storage.phases.' + phase)`、`errorText(t, code)`）不能靠静态扫描证明完整，必须由组件测试、状态矩阵或真实宿主预览覆盖。节点参数、枚举和显示名使用 `LocalizedText`/注册表生成，不在前端硬编码一套节点翻译。语言切换后重新读取，不缓存某一语言下的最终文案。
- **结构化日志。** 复用 `astrophoto.system.runlog` / MCP `runtime.runlog`；事件名、`source`、`phase`、`outcome` 和关联 ID 按[诊断模块](modules/diagnostics.md)选择。只写白名单字段和可关联 ID，不写请求/响应正文、凭据、素材内容、任意异常文本或完整路径；高频成功轮询走 `RouteSpec.quiet`，失败、拒绝和慢请求仍留证据。字段拼错会被白名单静默丢弃，新增字段时同步白名单、文档和测试。
- **通知、局部反馈与去重。** 成功 4 秒、警告 8 秒、需要用户处理的错误持续到关闭，`info` 默认 4 秒；只有持续进度或待确认的 `info` 可用 `Infinity` 且必须由拥有者清除。同任务/页面同错误只保留一条，成功清除同任务旧错误，同一条件由多个控件报告时合并。普通表单保存优先原处反馈；后台任务、跨页面操作和不可逆操作才发成功通知。Agent 导入只在任务面板已打开并观察到该任务时通知成功。错误详情先给可执行动作，没有真实重试时不伪造重试按钮。
- **长任务、进度、取消与历史。** 只有实际异步、可恢复或需要回查的操作才建模为任务；同步查询和短请求不要套任务框架。进度只来自服务端回执的 `processed/total` 或明确阶段；只有后端提供真实取消能力时才显示取消，`cancel_requested` 不等于终态。任务面板、业务页局部进度和持久摘要读同一回执，清除面板展示不删除持久摘要。成功详情 30 天、失败/部分成功 90 天；需恢复、重试、清理或结果未确认的任务不精简，规则见[存储模块](modules/storage.md#任务历史与精简)。
- **诊断与隐私。** 默认导出不含完整路径、请求/响应正文、素材内容、业务数据库或工作流 JSON；原始外部工具输出必须显式勾选确认，默认关闭，并提示可能包含路径和文件名。单次导出上限 25 MiB，服务端完成整个归档后才下载。ComfyUI 自带 “Show report” 是另一项功能，扩展不能控制或宣称其已脱敏。
- **资源与文件。** 打开或创建的进程、线程、WebSocket、AbortController、Blob URL、DOM 监听器和临时目录由创建者释放；节点 Widget 的 `onRemove`/Vue `onUnmounted` 必须覆盖正常关闭和异常路径。受管文件、源文件和节点结果的所有权见[工作流模块](modules/workflow.md#节点结果目录)和[存储模块](modules/storage.md)；不要把完整路径写入默认错误首屏或普通日志，也不要把临时状态放进全局长期缓存。

### 现有例子

- **新增用户可见错误。** 抛出点使用稳定码，例如 `StorageError("SIRIL_RUN_FAILED", "Siril reported an error while running this step.")`；码由 `astrophoto/core/error_catalog.py` 分类。节点包装层自动加前缀，不拼原始输出。前端经 `errorText(t, code)` 取 `errors.SIRIL_RUN_FAILED`，Siril 专属码放在 Siril Bundle。为错误码、两种语言、节点短消息和真实调用方补测试；动态码另写行为测试。入口：[错误目录](../astrophoto/core/error_catalog.py)、[节点包装](../astrophoto/workflow/node_definition.py)、[错误文案](../frontend/src/i18n/errorText.ts)、[词条测试](../tests/packaging/test_error_catalog_translations.py)。
- **新增长任务。** 持久任务拥有 `operation_id`、`phase`、`receipt.processed/total`、`created_ns`、`finished_ns`、`cancel_requested`，失败保留 `error.code`，部分完成用真实计数。后端只声明真实具备的能力，前端 `canCancelTask`/重试/继续入口按回执显示。入口：[任务面板](../frontend/src/features/tasks/TaskPanel.vue)、[任务状态](../frontend/src/features/tasks/taskState.ts)、[操作调度](../astrophoto/storage/operations.py)、[历史精简](../astrophoto/storage/history.py)。
- **新增需要诊断的操作。** 在处理开始/结束记录 `siril.run`，只写 `run_id`、`outcome`、`error_code`、`duration_ms`、`source="host.siril"` 等白名单字段；原始输出经 `store_diagnostic(run_id, text)` 写入独立文件。失败异常只带稳定码、短消息和必要 `details`（如 `run_id`）。导出时由 `diagnostics.build` 按范围筛选、默认脱敏。入口：[诊断构建](../astrophoto/system/diagnostics.py)、[诊断对话框](../frontend/src/features/diagnostics/DiagnosticsDialog.vue)、[日志写入](../astrophoto/system/runlog.py)、[诊断测试](../tests/integration/test_diagnostics.py)。

### 门禁与人工审查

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

自动门禁的边界：`test_frontend_translation_keys.py` 只校验字面量键；`test_mcp_boundary.py` 证明 `mcp/src` 不导入 `astrophoto`/`extension`，不证明运行时没有绕过；`test_error_catalog_translations.py` 覆盖登记的生产码和旧命名空间；`tests/backend/test_error_catalog.py` 扫描字面量 `StorageError("...")` 首参；`tests/backend/test_runlog.py` 证明当前白名单行为，不证明所有新字段都被人工归类。

需要人工或真实环境验证的内容：通知时长、去重与窄布局（组件场景测试 + 用户预览）；动态翻译键和运行时错误码（状态矩阵 + 真实错误路径）；日志新增字段的敏感性（审查 + 诊断样本）；取消与进度是否真实（隔离集成 + 真实 Siril/任务）；真实宿主节点关联、Widget 布局与焦点（8188 预览）；MCP 客户端连接与角色（真实客户端）；非 Windows、7 天日志容量和历史格式（当前环境不具备条件，记录未验证）。

### 完成定义

一个新增功能至少说明：适用与不适用的规则及原因；用户可见行为是否已确认、界面是否需要用户预览；错误码、中英文文案、日志事件、通知和任务状态的归属；数据与文件所有权、取消/恢复/清理和隐私边界；运行了哪些源码、单元、组件、隔离集成、真实宿主、真实 Siril 或真实 MCP 检查，未运行什么；长期契约变化是否同步实现、调用方、测试和权威文档，一次性证据是否留在 Feature。没有自动检查能证明“全项目文案正确”或“所有真实客户端已兼容”，不用宽泛字符串扫描、固定 sleep、删除断言或跳过测试制造通过。

## 节点接口

公共声明位于 `astrophoto/workflow/node_definition.py`，显式注册入口位于 `nodes/registry.py`；节点所属模块维护自己的列表，Siril 入口是 `extension/siril/registry.py`。示例见 `extension/siril/nodes/asinh.py` 和 `autostretch.py`；Siril 目前只有这两个节点使用公共声明，其余 64 个节点按 `extension/siril/node_definition.py` 的 `NodeDefinition` 声明，由注册表统一成同一元数据类型。已确认目标是全部迁移到公共声明、不保留长期双轨；迁移方向与待处理项见[节点接口单轨迁移](../.agents/features/2026-12-06_节点接口单轨迁移/log.md)。

`NodeDefinition` 将节点 ID、分组、中英文名称和说明、输入输出、参数、预览配置与 Python `backend` 放在一处。`Input`、`Output` 使用 V3 类型名或自定义类型，`LocalizedText` 提供英文与中文；声明生成 V3 Schema 和中文节点翻译。普通后端接收声明的输入和参数；单输出直接返回值，多输出按顺序返回元组。需要宿主上下文的节点可声明 `with_node_context=True`，由后端接收节点类，并可返回原生 `NodeOutput`。目前自动同步中文资源的脚本只消费 Siril 注册表，其他能力模块的声明尚未接入该流程。

公共单图预览适用于一个 `IMAGE_PATH` 输入、声明参数以及可在临时目录安全运行的节点。通过 `PreviewConfig(trigger="parameter_change", candidate=...)` 显式提供候选函数；`source_input` 指定作为预览来源的 `IMAGE_PATH` 输入，默认 `image_path`。函数接收源路径、候选 FITS 路径、取消检查和声明参数，必须验证业务参数、响应取消，并只向候选路径写处理结果。正式后端和候选函数可复用相同处理算法；正式执行可能有发布或其他副作用，公共预览不擅自调用正式后端。节点未提供候选函数时不会自动获得这条公共预览路径。批处理、多图输入和正式结果生命周期不由单图候选接口自动推断。

## 发行与安装

根 `pyproject.toml` 的 `project.version` 是唯一版本来源，MCP 从该文件读取版本；Tag 使用 `vX.Y.Z`，脚本接受无前导零的稳定 SemVer。更新依赖后更新 `uv.lock` 并随变更保存。

```sh
uv run python scripts/release.py sync 0.0.1
uv lock
uv run python scripts/release.py check --tag v0.0.1
pnpm -C frontend build
uv run python scripts/release.py registry
uv run python scripts/release.py artifacts --registry dist/registry.zip
```

发行前运行相关后端、MCP、前端和集成测试，检查目标宿主 Python 与依赖兼容性。源码 checkout 和 Registry 安装均通过 Extension 依赖声明安装运行依赖；Registry 构件包含 `mcp/src/astrophoto_mcp/` 运行源码和产品 Skill、根入口、`nodes/`、`astrophoto/`、Siril Python 运行文件、JS/CSS、翻译、README、LICENSE 及发行元数据。`requirements.txt` 从根项目依赖生成。

`.comfyignore` 排除 MCP 测试及项目元数据、前端源码、开发工具、测试、用户数据、数据库、日志和临时文件。构建从 Git 跟踪文件及未忽略的新文件中筛选，复制到临时目录后调用 comfy-cli 的 `zip_files` 打包，不修改用户的 Git index；`release.py` 验证必要文件、版本、依赖和排除边界，见[清单测试](../tests/packaging/test_contents.py)。不要在源码 checkout 根直接执行 `comfy node publish`，应发布经检查的暂存构件。

`release.yml` 在 `v*` Tag 上复用 CI，执行测试并生成、检查 Registry ZIP，随后在 `comfy-registry` environment 使用 `COMFY_REGISTRY_TOKEN` 发布经检查构件，不创建 GitHub Release。已发布版本不可覆盖，失败后先确认 Registry 实际状态再决定重试或升版。本地清单测试覆盖打包器生成的 ZIP 及从解压构件导入源码，不等同于真实 Manager 安装、更新、卸载或真实发布。

Registry 包包含科学节点、Astropy/Pillow 依赖声明、共享 JS/CSS 及节点翻译；Siril 官方程序由用户独立安装。样本 FITS、处理回执、配置、Workspace 和 Cache 不进入发行构件。处理语义见 [Siril 模块](modules/siril.md)。

## 数据根

开发验证从独立的 V1 Data Root 初始化。数据根固定为当前用户目录的 `~/.astrophoto/`，产品不提供自定义根；测试与开发宿主通过重定向 `HOME`/`USERPROFILE` 获得隔离数据根。遇到开发期数据库，按[存储模块](modules/storage.md#v1-数据与接口)换用新的隔离用户目录。

宿主在 V3 `on_load` 注册路由，通过状态接口可观察数据目录未打开。使用隔离空根打开侧栏，开库成功后核对 `config/`、`database/assets.db`、`storage/{objects,.staging}/` 和 `runtime/{cache,logs,locks}/`；保留已有目录，另选空根验证首次创建。扩展侧的初始化测试入口为 `tests/backend/test_storage_init.py`、`tests/integration/test_storage_api.py` 和 `tests/integration/test_storage_init.py`。
