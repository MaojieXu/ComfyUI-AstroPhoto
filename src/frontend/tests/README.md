# 前端测试说明

`src/frontend/tests/` 归前端工具链自己管理：Vitest 配置在 `src/frontend/vitest.config.mts`，命令在 `src/frontend/package.json`，与仓库根的 Python 测试互不收集。根 `tests/host/` 只是同名目录，放的是 Python 节点冒烟脚本，两者没有代码关系。

## 两类测试

| 类型 | 文件 | 运行方式 | 证明 |
| --- | --- | --- | --- |
| 组件与契约 | `tests/**/*.test.ts`（51 个） | Vitest + Playwright Chromium，`browser.enabled` | Vue 交互、请求失败、组件状态、宿主适配契约 |
| 真实宿主脚本 | `tests/host/*.mjs`（8 个） | `node` 直跑，连接本机回环上的真实 ComfyUI | 侧栏、画布、工作流、任务与 Siril 端到端行为 |

Vitest 通过 `tests/setup.ts` 初始化语言、模拟 `fetchApi` 并卸载组件。`tests/host.ts` 提供宿主模块替身，`tests/host/fixtures.ts` 供 TypeScript 测试复用。真实宿主脚本独立连接浏览器。

## 命令

在仓库根执行。

```sh
pnpm -C src/frontend install --frozen-lockfile
pnpm -C src/frontend exec playwright install chromium
pnpm -C src/frontend typecheck
pnpm -C src/frontend lint
pnpm -C src/frontend test
pnpm -C src/frontend check:build
pnpm -C src/frontend check:proxy
pnpm -C src/frontend check:design
```

`test` 是 `vite build && vitest run`，含一次构建；只跑单个文件或单项用例时用 `pnpm -C src/frontend exec vitest run tests/components/<file>`，避免重复构建。`build` 生成 `js/main.js` 与 `js/assets/main.css`，`watch` 是同一构建的监听模式。`check:build`、`check:proxy`、`check:design` 分别是构建产物、宿主代理路径与设计令牌检查。

## 真实宿主脚本

**只在一次性宿主和独立数据根运行。** 将 `COMFYUI_TEST_URL` 指向隔离的本机回环地址，核对宿主用户目录、工作区和 MCP 绑定实例。使用空白测试画布，退出浏览器不会撤销已提交的写入。下表中的必填变量缺失时脚本报错退出。没有 npm 入口时从仓库根运行 `node src/frontend/tests/host/<文件名>.mjs`。

