# 迁移工程报告 05：前端方向（frontend/ → src/web/）

## 0. 口径与工作树声明

- 仓库根：`C:/Users/Administrator/Desktop/WorkSpace/ComfyUI-0.46.0/custom_nodes/ComfyUI_AstroPhoto`。
- HEAD = `105ae959`（`git log --oneline -3`）。**工作树存在未提交修改**：`README.md`、`docs/development.md`、`js/assets/main.css`、`js/main.js`、`scripts/start_astrophoto_dev_host.ps1`（`git status --short`），另有两个未跟踪目录 `.agents/features/active/refactor/`、`.agents/features/active/research/`。
- 本报告**以工作树为准**。前端相关未提交修改只有 `js/main.js`、`js/assets/main.css`（构建产物），**不涉及** `frontend/`、`extension/` 源码，因此第 3、4 步的路径替换不会与这些未提交修改冲突；冲突只集中在 `docs/development.md`（第 6 步必改，见 §7）。
- 本报告只读探查，未修改、未移动、未新建除本文件以外的任何文件。
- 目标布局（方案 B，已定）：`frontend/ → src/web/`、`extension/frontend-entry.ts → src/web/frontend-entry.ts`、`extension/siril/ → src/software/siril/`、`extension/core/ → src/plugin/`；`js/`、`locales/` 不动；`pythonpath = ["src"]`、`ruff src = ["src", "tests"]`。

## (a) frontend/ 完整结构清单（排除 node_modules）

`git ls-files frontend | wc -l` = **254** 个受版本控制文件。

| 路径 | 文件数 | 用途 | 证据 |
| --- | --- | --- | --- |
| `frontend/src/` | 179 | 全部前端业务源码 | `git ls-files frontend/src \| wc -l` |
| `frontend/tests/` | 63 | 浏览器组件测试 + 真实宿主脚本 | 同上 |
| `frontend/scripts/` | 4 | 构建/代理/设计令牌校验 | `find frontend/scripts -type f` |
| 根配置（`eslint.config.mjs`、`tsconfig.json`、`vite.config.mts`、`vitest.config.mts`、`package.json`、`pnpm-lock.yaml`、`pnpm-workspace.yaml`、`FORM_DESIGN.md`） | 8 | pnpm 包根与工具配置 | `ls -a frontend` |

`frontend/src/` 细分：

| 目录/文件 | 文件数 | 职责 |
| --- | --- | --- |
| `src/main.ts`、`src/types.ts`、`src/host.d.ts` | 3 | 库入口 `initializeFrontend`、共享类型、宿主全局声明（`frontend/src/main.ts:1-12`） |
| `src/api/` | 7 | 公共请求与系统接口（client/diagnostics/failureReporting/mcp/notificationReporting/status/storage） |
| `src/bundles/` | 2 | `FrontendBundle` 接口与节点可用性 |
| `src/features/` | 79 | `assets/`（含 `imports/`、`projects/`）、`diagnostics/`、`equipment/`（`components/`、`pages/`）、`nodes/`（含 `errors/`）、`sidebar/`、`storage/`、`tasks/` |
| `src/host/` | 20 | ComfyUI 宿主适配（sidebar、canvas、workflowCache、locale、mountWidget 等） |
| `src/i18n/` | 10 | `check.ts`/`errorText.ts`/`index.ts`/`nodeDefinitions.ts` + `locales/{en,zh}/{assets,mcp,sidebar}.json` |
| `src/node_components/` | 27 | 画布 DOM Widget 与 `preview/` 预览组件 |
| `src/shared/` | 18 | 共用组件与 hooks |
| `src/styles/` | 3 | `theme.css`、`load.ts`、`fits-source.css` |
| `src/vendor/comfyui/` | 10 | 复用的宿主组件副本 |

`frontend/tests/` 细分：`components/` 39、`host/` 20、`widgets/` 1、`host.ts`（`comfy:app`/`comfy:api` 替身）、`preview.ts`、`setup.ts`（`git ls-files frontend/tests` 按段统计）。

