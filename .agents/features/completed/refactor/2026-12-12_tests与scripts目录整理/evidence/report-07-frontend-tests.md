# 前端测试与文档探查（只读）

## 1. `src/frontend/tests` 结构与运行方式

### 结构（共 63 个文件）

| 目录/文件 | 数量 | 内容 |
| --- | --- | --- |
| `tests/components/*.test.ts` | 39 | Vue 组件 / 业务界面行为 |
| `tests/host/*.test.ts` | 11 | vitest 下的宿主适配与契约用例 |
| `tests/widgets/cropRegion.test.ts` | 1 | 节点 Widget |
| `tests/host/*.mjs` | 8 | 独立 Playwright 真宿主脚本（不经 vitest） |
| `tests/setup.ts`、`tests/host.ts`、`tests/preview.ts`、`tests/host/fixtures.ts` | 4 | 共享替身与夹具（非用例） |

合计 39 + 11 + 1 + 8 + 4 = 63。

### 运行方式（`src/frontend/vitest.config.mts`）

- `test.include: ['tests/**/*.test.ts']`（`vitest.config.mts:25`）——只收集 `.test.ts`，`.mjs` 完全不参与 vitest。
- `test.setupFiles: ['./tests/setup.ts']`（`:26`）。
- **browser mode 默认启用**：`browser.enabled: true`、`provider: playwright()`、`headless: true`、`instances: [{ browser: 'chromium' }]`（`:27-32`）。
- 别名把宿主边界换成替身（`:13-20`）：`comfy:app` / `comfy:api` / `../../scripts/app.js` / `../../scripts/api.js` / `../../../scripts/domWidget.js` 全部指向 `./tests/host.ts`；`@` → `./src`。
- `optimizeDeps.include` 预热 `@comfyorg/design-system/*` 具体入口（`:10`），`dedupe: ['vue','vue-i18n']`（`:21`），`server.fs.allow` 放开到仓库上两级（`:23`），以便加载 `src/astrophoto_software/**`。
- `vite.config.mts` 只描述 `vite build` 库模式（`:89-112`），无 test 段；`tsconfig.json:27` 的 `exclude` 含 `"tests"`，因此 `typecheck`（`package.json:27`，`vue-tsc --noEmit`）**不覆盖测试文件**。

## 2. `src/frontend/tests/host/` 的 `.mjs` 与根 `tests/host/node_components_smoke.py` 的关系

**两者没有关系，只是目录名撞名。**

- `tests/host/node_components_smoke.py`（第 1-55 行）是 Python 脚本：`import execution, folder_paths, nodes`，构造 `astrophoto.workflow.node_definition.NodeDefinition`，直接跑 `execution.validate_prompt` / `PromptExecutor.execute_async`，断言 64x64 RGB 预览图（`:31-54`）。它属于后端/节点层，与前端测试无 import 或数据交换；根 pytest `testpaths` 也不含 `tests/host`（`pyproject.toml:56-62`），需手工执行。
- `.mjs` 侧全部是 Playwright 真宿主脚本，各自独立运行、互不 import（每个只 `import { chromium } from 'playwright'`）：`host-runtime.mjs`、`assets-host.mjs`、`equipment-host.mjs`、`storage-host.mjs`、`siril-host.mjs`、`canvas-bridge.mjs`、`siril-presentation.mjs`、`review-fixes.mjs`。它们需要真实宿主 URL、独立 Data Root 与证据目录，例如 `host-runtime.mjs:7-13`（`COMFYUI_TEST_URL`、`ASTROPHOTO_BASELINE_WORKFLOW`、`ASTROPHOTO_MIGRATION_EVIDENCE`，并强制 loopback），`siril-host.mjs:8-12`，`assets-host.mjs:9-14`。
- 唯一跨目录耦合：`siril-host.mjs:11` 读取 `../../../../tests/nodes/siril_schema.json`（即根 `tests/nodes/` 的 schema 快照），这是 frontend 真宿主脚本对根 Python 测试资产的**单向读取**。
- 因此 `tests/host/` 这个路径在两棵树里含义不同：根目录那一个 = 节点执行冒烟（Python 宿主），`src/frontend/tests/host/` = 浏览器宿主脚本 + vitest 契约用例。

