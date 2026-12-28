# AstroPhoto 前端工程操作手册

首次运行按第 1～3 节操作。已有开发环境可直接查看[命令速查](#4-命令速查)。从[前端开发指南](../../docs/frontend/architecture.md#astrophoto-前端开发指南)按任务进入[架构](../../docs/frontend/architecture.md)、[功能接入](../../docs/frontend/architecture.md#前端功能接入与-vue-开发)、[视觉规范](../../docs/frontend/design.md)、[组件选型](../../docs/frontend/components.md)或[测试设计](../../docs/frontend/architecture.md#测试设计)。

## 1. 环境准备

以下示例使用 Windows PowerShell。从扩展仓库根目录进入前端工程，后续命令均以 `src/frontend/` 为起点。

```powershell
Set-Location .\src\frontend
node --version
pnpm --version
```

使用 [package.json](package.json) 中 `packageManager` 指定的 pnpm。预览需要已安装 AstroPhoto 运行依赖的 ComfyUI 宿主，准备方法见[环境初始化](../../docs/dev-host.md#环境初始化)。

## 2. 安装依赖

```powershell
pnpm install --frozen-lockfile
```

确认缺少 Chromium 且安装获授权时，执行 `pnpm exec playwright install chromium`。

新增运行依赖用 `pnpm add <包名>`，开发工具用 `pnpm add -D <包名>`。变更依赖时同步检查并提交 [package.json](package.json) 和 [pnpm-lock.yaml](pnpm-lock.yaml)。

## 3. 日常开发

首次启动按[依赖与启动说明](../../docs/dev-host.md#日常开发启动)准备环境。在 src/frontend 目录执行以下命令即可启动或复用原宿主和前端监听，无需另开终端。

```powershell
..\..\scripts\start_astrophoto_dev_host.ps1 -Cpu
```

打开启动输出中的地址，例如 [ComfyUI 开发实例](http://127.0.0.1:8188/)，点击左侧「天文」或「AstroPhoto」。按[监听规则](AGENTS.md#测试与收尾)保持单个 `pnpm watch`，持续构建成功后手动刷新浏览器。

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
| `pnpm test` | 包含集成和 Chromium，仅在明确授权覆盖相应范围时使用 |
| `pnpm test:watch` | 自动重跑测试，日常开发不启动。与 `pnpm watch` 的构建监听分开 |

## 5. 测试与验证

日常先连续完成控件、请求和结果展示，再按[前端验证矩阵](../../docs/frontend/architecture.md#前端验证矩阵)集中收尾。需要行为测试时从 [Vitest 配置](vitest.config.mts) 选轻量项目、具体文件和唯一用例，遵守[行为测试预算与停止](../../docs/testing.md#行为测试预算与停止)。完整命令选择示例见[验证命令](../../docs/testing.md#验证命令)。

- 优先用 Node 测单一映射。只有独立组件需要 DOM 时才选 happy-dom。`--project node` 仍可能收集集成用例，不能单独用作范围限制。
- 用户明确要求集成、浏览器或 E2E 后才执行相应范围。测试文件位置不代表实际依赖，先检查顶层导入及共享初始化。
- 定向 ESLint 与受影响的类型检查在[整批收尾](../../docs/development.md#交付流程)时合并。已有 `watch` 产物与当前修订一致时不另跑 `pnpm build`。避免两个进程同时写入 `js/`。

## 6. 构建与宿主加载

[Vite](vite.config.mts) 从 [frontend-entry.ts](frontend-entry.ts) 构建到扩展根目录的 `js/main.js` 和 `js/assets/main.css`。只修改源码，不手动编辑产物。 `js/` 随源码提交，CI 在干净目录重建并检查差异。

[扩展根入口](../../__init__.py)在 8188 直接加载 js 和 astrophoto。启动脚本设置独立数据根及 MCP 8765。旧预览环境已退役。工作台使用常规构建，重新配置见[开发实例](../../docs/development.md#开发实例)。

### 隔离测试

仅在获准真实宿主专项时搭建测试宿主，必须使用独立端口与数据根。测试专属构建只用于自动化和 Probe 联调，不能覆盖常规 js 产物。核对目标脚本和真实服务地址后再执行，见[宿主验证](../../docs/testing-special.md#真实宿主验证)。

## 7. 常见问题

浏览器专项先分清启动、挂载、交互和布局失败。核对当前执行用户、Playwright 版本对应的浏览器、PLAYWRIGHT_BROWSERS_PATH 及当前用户 LocalAppData 下的 ms-playwright 缓存。隔离环境不可见时先在获准的宿主环境核对，勿硬编码用户路径或自动重装。确实缺失时另获安装授权。已启动但点击失败时检查定位范围、视口、遮挡和实际计算样式。

生产类型与测试类型的范围分别见 [tsconfig.json](tsconfig.json) 和 [tsconfig.test.json](tsconfig.test.json)。只改测试时优先检查测试配置。两边都受影响时集中核对，避免在依赖尚未接通时反复启动。

| 现象 | 优先检查 |
| --- | --- |
| 修改后页面没有变化 | 查看 `watch` 的最后一次构建结果，确认访问的实例和输出目录，再刷新页面 |
| 仍加载原版界面 | 核对开发启动脚本、宿主进程、实际后端及 js 资源，确认当前工作树的扩展已被加载 |
| 左侧没有天文入口 | 检查宿主扩展导入日志、浏览器控制台以及扩展 `main.js` 的网络请求 |
| Chromium 无法启动 | 核实授权、依赖与环境，确认缺失且安装获准后再按第 2 节处理 |
| Chromium 首次运行意外重载 | 查首条 Vite 依赖优化日志和 `vitest.config.mts` 中的 `optimizeDeps`。不自动重跑或提高超时，按已有证据记录问题 |
| 控件样式缺失 | 检查 `assets/main.css` 是否成功加载，再核对宿主实际提供的样式和主题变量 |
| 宿主提示依赖版本不匹配 | 对照宿主 `requirements.txt` 检查启动实例使用的 Python 环境 |
| 素材或设备数据不符 | 从启动环境核对 `ASTROPHOTO_DATA_HOME`。通过 `/astrophoto/v1/status` 检查 `storage.status`，就绪时将 `storage.instance_id` 与目标根 `database/identity.json` 的 `instance_id` 比对。状态接口不公开数据根路径。 |
