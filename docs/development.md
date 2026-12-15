# 开发指南

本页负责仓库入口、开发环境、常用命令、测试分层、宿主验证、发行和新增功能检查流程；业务规则见 `modules/`，接口见 [接口参考](api/README.md)，系统组成见[架构总览](architecture.md)。环境、脚本、门禁或发布边界变化时更新本页。

## 仓库布局

| 路径 | 开发入口 |
| --- | --- |
| `__init__.py`、`src/` | V3 扩展入口：把 `src/` 注入导入路径后装配业务与 Bundle；`src/astrophoto/nodes/` 声明内置科学数据节点 Schema 并交给宿主执行 |
| `src/astrophoto/host/` | 宿主运行时装配、处理 Bundle 接口、事件和宿主适配 |
| `src/astrophoto/core/`、`src/astrophoto/api/`、`src/astrophoto/system/` | 核心配置与错误、公共 HTTP 注册和分发、宿主状态与日志 |
| `src/astrophoto/storage/`、`src/astrophoto/database/` | 数据根、工作区、缓存和迁移；SQLite 模型、连接及 Schema 版本 |
| `src/astrophoto/assets/`、`src/astrophoto/equipment/` | 素材、设备与组合的 HTTP 声明、Pydantic 模型、业务操作、查询和持久写入，另含 FITS 元数据及设备快照 |
| `src/astrophoto/workflow/` | 在线画布用例、工作流检查、执行输入和节点预览 |
| `src/frontend/frontend-entry.ts`、`src/astrophoto_software/siril/` | Vite 统一入口；Siril 命令、处理会话、节点和路由，Bundle 界面位于 `src/astrophoto_software/siril/frontend/` |
| `src/frontend/src/` | `api/` 公共请求与系统接口，`bundles/` 接口，`features/` 业务界面及客户端，`host/` 宿主适配，`i18n/` 翻译，`shared/` 共用组件，`vendor/comfyui/` 复用的宿主组件 |
| `src/frontend/tests/`、`src/frontend/scripts/` | Vue 组件与控件、宿主适配及 Playwright 用例，构建产物和代理检查 |
| `js/`、`locales/` | 宿主加载的 JS/CSS 产物和随扩展发布的界面与节点翻译 |
| `src/astrophoto/mcp/`、`tests/mcp/` | 内置 HTTP 服务工厂：`protocol/` 协议原语、`api/` 业务回执与协议投影、`operations/` 编排、`tools/` 工具声明、`runtime/` 连接与会话 |
| `tests/`、`src/astrophoto_software/siril/tests/` | 根 `tests/` 放项目级、跨组件与发行边界测试；每个 software 在自己的目录内放行为测试，共享宿主替身在 `tests/support/` |
| `pyproject.toml`、`scripts/`、`tests/assets/`、`.github/workflows/` | 版本源与 uv 项目；常用工程脚本；测试数据工具；CI 与发布流程 |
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

前端 `watch` 的产物 `js/` 立即生效，刷新浏览器即可；`src/` 下的 Python 代码、节点注册和依赖变化必须重启宿主。只刷新浏览器会让新前端配上旧后端，表现为接口字段或响应格式与文档不符（例如预览返回旧格式）。重启前核对监听 `8188` 的进程与数据根，停止该进程后用启动脚本重新拉起。

## 常用命令

从仓库根执行。前端使用自己的锁文件，安装 Playwright 时 Linux CI 需额外传 `--with-deps` 安装 Chromium 系统依赖，见 [CI 配置](../.github/workflows/ci.yml)。