## 3. 前端测试文档分布

| 文档 | 测试相关内容 |
| --- | --- |
| `docs/modules/frontend.md:73-80` | 唯一「代码与测试入口」表：`src/frontend/tests/components/`、`src/frontend/tests/host/`、`typecheck`/`lint`/`test`/`check:build`/`check:proxy` |
| `docs/modules/frontend.md:60-62` | 设计确认与验收，转引 `comfy-frontend#最小检查` 与 `development.md#本机前端预览` |
| `docs/modules/frontend.md:48` | i18n 门禁（`src/frontend/src/i18n/check.ts` 在 `watch`/`build` 失败） |
| `docs/modules/frontend-design.md:153-161` | 「与宿主基线的现状差距」，`check:design` 基线只降不升 |
| `docs/modules/frontend-components.md` | **无测试章节**，只讲组件选型 |
| `src/frontend/FORM_DESIGN.md` | **无任何测试内容**（35 行，纯宿主表单实现参考） |
| `.agents/skills/comfy-frontend/SKILL.md:69-84`「构建、文案与验证」 | 最小可执行测试命令（`typecheck` / `vitest run tests/components/X.test.ts` / `check:design`），`check:design` 基线路径与豁免规则 |
| `.agents/skills/comfy-frontend/SKILL.md:14-20,35-48` | 改动分级必做检查、最小检查清单、替身不等于真实验收 |
| `docs/development.md:84` | 单项用例：`pnpm -C src/frontend exec vitest run tests/components/<file>`，避免重复构建 |
| `docs/development.md:90-105` | 测试分层表：浏览器组件层 = `src/frontend/tests/`；真实宿主层 = `tests/integration/ -m host` 与 `src/frontend/tests/host/` |
| `docs/development.md:136-183` | 「本机前端预览」与「宿主回归」：`test:host`、`test:host --nodes-2` 及环境变量 |
| `docs/README.md:14,31-33` | 任务索引，指向 `modules/frontend*.md` |

## 4. 前端测试依赖的共享资产

| 资产 | 位置 | 证据 |
| --- | --- | --- |
| 宿主替身（`app`/`api`/`settings`/`tabs`/`mountOptions`/`pngResponse`/`drawStroke`） | `src/frontend/tests/host.ts:1-98`（实际 57 行，alias 目标） | `vitest.config.mts:14-19` |
| setup（清 mock、`Comfy.Locale`、toast、`fetchApi` 默认响应、自动卸载） | `src/frontend/tests/setup.ts:1-24` | `vitest.config.mts:26` |
| 预览响应构造 | `src/frontend/tests/preview.ts:1-17` | — |
| 状态/节点定义夹具（`status`、`storageStatus`、`definitions`） | `src/frontend/tests/host/fixtures.ts:1-35`，被 5 个 components 用例引用（AssetsLibrary / BundleBoundary / Library / SidebarNavigation / StorageLifecycle） | `grep host/fixtures` |
| 界面字典 en/zh | `src/frontend/src/i18n/locales/{en,zh}/*.json`（assets/mcp/sidebar） | `Localization.test.ts:2-7`；`vite.config.mts:41-43` |
| 扩展级字典（随包发布） | `locales/{en,zh}/main.json` | `Localization.test.ts:8-9` |
| Siril Bundle 字典 | `src/astrophoto_software/siril/frontend/locales/{en,zh}/siril.json` | `Localization.test.ts:10-11`；`vite.config.mts:44-46` |
| 校验逻辑（构建期与用例共用） | `src/frontend/src/i18n/check.ts` | `vite.config.mts:8-9`；`Localization.test.ts:19` 注释 |
| 设计 token 基线 | `src/frontend/scripts/design-tokens-baseline.json`（19 组条目） | `check-design-tokens.mjs:6`；`SKILL.md:81` |
| 节点 schema 快照（真宿主脚本读取） | `tests/nodes/siril_schema.json` | `siril-host.mjs:11` |
| Python 侧 i18n 门禁（与 `Localization.test.ts` 重叠） | `tests/packaging/test_frontend_translation_keys.py:1-30` | 同一批 `src/frontend/src/i18n/locales` 字典 |