**非受版本控制、不能随迁移搬走的内容**（存在但不是 `git mv` 的对象）：
- `frontend/node_modules/` —— 唯一的一份依赖安装（`find . -maxdepth 3 -name node_modules` 只命中 `./frontend/node_modules`，仓库根**没有** `node_modules`）。
- `frontend/.vitest/attachments/`（约 190 个失败截图，`.gitignore:123` 忽略）。
- `frontend/debug.log`（`.gitignore:79 *.log`）。
- 两个**空目录** `frontend/src/features/nodes/preview/`、`frontend/src/features/nodes/sources/`（`ls -a` 只有 `.`/`..`；git 不跟踪空目录，`git mv` 不会搬迁，需迁移后手动删除，否则 `src/web/src/features/nodes/` 会残留误导性空目录）。

## (b) vite.config.mts 路径行逐行对照

文件：`frontend/vite.config.mts`（迁移后 `src/web/vite.config.mts`，下称 ROOT = 配置文件所在目录）。

| 行 | 当前值 | 迁移后取值 | 说明 |
| --- | --- | --- | --- |
| 8 | `from './src/i18n/check.ts'` | 不变 | 相对 ROOT，`src/i18n` 与 config 同包根同级 |
| 9 | `from './src/i18n/check.ts'`（类型） | 不变 | 同上 |
| 12 | `ROOT = fileURLToPath(new URL('.', import.meta.url))` | 不变 | ROOT 语义从 `frontend/` 变为 `src/web/` |
| 41 | `join(ROOT, 'src/i18n/locales/en')` | 不变 | `src/web/src/i18n/locales/en` |
| 42 | `join(ROOT, 'src/i18n/locales/zh')` | 不变 | 同上 |
| 43 | `compareCatalogs('src/i18n/locales', ...)` | 不变 | 仅错误文案标签 |
| 44 | `join(ROOT, '../extension/siril/frontend/locales/en')` | `join(ROOT, '../software/siril/frontend/locales/en')` | **必改**：`extension/siril → src/software/siril` |
| 45 | `join(ROOT, '../extension/siril/frontend/locales/zh')` | `join(ROOT, '../software/siril/frontend/locales/zh')` | **必改** |
| 46 | `compareCatalogs('extension/siril/frontend/locales', ...)` | `'software/siril/frontend/locales'` | 错误文案标签 |
| 48 | `sourceFiles(join(ROOT, 'src'))` | 不变 | 扫描 `src/web/src`，`sourceFiles` 内部仍跳过 `vendor`（行 33） |
| 64 | 错误文案 `'Edit frontend/src/i18n/locales, or extension/siril/frontend/locales for the bundle.'` | `'Edit src/web/src/i18n/locales, or src/software/siril/frontend/locales for the bundle.'` | 用户可见文案，按项目错误契约需可诊断 |
| 70 | `defineConfig({` | 不变 | — |
| 72 | `define: { 'process.env.NODE_ENV': 'production' }` | 不变 | `check-build.mjs:14` 断言产物不含 `process.env.NODE_ENV` |
| 77–78 | `importer?.includes('/extension/') && (source.startsWith('@comfyorg/design-system/') \|\| '@vueuse/core' \|\| 'reka-ui')` → `resolveFrontendDependency(source)` | 改为 `importer?.includes('/src/software/')`（或等价的 `'/software/'`） | **必改且最易漏**：仓库根无 `node_modules`，`@comfyorg/design-system` 等只能由 `src/web/node_modules` 提供；不改则 Siril Bundle 的 design-system/vueuse/reka-ui 解析失败 |
| 84 | `dedupe: ['vue','vue-i18n','@comfyorg/design-system','@vueuse/core','reka-ui']` | 不变 | — |
| 86 | `alias '@': fileURLToPath(new URL('./src', import.meta.url))` | 不变 | 仍指向包内 `src`（源码中 58 处 `from '@/'`，如 `src/node_components/index.ts:1`） |
| 91 | `entry: new URL('../extension/frontend-entry.ts', ...)` | `new URL('./frontend-entry.ts', ...)` | entry 文件迁入 `src/web/frontend-entry.ts` |
| 92–94 | `formats:['es']`、`fileName:'main'`、`cssFileName:'main'` | 不变 | — |
| 97–99 | `external: ['comfy:app','comfy:api']` | 不变 | 宿主运行时模块 |
| 102 | `paths: { 'comfy:app': '../../scripts/app.js', 'comfy:api': '../../scripts/api.js' }` | **不变** | 这是产物内 URL，相对**运行时** `/extensions/ComfyUI_AstroPhoto/main.js`，与仓库布局无关；`check-build.mjs:9,19-22` 与 `check-proxy.mjs:22` 依赖其形状 |
| 103–104 | `assetFileNames:'assets/[name].[ext]'`、`entryFileNames:'main.js'` | 不变 | — |
| 107 | `outDir: '../js'` | `outDir: '../../js'` | **必改**：否则产物落 `src/js/`，宿主 `WEB_DIRECTORY="./js"`（`__init__.py:5`）加载不到 |
| 108–111 | `emptyOutDir:false`、`sourcemap:false`、`assetsInlineLimit:0`、`cssCodeSplit:false` | 不变 | — |