| 脚本 | npm 入口 | 必需环境变量 | 副作用 |
| --- | --- | --- | --- |
| `host-runtime.mjs` | `test:host` | `COMFYUI_TEST_URL`、`ASTROPHOTO_BASELINE_WORKFLOW`、`ASTROPHOTO_MIGRATION_EVIDENCE` | 载入工作流、改画布、书签和界面设置，退出时尝试恢复偏好。在证据目录写截图和成功或失败报告 |
| `equipment-host.mjs` | `test:equipment-host` | `COMFYUI_TEST_URL`、`ASTROPHOTO_TEST_EQUIPMENT_RUN` | 运行 ID 是设备名后缀（1–24 位英文字母、数字或连字符）。直接在目标库创建、修改和清理设备与组合。`--prepare-restart` 成功后保留记录，重启后用同一 ID 和 `--verify-restart` 验证并清理 |
| `storage-host.mjs` | `test:storage-host` | `COMFYUI_TEST_URL`（HTTP、`127.0.0.1`）、`ASTROPHOTO_TEST_STORAGE_ROOT`（绝对路径） | 核对数据根为指定目录下的 `astrophoto`，注册并清理测试工作区。修改预览长边并保留新值 |
| `siril-host.mjs` | `test:siril-host` | `COMFYUI_TEST_URL`，完整模式另需 `ASTROPHOTO_SIRIL_TEST_CLI`、`ASTROPHOTO_SIRIL_TEST_FITS`、`ASTROPHOTO_SIRIL_EVIDENCE` | 加载测试图。完整模式连接 Siril、设置证据目录下的默认工作区、提交任务，保留配置、结果和证据。退出时尝试恢复界面偏好 |
| `siril-presentation.mjs` | 无 | `COMFYUI_TEST_URL` | 默认切换语言与节点渲染模式，结束时尝试恢复设置。每种模式都向画布加载两个裁剪节点，输出断言结果，不生成截图 |
| `assets-host.mjs` | 无 | `COMFYUI_TEST_URL`（HTTP、`127.0.0.1`）、`ASTROPHOTO_TEST_ASSETS_ROOT`、`ASTROPHOTO_TEST_ASSET_SOURCE`（均为绝对路径） | 核对数据根，导入素材并创建项目引用，结束时尝试删除测试项目和素材并复核原件大小、修改时间 |
| `canvas-bridge.mjs` | 无 | `COMFYUI_TEST_URL`，可选 `ASTROPHOTO_TEST_MCP_URL`、`ASTROPHOTO_AGENT_TEST_FITS` | 即使使用 `--node-discovery-only`，也会清空测试画布、新建草稿、添加节点、调参并连线。完整模式还改渲染设置，保存、导入、改名与删除工作流，提交任务并验证已完成任务不可取消。会留下工作流文件和任务记录 |
| `review-fixes.mjs` | 无 | `COMFYUI_TEST_URL`，可选 `ASTROPHOTO_TEST_MCP_URL` | 通过 MCP 导入 `good-*.json` 和 `failed-*.json`。第二次模拟文件列表同步失败，返回 `partial` 时文件已写入。两份工作流均保留 |

`siril-host.mjs --registration-only` 仅需宿主 URL，仍会加载节点图。`siril-presentation.mjs --current` 沿用当前语言与渲染模式，仍会替换测试画布。两个 MCP 脚本默认连接 `http://127.0.0.1:8765/mcp`。清理前先核对测试实例和残留文件，勿对日常使用的库运行这些脚本。

## 未覆盖

- 真实 ComfyUI_frontend 版本的宿主差异（脚本针对 Frontend 1.59.6 与 ComfyUI 0.46.0 编写）。
- 真实 Siril 处理结果的文件级比对（由 `siril-host.mjs` 的 CLI 段覆盖一部分）。
- 非 Chromium 浏览器与移动端布局。

## Phase 3 隔离环境

仅在本项目的 8188 测试宿主和匹配的本机 MCP 上运行。仓库根先用 `uv run --frozen --group test-nodes python tests/host/canvas_samples.py generate .artifact/pt3-input-01` 生成一个新目录，再设 ASTROPHOTO_TEST_FIXTURES 为该目录绝对路径、COMFYUI_TEST_URL 为 http://127.0.0.1:8188。可设置 ASTROPHOTO_TEST_MCP_URL，默认 http://127.0.0.1:8765/mcp。要求 Bin2、关闭自动队列、已安装 Chromium。按顺序用 node 运行本目录 host 下的脚本，输出重定向到本轮独立日志。自动操作限已授权的隔离页面。

- canvas-drafts.mjs 新建两张草稿，默认不保存、不排队。单独授权文件验收后才加 --save，另存唯一 PT3 文件并原位保存、关闭、重开、按原修订清理。失败时检查日志中的 path，只核对该文件。
- canvas-e2e.mjs 新建草稿，验证调参、正式执行、断线查原号、重复缓存、选集、RGB 和选区。最多六次正式提交，保留宿主任务历史。两个脚本可另传 --nodes-2，结束时恢复原 Vue Nodes 偏好。重启无需保存测试草稿。
- canvas-tuning.mjs 仅独立运行时需 ASTROPHOTO_TEST_CANVAS 及 ASTROPHOTO_TEST_NODE，必须是本轮刚创建的隔离乘法链，使用样本 red.fit 和因子 2。将改成 3、4 再恢复 3 并正式提交两次，验证两次均能取回同一产物。不要给个人工作流设置这些变量。
