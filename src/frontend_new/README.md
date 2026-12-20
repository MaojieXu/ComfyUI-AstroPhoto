# AstroPhoto 前端工程操作手册

首次运行按第 1～3 节操作。已有开发环境可直接查看[命令速查](#4-命令速查)。从[前端开发指南](../../docs/frontend/README.md)按任务进入[架构](../../docs/frontend/architecture.md)、[功能接入](../../docs/frontend/development.md)、[视觉规范](../../docs/frontend/design.md)、[组件选型](../../docs/frontend/components.md)或[测试设计](../../docs/frontend/development.md#测试设计)。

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

确认缺少 Chromium 且安装获授权时，执行 `pnpm exec playwright install chromium`。

新增运行依赖用 `pnpm add <包名>`，开发工具用 `pnpm add -D <包名>`。变更依赖时同步检查并提交 [package.json](package.json) 和 [pnpm-lock.yaml](pnpm-lock.yaml)。

## 3. 日常开发

### 终端一：持续构建

日常前端实施默认使用 `pnpm watch`。按[监听规则](AGENTS.md#测试与收尾)复用或启动同一工作树的监听，首次构建后保持运行。此命令执行 `vite build --watch`，持续更新 js_new，不启动网页服务器或自动刷新浏览器。最后一次构建成功后由用户刷新。

### 终端二：启动宿主

已运行时先确认是 8188 新版开发实例。首次启动按[依赖与启动说明](../../docs/development.md#日常开发启动)准备环境，在 src/frontend_new 目录另开终端运行：

```powershell
..\..\scripts\start_astrophoto_dev_host.ps1 -Cpu
```

打开启动输出中的地址，例如 [ComfyUI 开发实例](http://127.0.0.1:8188/)，点击左侧「天文」或「AstroPhoto」。

| 修改内容 | 生效方式 |
| --- | --- |
| Vue、TypeScript、CSS、界面翻译 | 等待构建成功，刷新页面 |
| Vite 配置、前端依赖 | 停止监听，必要时更新依赖，再启动监听 |
| Python 后端、节点注册或开发入口 | 重启对应宿主并刷新页面 |

## 4. 命令速查

| 命令 | 用途 |
| --- | --- |
| `pnpm watch` | 持续构建，按 Ctrl+C 停止 |
| `pnpm build` | 单次构建 |
| `pnpm typecheck` | 检查生产源码类型 |
| `pnpm typecheck:test` | 检查包含测试与工程配置的类型 |
| `pnpm lint` | 运行 ESLint，不允许警告 |
| `pnpm test` | 运行常规 Vitest 项目，按需用 `--project` 选择环境 |
| `pnpm test:watch` | 监听变更并重新运行相关测试 |

## 5. 测试与验证

按[前端验证矩阵](../../docs/frontend/development.md#前端验证矩阵)选择范围，在本目录按 [Vitest 配置](vitest.config.mts) 选择环境、文件和用例。下列命令是示例，不是整组执行清单。全量另需授权。

```powershell
pnpm exec vitest run --project node
pnpm exec vitest run --project component
pnpm exec vitest run --project browser
pnpm exec vitest run src/api
pnpm exec vitest run src/api/client.test.ts
pnpm exec vitest run --project browser AssetImportPage.browser.test.ts -t "uses the saved session"
pnpm exec eslint src/features/assets/components/AssetImportPage.vue --max-warnings 0
pnpm exec vitest run -t "createApiClient"
pnpm test --reporter=verbose
```

按变更风险选用下列命令。涉及提交或阶段交付时，复用仍有效的检查结果。`watch` 已成功生成当前源码对应的产物时跳过 `pnpm build`。需要独立重建时，先停止写入同一目录的监听，避免两个进程同时写入 `js_new/`。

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

[扩展根入口](../../__init__.py)在 8188 直接加载 js_new 和 astrophoto_new。启动脚本设置独立数据根及 MCP 8765。旧预览环境已退役。工作台使用常规构建，重新配置见[开发实例](../../docs/development.md#开发实例)。

### 隔离测试

测试宿主必须使用独立端口与数据根。测试专属构建只用于自动化和 Probe 联调，不能覆盖常规 js_new 产物。核对目标脚本和真实服务地址后再执行，见[宿主验证](../../docs/testing.md#真实宿主验证)。

## 7. 常见问题

浏览器专项先分清启动、挂载、交互和布局失败。核对当前执行用户、Playwright 版本对应的浏览器、PLAYWRIGHT_BROWSERS_PATH 及当前用户 LocalAppData 下的 ms-playwright 缓存。隔离环境不可见时先在获准的宿主环境核对，勿硬编码用户路径或自动重装。确实缺失时另获安装授权。已启动但点击失败时检查定位范围、视口、遮挡和实际计算样式。

生产类型与测试类型的范围分别见 [tsconfig.json](tsconfig.json) 和 [tsconfig.test.json](tsconfig.test.json)。只改测试时优先检查测试配置。两边都受影响时集中核对，避免在依赖尚未接通时反复启动。

| 现象 | 优先检查 |
| --- | --- |
| 修改后页面没有变化 | 查看 `watch` 的最后一次构建结果，确认访问的实例和输出目录，再刷新页面 |
| 仍加载原版界面 | 核对开发启动脚本、宿主进程、实际后端及 js_new 资源，确认当前工作树的扩展已被加载 |
| 左侧没有天文入口 | 检查宿主扩展导入日志、浏览器控制台以及扩展 `main.js` 的网络请求 |
| Chromium 无法启动 | 在本目录执行第 2 节的浏览器安装命令 |
| Chromium 首次运行意外重载 | 查看首条 Vite 依赖优化日志，核对 `vitest.config.mts` 的 `optimizeDeps.entries` 和 `include`。修复后冷启动复测受影响用例，不能仅凭第二次通过判断已解决。 |
| 控件样式缺失 | 检查 `assets/main.css` 是否成功加载，再核对宿主实际提供的样式和主题变量 |
| 宿主提示依赖版本不匹配 | 对照宿主 `requirements.txt` 检查启动实例使用的 Python 环境 |
| 素材或设备数据不符 | 从启动环境核对 `ASTROPHOTO_DATA_HOME`。通过 `/astrophoto/v1/status` 检查 `storage.status`，就绪时将 `storage.instance_id` 与目标根 `config/identity.json` 的 `instance_id` 比对。状态接口不公开数据根路径。 |