**build target / dev server**：该配置**没有** `build.target`，也没有 `server` 段（`grep -n "target\|server\|define" frontend/vite.config.mts` 只命中行 5、70、72）。`dev server` 相关配置只存在于 `vitest.config.mts:23`（`server.fs.allow`），本项目的开发入口是 `vite build --watch`（`package.json:29`，注释见 `vite.config.mts:58`），迁移不引入 dev server。

## (c) 其余配置文件中的仓库相对路径

### c1. tsconfig.json（仅此一个 tsconfig，`find frontend -name 'tsconfig*'` 无其他命中）

| 行 | 当前值 | 目标值 |
| --- | --- | --- |
| 15 | `"@/*": ["./src/*"]` | 不变（相对 config 仍是包内 `src`） |
| 16–22 | `./node_modules/...` 5 组路径映射 | 不变（`node_modules` 仍在包根） |
| 26 | `include`: `["src/**/*.ts","src/**/*.tsx","src/**/*.vue","../extension/**/*.ts","../extension/**/*.tsx","../extension/**/*.vue"]` | `["src/**/*.ts","src/**/*.tsx","src/**/*.vue","frontend-entry.ts","../plugin/**/*.ts","../plugin/**/*.tsx","../plugin/**/*.vue","../software/**/*.ts","../software/**/*.tsx","../software/**/*.vue"]` —— **注意** `frontend-entry.ts` 迁到 `src/web/` 根，不在 `src/web/src` 之下，当前只因 `../extension/**` 才被 typecheck 覆盖；只改 `../extension` 前缀会静默漏检入口文件 |
| 27 | `"exclude": ["node_modules", "../js", "tests"]` | `["node_modules", "../../js", "tests"]`（`tests` 指 `src/web/tests`，仍成立） |

### c2. eslint.config.mjs（以仓库根为 cwd 运行，`package.json:28` 先 `cd ..`）

| 行 | 当前值 | 目标值 |
| --- | --- | --- |
| 6 | `ignores: ['**/node_modules/**']` | 不变 |
| 7 | `files: ['frontend/src/**/*.{ts,tsx,vue}', 'extension/**/*.{ts,tsx,vue}']` | `['src/web/src/**/*.{ts,tsx,vue}', 'src/web/frontend-entry.ts', 'src/plugin/**/*.{ts,tsx,vue}', 'src/software/**/*.{ts,tsx,vue}']` |
| 15 | `files: ['frontend/src/vendor/**/*.ts','frontend/src/vendor/**/*.vue']` | `['src/web/src/vendor/**/*.ts','src/web/src/vendor/**/*.vue']` |

### c3. vitest.config.mts