```sh
uv sync --frozen --group test-nodes
uv run python --version
uv lock --check
uv run ruff check src tests scripts __init__.py
pnpm -C src/frontend install --frozen-lockfile
pnpm -C src/frontend exec playwright install chromium
pnpm -C src/frontend typecheck
pnpm -C src/frontend lint
pnpm -C src/frontend test
pnpm -C src/frontend build
pnpm -C src/frontend check:build
pnpm -C src/frontend check:proxy
uv run --frozen --group test-nodes pytest
uv run --frozen --group test-nodes pytest src/astrophoto_software/test/tests
uv run pytest tests/nodes tests/backend src/astrophoto_software/siril/tests/units src/astrophoto_software/siril/tests/nodes
uv run pytest tests/integration src/astrophoto_software/siril/tests/integration -m "not host"
uv run pytest tests/packaging
uv run pytest tests/mcp
uv run pytest src/astrophoto_software/siril/tests
```

`build` 生成 `js/main.js` 和 `js/assets/main.css`；前端开发默认运行 `pnpm -C src/frontend watch`（`vite build --watch`）。启动前检查是否已有适用于当前工作树的监听进程：有则复用，没有则启动一个，确认首次构建和本次变更的构建成功；监听构建成功后不重复 `build`。只需单项组件测试时用 `pnpm -C src/frontend exec vitest run tests/components/<file>`，避免重复构建。发布或任务要求验证独立构建产物时才执行 `build`。

## 测试分层与验证责任

按风险选择验证层，标明环境、测试替身、执行范围和实际结果；宿主、Siril、Desktop 或物理卷未参与时不得声称相应实机通过。

| 层次 | 入口 | 可以证明 | 不能单独证明 |
| --- | --- | --- | --- |
| 单元 | `tests/nodes/`、`tests/backend/`、`tests/mcp/`、`src/astrophoto_software/siril/tests/units/`、`src/astrophoto_software/siril/tests/nodes/` | 节点 Schema、领域规则、失败和资源责任；MCP 使用内存 Client 和 HTTPX 替身 | 实际宿主、网络及外部软件行为 |
| HTTP 集成 | `tests/integration/` 非 host、`src/astrophoto_software/siril/tests/integration/` | aiohttp 路由、真实请求解析、状态与数据库/文件副作用 | ComfyUI 实际加载或真实跨进程部署 |
| 浏览器组件 | `src/frontend/tests/` 的 `*.test.ts` | Vue 交互、请求失败、组件状态及部分真实构建加载 | 不同宿主版本或真实处理结果 |
| 真实宿主 / 外部软件 | `tests/integration/` 的 host 标记、`tests/host/node_components_smoke.py`、`src/frontend/tests/host/*.mjs` | 指定版本和环境中的注册、工作流、UI 或 CLI 行为 | 其他版本、平台和未执行场景 |
| 打包和契约 | `tests/packaging/`、`scripts/api_inventory.py` | 发行构件内容与版本、MCP 与 Extension 的导入边界、文档入口与归档日志、HTTP 注册与 MCP 声明 Schema 的快照 | 全字段业务语义或实际目标环境运行 |

**落点规则。** 新增测试按下列顺序判定一次，不需要再读其他文件：

1. 先按运行工具区分。Vitest 的 `*.test.ts` 一律放 `src/frontend/tests/`，包括 Siril 控件与预览客户端。真实浏览器脚本放 `src/frontend/tests/host/*.mjs`。后续规则只适用于 Python。
2. 独立的 ComfyUI 执行器冒烟脚本放 `tests/host/`。发行、文档、架构边界与 API 清单检查放 `tests/packaging/`。
3. 单个软件自身的 Python 行为放 `src/astrophoto_software/<name>/tests/`。例如 Siril 会话超时放 `units/`，节点声明放 `nodes/`，软件专属 HTTP 路由放 `integration/`。见 [Siril 测试说明](../src/astrophoto_software/siril/tests/README.md)。
4. 跨组件集成、业务 HTTP 和 pytest 的真实宿主场景放 `tests/integration/`，例如设备删除影响查询。MCP 直连与公开 HTTP 的对照测试也归这里。
5. MCP 工具、协议和运行时自身的测试放 `tests/mcp/`，例如用替身验证分页续查。项目节点声明与注册放 `tests/nodes/`。其余项目级后端单元测试放 `tests/backend/`，包括核心与软件间的适配，如 `test_fits_png.py`。

