# 前端测试说明

`src/frontend/tests/` 归前端工具链自己管理：Vitest 配置在 `src/frontend/vitest.config.mts`，命令在 `src/frontend/package.json`，与仓库根的 Python 测试互不收集。根 `tests/host/` 只是同名目录，放的是 Python 节点冒烟脚本，两者没有代码关系。

## 两类测试

| 类型 | 文件 | 运行方式 | 证明 |
| --- | --- | --- | --- |
| 组件与契约 | `tests/**/*.test.ts`（51 个） | Vitest + Playwright Chromium，`browser.enabled` | Vue 交互、请求失败、组件状态、宿主适配契约 |
| 真实宿主脚本 | `tests/host/*.mjs`（8 个） | `node` 直跑，连接本机回环上的真实 ComfyUI | 侧栏、画布、工作流、任务与 Siril 端到端行为 |

`tests/setup.ts` 是 Vitest 的 `setupFiles`：挂 `Comfy.Locale`、默认 `fetchApi` 响应并自动卸载组件。`tests/host.ts` 是 `comfy:app`、`comfy:api` 与宿主 `scripts/*.js` 的别名替身，`tests/host/fixtures.ts` 放真实宿主脚本共用的夹具。组件测试不经过真实宿主。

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

全部要求 `COMFYUI_TEST_URL` 指向本机回环上的隔离宿主；每个脚本自行校验协议与主机名，`storage-host.mjs` 与 `assets-host.mjs` 只接受 `127.0.0.1`，其余见各自的断言。

| 脚本 | npm 入口 | 必需环境变量 | 副作用 |
| --- | --- | --- | --- |
| `host-runtime.mjs` | `test:host` | `COMFYUI_TEST_URL`、`ASTROPHOTO_BASELINE_WORKFLOW`、`ASTROPHOTO_MIGRATION_EVIDENCE` | 写 `report.json` 到证据目录 |
| `equipment-host.mjs` | `test:equipment-host` | `COMFYUI_TEST_URL`、`ASTROPHOTO_TEST_EQUIPMENT_RUN` | 在指定运行目录内建设备 |
| `storage-host.mjs` | `test:storage-host` | `COMFYUI_TEST_URL`（须为 `127.0.0.1`）、`ASTROPHOTO_TEST_STORAGE_ROOT` | 在指定根内做位置移除与重置 |
| `siril-host.mjs` | `test:siril-host` | `COMFYUI_TEST_URL`、`ASTROPHOTO_SIRIL_TEST_CLI`、`ASTROPHOTO_SIRIL_TEST_FITS`、`ASTROPHOTO_SIRIL_EVIDENCE` | 写工作流、运行与 CLI 证据到证据目录 |
| `siril-presentation.mjs` | 无，`node` 直跑 | `COMFYUI_TEST_URL` | 只读浏览器截图证据 |
| `assets-host.mjs` | 无，`node` 直跑 | `COMFYUI_TEST_URL`（须为 `127.0.0.1`）、`ASTROPHOTO_TEST_ASSETS_ROOT`、`ASTROPHOTO_TEST_ASSET_SOURCE` | 在素材根内导入与删除 |
| `canvas-bridge.mjs` | 无，`node` 直跑 | `COMFYUI_TEST_URL`；可选 `ASTROPHOTO_AGENT_TEST_FITS` | 改写隔离画布与工作流 |
| `review-fixes.mjs` | 无，`node` 直跑 | `COMFYUI_TEST_URL`；可选 `ASTROPHOTO_TEST_MCP_URL` | 只读检查，默认 MCP 地址 `http://127.0.0.1:8765/mcp` |

`siril-host.mjs` 支持 `--registration-only`，只校验节点注册，不需要 CLI、FITS 与证据目录。`siril-presentation.mjs` 支持 `--current` 对比当前渲染。所有脚本都会在宿主上创建节点或写文件，只用一次性宿主与独立数据根。

## 未覆盖

- 真实 ComfyUI_frontend 版本的宿主差异（脚本针对 Frontend 1.59.6 与 ComfyUI 0.46.0 编写）。
- 真实 Siril 处理结果的文件级比对（由 `siril-host.mjs` 的 CLI 段覆盖一部分）。
- 非 Chromium 浏览器与移动端布局。
