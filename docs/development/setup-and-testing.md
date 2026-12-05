# 开发与验证

本文负责开发环境、工程命令和隔离宿主操作；验证责任由[测试分层](testing.md)定义，发行由[双包发布](publishing.md)定义。环境、脚本或测试入口变化时更新本文。

## 仓库布局

从仓库根目录按任务定位实际入口。模块之间的依赖和运行生命周期见[系统架构](../architecture/overview.md)。

| 路径                                                                       | 开发入口                                                                                                                                       |
| -------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- |
| `__init__.py`、`nodes/`                                                    | V3 扩展入口，绘图板与科学数据节点                                                                                                              |
| `astrophoto/host/`                                                          | 宿主运行时装配、处理 Bundle 接口、事件和宿主适配 |
| `astrophoto/core/`、`astrophoto/api/`、`astrophoto/system/`              | 核心配置与错误、公共 HTTP 注册和分发、宿主状态与日志 |
| `astrophoto/storage/`、`astrophoto/database/`                              | 数据根、工作区、缓存和迁移，SQLite 模型、连接及 Schema 版本                                                                                    |
| `astrophoto/assets/`、`astrophoto/equipment/`                              | 素材、设备与组合的 HTTP 声明、Pydantic 模型、业务操作、查询和持久写入，另含 FITS 元数据及设备快照                                              |
| `astrophoto/workflow/`                                                      | 在线画布用例、工作流检查、执行输入和节点预览 |
| `extension/frontend-entry.ts`、`extension/siril/`                          | Vite 统一入口，Siril 命令、处理会话、节点和路由。Bundle 专用界面位于 `extension/siril/frontend/`                                               |
| `frontend/src/`                                                            | `api/` 公共请求与系统接口，`bundles/` 接口，`features/` 业务界面及客户端，`host/` 宿主适配，`i18n/` 翻译，`shared/` 共用组件，`vendor/comfyui/` 复用的宿主组件 |
| `frontend/tests/`、`frontend/scripts/`                                     | Vue 组件与控件、宿主适配及 Playwright 用例，构建产物和代理检查                                                                                 |
| `js/`、`locales/`                                                          | 宿主加载的 JS/CSS 产物和随扩展发布的界面与节点翻译                                                                                             |
| `mcp/src/astrophoto_mcp/`、`mcp/tests/`                                    | 独立 CLI 与服务工厂，`clients/` HTTP 客户端、`runtime/` 会话和目标、`tools/` 工具及协议测试 |
| `tests/nodes/`、`tests/backend/`、`tests/integration/`、`tests/packaging/` | 节点、后端、跨组件与可选真实宿主、版本与发行边界                                                                                               |
| `pyproject.toml`、`scripts/`、`.github/workflows/`                         | 版本源与 uv workspace，发行、安装验证和 Siril 翻译脚本，CI 与发布流程                                                                          |
| `docs/`、`.agents/`                                                        | 长期文档与开发 Agent 工作资料。Feature、Skill 及历史资料的入口见[仓库指引](../../AGENTS.md)。                                                  |

## 开发环境与宿主