| 行 | 当前值 | 目标值 | 说明 |
| --- | --- | --- | --- |
| 14–15 | `{ find: 'comfy:app' \| 'comfy:api', replacement: new URL('./tests/host.ts') }` | 不变 | 前提是 `tests/host.ts` 仍与 config 同包根（见 §(g)） |
| 16 | `{ find: '@', replacement: new URL('./src') }` | 不变 | — |
| 17–19 | `'../../scripts/app.js'`、`'../../scripts/api.js'`、`'../../../scripts/domWidget.js'` → `./tests/host.ts` | 不变 | 这些是**产物/源码内的字面模块名**（`vite.config.mts:102` 与 vendor widget 路径），不是文件系统路径 |
| 23 | `server: { fs: { allow: [new URL('..')] } }` | `new URL('../..')` | 当前 `'..'` = 仓库根；迁移后 `'..'` 只到 `src/`，需退到仓库根才能覆盖 `src/software/siril/frontend` |
| 25 | `include: ['tests/**/*.test.ts']` | 不变（若 `tests/` 留在 `src/web/tests`，见 §(g)） | |
| 26 | `setupFiles: ['./tests/setup.ts']` | 不变 | |
| 27–33 | `browser: playwright/chromium` | 不变 | |

### c4. package.json

| 行 | 当前值 | 目标值 |
| --- | --- | --- |
| 28 | `"lint": "cd .. && eslint --config frontend/eslint.config.mjs frontend/src extension --max-warnings 0"` | `"lint": "cd ../.. && eslint --config src/web/eslint.config.mjs src/web/src src/web/frontend-entry.ts src/plugin src/software --max-warnings 0"` |
| 30–33 | `node tests/host/{host-runtime,equipment-host,storage-host,siril-host}.mjs` | 不变（脚本相对包根，随包搬迁） |
| 34–36 | `node scripts/check-build.mjs` / `check-proxy.mjs` / `check-design-tokens.mjs` | 不变（脚本内部路径需改，见 §(d)） |
| 26 | `"test": "vite build && vitest run"` | 不变（但依赖 `outDir` 正确） |

## (d) frontend/scripts/*.mjs 与 design-tokens-baseline.json 的路径行

`scripts/` 目录本身随包搬迁（`frontend/scripts → src/web/scripts`），但其中用 `new URL('../..', import.meta.url)` 计算"仓库根"的写法会**整体偏移一层**。

### d1. scripts/check-build.mjs

| 行 | 当前值 | 目标值 |
| --- | --- | --- |
| 3 | `root = new URL('../../js/', import.meta.url)` | `new URL('../../../js/', ...)`（否则解析到 `src/js/`） |
| 8 | `new URL('../pnpm-lock.yaml', import.meta.url)` | 不变（仍在 `src/web/pnpm-lock.yaml`） |
| 19–22 | `new URL('extensions/ComfyUI_AstroPhoto/main.js', prefix)` 与产物内相对 URL 断言 | 不变 |

### d2. scripts/check-proxy.mjs

| 行 | 当前值 | 目标值 |
| --- | --- | --- |
| 16 | `readFile(new URL('../../js/main.js', import.meta.url))` | `'../../../js/main.js'` |
| 17 | `readFile(new URL('../../js/assets/main.css', import.meta.url))` | `'../../../js/assets/main.css'` |
| 6–7、19–22、43–48 | `/proxy/comfy`、`/extensions/ComfyUI_AstroPhoto/`、扩展名清单 | 不变 |

### d3. scripts/check-design-tokens.mjs

| 行 | 当前值 | 目标值 |
| --- | --- | --- |
| 4 | `root = new URL('../../', import.meta.url).pathname...` | `new URL('../../../', ...)`（当前 `../..` = 仓库根；迁移后 `../..` 只到 `src/`） |
| 5 | `roots = ['frontend/src', 'extension/siril/frontend']` | `['src/web/src', 'src/software/siril/frontend']` |
| 7 | `baselinePath = join(root, 'frontend/scripts/design-tokens-baseline.json')` | `join(root, 'src/web/scripts/design-tokens-baseline.json')` |