**环境条件。** pytest 使用 `-rs` 查看跳过原因。真实宿主用例检查 `COMFYUI_TEST_URL`，跨盘与备份用例分别检查 `ASTROPHOTO_TEST_SECOND_VOLUME`、`ASTROPHOTO_TEST_BACKUP_VOLUME`。部分 Siril 测试直接探测 Windows 安装路径，未设置 `ASTROPHOTO_SIRIL_TEST_CLI` 也可能运行，见 [CLI 条件](../src/astrophoto_software/siril/tests/README.md#环境变量)。

Node 宿主脚本缺少必填参数会报错退出。运行前按[前端测试说明](../src/frontend/tests/README.md#真实宿主脚本)核对必填值、可选模式、写入范围和清理条件。

**共享 fixture 与夹具。** 三棵 Python 测试树共用 `tests/support/host_doubles.py` 的 `extension` 与 `source_path`，`tests/conftest.py` 还对 MCP 调用拦截扩展 HTTP 自调用并记录协议正常返回的工具名（业务结果由用例断言）；MCP 日志隔离由 `tests/mcp/conftest.py` 管理；前端环境在 `src/frontend/tests/setup.ts` 与 `src/frontend/tests/host/fixtures.ts`；Siril Schema 快照在 `src/astrophoto_software/siril/tests/fixtures/siril_schema.json`；合成素材与设备夹具的生成、校验和导入脚本在 `tests/assets/`。夹具就近放置，不建集中 data 根。

**工程脚本。** 根 `scripts/` 只放常用工程脚本，每个都有文档入口：

| 脚本 | 命令 | 用途 |
| --- | --- | --- |
| `release.py` | `uv run python scripts/release.py check`、`registry`、`artifacts` | 版本、必要文件与发行包边界 |
| `api_inventory.py` | `uv run python -m scripts.api_inventory --output docs/api/inventory.json` | 生成注册表与 MCP 工具清单，见 [接口参考](api/README.md) |
| `render_api_reference.py` | `uv run python scripts/render_api_reference.py --output build/api-reference` | 由清单渲染参考页 |
| `node_locales.py` | `uv run python scripts/node_locales.py --check` | 节点中文词条同步校验 |
| `start_astrophoto_dev_host.ps1` | `powershell -File scripts/start_astrophoto_dev_host.ps1` | 后台启动开发宿主 |

测试数据工具迁到 `tests/assets/`（生成、校验、导入合成素材与设备夹具），逐文件耗时与内存报告用 `uv run python tests/tools/performance_report.py --top 20`，一次性调查证据在 `.agents/evidence/`。

根 pytest 按 `testpaths` 收集项目、Siril 和[天文测试节点](../src/astrophoto_software/test/tests/README.md)三棵测试树。全量回归需启用 test-nodes 依赖组，该组不进入发行依赖；真实 host 测试默认 skip，不扫描 `reference/`。契约变更应验证生产者和真实消费者，以及适用的无效输入、冲突、状态变化、副作用、清理和恢复；不要为过时测试保留废弃行为。Feature 的验收场景与一次性证据留在其 `log.md`，不放入长期规范。

### 案例索引

先按方法或路径在[接口参考](api/README.md)定位实现，再按下表选取行为测试；每行可独立运行 `uv run pytest -q <文件或节点>`。

| 修改内容 | 测试入口 | 主要断言 |
| --- | --- | --- |
| 本机授权、设备及设备组合 | `tests/integration/test_equipment_api.py` | 状态码、字段错误、归档、组合成员与删除回执，含 MCP 直连与公开 HTTP 的设备投影对照 |
| 文件登记、宿主导入和设备快照 | `tests/integration/test_photography_library.py` | 来源与受管副本、任务回读、当前关联和绑定快照 |
| 浏览器直传 | `tests/integration/test_direct_import.py` | 上传真实字节，取消、重试、重启恢复及已提交但回执失败时的数据库与磁盘状态 |
| 分类与分页 | `tests/integration/test_catalog_pagination.py` | 列表顺序、变更后的游标、主帧候选及下一页 |
| 导入前校准候选 | `tests/integration/test_calibration_ownership.py` | POST 查询按相机筛选、分页、保留已选主帧，拒绝同时按 ID 和名称选择 |
| 项目树、逻辑引用和校准绑定 | `tests/integration/test_photography_library.py::test_typed_catalog_import_calibration_and_project_tree` | 类型化导入、校准和项目查询共用实际素材登记 |
| 受管文件协调 | `tests/backend/test_managed_rename.py` | 临时工作区改名、登记核对与中断点恢复 |
| 公共分派与依赖边界 | `tests/integration/test_http_dispatch.py`、`tests/packaging/test_library_architecture.py` | 分派行为；已注册处理器、业务模块与持久写入的依赖 |
| 路由与文档 | `tests/packaging/test_api_inventory.py`、`tests/packaging/test_document_navigation.py` | 注册表与清单一致、生成页覆盖、示例 Schema；文档入口与归档日志六章节 |

新增或变更路由时给实际 HTTP 请求添加断言。专用路径与动态路径有重叠时请求两种资源，确认响应属于各自处理器。写操作同时检查回执和后续查询，涉及受管文件时检查实际字节或归属。失败时可用相同 pytest 节点重现，并用 `--junitxml=<路径>` 保存该环境的结果。

审计完整 HTTP 覆盖时，在隔离集成测试上启用[路由观察器](../tests/library_http_report.py)，报告按方法和实际匹配的路由模板列出已通过用例观察到的成功响应：

```sh
uv run pytest tests/integration src/astrophoto_software/siril/tests/integration -m "not host" -p tests.library_http_report --library-http-report .artifact/library-http-report.json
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

等待 `comfy-stderr.log` 出现 `Starting server` 和 GUI 地址后，检查首页与扩展资源返回 200，保持侧栏关闭，通过 `GET /astrophoto/v1/status` 确认 `storage.status` 为 `ready` 并核对数据根：

```powershell
Get-Content .artifact/frontend-preview/comfy-stderr.log -Tail 20
curl.exe --noproxy '*' -sS -o NUL -w '%{http_code}\n' --max-time 5 http://127.0.0.1:8188/
curl.exe --noproxy '*' -sS -o NUL -w '%{http_code}\n' --max-time 5 http://127.0.0.1:8188/extensions/ComfyUI_AstroPhoto/main.js
.\.venv\Scripts\python.exe tests/assets/generate_library_test_assets.py .artifact/test-assets
.\.venv\Scripts\python.exe tests/assets/verify_library_test_assets.py .artifact/test-assets
.\.venv\Scripts\python.exe tests/assets/import_library_test_assets.py .artifact/test-assets --data-root .artifact/frontend-preview/astrophoto-managed-import --seed-equipment --execute
```

进程 ID、首页 HTTP、扩展资源和数据目录状态分别证明进程已创建、Web 服务可用、构建产物已加载和素材库已就绪；记录本轮实际验证到的层级。沙箱中看不到端口或进程不能证明宿主未运行，应在宿主环境核对监听进程、工作区及 HTTP 状态。

### 宿主回归

迁移验收使用 ComfyUI `v0.46.0` 与 Frontend `1.59.6`，从隔离宿主的 `.venv` 启动 CPU 环境，监听回环，使用独立 Data Root、input、output、temp 及用户目录。本机业务 API 要求直接回环、单用户且未启用 CORS。

```powershell
$env:COMFYUI_TEST_URL = 'http://127.0.0.1:8188'
uv run pytest tests/integration -m host
$env:ASTROPHOTO_BASELINE_WORKFLOW = (Resolve-Path '.artifact/frontend-migration/baseline/workflow.json').Path
$env:ASTROPHOTO_MIGRATION_EVIDENCE = (Resolve-Path '.artifact/frontend-migration').Path
pnpm -C src/frontend test:host
pnpm -C src/frontend test:host --nodes-2
```

`test:host` 使用真实浏览器检查侧栏、画布和工作流，脚本位于 `src/frontend/tests/host/`。前端的其余宿主脚本（`siril-host.mjs`、`siril-presentation.mjs`、`assets-host.mjs`、`equipment-host.mjs`、`storage-host.mjs`、`canvas-bridge.mjs`、`review-fixes.mjs`）用 `node src/frontend/tests/host/<文件>.mjs` 直接运行。

节点声明另用真实 ComfyUI 执行器验证。按上文的 `custom_nodes/ComfyUI_AstroPhoto` 布局，从扩展仓库根运行以下 PowerShell 命令。若宿主另行安装，将 `$comfyRoot` 指向包含 `main.py` 和 `comfy/` 的源码根，使用配套的宿主 Python。

```powershell
$comfyRoot = (Resolve-Path '..\..').Path
$previousPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = $comfyRoot
    & (Join-Path $comfyRoot '.venv\Scripts\python.exe') tests/host/node_components_smoke.py --cpu
    if ($LASTEXITCODE -ne 0) { throw "Node smoke test exited with $LASTEXITCODE" }
} finally {
    $env:PYTHONPATH = $previousPath
}
```

脚本独立于 pytest，在临时目录检查平均节点输出的 64×64 RGB 预览及像素值。浏览器交互与真实 Siril 处理需分别验证。

新声明与正式输出可从仓库根运行 `& ..\..\.venv\Scripts\python.exe tests/host/declarative_execution.py --cpu --disable-auto-launch`。脚本显式装配数学扩展，使用独立临时数据根核对双分支 5X、批量均值 4X、源文件和终点回执。无需启动浏览器或配置外部处理软件。

## 新增或修改功能

只有涉及用户可见行为、HTTP/MCP 契约、节点/Siril 能力、持久化或诊断的变更才需要走完整清单；普通内部重构、纯测试整理和性质相同的同步查询不强制改造成长任务。

| 变更 | 首先阅读 | 实际落点 |
| --- | --- | --- |
| HTTP 业务能力 | [HTTP 契约](api/http/contracts.md)、[接口参考](api/README.md)、[架构总览](architecture.md) | `RouteSpec`、领域 `routes.py`、`dispatch.py`；修改后重新生成清单与参考页 |
| 前端页面、控件或交互 | [comfy-frontend](../.agents/skills/comfy-frontend/SKILL.md)、[前端模块](modules/frontend.md)、[宿主视觉基线](modules/frontend-design.md) | `src/frontend/src/features/`、`host/`、已有设计系统适配；取值按基线页，用户可见方案先确认 |
| ComfyUI 节点或 Widget | [节点接口](#节点接口)、[节点清单](modules/nodes.md)、[前端模块](modules/frontend.md) | `NodeDefinition`/V3 Schema、注册表、DOM Widget 挂载 |
| Siril 功能 | [节点接口](#节点接口)、[Siril 模块](modules/siril.md) | `src/astrophoto_software/siril/registry.py`、业务模块、命令表、预览/处理生命周期 |
| MCP 工具 | [MCP 契约](api/mcp/contracts.md)、[MCP 模块](modules/mcp.md) | `src/astrophoto/mcp/tools/`，已批准的业务工具经宿主注入的 `HostServices` 调用业务服务，见 [MCP 模块](modules/mcp.md#第一阶段结果) |

节点错误详情、任务面板、诊断对话框和通知属于用户可见前端，布局、控件和文案由主 Agent 按 [comfy-frontend](../.agents/skills/comfy-frontend/SKILL.md) 与 [AGENTS.md 的用户可见前端改动流程](../AGENTS.md#用户可见前端改动)处理，不把设计判断委派给子代理。

### 跨边界检查

- **错误与文案。** 新增和改动的错误路径说明实际操作、阶段、安全证据及可用编号。领域使用 `StorageError(code)`，生产码登记在 `src/astrophoto/core/error_catalog.py`，共享与 Siril 文案统一为 `errors.<CODE>` 并维护中英文。响应码或词条缺失时使用已有的协议现象和业务上下文。通用兜底已在首版诊断切换中清理。 [错误契约](modules/diagnostics.md#错误契约)
- **双语。** 新增 `t('literal')` 时同时检查公共字典和适用的 Bundle 字典；新词条中英文非空且键对称。动态键（如 `t('storage.phases.' + phase)`、`errorText(t, code)`）不能靠静态扫描证明完整，必须由组件测试、状态矩阵或真实宿主预览覆盖。节点参数、枚举和显示名使用 `LocalizedText`/注册表生成，不在前端硬编码一套节点翻译。语言切换后重新读取，不缓存某一语言下的最终文案。
- **结构化日志。** 以宿主 `astrophoto.system.runlog` 为唯一事件入口，事件名、来源、阶段、结果、原因码和属性白名单登记在 `src/astrophoto/system/log_events.py`。只记录允许的安全字段，成功高频轮询沿用 `RouteSpec.quiet`。内置 MCP 通过 `event_sink` 回调把事件交给宿主，独立装配不写文件。 [结构化日志](modules/diagnostics.md#结构化日志)
- **通知、局部反馈与去重。** 成功 4 秒、警告 8 秒、需要用户处理的错误持续到关闭，`info` 默认 4 秒；只有持续进度或待确认的 `info` 可用 `Infinity` 且必须由拥有者清除。同任务/页面同错误只保留一条，成功清除同任务旧错误，同一条件由多个控件报告时合并。普通表单保存优先原处反馈；后台任务、跨页面操作和不可逆操作才发成功通知。Agent 导入只在任务面板已打开并观察到该任务时通知成功。错误详情先给可执行动作，没有真实重试时不伪造重试按钮。
- **长任务、进度、取消与历史。** 只有实际异步、可恢复或需要回查的操作才建模为任务；同步查询和短请求不要套任务框架。进度只来自服务端回执的 `processed/total` 或明确阶段；只有后端提供真实取消能力时才显示取消，`cancel_requested` 不等于终态。任务面板、业务页局部进度和持久摘要读同一回执，清除面板展示不删除持久摘要。成功详情 30 天、失败/部分成功 90 天；需恢复、重试、清理或结果未确认的任务不精简，规则见[存储模块](modules/storage.md#任务历史与精简)。
- **诊断与隐私。** 导出包含日志安全投影及已保存的外部工具原始输出；界面提示原文可能包含路径和文件名。报告覆盖完整关联运行和时间上下文，服务端先用临时文件完成归档再下载，不人为限制 ZIP 大小或事件条数。ComfyUI 自带 “Show report” 是另一项功能，扩展不能控制或宣称其已脱敏。
- **资源与文件。** 打开或创建的进程、线程、WebSocket、AbortController、Blob URL、DOM 监听器和临时目录由创建者释放；节点 Widget 的 `onRemove`/Vue `onUnmounted` 必须覆盖正常关闭和异常路径。受管文件、源文件和节点结果的所有权见[工作流模块](modules/workflow.md#节点结果目录)和[存储模块](modules/storage.md)；不要把完整路径写入默认错误首屏或普通日志，也不要把临时状态放进全局长期缓存。

### 现有例子

- **新增用户可见错误。** 例如 Siril 在执行叠加时退出且返回码为 1，使用已登记的 `SIRIL_RUN_FAILED`，附实际命令阶段、退出码和运行编号。节点首屏可显示「Siril 叠加在命令执行阶段中止，退出码为 1」，在详情展示编号及安全证据。为错误码、中英文、节点短消息和实际调用方补测试，覆盖无匹配词条与意外异常路径。入口：[错误目录](../src/astrophoto/core/error_catalog.py)、[节点包装](../src/astrophoto/workflow/node_definition.py)、[错误文案](../src/frontend/src/i18n/errorText.ts)、[词条测试](../tests/packaging/test_error_catalog_translations.py)。
- **新增长任务。** 持久任务拥有 `operation_id`、`phase`、`receipt.processed/total`、`created_ns`、`finished_ns`、`cancel_requested`，失败保留 `error.code`，部分完成用真实计数。后端只声明真实具备的能力，前端 `canCancelTask`/重试/继续入口按回执显示。入口：[任务面板](../src/frontend/src/features/tasks/TaskPanel.vue)、[任务状态](../src/frontend/src/features/tasks/taskState.ts)、[操作调度](../src/astrophoto/storage/operations.py)、[历史精简](../src/astrophoto/storage/history.py)。
- **首版诊断接入示例。** Core「结果入库」节点用执行编号记录来源验证结果，创建任务时原子保留来源，收到任务号记录已受理。后台按实际回执报告失败阶段、失败码和任务号。节点与任务通知沿原渠道出现，点详情按编号读取安全证据。 [Core 五节点适配](../.agents/features/abandoned/feature/2026-12-09_统一SQLite日志与MCP诊断/log.md#4-完整适配实例core-五个公用节点)

### 门禁与人工审查

完整门禁命令见上方「常用命令」；CI 分组与本地一致。

自动门禁的边界：`test_frontend_translation_keys.py` 只校验字面量键；`test_library_architecture.py` 只证明 MCP 不直接用 SQLite/SQLAlchemy，不证明运行时没有绕过业务层；`test_error_catalog_translations.py` 覆盖登记的生产码和旧命名空间；`tests/backend/test_error_catalog.py` 扫描字面量 `StorageError("...")` 首参；`tests/backend/test_runlog.py` 证明当前白名单行为，不证明所有新字段都被人工归类。

需要人工或真实环境验证的内容：通知时长、去重与窄布局（组件场景测试 + 用户预览）；动态翻译键和运行时错误码（状态矩阵 + 真实错误路径）；日志新增字段的敏感性（审查 + 诊断样本）；取消与进度是否真实（隔离集成 + 真实 Siril/任务）；真实宿主节点关联、Widget 布局与焦点（8188 预览）；MCP 客户端连接与角色（真实客户端）；支持的本机卷与统一诊断文件峰值（按 Feature 的独立容量场景验证）。

### 完成定义

一个新增功能至少说明：适用与不适用的规则及原因；用户可见行为是否已确认、界面是否需要用户预览；错误码、中英文文案、日志事件、通知和任务状态的归属；数据与文件所有权、取消/恢复/清理和隐私边界；运行了哪些源码、单元、组件、隔离集成、真实宿主、真实 Siril 或真实 MCP 检查，未运行什么；长期契约变化是否同步实现、调用方、测试和权威文档，一次性证据是否留在 Feature。没有自动检查能证明“全项目文案正确”或“所有真实客户端已兼容”，不用宽泛字符串扫描、固定 sleep、删除断言或跳过测试制造通过。

## 节点接口

公共声明入口为 `src/astrophoto/workflow/node_definition.py`，共享画布控件在 `src/frontend/src/node_components/`。Core 节点分别在 `src/astrophoto/nodes/` 声明，由该目录的注册表和 `src/astrophoto/nodes/bundle.py` 交给宿主。Siril 的清单位于 `src/astrophoto_software/siril/registry.py`，目前 `asinh.py` 和 `autostretch.py` 使用公共 V3 声明，其余节点由 Siril 的注册表装配。迁移方向见[节点接口单轨迁移](../.agents/features/completed/refactor/2026-12-06_节点接口单轨迁移/log.md)。

`NodeDefinition` 将节点 ID、分组、中英文名称和说明、输入输出、参数、预览配置与 Python `backend` 放在一处。`Input`、`Output` 使用 V3 类型名或自定义类型，`LocalizedText` 提供英文与中文；声明生成 V3 Schema 和中文节点翻译。普通后端接收声明的输入和参数；单输出直接返回值，多输出按顺序返回元组。需要宿主上下文的节点可声明 `with_node_context=True`，由后端接收节点类，并可返回原生 `NodeOutput`。目前自动同步中文资源的脚本只消费 Siril 注册表，其他能力模块的声明尚未接入该流程。

## 发行与安装

根 `pyproject.toml` 的 `project.version` 是唯一版本来源，MCP 从该文件读取版本；Tag 使用 `vX.Y.Z`，脚本接受无前导零的稳定 SemVer。更新依赖后更新 `uv.lock` 并随变更保存。

```sh
uv run python scripts/release.py sync 0.0.1
uv lock
uv run python scripts/release.py check --tag v0.0.1
pnpm -C src/frontend build
uv run python scripts/release.py registry
uv run python scripts/release.py artifacts --registry dist/registry.zip
```

发行前运行相关后端、MCP、前端和集成测试，检查目标宿主 Python 与依赖兼容性。源码 checkout 和 Registry 安装均通过 Extension 依赖声明安装运行依赖；Registry 构件包含根入口 `__init__.py`、`src/` 下 `astrophoto/`（业务核心、内置节点、MCP 运行源码和产品 Skill）、`astrophoto_software/siril/` 的 Python 运行文件，以及 JS/CSS、翻译、README、LICENSE 及发行元数据。`requirements.txt` 从根项目依赖生成。

`.comfyignore` 排除 MCP 测试及项目元数据、前端源码、开发工具、测试、用户数据、数据库、日志和临时文件。构建从 Git 跟踪文件及未忽略的新文件中筛选，复制到临时目录后调用 comfy-cli 的 `zip_files` 打包，不修改用户的 Git index；`release.py` 验证必要文件、版本、依赖和排除边界，见[清单测试](../tests/packaging/test_contents.py)。不要在源码 checkout 根直接执行 `comfy node publish`，应发布经检查的暂存构件。

`release.yml` 在 `v*` Tag 上复用 CI，执行测试并生成、检查 Registry ZIP，随后在 `comfy-registry` environment 使用 `COMFY_REGISTRY_TOKEN` 发布经检查构件，不创建 GitHub Release。已发布版本不可覆盖，失败后先确认 Registry 实际状态再决定重试或升版。本地清单测试覆盖打包器生成的 ZIP 及从解压构件导入源码，不等同于真实 Manager 安装、更新、卸载或真实发布。

Registry 包包含科学节点、Astropy/Pillow 依赖声明、共享 JS/CSS 及节点翻译；Siril 官方程序由用户独立安装。样本 FITS、处理回执、配置、Workspace 和 Cache 不进入发行构件。处理语义见 [Siril 模块](modules/siril.md)。

## 数据根

开发验证从独立的 V1 Data Root 初始化。数据根固定为当前用户目录的 `~/.src/astrophoto/`，产品不提供自定义根；测试与开发宿主通过重定向 `HOME`/`USERPROFILE` 获得隔离数据根。遇到开发期数据库，按[存储模块](modules/storage.md#v1-数据与接口)换用新的隔离用户目录。

宿主在 V3 `on_load` 注册路由，安装清理回调后异步开库。使用隔离空根启动，不打开浏览器，通过状态接口确认就绪，开库成功后核对 `config/`、`database/assets.db`、`storage/{objects,.staging}/` 和 `runtime/{cache,logs,locks}/`；保留已有目录，另选空根验证首次创建。扩展侧的初始化测试入口为 `tests/backend/test_storage_init.py`、`tests/integration/test_storage_api.py` 和 `tests/integration/test_storage_init.py`。
