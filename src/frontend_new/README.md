# AstroPhoto 前端工程操作手册

首次运行按第 1～3 节操作。已有开发环境可直接查看[命令速查](#4-命令速查)。架构、视觉规范、组件选型和测试设计见[前端开发指南](../../docs/frontend_new.md)。

## 1. 环境准备

以下示例使用 Windows PowerShell。从扩展仓库根目录进入前端工程，后续命令均以 `src/frontend_new/` 为起点。

```powershell
Set-Location .\src\frontend_new
node --version
pnpm --version
```

使用 [package.json](package.json) 中 `packageManager` 指定的 pnpm。预览需要已安装 AstroPhoto 运行依赖的 ComfyUI 宿主，准备方法见[环境初始化](../../docs/development.md#环境初始化)。

## 2. 安装依赖

```powershell
pnpm install --frozen-lockfile
```

首次运行浏览器测试时，若缺少 Chromium，执行 `pnpm exec playwright install chromium`。

新增运行依赖用 `pnpm add <包名>`，开发工具用 `pnpm add -D <包名>`。变更依赖时同步检查并提交 [package.json](package.json) 和 [pnpm-lock.yaml](pnpm-lock.yaml)。

## 3. 日常开发

### 终端一：持续构建

执行 `pnpm watch`，等待首次构建成功并保持终端运行。已有同一工作树的监听进程时直接复用。此命令执行 `vite build --watch`，不会启动网页服务器或自动刷新浏览器。

### 终端二：启动宿主

已有新版实例时直接打开其地址。保留原版实例时使用[隔离预览](#隔离预览)。否则在新终端中进入 `src/frontend_new/`，启动[开发宿主](../../scripts/start_astrophoto_dev_host.ps1)。

```powershell
$env:ASTROPHOTO_FRONTEND = 'new'
..\..\scripts\start_astrophoto_dev_host.ps1
```

脚本默认使用 ComfyUI 根目录中的 Python 虚拟环境。宿主或解释器在其他位置时指定 `-HostRoot` 或 `-Python`。仅在需要 CPU 模式时追加 `-Cpu`。脚本在后台启动宿主，关闭终端不会停止该进程。

打开启动输出中的地址，例如 [ComfyUI 开发实例](http://127.0.0.1:8188/)，点击左侧「天文」或「AstroPhoto」。

| 修改内容 | 生效方式 |
| --- | --- |
| Vue、TypeScript、CSS、界面翻译 | 等待构建成功，刷新页面 |
| Vite 配置、前端依赖 | 停止监听，必要时更新依赖，再启动监听 |
| Python 后端、节点注册或前端选择变量 | 重启对应宿主并刷新页面 |

## 4. 命令速查

| 命令 | 用途 |
| --- | --- |
| `pnpm watch` | 持续构建，按 Ctrl+C 停止 |
| `pnpm build` | 单次构建 |
| `pnpm typecheck` | 检查生产源码类型 |
| `pnpm typecheck:test` | 检查包含测试与工程配置的类型 |
| `pnpm lint` | 运行 ESLint，不允许警告 |
| `pnpm test` | 运行全部 Vitest 项目 |
| `pnpm test:watch` | 监听变更并重新运行相关测试 |

## 5. 测试与验证

按 [Vitest 配置](vitest.config.mts) 的项目名、目录、文件或用例名选择范围。下列命令按需单独运行。

```powershell
pnpm exec vitest run --project node
pnpm exec vitest run --project component
pnpm exec vitest run --project browser
pnpm exec vitest run src/api
pnpm exec vitest run src/api/client.test.ts
pnpm exec vitest run -t "createApiClient"
pnpm test --reporter=verbose
```

提交前依次执行以下检查。若 `watch` 正在写入同一输出目录，先停止监听再单次构建。

```powershell
pnpm typecheck
pnpm typecheck:test
pnpm lint
pnpm test
pnpm build
```

`pnpm test` 不会构建发行产物、启动真实 ComfyUI 或运行独立 Software 测试。涉及宿主交互时，另行核对真实页面和操作结果。

## 6. 构建与宿主加载

[Vite](vite.config.mts) 从 [frontend-entry.ts](frontend-entry.ts) 构建到扩展根目录的 `js_new/main.js` 和 `js_new/assets/main.css`。只修改源码，不手动编辑产物。

[扩展入口](../../__init__.py) 在宿主启动时选择静态资源目录。端口本身不决定加载哪个前端。

| 环境变量 | 用途 |
| --- | --- |
| `ASTROPHOTO_FRONTEND` | 设为 `new` 加载 `js_new/`，未设置时加载 `js/` |
| `ASTROPHOTO_DATA_HOME` | 指定扩展数据根。日常启动脚本会为子进程设置开发数据根 |
| `ASTROPHOTO_MCP_PORT` | 指定当前实例的 MCP 监听端口 |

切回原版时，在新终端中不设置 `ASTROPHOTO_FRONTEND`，或执行 `Remove-Item Env:ASTROPHOTO_FRONTEND -ErrorAction SilentlyContinue` 后重启对应实例。

### 隔离预览

需要同时运行两个宿主时，分别使用独立的 HTTP 和 MCP 端口、扩展数据根、宿主用户目录、输入输出和临时目录。仅更改启动脚本的 `-Port` 仍会共用日常开发数据根。

以下示例假定扩展位于 ComfyUI 的 `custom_nodes/` 下，宿主使用自己的 `.venv`。从 `src/frontend_new/` 开始，在独立终端中运行。示例端口可调整，启动前确认均未被占用。

```powershell
$httpPort = 8189
$mcpPort = 18289
Get-NetTCPConnection -State Listen -LocalPort $httpPort,$mcpPort -ErrorAction SilentlyContinue
```

如有监听结果，先核对实例或改用空闲端口。确认后在同一终端继续。

```powershell
$hostRoot = (Resolve-Path ..\..\..\..).Path
$preview = (New-Item -ItemType Directory -Force ..\..\.artifact\tests\frontend-new).FullName
New-Item -ItemType Directory -Force "$preview/user","$preview/input","$preview/output","$preview/temp" | Out-Null
$env:ASTROPHOTO_FRONTEND = 'new'
$env:ASTROPHOTO_DATA_HOME = "$preview\.astrophoto"
$env:ASTROPHOTO_MCP_PORT = "$mcpPort"
Push-Location $hostRoot
try {
    & .\.venv\Scripts\python.exe .\main.py --listen 127.0.0.1 --port $httpPort `
        --disable-auto-launch --user-directory "$preview/user" `
        --input-directory "$preview/input" --output-directory "$preview/output" `
        --temp-directory "$preview/temp"
} finally {
    Pop-Location
}
```

需要 CPU 模式时在 Python 命令末尾追加 `--cpu`。打开[隔离预览示例](http://127.0.0.1:8189/)，按实际端口调整地址。按 Ctrl+C 停止前台宿主，关闭独立终端后环境变量随会话释放。

## 7. 常见问题

| 现象 | 优先检查 |
| --- | --- |
| 修改后页面没有变化 | 查看 `watch` 的最后一次构建结果，确认访问的实例和输出目录，再刷新页面 |
| 仍加载原版界面 | 检查启动宿主的终端是否设置了 `ASTROPHOTO_FRONTEND=new`，并确认宿主已重启 |
| 左侧没有天文入口 | 检查宿主扩展导入日志、浏览器控制台以及扩展 `main.js` 的网络请求 |
| Chromium 无法启动 | 在本目录执行第 2 节的浏览器安装命令 |
| Vitest 首次加载失败 | 单独运行 `browser` 项目，查看首条依赖解析错误和导入文件路径，对比首次与重复运行结果 |
| 控件样式缺失 | 检查 `assets/main.css` 是否成功加载，再核对宿主实际提供的样式和主题变量 |
| 宿主提示依赖版本不匹配 | 对照宿主 `requirements.txt` 检查启动实例使用的 Python 环境 |
| 素材或设备数据不符 | 查看对应实例的 `/astrophoto/v1/status`，核对 `data_home` 和 `storage.status` |