前端布局、宿主组件复用及主题适配见 [AstroPhoto 前端设计规范](../architecture/frontend.md)。用户可见的改动按[仓库设计流程](../../AGENTS.md#用户可见前端改动)确认和复核。仅在用户明确要求时使用 Computer Use 检查界面。

| 环境         | 当前基准                                                                      | 用途                                |
| ------------ | ----------------------------------------------------------------------------- | ----------------------------------- |
| uv workspace | Python 3.12、独立根 `.venv`                                                   | 开发、单元/HTTP 集成、MCP、打包测试 |
| ComfyUI 宿主 | 隔离 .venv：Python 3.12.16、Torch 2.15.0+cpu、Backend 0.46.0、Frontend 1.59.6 | 真实节点加载、执行、UI 与状态路由   |
| CI           | Python 3.12，Node 26.13.1                                                     | 支持范围与独立自动验证              |

`.python-version` 指定 3.12，两个发行包的 `requires-python` 均为 `>=3.12,<3.13`。根项目和 MCP workspace member 共用一个 `uv.lock`。在仓库独立 `.venv` 内运行 `uv sync`，禁止向 ComfyUI 的 Python 环境同步工作区依赖。节点单元测试使用 V3 替身，宿主依赖及其原生扩展接口由隔离的 ComfyUI 提供。集成时优先复用目标版本的原生机制。

### 开发宿主初始化与启动

首次在 Windows 上准备宿主时，从用于存放项目的目录执行以下 PowerShell 命令。使用独立的 ComfyUI `v0.46.0` 目录，其 `.venv` 只安装宿主及扩展的运行依赖。已有该版本的开发宿主时，可核对环境后复用。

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

在 AstroPhoto 仓库根目录按[安装与日常命令](#安装与日常命令)同步 Python 开发工作区、安装前端依赖并执行 `build`。持续开发前端时，可以在另一个终端从仓库根目录运行 `watch`，等待首次构建完成。

从 AstroPhoto 仓库根目录返回 ComfyUI 宿主根目录，指定独立的数据根并启动。先核对端口与当前运行实例，`8188` 已被占用且无法复用时，改用空闲端口。

```powershell
Set-Location ..\..
$env:ASTROPHOTO_HOME = Join-Path $PWD 'custom_nodes\ComfyUI_AstroPhoto\.artifact\.astrophoto'
New-Item -ItemType Directory -Force -Path $env:ASTROPHOTO_HOME | Out-Null
uv run --no-project --python .venv main.py --cpu --listen 127.0.0.1 --port 8188
```

宿主启动后打开 [http://127.0.0.1:8188](http://127.0.0.1:8188)，确认侧栏加载 AstroPhoto。需要独立的工作流、用户目录或测试数据时，使用下文的[本机前端预览](#本机前端预览)。

## 安装与日常命令

从仓库根目录执行。CI 固定 uv 0.13.8、Node 26.13.1 与 pnpm 11.13.1，前端使用自己的锁文件。Linux CI 安装 Playwright 时额外传 `--with-deps` 安装 Chromium 系统依赖。见 [CI 配置](../../.github/workflows/ci.yml)和[前端脚本](../../frontend/package.json)。

```sh
uv sync --frozen  # 按现有锁文件同步 Python 工作区依赖，不更新锁文件
uv run python --version  # 显示 uv 项目环境使用的 Python 版本
uv lock --check  # 检查 uv.lock 是否与项目依赖配置一致
uv run ruff check astrophoto extension nodes mcp/src mcp/tests scripts tests __init__.py  # 检查指定 Python 代码的 Ruff 规则
pnpm -C frontend install --frozen-lockfile  # 按前端锁文件安装依赖，不更新锁文件
pnpm -C frontend exec playwright install chromium  # 安装 Playwright 使用的 Chromium 浏览器
pnpm -C frontend typecheck  # 用 vue-tsc 检查前端类型，不生成文件
pnpm -C frontend lint  # 用 ESLint 检查前端和扩展代码，警告也会导致失败
pnpm -C frontend test  # 先构建前端，再运行 Vitest 浏览器测试
pnpm -C frontend build  # 构建 ComfyUI 使用的前端 JS 和 CSS
pnpm -C frontend check:build  # 检查构建产物、依赖及宿主相对资源路径
pnpm -C frontend check:proxy  # 用 Chromium 和模拟宿主检查代理前缀下的资源加载
```

`build` 生成 `js/main.js` 和 `js/assets/main.css`。前端开发默认运行 `pnpm -C frontend watch`（`vite build --watch`）监听源码并自动更新这些产物。启动前检查是否已有适用于当前工作树的监听进程：已有则复用，没有则启动一个；确认首次构建和本次变更的构建成功，失败时报告错误。监听构建成功后无需再手动运行 `build`。页面未自动更新时，构建完成后刷新浏览器。

`test` 先构建再运行 Vitest Chromium。只需执行单项组件测试时，可用 `pnpm -C frontend exec vitest run tests/components/SourceSync.test.ts`，将路径替换为相关测试，避免重复构建。发布或任务要求验证独立构建产物时执行 `build`。Python 节点或后端变更按实际情况重启宿主，重启前核对目标实例。产物就绪后，`check:build` 检查宿主相对路径，`check:proxy` 用 Chromium 检查代理前缀下的资源加载。

开发时 uv 从本地 workspace 解析 MCP，源码 `requirements.txt` 中的 `./mcp` 也从仓库根解析。可在已启动的 ComfyUI 之外单独启动 stdio 服务。修改 MCP 源码后，重启客户端管理的 MCP 进程以加载变更。本机连接和自动发现见 [MCP](../integrations/mcp.md)。

```sh
uv run astrophoto-mcp --version  # 输出独立 MCP 服务版本
uv run astrophoto-mcp --comfy-url http://127.0.0.1:8188  # 通过 stdio 启动 MCP，并连接指定 ComfyUI 实例
```

## 四类验证

### Unit Tests

```sh
uv run pytest tests/nodes tests/backend  # 运行节点与后端单元测试
uv run --project mcp pytest mcp/tests  # 使用 MCP 项目环境运行 MCP 测试
```

节点测试核验 V3 entrypoint、节点列表、Schema、输入校验和 LoadImage 委托/NodeOutput，
使用按 0.45.0 源码签名编写的窄 test double。Core 测试验证路径/配置和导入无写入副作用。
MCP 测试使用 FastMCP 内存 Client、HTTPX MockTransport 和可选真实 stdio 子进程，覆盖基础诊断、本机业务工具和自动发现。真实 stdio 按本轮授权范围单独执行或排除。

### Integration Tests

定位素材、项目、设备或直传的单项测试入口见[素材库与设备库测试](testing.md#素材库与设备库)。生成接口清单和参考页的命令见[API 维护入口](../api/README.md)。

```sh
uv run pytest tests/integration -m "not host"  # 运行不依赖真实宿主的集成测试
```

aiohttp TestServer/TestClient 测试真实 HTTP、原生 RouteTableDef、重复注册与状态变化，
但 ComfyUI 注册边界为替身。Vitest Chromium 运行 Canvas 真像素、触摸、上传序列化、错误分支，
另加载真实构建 main.js 验证独立 Vue 初始化、主题、国际化与 onRemove 清理。
真实 ComfyUI 加载与执行另由宿主用例验证。

### Host Runtime Verification

#### 本机前端预览

日常宿主的准备、启动和数据根设置见[开发宿主初始化与启动](#开发宿主初始化与启动)。以下流程用于需要独立工作区的隔离预览和宿主测试，执行前确认目标实例与数据根。隔离预览使用仓库下的 `.artifact/frontend-preview/` 工作区。复用其中的 `input/`、`output/`、`temp/`、`user/` 目录和下文指定的数据根。当前 ComfyUI 0.46.0 源码和 Python 环境位于系统临时目录下的 `astrophoto-http-host-v046-src/` 与 `astrophoto-http-host-v046-env/`；预览工作区的 `custom_nodes/ComfyUI_AstroPhoto` 指向本仓库。前端开发启动时按上述流程启动或复用监听构建，等待构建成功后使用宿主。

验收时分别记录 ComfyUI CLI 和 Desktop 实机结果。CLI 用隔离 Data Root 和回环地址，可验证扩展路由、stdio 连通性和常用端口回退。Desktop 还需启动一个已加载 AstroPhoto 的本机安装实例，核对 Desktop 端口锁记录的 PID、实际监听端口和 MCP 候选地址，并在宿主重启后检查重新发现。只有 Comfy Cloud 配置时，保留 Desktop 本机项的未覆盖状态。

当前预览将 `ASTROPHOTO_HOME` 指向同一工作区内的 `astrophoto-managed-import/`。新数据根的默认工作区位于 `storage/Local/`，旧测试数据根由开发环境按需重建。

从仓库根目录打开宿主环境的 PowerShell 执行以下命令。在 Codex 中，启动与探测都使用宿主环境执行（`require_escalated`）。沙箱中看不到端口或进程不能证明宿主未运行；应在宿主环境核对监听进程、工作区及 HTTP 状态，无法核实时报告限制。

```powershell
# 先检查端口。若已有监听，核对进程使用的是本预览工作区，再验证 HTTP。
Get-NetTCPConnection -LocalPort 8188 -State Listen -ErrorAction SilentlyContinue  # 查询 8188 监听连接及所属进程
```

端口空闲时启动；如果本预览实例已在运行，直接跳到 HTTP 验证。

```powershell
New-Item -ItemType Directory -Force -Path '.artifact/frontend-preview/input', '.artifact/frontend-preview/output', '.artifact/frontend-preview/temp', '.artifact/frontend-preview/user' | Out-Null  # 创建预览目录
$previewRoot = (Resolve-Path '.artifact/frontend-preview').Path  # 获取预览工作区绝对路径
$comfyHostRoot = (Resolve-Path (Join-Path $env:TEMP 'astrophoto-http-host-v046-src')).Path  # 获取 ComfyUI 宿主目录
$comfyPython = (Resolve-Path (Join-Path $env:TEMP 'astrophoto-http-host-v046-env/Scripts/python.exe')).Path  # 获取隔离环境的 Python
$env:ASTROPHOTO_HOME = Join-Path $previewRoot 'astrophoto-managed-import'  # 设置扩展数据根
$launchArgs = @(  # 配置 CPU、本地端口、扩展白名单及预览目录
    'main.py'
    '--cpu'
    '--listen', '127.0.0.1'
    '--port', '8188'
    '--disable-all-custom-nodes'
    '--whitelist-custom-nodes', 'ComfyUI_AstroPhoto'
    '--base-directory', ('"{0}"' -f $previewRoot)
    '--user-directory', ('"{0}\user"' -f $previewRoot)
    '--offline'
)
# 隐藏窗口启动目标宿主，将输出写入预览日志并返回进程信息
Start-Process -FilePath $comfyPython `
    -WorkingDirectory $comfyHostRoot -ArgumentList $launchArgs -WindowStyle Hidden `
    -RedirectStandardOutput (Join-Path $previewRoot 'comfy-stdout.log') `
    -RedirectStandardError (Join-Path $previewRoot 'comfy-stderr.log') -PassThru
```

在宿主环境等待 `comfy-stderr.log` 出现 `Starting server` 和 GUI 地址，然后执行：

```powershell
Get-Content .artifact/frontend-preview/comfy-stderr.log -Tail 20  # 查看宿主最近的启动日志
curl.exe --noproxy '*' -sS -o NUL -w '%{http_code}\n' --max-time 5 http://127.0.0.1:8188/  # 检查宿主首页 HTTP 状态
curl.exe --noproxy '*' -sS -o NUL -w '%{http_code}\n' --max-time 5 http://127.0.0.1:8188/extensions/ComfyUI_AstroPhoto/main.js  # 检查扩展前端资源 HTTP 状态
```

首页和扩展前端资源返回 HTTP 200 后，打开 AstroPhoto 侧栏触发开库。通过 `GET /astrophoto/v1/status` 确认 `storage.status` 为 `ready` 并核对返回的数据根，再生成、验证和导入分场景测试数据。导入命令拒绝已有同名记录。

```powershell
.\.venv\Scripts\python.exe scripts/generate_library_test_assets.py .artifact/test-assets  # 生成测试素材及清单
.\.venv\Scripts\python.exe scripts/verify_library_test_assets.py .artifact/test-assets  # 验证测试素材及清单
.\.venv\Scripts\python.exe scripts/import_library_test_assets.py .artifact/test-assets --data-root .artifact/frontend-preview/astrophoto-managed-import --seed-equipment --execute  # 核对数据根并导入测试素材和设备
```

进程 ID、首页 HTTP、扩展前端资源和数据目录状态分别证明进程已创建、Web 服务可用、构建产物已加载和素材库已就绪。记录本轮实际验证到的层级。

#### 宿主回归验证

迁移验收使用 ComfyUI `v0.46.0` 与 Frontend `1.59.6`。从隔离宿主的 `.venv` 启动 CPU 环境，监听回环，使用独立 Data Root、input、output、temp 及用户目录。本机业务 API 要求直接回环、单用户且未启用 CORS。以下 PowerShell 示例假定已准备可重开的基线工作流及证据目录，路径可替换为本机实际位置。先检查运行中宿主的状态和注册，再运行两种画布的浏览器用例。

```powershell
$env:COMFYUI_TEST_URL = 'http://127.0.0.1:8188'  # 指定真实宿主地址
uv run pytest tests/integration -m host  # 运行标记为 host 的集成测试
$env:ASTROPHOTO_BASELINE_WORKFLOW = (Resolve-Path '.artifact/frontend-migration/baseline/workflow.json').Path  # 指定基线工作流
$env:ASTROPHOTO_MIGRATION_EVIDENCE = (Resolve-Path '.artifact/frontend-migration').Path  # 指定验收证据目录
pnpm -C frontend test:host  # 在默认画布模式运行宿主浏览器测试
pnpm -C frontend test:host --nodes-2  # 在 nodes 2.0 画布模式运行宿主浏览器测试
```

`test:host` 使用真实浏览器检查侧栏、画布和当前工作流重开，绘图验收到临时 PNG 和 `[temp]` prompt 引用。实际宿主脚本位于 `frontend/tests/host/`。验证时使用包含已绘制像素、FITS 来源和 AutoStretch 的工作流。验证上传失败阻止提交、保留画布和重试成功，并区分真实宿主与浏览器模拟故障。绘图节点直接将带标注路径交给宿主 `LoadImage`，由宿主执行路径解析。

绘图故障链可在独立测试宿主复验：设置 `COMFYUI_TEST_URL` 为该宿主的回环地址、`ASTROPHOTO_DRAWING_EVIDENCE` 为截图目录后运行 `pnpm -C frontend test:drawing-host`。脚本在新浏览器页面构造临时画布并提交测试工作流；仅用于隔离宿主，不应指向含用户工作流或任务的实例。

### Packaging Verification

```sh
uv run pytest tests/packaging  # 运行打包与发行边界测试
uv run python scripts/release.py check  # 检查版本及发布配置一致性
uv build mcp --no-sources --out-dir dist/mcp  # 构建 MCP wheel 和源码包
uv run python scripts/release.py registry  # 构建 Comfy Registry 扩展 ZIP
uv run python scripts/release.py artifacts --registry dist/registry.zip --wheel dist/mcp/astrophoto_mcp-0.0.1-py3-none-any.whl --sdist dist/mcp/astrophoto_mcp-0.0.1.tar.gz  # 校验双包构件及清单
uv run python scripts/check_install.py dist/mcp/astrophoto_mcp-0.0.1-py3-none-any.whl --version 0.0.1  # 隔离安装 MCP wheel 并验证握手和工具调用
```

先构建前端再生成 Registry ZIP。上述 wheel/sdist 文件名以仓库版本 0.0.1 为例。发版检查和双包清单见[双包发布](publishing.md)。

根 pytest 默认收集 nodes/backend/integration/packaging，真实 host 测试默认 skip；不扫描
reference 或 MCP 的测试。MCP 有自己的 pytest 配置和 dev 依赖，保留独立入口。

## 现行前端边界

Vite 8、Vue 插件与 Tailwind 接法对齐 ComfyUI Frontend `v1.59.6`，保留独立的 AstroPhoto 配置和锁。`extension/frontend-entry.ts` 组装公共 `frontend/src/main.ts` 与 Siril Bundle，运行构件为 `js/main.js` 和 `js/assets/main.css`。宿主 `app`、`api` 仍走相对链接。Vue 和 Vue I18n 由扩展自己的构建提供，按宿主回调挂载和释放；绘图使用作用域样式，Tailwind 不引入全局重置。

## 数据根目录

开发验证从独立的 V1 Data Root 初始化。遇到开发期数据库，按[存储基线](../domains/storage.md#v1-数据与接口)切换到新的隔离位置。

`ASTROPHOTO_HOME` 可设为绝对目录，默认 `~/.astrophoto/`。宿主在 V3 `on_load` 注册路由。通过状态接口可观察数据目录未打开。使用隔离的空根打开侧栏，开库成功后核对 `config/`、`database/assets.db`、`storage/Local/` 和 `runtime/locks/`。保留已有目录，另选空根验证首次创建。维护和迁移操作见[本地存储](../domains/storage.md)。

扩展侧的初始化测试入口为 `tests/backend/test_storage_init.py`、`tests/integration/test_storage_api.py` 和 `tests/integration/test_storage_init.py`。集成用例直接调用扩展的 HTTP 接口，MCP 工具清单由 MCP 包的测试独立核对。