### d4. scripts/design-tokens-baseline.json（21 行，19 个 `文件|规则` 键）

键名以"仓库相对路径"为前缀，必须与前条 `roots` 改动同批替换：

- `frontend/src/...` 前缀共 **16** 键：`styles/theme.css`(3)、`features/nodes/errors/nodeErrors.css`(2)、`features/equipment/components/equipment.css`(2)、`features/assets/CatalogProjects.vue`(2)、`features/assets/assets.css`(2)、`shared/detail-accordion.css`(1)、`node_components/preview/nodePreview.css`(1)、`node_components/preview/inspector.css`(1)、`node_components/preview/imagePreview.css`(1)、`features/storage/StorageLifecyclePanel.vue`(1)。
- `extension/siril/frontend/cropRegion.css` 前缀共 **3** 键。
- 迁移后：`frontend/src` → `src/web/src`（16 键），`extension/siril` → `src/software/siril`（3 键）。可用 `node scripts/check-design-tokens.mjs --write-baseline`（行 8、72–77）重新生成，但重写会掩盖真实变化，建议按前缀替换后比对。

> 注：`plan-01-src-migration.md:169` 已写"19 处路径键"，与本报告统计一致（21 行含 `{`、`}` 与末尾空行）。

## (e) frontend/tests 与 extension 的双向引用

### e1. tests → extension/siril/frontend（13 处，均落在 `frontend/tests/`）

`frontend/tests/components/Localization.test.ts:10,11,15`；`NodeErrorDetails.test.ts:9`；`ScientificNodes.test.ts:4,5,6`；`SirilChainedPreview.test.ts:2,3,4`；`SirilSettings.test.ts:5,6,10`；`tests/host/sirilPreviewApi.test.ts:2`；`tests/widgets/cropRegion.test.ts:2`。写法统一为 `'../../../extension/siril/frontend...'`。

- 迁移后路径：`src/web/tests/components/x.test.ts` 的 `../../../` 恰好仍是 `src/`，因此替换为 `'../../../software/siril/frontend...'` **层级不变**，只需替换目录段（`extension/siril` → `software/siril`）。
- 另有非 import 的字面路径：`tests/host/siril-host.mjs:11`、`tests/host/siril-presentation.mjs:8` 读 `new URL('../../../tests/nodes/siril_schema.json', import.meta.url)` —— 当前指向**仓库根** `tests/nodes/`；迁移后 `../../../` 只到 `src/`，必须改成 `'../../../../tests/nodes/siril_schema.json'`。这是最容易漏的一条（不改则 `test:siril-host` 报 ENOENT）。

### e2. extension → frontend/src（60 行，6 个文件）

`extension/frontend-entry.ts:2,4`（`../frontend/src/main`、`../frontend/src/node_components`）以及 `extension/siril/frontend/{api.ts:1-4, CropRegion.tsx:2-14, index.ts:1, SingleImagePreview.tsx:3-21, SirilNodes.tsx:1-6, SirilSettings.tsx}`，统一写法 `'../../../frontend/src/...'`（`grep -rn "\.\./\.\./\.\./frontend/src" extension/siril/frontend | wc -l` = 60）。

- `extension/frontend-entry.ts → src/web/frontend-entry.ts`：行 2 变为 `'./src/main'`，行 4 变为 `'./src/node_components'`；行 3 `'./siril/frontend'` 变为 `'../software/siril/frontend'`。此文件本身允许改动。
- **与"`extension/siril/` 内部零改动"直接冲突（本报告最重要的发现）**：`src/software/siril/frontend/api.ts` 位于 `src/software/siril/frontend/`，`../../../` 只到 `src/`，原写法会解析成 `src/frontend/src/...`（不存在）。要达到 `src/web/src/...` 必须写成 `'../../../web/src/...'`，即这 60 行（其中 58 行在 `extension/siril/` 内）**至少各改一个目录段**。除非（a）把 `src/web` 换成 `src/frontend` 之类保持目录名的方案，或（b）给 `extension/siril/frontend/*.ts` 引入 `@` 别名重写（改动更大）。**结论：`extension/siril/` 内部"零改动"在方案 B 下不成立，需在计划中明确为"仅目录段替换"或改设计。**

