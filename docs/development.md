# 开发指南

从仓库根目录执行下列命令。首次开发先[初始化环境](#环境初始化)，已有环境直接看[日常开发启动](#日常开发启动)或[常用命令](#常用命令)。测试归属见[测试规范](testing.md)，Agent 操作授权见 [AGENTS.md](../AGENTS.md#沟通与协作)。

## 仓库布局

| 路径 | 用途 |
| --- | --- |
| [__init__.py](../__init__.py)、[host/](../src/astrophoto/host/) | ComfyUI 扩展入口、节点装配、服务启动与关闭 |
| [src/astrophoto/](../src/astrophoto/) | Core 节点、工作流、存储、业务服务、HTTP 与 MCP |
| [src/astrophoto_software/](../src/astrophoto_software/) | 各 Software 的实现和独立测试 |
| [src/frontend/](../src/frontend/) | Vue 与 TypeScript 源码、前端工具和测试 |
| [js/](../js/)、[locales/](../locales/) | 宿主直接加载的前端产物与翻译资源 |
| [tests/](../tests/)、[scripts/](../scripts/) | 公共框架与 Core 测试、工程脚本 |
| [docs/](README.md)、[.github/workflows/](../.github/workflows/) | 开发文档、持续集成与发布流程 |

## 环境初始化

项目使用 uv 管理独立的 `.venv`。[.python-version](../.python-version) 指定默认解释器，[pyproject.toml](../pyproject.toml) 的 `requires-python` 定义支持范围，[uv.lock](../uv.lock) 锁定开发依赖。前端工具和命令见 [package.json](../src/frontend/package.json)。

```powershell
uv sync
pnpm -C src/frontend install --frozen-lockfile
```

ComfyUI 使用自己的 Python 环境和计算设备配置。扩展放在宿主的 `custom_nodes/ComfyUI_AstroPhoto/` 下。若宿主使用根目录中的 `.venv`，可从扩展根目录安装运行依赖。

```powershell
uv pip install --python ..\..\.venv\Scripts\python.exe -r requirements.txt
```

宿主解释器在其他位置时替换 `--python` 后的路径。只向宿主安装扩展的运行依赖，开发工具留在项目环境中。

## 日常开发启动

### 1. 终端一启动前端监听

如果当前工作树已有 `watch` 进程，直接复用。否则在扩展仓库根目录运行以下命令。

```powershell
pnpm -C src/frontend watch
```

等待首次构建成功，保持终端运行。Vite 会持续将前端变更写入 `js/`，页面由 ComfyUI 宿主提供。

### 2. 终端二启动 ComfyUI 宿主

另开终端，进入同一扩展仓库根目录。若本项目开发宿主已在运行，核对实例后直接复用。否则运行[启动脚本](../scripts/start_astrophoto_dev_host.ps1)。

```powershell
.\scripts\start_astrophoto_dev_host.ps1
```

仅在宿主需要 CPU 模式时追加 `-Cpu`。

### 3. 打开开发页面

等待宿主启动后，打开 [ComfyUI](http://127.0.0.1:8188/)，进入 AstroPhoto 侧栏。页面未加载或素材库未就绪时，按[本机前端预览](#本机前端预览)核对实例和存储状态。

### 4. 修改后如何生效

| 修改内容 | 生效方式 |
| --- | --- |
| Vue、TypeScript、CSS | 等待 `watch` 构建成功后刷新页面，无需重复运行 `build` |
| Python 后端或节点注册 | 重启宿主后刷新页面 |
| 节点或分组翻译 | 运行 `uv run python -m scripts.node_locales`，重启宿主后刷新页面 |
| 宿主运行依赖 | 在宿主环境安装更新后重启宿主 |

## 常用命令

| 目的 | 命令 |
| --- | --- |
| 检查 Python 锁文件 | `uv lock --check` |
| Python 静态检查 | `uv run ruff check src tests scripts __init__.py` |
| 公共 Python 测试 | `uv run pytest` |
| 单个 Software 测试 | `uv run pytest src/astrophoto_software/basic_nodes/tests` |
| 前端类型检查 | `pnpm -C src/frontend typecheck` |
| 前端代码检查 | `pnpm -C src/frontend lint` |
| 首次准备浏览器测试 | `pnpm -C src/frontend exec playwright install chromium` |
| 前端构建与组件测试 | `pnpm -C src/frontend test` |
| 仅构建前端 | `pnpm -C src/frontend build` |
| 持续构建前端 | `pnpm -C src/frontend watch` |

### 测试分层与验证责任

先按[测试所有权](testing.md#测试所有权)选择目录，再按验证目标选择用例。根目录 `uv run pytest` 的收集范围由 `testpaths` 决定，不包含各 Software 的独立测试、前端或真实宿主脚本。完整命令与 CI 范围见[测试规范](testing.md#运行与验证)。

## 宿主验证

### 本机前端预览

按[日常开发启动](#日常开发启动)启动服务。脚本默认使用上两级目录中的 ComfyUI 和宿主 `.venv`，监听 `127.0.0.1:8188`。用 `-HostRoot` 或 `-Python` 指定其他宿主路径或解释器。端口被占用时先核对实例，不自动切换端口。

通过[扩展状态](http://127.0.0.1:8188/astrophoto/v1/status) 核对扩展 ID、实际数据根和存储状态。访问素材前确认 `storage.status` 为 `ready`。Agent 自动重启的范围见[操作授权](../AGENTS.md#开发环境与操作授权)。

日常预览无需运行浏览器回归。需要自动化验证时，按[真实宿主验证](testing.md#真实宿主验证)选择隔离环境。

### 数据根

默认数据根为 `~/.astrophoto/`。[路径解析](../src/astrophoto/core/paths.py) 优先采用 `ASTROPHOTO_DATA_HOME` 指向的具体目录。启动脚本仅为宿主子进程指定 `.artifact/dev-home/.astrophoto/`，保留用户原有的 `HOME` 和 `USERPROFILE`。

开发素材、报告和临时文件放在 `.artifact/`，应当能从源码重新生成。常规重启保留数据，清理范围遵循[开发环境与操作授权](../AGENTS.md#开发环境与操作授权)。

## 新增或修改功能

| 变更 | 先查阅 |
| --- | --- |
| 模块职责与依赖方向 | [架构总览](architecture.md) |
| Software、算法和控件 | [Software 开发指南](modules/software.md) |
| 节点连线、预览、正式执行 | [工作流](modules/workflow.md) |
| 前端交互与界面 | [前端模块](modules/frontend.md) |
| HTTP 或 MCP 契约 | [接口参考](api/README.md)与 [MCP 模块](modules/mcp.md) |
| 数据、错误与日志 | [存储](modules/storage.md)与[诊断](modules/diagnostics.md) |

### 节点接口

从 [astrophoto.workflow](../src/astrophoto/workflow/__init__.py) 导入声明类型。节点结构、参数选择、组件绑定和分组顺序见 [Software 开发指南](modules/software.md#节点结构)。节点或分组文案变化后运行 `uv run python -m scripts.node_locales` 同步翻译。

### 工程脚本

- Python 依赖变更后更新 `uv.lock`，运行 `uv run python scripts/release.py sync` 从项目元数据同步 `requirements.txt`。前端依赖变更时同步 pnpm 锁文件。
- 接口变化后运行 `uv run python -m scripts.api_inventory --output docs/api/inventory.json` 更新机器可读清单。需要浏览参考页时运行 `uv run python scripts/render_api_reference.py --output .artifact/api-reference`。

## 发行与安装

用户安装见[项目说明](../README.md)。项目版本在 [pyproject.toml](../pyproject.toml) 的 `project.version` 维护。发布前核对依赖、前端产物、节点翻译和[发行过滤规则](../.comfyignore)。

```powershell
uv run python scripts/release.py check
uv run python scripts/release.py registry
uv run python scripts/release.py artifacts --registry dist/registry.zip
```

[发行脚本](../scripts/release.py) 在临时目录打包。构件包含扩展入口、运行源码、产品 MCP Skill、前端产物、翻译和安装元数据。开发环境、测试及本地数据不随包发布。

[发布工作流](../.github/workflows/release.yml) 在 `v*` 标签上复用 [CI](../.github/workflows/ci.yml)，校验标签与项目版本，下载、检查并解压 CI 产物后从暂存目录发布。发布失败时先核对 Registry 上的实际状态。
