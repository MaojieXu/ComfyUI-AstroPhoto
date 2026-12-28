# 本地开发宿主

[开发指南](development.md) · [开发实例与端口](development.md#开发实例) · [日常启动](#日常开发启动) · [常用命令](#常用命令) · [宿主验证](#宿主验证) · [开发产物](#开发产物管理)

在 ComfyUI 扩展根目录执行以下命令。安装依赖、运行验证或清理数据前，先核对[操作授权](../AGENTS.md#开发环境与操作授权)。

## 环境初始化

Windows 本地从 `ComfyUI/custom_nodes/<扩展目录>` 开发，运行、调试、测试和静态检查共用 `ComfyUI/.venv` 中的 Python 3.12。以下命令都从扩展根目录用原生 PowerShell 执行。编辑器选用 `..\..\.venv\Scripts\python.exe`。无需激活环境，不在扩展目录创建 `.venv`。

`Get-Command uv.exe` 应指向独立安装的 Windows uv。确认宿主的 `main.py`、`..\..\.venv\pyvenv.cfg` 与解释器属于同一份 ComfyUI。不要设置 `UV_PROJECT_ENVIRONMENT` 指向宿主。项目级 `uv run` 可能创建扩展环境，`uv sync` 或 `uv pip sync` 可能移除宿主或其他插件所需的包，本地均不使用。

仅使用扩展时，按[安装说明](../README.md)安装运行依赖。开发机初次配置或依赖变化时，经授权再按以下步骤增量补齐。`dev` 组包含 pytest、Hypothesis、Ruff 和打包测试调用的 `comfy-cli`，无需发布扩展。

```powershell
$hostPython = '..\..\.venv\Scripts\python.exe'
$installed = uv pip freeze --python $hostPython
if ($LASTEXITCODE -ne 0 -or !$installed) { throw 'Check the ComfyUI environment.' }
$installed | uv pip install --python $hostPython -c - -r requirements.txt --group dev --dry-run
```

先核对预检仅新增需要的包。`-c -` 将已安装版本作为约束，遇到冲突先查清阻塞项，不自动降级或升级。确认后在同一终端执行下列命令，任一步失败即停止。

```powershell
$installed | uv pip install --python $hostPython -c - -r requirements.txt --group dev
uv pip check --python $hostPython
..\..\.venv\Scripts\python.exe -m pytest --version
```

日常按[常用命令](#常用命令)直接调用宿主解释器。缺包或解释器错误时停止相关验证并报告，不切换系统 Python、Anaconda、WSL，不注入其他环境的包。隔离测试使用独立数据根、数据库和端口，保留原有的测试扩展与子进程隔离。

[pyproject.toml](../pyproject.toml) 定义支持范围和依赖，[.python-version](../.python-version) 指定默认开发版本。CI 在独立检出中用 [uv.lock](../uv.lock) 复现依赖，另行验证干净安装、多版本和发行包。锁文件过期先核对声明，不将 CI 环境同步到宿主。

前端使用独立的 pnpm 锁文件，仅获准初始化或更新依赖时运行 `pnpm -C src/frontend install --frozen-lockfile`。版本与排障见[前端工程手册](../src/frontend/README.md)。

宿主目录不带版本号。运行版本查 `/system_stats`，源码版本查宿主 Git 标签及 `comfyui_version.py`。仅在明确要求时升级至官方最新稳定版，先核对本地修改、运行依赖和回退版本，升级后验证宿主、前端及扩展。启动不更新源码或安装依赖。迁移父目录后重新核对宿主解释器和数据根。

## 日常开发启动

首次运行按[环境初始化](#环境初始化)准备依赖。在能读取 Windows 进程和端口的宿主 PowerShell 中，从仓库根执行一次。GPU 环境可省略 `-Cpu`。

```powershell
.\scripts\start_astrophoto_dev_host.ps1 -Cpu
```

脚本按工作树互斥启动。第二次调用与第一次重叠时会提示正在启动，请等待第一次的结果。脚本只补启动缺少的一端，两端都未运行时并行启动。返回地址、启动或复用状态、监听 PID 和脚本内耗时，不含对话、审批和浏览器加载。性能复测分别记录两端停止后首次执行、就绪后再次执行的结果，复用时两个 PID 应保持不变。不要为日常启动主动停止服务。

- 新启动时按[端口优先级](backend/core.md#后端配置管理)读取端口，保留宿主自己的配置加载。复用时按当前运行身份从 `/status` 和 `/mcp` 取得实际地址，分别核对 HTTP 与 MCP 回环监听、同一宿主 PID、解释器、入口及开发库身份。显式 `-McpPort` 必须匹配运行端口。保存后待重启的偏好和新终端的环境变量不改变已运行实例，设备参数也只在新启动时生效。
- 前端匹配本工作树的 Vite `build --watch`，要求 `js/main.js` 和 `js/assets/main.css` 均非空且写入时间不早于该监听进程的创建时间。复用不证明最近一次增量构建成功。仅做前端开发时按[监听规则](../src/frontend/AGENTS.md#测试与收尾)复用监听，缺少时可单独运行 `pnpm -C src/frontend watch`。
- 端口冲突、身份不符、重复监听或监听参数不明时退出，不抢占端口。已知 MCP 启动失败时报告具体原因。等待上限约 90 秒，等待前端后会重新确认后端。失败按[宿主验证](#宿主验证)核对仍在运行的进程，前端失败时先看构建错误。不要在沙箱中重复探测宿主。

用户自行打开 [8188](http://127.0.0.1:8188/)，进入 AstroPhoto 侧栏。获准代为预览时遵循[浏览器边界](../AGENTS.md#用户可见前端改动)。未迁移能力显示不可用，不通过旧后端补齐。

### 修改后如何生效

| 修改内容 | 生效方式 |
| --- | --- |
| Vue、TypeScript、CSS、前端界面翻译 | 复用当前工作树的 `watch`，构建成功后刷新浏览器，不重启 ComfyUI |
| 后端运行时代码、节点注册或宿主启动配置 | 需要重新加载才能生效时，重启对应宿主并刷新页面 |
| 节点或分组翻译 | 当前入口无注册节点，保留工作台使用的静态词条。Software 接入后按其正式声明恢复生成 |
| 宿主运行依赖 | 在宿主环境安装更新后重启宿主 |

## 常用命令

此表用于选择入口，不是执行清单。日常按[交付流程](development.md#交付流程)集中检查。CI 独立运行。

| 目的 | 命令 |
| --- | --- |
| 检查 Python 锁文件 | `uv lock --check` |
| C0 静态检查示例 | `..\..\.venv\Scripts\python.exe -m ruff check tests/unit/host/test_launch.py` |
| C0 命名与说明示例 | `..\..\.venv\Scripts\python.exe scripts/check_standards.py --path tests/unit/host/test_launch.py` |
| 依赖和测试边界 | [架构检查](backend/architecture.md#架构检查) |
| C1 最小连通 | 见[精确选择与时限](testing.md#本地分级入口)。仅选具体用例，不能凭 `quick` 判定耗时或授权 |
| 模块、全量、Software、实机专项 | 按用户明确要求的范围查看[专项入口](testing.md#验证命令) |
| 前端监听与单次构建 | `pnpm -C src/frontend watch` 或 `pnpm -C src/frontend build` |
| 前端检查与测试 | 见[新版验证环境](testing.md#新版前端测试环境)及[工程命令速查](../src/frontend/README.md#4-命令速查) |

### 测试分层与验证责任

开发按[本地测试分级](testing.md#本地测试分级)和[行为测试预算](testing.md#行为测试预算与停止)收尾。普通启动、热更新或重载不追加测试。裸 pytest、`pnpm test` 和模块别名可能收集集成用例。

## 宿主验证

**改动后的重载。** 按[重启规则](../AGENTS.md#开发环境与操作授权)在确需重载时集中处理。用已有证据核实身份、数据根和安全关闭条件。用户明确要求数据库集成验证时再查[新建、独占和重开](../tests/integration/storage/library/test_runtime.py)。不可将日常库作为测试目标。

停进程之前先核对[唯一日常启动入口](../scripts/README.md)、原参数、解释器、数据根和恢复条件。自动审批拒绝时不得绕过，报告原实例状态、拒绝原因和恢复所需的最小操作。

**启动失败。** 先按实际错误区分端口占用、进程退出、存储不可用和前端构建失败。CIM 拒绝、沙箱端口列表为空、请求超时或浏览器不可访问只说明本次观察受限。核对宿主的监听 PID、启动入口、状态和数据根身份。证据冲突时先查已有实例，禁止重复启动。

若怀疑初始化或开库逻辑有误，先查看现有日志与代码。只有用户要求集成验证时才在隔离根复现。隔离用例通过只证明该环境的行为。开库失败不能单独证明旧库不兼容，也不授权删除或重建。工具排障结合实际返回、官方说明和本机状态，分开报告已证实事实、可能原因及下一项最小检查。

重建开发根时使用失败即停的命令作用域（PowerShell 使用 `$ErrorActionPreference = 'Stop'`）。先确认项目路径、实例、确需重建及无链接越界，再停对应进程，确认退出和锁可取得。任何错误或无法证明归属时立即停止，禁止在失败后继续删除。处理期间防止其他实例重新取得该根，完成后按需核对新实例身份。

### 本机前端预览

用户要求本机预览并允许相应操作时，核对 8188 进程实际加载 `astrophoto` 及常规 `js/` 产物，比较宿主返回的 JS、CSS 与本次构建。仅端口、页面标题或连接弹窗正常均不足以证明接入。

在同源工作台通过宿主 API 读取 `/astrophoto/v1/status`，携带 `X-AstroPhoto-Local: 1`。核对 `runtime_id`、存储状态、就绪时的 `storage.instance_id` 与独立根身份。按[接口契约](backend/http.md#接口参考)携带当前运行时身份读取 MCP 详情，核对运行时实际地址。根路径由启动环境核实，不要求状态响应公开本地路径。

日常预览无需运行浏览器回归。用户明确要求自动化实机验证时，按[真实宿主验证](testing-special.md#真实宿主验证)选择隔离环境。启动、排空和原生退出限制见[运行时指南](backend/architecture.md#应用宿主与并发)。仅要求重启时遵守[重启规则](../AGENTS.md#开发环境与操作授权)。

### 数据根

新版 [RuntimeAppSettings](../src/astrophoto/core/config/manager.py) 默认从 `~/.astrophoto/` 读取[系统配置和用户偏好](backend/core.md#后端配置管理)。`ASTROPHOTO_DATA_HOME` 直接指定最终根，不重复追加 `.astrophoto`。隔离测试不得复用开发根。

## 开发产物管理

仓库根目录的 `.artifact/` 按需创建，排除在 Git 和发行包之外。**只清理工具缓存时选 `.artifact/cache/`**。清空整个目录会一并删除开发库和受管素材。重建与清理按[开发环境与操作授权](../AGENTS.md#开发环境与操作授权)执行。

| 相对路径 | 内容 | 清理时机 |
| --- | --- | --- |
| `dev-home/` | 仅存放扩展数据根 `.astrophoto/` 和同级 `.astrophoto.lock` | 主动重置时先停用对应宿主 |
| `cache/pytest/`、`cache/ruff/` | [项目配置](../pyproject.toml)指定的工具缓存 | 工具退出后可清理，pytest 会丢失上次失败记录 |
| `tests/integration/<运行编号>/`、`tests/e2e/<运行编号>/` | 跨进程使用的隔离数据根、输入与输出 | 测试结束后释放资源，只清理本轮目录 |
| `performance/` | [性能实验](../tests/performance/README.md#实验归属与资源)的报告、数据集及隔离副本。IMAGE Demo 数据根位于副本内部的 `.artifact/image-demo/.astrophoto/` | 停止隔离实例并确认不再复用后按实验清理 |
| `reports/coverage/`、`reports/performance/` | 覆盖率及需要留存的测试套件耗时报告 | 按需覆盖或删除 |
| `reports/host/`、`reports/screenshots/` | 宿主验证报告及配套截图、独立截图 | 核对结果后按需删除 |
| `temp/` | 一次性脚本、补丁、临时响应和验证用 ZIP | 任务结束时清理本次文件 |

正式发行 ZIP 放入 `dist/`。固定测试样本随所属测试维护，外部原始素材保留在原位置。VS Code 可通过本地 `files.exclude` 隐藏 `__pycache__`、`.venv`、`.codegraph`、`node_modules` 和 `.artifact/cache`，保留开发库可见。

## Windows 开发命令规范

- 调用带 Shell 选择的命令工具（如 `exec_command`）时，每次显式传 `"shell": "powershell"`；禁止省略，禁止改用 `bash`、`cmd`、WSL 或 Git Bash，失败也不得换壳重试。
- 每条命令保持简短、独立、可验证，只做一件事；不要拼接复杂管道、嵌套引号或多任务长脚本，少用 .NET 方法链。不照搬 Bash 写法：环境变量用 `$env:NAME = 'value'`，路径拼接用 `Join-Path`，条件执行用独立命令或 `if`，不要用 `export`、`mkdir -p`、`rm -rf`、`/dev/null`、heredoc 或 `sed -i`。
- 检索优先 `rg`：内容用 `rg -n`（固定串加 `-F`），枚举文件用 `rg --files`；包含隐藏文件或被忽略项时加 `--hidden --no-ignore`。读取用 `Get-Content -LiteralPath`（行范围 `Select-Object -Skip/-First`，末尾 `-Tail`）；属性和目录用 `Get-Item`、`Get-ChildItem`。
- 修改既有代码或文档优先宿主直接提供的 `apply_patch` 等专用补丁工具；工具列表没有时，再用 PowerShell 的 `Set-Content -LiteralPath` 或 `[IO.File]::ReadAllText/WriteAllText` 精确改写并保留 UTF-8/LF。不要在 Shell 中嵌入多行补丁或整段脚本。
- 文件操作用完整 cmdlet 名和字面路径：目录用 `New-Item -ItemType Directory -Path`（`New-Item` 不接受 `-LiteralPath`），复制/移动/重命名/判断用 `Copy-Item`、`Move-Item`、`Rename-Item`、`Test-Path`，并优先传 `-LiteralPath`。本执行器会拦截 `Remove-Item` 的 `-Force` 和 `-Recurse`；确认目标在授权临时目录后，逐个 `Remove-Item -LiteralPath` 删除文件再删空目录，或停止报告，不得绕过。
- 从扩展根显式调用 `..\..\.venv\Scripts\python.exe`，后接脚本路径、`-m pytest` 或 `-m ruff`。用原生 PowerShell 和独立 uv，缺包或解释器异常时停止相关验证并报告，不切换 Anaconda、WSL、系统 Python 或临时环境。安装须单独获准，先预检对宿主的影响，不擅自替换既有包或重建、删除宿主环境。前端在 `src/frontend` 按 `package.json` 用 `pnpm` 执行脚本，不擅自运行 `install`/`ci`。
- 按命令行工具的实际输出和退出码判断：PowerShell 原生命令看 `$LASTEXITCODE`，cmdlet 看 `$?`。失败先定位原因，不无依据重试；连续失败改为更简单的单步命令，不通过换解释器、改配置或换 Shell 规避。