### e3. 其他方向的引用

- `frontend/src/` 反向引用 `extension/`：**0 处**（`grep -rn "extension/" frontend/src` 无命中），单向依赖有利于拆分。
- `frontend/tests/` 内引用 `../src/...`（大量，如 `tests/setup.ts:4`）与 `'@'` 别名，迁移后仍成立（同包根）。
- 根 `package.json`/`vitest` 之外没有其他 TS 工程引用 `frontend-entry.ts`（`grep -rn "frontend-entry" frontend` 仅 `vite.config.mts:91`）。

## (f) pnpm-lock.yaml / node_modules / pnpm-workspace.yaml 与重装要求

- 位置：`frontend/pnpm-lock.yaml`（`lockfileVersion: '9.0'`，`importers: "."`，即**单包无 workspace 成员**）、`frontend/pnpm-workspace.yaml`（只有 `allowBuilds: esbuild/@tailwindcss/oxide`，**没有 `packages:` 列表**）、`frontend/node_modules/`（仓库内唯一安装）。
- 迁移不动 `pnpm-lock.yaml` 内容：包名与依赖集合不变，`git mv frontend src/web` 会一起搬走锁文件，`pnpm -C src/web install --frozen-lockfile` 应直接通过。
- **`node_modules` 必须重装**：它是 gitignore（`.gitignore:104`）、体积大且含 `.bin` 符号链接与绝对路径，不应 `git mv`。执行顺序建议：`git mv frontend src/web` → `rm -rf src/web/node_modules`（或先 rm 再 mv，避免 Windows 上长路径导致 mv 失败） → `pnpm -C src/web install --frozen-lockfile` → `pnpm -C src/web exec playwright install chromium`（浏览器二进制在用户缓存，迁移不失效，但 CI 上是独立步骤，见 `.github/workflows/ci.yml:31`）。
- `pnpm-workspace.yaml` 随包搬迁，无需改内容；若未来把仓库根纳入 workspace 才需重新评估。
- 迁移后所有 `pnpm -C frontend ...` 调用点都要改：`README.md:33-34`、`docs/development.md:71-78,81,175-176,219-223,248`、`.github/workflows/ci.yml:28-35`（共 7 处 `pnpm -C frontend`）。

## (g) vitest include 模式与 tests/ 目录位置的耦合

现状耦合链（三条互相绑定，任一变动就会断）：

1. `vitest.config.mts:25` `include: ['tests/**/*.test.ts']` —— 相对 **config root**（即 `frontend/`），因此测试必须与 `package.json`、`vitest.config.mts` 同包根。
2. `vitest.config.mts:14-15` 把 `comfy:app`/`comfy:api` 指向 `./tests/host.ts`；`setupFiles: ['./tests/setup.ts']`（行 26）。`tests/host.ts:2` 又用 `'../src/i18n'`，与 `src/` 同一相对布局。
3. `package.json:30-33` 的 `test:host` 等脚本用 `node tests/host/*.mjs`（相对包根）。

结论与前提：