## 5. `src/frontend/package.json` 中测试相关 scripts

| script | 定义 | 性质 |
| --- | --- | --- |
| `test` | `vite build && vitest run`（`:26`） | 组件/契约用例，**强制先构建** |
| `test:host` | `node tests/host/host-runtime.mjs`（`:30`） | 真宿主 Playwright |
| `test:equipment-host` | `node tests/host/equipment-host.mjs`（`:31`） | 真宿主 |
| `test:storage-host` | `node tests/host/storage-host.mjs`（`:32`） | 真宿主 |
| `test:siril-host` | `node tests/host/siril-host.mjs`（`:33`） | 真宿主（需 Siril CLI/FITS） |
| `check:build` | `node scripts/check-build.mjs`（`:34`） | 产物契约断言（`check-build.mjs:4-12`） |
| `check:proxy` | `node scripts/check-proxy.mjs`（`:35`） | 反代前缀下真实加载（`check-proxy.mjs:1-6`） |
| `check:design` | `node scripts/check-design-tokens.mjs`（`:36`） | 样式 token 基线门禁（不进构建，手跑） |
| `typecheck` / `lint` | `vue-tsc --noEmit`（`:27`）/ 根 eslint（`:28`） | 静态门禁，`typecheck` 不含 `tests` |

非测试：`build`（`:25`）、`watch`（`:29`）。注意 `canvas-bridge.mjs`、`siril-presentation.mjs`、`review-fixes.mjs` **没有** package.json 条目，只能手工 `node` 运行。

## 6. 结论（6 行内）

1. 前端可独立维护 `src/frontend/tests/`（39 components + 11 host contract + widgets + 8 `.mjs`）、`tests/host.ts`/`setup.ts`/`preview.ts`/`fixtures.ts` 替身，以及 `vitest.config.mts`。
2. 留在 `src/frontend`：浏览器模式配置细节、宿主替身实现、`check-design-tokens.mjs` + `design-tokens-baseline.json`、`i18n/check.ts`、真宿主脚本的环境变量契约（`SKILL.md:69-84` 的命令清单可留在技能里作为动作入口）。
3. 回到根 `docs/development.md`：测试分层归属（哪层证明什么、真实宿主命令与环境变量）、`test:host` 运行前置、`pytest` 与前端门禁的分工。
4. 留在根 `docs/modules/frontend.md:73-80`：只保留入口索引（目录 + script 名），不复制 vitest/playwright 实现细节。
5. 命名冲突需显式消歧：根 `tests/host/`（Python 节点冒烟）与 `src/frontend/tests/host/`（浏览器）应在两份文档各写一句，避免被当成同一层；唯一真实耦合是 `siril-host.mjs:11` 读 `tests/nodes/siril_schema.json`。
6. 遗留风险：`FORM_DESIGN.md` 与 `frontend-components.md` 无测试内容属正常；但 `tsconfig.json:27` 排除 `tests`，测试文件无类型检查，且 `pnpm test` 每次先 `vite build`，与 `development.md:84` 的 `exec vitest run` 建议并存，容易误用。

## 文件清单

1. `src/frontend/vitest.config.mts`（1-33）
2. `src/frontend/package.json`（24-37）
3. `src/frontend/tsconfig.json`（26-27）
4. `src/frontend/tests/host.ts`（1-57）
5. `src/frontend/tests/setup.ts`（1-24）
6. `src/frontend/tests/host/fixtures.ts`（1-35）
7. `src/frontend/tests/components/Localization.test.ts`（1-46）
8. `src/frontend/tests/host/siril-host.mjs`（1-12）
9. `src/frontend/scripts/check-design-tokens.mjs`（1-30）
10. `tests/host/node_components_smoke.py`（1-55）
11. `tests/packaging/test_frontend_translation_keys.py`（1-30）
12. `docs/modules/frontend.md`（60-80）
13. `docs/development.md`（84、90-105、136-183）
14. `.agents/skills/comfy-frontend/SKILL.md`（14-48、69-84）