- 若按"`frontend/` 整体搬迁"执行（`frontend/ → src/web/`，含 `tests/`），则 `src/web/` 内 `tests/`、`src/`、`package.json`、`vitest.config.mts` 的相对关系**完全不变**，行 14–15、25、26 与 `package.json:30-33` 全部无需改动。
- 根 `tests/` 指的是**Python 测试**，与 `frontend/tests` 是两套互不包含的目录（`pyproject.toml:56-61` 的 `testpaths` 只列 `tests/nodes|packaging|backend|integration`）。**方案 B 不应把 `frontend/tests` 合并进根 `tests/`**：那会把 `include` 改成 `'../tests/web/**/*.test.ts'`，同时破坏行 14–15/26 与 `package.json` 脚本的相对基准，收益为零。
- 但 pytest 的 `norecursedirs` 目前靠目录名排除前端：`pyproject.toml:65` `norecursedirs = ["reference", "frontend", "mcp", ".venv", "dist"]`。迁移后 `frontend` 不再是目录名，若不同步为 `src/web`，pytest 会爬进 `src/web/`（其中 `*.vue`/`node_modules` 不会被收集，但 `node_modules` 递归会显著拖慢收集）。这属于第 1 步配置改动，与前端文件迁移是同一批。
- `pyproject.toml:52` `[tool.comfy] includes = ["js", "locales"]` 与 `WEB_DIRECTORY = "./js"`（`__init__.py:5`）不受影响：产物位置不变。
- `.comfyignore:14` 有 `frontend/` 整目录排除，迁移后必须改为 `src/web/`，否则发布构件会把整个前端源码打进 registry 包（`tests/packaging/test_contents.py` 与 `scripts/release.py` 另有白名单，属第 5 步）。

## 风险与未核实

1. **`extension/siril/` 内部零改动不成立**（§e2，`extension/siril/frontend` 58 行 + 入口 2 行），需决策：接受目录段替换，或换布局。
2. **`vite.config.mts:77` 的 `'/extension/'` 判定**是隐式依赖仓库目录名的行为，改前缀后要确保 `@comfyorg/design-system`、`@vueuse/core`、`reka-ui` 仍从 `src/web/node_modules` 解析；迁移后必须跑一次 `pnpm -C src/web build` 并检查产物含 `AstroPhoto.Siril`（`scripts/check-build.mjs:12`）。
3. **`tsconfig.json:26` 若只替换前缀会漏检 `frontend-entry.ts`**（见 §c1）。
4. **`src/web/src/features/nodes/{preview,sources}/` 空目录**不随 `git mv` 迁移，可能在 `src/web` 留下误导性空目录；它们当前就已在 `frontend/` 中存在（未跟踪），属既有噪声。
5. **未核实**：`src/web/node_modules` 迁移后 `.bin` 与 pnpm store 硬链接跨目录重装能否保持离线可用（本报告未执行任何安装命令）；`frontend/node_modules` 实际体积未测（`du -sh` 超时）。
6. **未核实**：Playwright 浏览器二进制缓存位置（用户级缓存），以及 `check-proxy.mjs` 在迁移后是否需要额外沙箱权限。
7. **未核实**：`docs/development.md:135-176` 提到的 `.artifact/frontend-preview`、`frontend-migration` 预览/证据工作区脚本是否会写死 `frontend/` 路径（未逐一读完该文件全部行；已确认行 71-81、91-92、175-179、188、207-208、219-223、236、248 含 `frontend/` 字面量）。
8. 文档与技能文件的大量内联路径（`docs/` 约 46 处 `frontend/src`、`.agents/skills/comfy-frontend/SKILL.md` 等）属第 6 步，本报告未逐行列表。

## 建议的执行顺序（仅前端方向）

1. `git mv frontend src/web`；`git mv extension/frontend-entry.ts src/web/frontend-entry.ts`（若第 3 步已 `git rm` 则先恢复）；删除两个空目录。
2. 同批改：`vite.config.mts` 行 44-46、77、91、107 + 64 文案；`tsconfig.json:26-27`；`eslint.config.mjs:7,15`；`package.json:28`；`vitest.config.mts:23`；`scripts/check-build.mjs:3`；`scripts/check-proxy.mjs:16-17`；`scripts/check-design-tokens.mjs:4,5,7`；`design-tokens-baseline.json` 19 键。
3. 同批改：`extension/siril/frontend` 58 行目录段、`frontend-entry.ts` 3 行、`src/web/tests` 13 行 + 2 处 `siril_schema.json` 相对层级。
4. `rm -rf src/web/node_modules` → `pnpm -C src/web install --frozen-lockfile` → `pnpm -C src/web exec playwright install chromium`。
5. 验证：`pnpm -C src/web typecheck`、`lint`、`test`、`check:build`、`check:proxy`、`check:design`，并确认产物写到仓库根 `js/`。
