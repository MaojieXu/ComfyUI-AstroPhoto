# report-06 frontend 移入 src/frontend 的构建影响

只读探查，未修改任何文件。行号均指当前工作树（`git status` 显示 `README.md`、`docs/development.md`、`js/assets/main.css`、`js/main.js`、`scripts/start_astrophoto_dev_host.ps1` 已有未提交修改，本次未触碰）。

## 1) 事实与证据

### 1.1 frontend/ 目录构成

| 项 | 事实 | 证据 |
| --- | --- | --- |
| 包根 | `frontend/` 是独立 pnpm 包根，仓库根**没有** `pnpm-workspace.yaml` | `frontend/package.json:1-6`；根目录 `ls` 无该文件；`frontend/pnpm-workspace.yaml:1-3` 仅 `allowBuilds: esbuild / @tailwindcss/oxide` |
| 锁文件 | `frontend/pnpm-lock.yaml` 在包内 | `frontend/package.json` + `frontend/scripts/check-build.mjs:8` 读取 `../pnpm-lock.yaml` |
| 包名/版本线 | `name: astrophoto-frontend`，`private: true`，`type: module`，`packageManager: pnpm@11.13.1` | `frontend/package.json:2-6` |
| 源码规模 | `frontend/src` 179 个文件；`frontend/tests` 63 个文件（components 39 / host 20 / widgets 1），其中 51 个 `*.test.ts` | `find frontend/src -type f`、`find frontend/tests -type f` |
| 包根其它文件 | `eslint.config.mjs`、`tsconfig.json`、`vite.config.mts`、`vitest.config.mts`、`FORM_DESIGN.md`、`scripts/{check-build,check-proxy,check-design-tokens}.mjs`、`scripts/design-tokens-baseline.json` | `ls frontend` |

### 1.2 package.json scripts（全部以 `frontend/` 为 cwd）

| script | 命令 | 是否有仓库相对路径 |
| --- | --- | --- |
| `build` | `vite build` | 否（路径在 vite.config 内） |
| `watch` | `vite build --watch` | 否 |
| `test` | `vite build && vitest run` | 否 |
| `typecheck` | `vue-tsc --noEmit` | 否（路径在 tsconfig 内） |
| `lint` | `cd .. && eslint --config frontend/eslint.config.mjs frontend/src extension --max-warnings 0` | **是**，硬编码 `frontend/src`、`extension`、`frontend/eslint.config.mjs` |
| `check:build` / `check:proxy` / `check:design` | `node scripts/check-*.mjs` | 否（脚本内用 `new URL('../../...')`） |
| `test:host` 等 4 个 | `node tests/host/*.mjs` | 否（包内相对） |

证据：`frontend/package.json:27-41`。

### 1.3 vite.config.mts 路径与产物契约

| 位置 | 当前值 | 语义 |
| --- | --- | --- |
| `ROOT` | `new URL('.', import.meta.url)`，即 `frontend/` | 后续 i18n 校验全部基于它 |
| i18n 字典 | `join(ROOT,'src/i18n/locales/{en,zh}')` | 随 frontend 目录移动自动跟随 |
| Siril 字典 | `join(ROOT,'../extension/siril/frontend/locales/{en,zh}')` | 依赖 `frontend` 与 `extension` **同级** |
| 构建入口 | `new URL('../extension/frontend-entry.ts', import.meta.url)` | 依赖同级关系 |
| 别名 `@` | `new URL('./src', import.meta.url)` | 包内相对 |
| external | `['comfy:app','comfy:api']` | 与源码路径无关 |
| `output.paths` | `comfy:app → ../../scripts/app.js`，`comfy:api → ../../scripts/api.js` | **相对于产物 `js/main.js` 的运行时 URL**，只取决于 outDir |
| `outDir` | `'../js'`，`emptyOutDir: false` | 相对 `frontend/` |
| 文件名 | `entryFileNames:'main.js'`、`assetFileNames:'assets/[name].[ext]'`、`cssFileName:'main'`、`codeSplitting:false` | 产物固定 `js/main.js`、`js/assets/main.css` |
| 依赖解析插件 | `resolveId` 用 `importer?.includes('/extension/')` 判定 | 与绝对路径无关，移动后仍成立 |

证据：`frontend/vite.config.mts:11-12,39-53,70-112`。

### 1.4 tsconfig / vitest / eslint 范围

| 文件 | 关键内容 | 证据 |
| --- | --- | --- |
| `tsconfig.json` | `paths: {"@/*":["./src/*"], ...node_modules 映射}`；`include: ["src/**/*.ts","src/**/*.tsx","src/**/*.vue","../extension/**/*.ts","../extension/**/*.tsx","../extension/**/*.vue"]`；`exclude: ["node_modules","../js","tests"]` | `frontend/tsconfig.json:14-27` |
| `vitest.config.mts` | 别名 `comfy:app`/`comfy:api`/`../../scripts/app.js`/`../../scripts/api.js`/`../../../scripts/domWidget.js` → `tests/host.ts`；`'@'` → `./src`；`server.fs.allow: new URL('..')`（=仓库根）；`include: ['tests/**/*.test.ts']`；`setupFiles: ['./tests/setup.ts']`；browser playwright chromium | `frontend/vitest.config.mts:12-33` |
| `eslint.config.mjs` | 生效域写死 `frontend/src/**` 与 `extension/**`；vendor 例外写死 `frontend/src/vendor/**` | `frontend/eslint.config.mjs:7,15` |

### 1.5 相对 import 的现有深度（决定移动后是否要改源码）

| 方向 | 现状证据 | 移动方式（frontend→src/frontend，extension→src/extension）后的结果 |
| --- | --- | --- |
| `frontend/tests/components/*` → `../../src/...` | `frontend/tests/components/FormatBytes.test.ts:2` | 不变（tests 与 src 仍在同一父目录下） |
| `frontend/tests/{components,widgets}/*` → `../../../extension/...` | `frontend/tests/components/SirilSettings.test.ts:5`、`frontend/tests/widgets/cropRegion.test.ts:2` | 不变（frontend 与 extension 同步下移一层） |
| `extension/frontend-entry.ts` → `../frontend/src/main`、`../frontend/src/node_components` | `extension/frontend-entry.ts:2,4` | 不变 |
| `extension/siril/frontend/*.tsx` → `../../../frontend/src/host/domWidgetMounts` | `extension/siril/frontend/CropRegion.tsx:4`、`SirilNodes.tsx:15` | 不变 |
| `frontend/src` 内部全部 import | 仅 `./`、`../`（2 级 39 处、3 级 49 处，全部指向 `frontend/src` 内部）；`@/...` 走别名 | 不变 |
| `frontend/tests/components/Localization.test.ts` → `../../../locales/{en,zh}/main.json` | `frontend/tests/components/Localization.test.ts:8-9` | **断**：`locales/` 不在迁移四目录内，需改为 `../../../../locales/...` |
| `frontend/tests/host/{siril-host,siril-presentation}.mjs` → `../../../tests/nodes/siril_schema.json` | `frontend/tests/host/siril-host.mjs:11`、`siril-presentation.mjs:8` | **断**：根 `tests/` 不迁移，需 `../../../../tests/...` |
| frontend 自身源码 → 仓库根其它目录 | 无（`rg "from '\.\./\.\./\.\./" frontend/src` 结果全部落在 `frontend/src` 内） | 无需改动 |

### 1.6 产物路径与宿主加载约定

| 项 | 事实 | 证据 |
| --- | --- | --- |
| 宿主加载 | `WEB_DIRECTORY = "./js"` | `__init__.py:5` |
| 注册/发布校验 | 打包必须恰好一个 `js/main.js`，白名单根 `{"astrophoto","extension","js","locales","mcp"}` | `scripts/release.py:118-120` |
| 产物校验 | `js/main.js` 只能 import `../../scripts/app.js`，保持反向代理前缀 | `tests/packaging/test_contents.py:97-102`、`frontend/scripts/check-build.mjs:3-23` |
| 运行时身份 | `extensionModuleName` 从 URL 中 `/extensions/<dir>/main.js` 解析 | `frontend/src/host/extensionIdentity.ts:1-5`（`frontend/tests/components/NodeSearch.test.ts:61-62`） |
| 产物已入库 | `js/main.js`、`js/assets/main.css` 两个文件，未被 `.gitignore` 忽略 | `find js -type f`；`.gitignore` 无 `js/` |
| 发布清单 | `[tool.comfy] includes = ["js","locales"]` | `pyproject.toml:52` |
| 产物与源码位置无关 | `outDir` 是唯一决定产物的配置；`output.paths` 描述的是产物内部相对 URL | `frontend/vite.config.mts:96-108` |

### 1.7 仓库内对 `frontend/` 路径/命令的依赖点

| 文件 | 依赖形态 | 证据 |
| --- | --- | --- |
| `.github/workflows/ci.yml` | `pnpm --dir frontend install`、`pnpm -C frontend {typecheck,lint,test,check:build,check:proxy}`、`--dir frontend exec playwright` | `ci.yml:28-35` |
| `scripts/check_node.py` | `run(pnpm,"-C","frontend","exec","vitest","run",*frontend)`，测试路径 `tests/widgets/...`、`tests/components/...` 相对 frontend | `scripts/check_node.py:88`、`FRONTEND` 表 |
| `tests/packaging/test_contents.py` | 断言 Registry 不含 `Path(name).parts[0] in {"reference","frontend","tests","benchmark"}` | `test_contents.py:33` |
| `scripts/release.py` | `allowed_roots={"astrophoto","extension","js","locales","mcp"}`，且 `parts[0]=="extension"`/`parts[0]=="mcp"` 的分支按首段判断 | `release.py:120-133` |
| `.comfyignore` | 忽略 `frontend/`、`extension/*` 白名单、`tests/` 等 | `.comfyignore:14-33` |
| `pyproject.toml` | `norecursedirs=[...,"frontend","mcp",...]`；`[tool.ruff] extend-exclude` 无 frontend | `pyproject.toml:65,86` |
| Python 测试读取前端源码 | `ROOT/"frontend/src/i18n/locales"`、`ROOT/"frontend/src/node_components/preview"`、`_used("frontend/src")`、`_used("extension/siril/frontend")` | `test_error_catalog_translations.py:11,17,23,40`、`test_node_inspector_contract.py:9`、`test_frontend_translation_keys.py:29,37,60,68` |
| 三个 check 脚本 | `check-build.mjs` 用 `new URL('../../js/')`、`../pnpm-lock.yaml`；`check-proxy.mjs` 用 `new URL('../../js/main.js')`；`check-design-tokens.mjs` 用 `new URL('../../')` + `roots=['frontend/src','extension/siril/frontend']` + `baselinePath=join(root,'frontend/scripts/design-tokens-baseline.json')` | `check-build.mjs:3,8`、`check-proxy.mjs:16-17`、`check-design-tokens.mjs:4-7` |
| 文档/技能 | `pnpm -C frontend` 共 30 处（`AGENTS.md` 6、`docs/development.md` 17、`docs/modules/frontend.md` 2、`docs/modules/frontend-design.md` 1、`README.md` 2、`docs/README.md` 等）；`frontend/src` 共 152 处，`frontend/` 在 md/py/mjs/mts/json/yml 中共 138 处，分布于 25 个文件 | `rg -o` 统计（见 1.7 文件清单）；`.agents/skills/comfy-frontend/SKILL.md:55,71,76-81` |

## 2) 对本需求的直接含义

### 2.1 产物路径可以完全不变

- `js/main.js` 与 `js/assets/main.css` 只由 `outDir`（`frontend/vite.config.mts:107`）加 `entryFileNames/assetFileNames`（`:100-104`）决定；把 `outDir` 从 `'../js'` 改成 `'../../js'` 即可让产物仍落在仓库根 `js/`。
- 宿主 `WEB_DIRECTORY="./js"`（`__init__.py:5`）、`[tool.comfy] includes`（`pyproject.toml:52`）、`output.paths` 的 `../../scripts/app.js`（`vite.config.mts:102`）、发布校验（`release.py:118`）、代理前缀校验（`tests/packaging/test_contents.py:97-102`）**都不需要改**，因为它们描述的是产物位置或产物内部相对 URL，与源码位置无关。
- 结论：frontend 移入 `src/frontend` 是"源码搬家"，不是"产物改路"；宿主侧契约零改动。

### 2.2 必须改的配置（按最小集）

| # | 文件 | 改动性质 |
| --- | --- | --- |
| 1 | `frontend/vite.config.mts:107` → 移至 `src/frontend/vite.config.mts` | `outDir: '../js'` → `'../../js'`；`../extension/frontend-entry.ts` 与 `../extension/siril/frontend/locales` 保持原样（仍在 src/ 下同级） |
| 2 | `frontend/tsconfig.json:27` | `exclude` 的 `"../js"` → `"../../js"`；`include`/`paths` 保持原样 |
| 3 | `frontend/vitest.config.mts:23` | `server.fs.allow` 的 `new URL('..')` 需放宽到仓库根（`'../..'`），否则 `Localization.test.ts` 引入根 `locales/` 会被 fs 限制拦截 |
| 4 | `frontend/package.json:31`（`lint`） | `--config frontend/eslint.config.mjs frontend/src extension` → `src/frontend/eslint.config.mjs src/frontend/src src/extension`（若四目录同移） |
| 5 | `frontend/eslint.config.mjs:7,15` | `frontend/src/**` → `src/frontend/src/**`；`extension/**` → `src/extension/**`；vendor 例外同步 |
| 6 | `frontend/scripts/{check-build,check-proxy,check-design-tokens}.mjs` | 各 `new URL('../../...')` 深处再加一层 `../`；`check-design-tokens.mjs:5-7` 的 `roots`、`baselinePath` 需改成 `src/frontend/src`、`src/extension/siril/frontend`、`src/frontend/scripts/...` |
| 7 | 源码 3 处相对路径 | `frontend/tests/components/Localization.test.ts:8-9`（`../../../locales`）、`frontend/tests/host/siril-host.mjs:11`、`siril-presentation.mjs:8`（`../../../tests/nodes`）需各加一层 |
| 8 | `.github/workflows/ci.yml:28-35` | `--dir frontend`/`-C frontend` → `src/frontend`（6 行） |
| 9 | `scripts/check_node.py:88` | `pnpm -C frontend` → `-C src/frontend` |
| 10 | `.comfyignore:14` | `frontend/` → `src/`（或按新的 src 布局重写白名单） |
| 11 | `scripts/release.py:120-133` | `allowed_roots` 增 `src`，且 `parts[0]=="extension"`/`"mcp"`/`"astrophoto"` 的首段判断全部失效，需改为 `parts[0]=="src"` 后的二级判断 |
| 12 | `tests/packaging/test_contents.py:33` | 首段集合 `{"reference","frontend","tests","benchmark"}` 需加 `src` 或改写 |
| 13 | Python 前端源码路径断言 4 个文件 | `test_error_catalog_translations.py`、`test_frontend_translation_keys.py`、`test_node_inspector_contract.py` 中 `frontend/src`、`extension/siril/frontend` 前缀 |
| 14 | `pyproject.toml:65` | `norecursedirs` 的 `"frontend"`/`"mcp"` 需改为 `"src"` 或保留两项并存 |
| 15 | 文档 | `pnpm -C frontend` 30 处 + `frontend/src` 152 处 + `frontend/` 138 处，涉及 13 个 md、`AGENTS.md`、`.agents/skills/comfy-frontend/SKILL.md` |

### 2.3 frontend/tests 是否要跟着移

- 需要跟着移，且只有两种自洽选择：
  - **A（推荐）** 保持 `src/frontend/tests/`：`tests/components → ../../src/...` 与 `tests → ../../../extension/...` 的既有深度**自动成立**（1.5 表格），源码改动仅 3 处根目录逃离路径。
  - **B** 把 tests 拆到仓库根 `tests/frontend/`：则 `../../src/...`、`../../../extension/...` 共约 40+ 处 import 需重写，且 `vitest.config` 的 `include`/`setupFiles`/`server.fs.allow` 全部重估。成本远高于 A。
- `frontend/tests` 与 `frontend/src` 是同一包的两个子目录（`vitest.config.mts:25-26` 用包内相对 glob），因此 A 之外没有"只移 src 不移 tests"的可行形态。
- `tests/host/*.mjs`（8 个）是由 `package.json` 的 `test:host` 系列以包内相对路径启动的 Playwright 脚本（`frontend/package.json:37-40`），随包移动即可，只有 2 个跨到根 `tests/` 的需改一层。

## 3) 代价、风险与前置条件

| 类别 | 内容 | 证据 |
| --- | --- | --- |
| 主要代价：发布链路重写 | `release.py` 的 Registry 白名单/首段判断与 `.comfyignore` 是"扁平四目录"假设（`allowed_roots={"astrophoto","extension","js","locales","mcp"}`），移入 `src/` 后必须改成两级判断；这是本次迁移最重、最容易漏的改动，且由 `tests/packaging/test_contents.py` 强约束 | `release.py:120-133`、`.comfyignore:14-33`、`test_contents.py:33,140-160` |
| 风险：`frontend` 与 `extension` 必须**同层同移** | 6 处跨目录 import（`extension/frontend-entry.ts:2,4`，`extension/siril/frontend/*.tsx:4,6,15`，`frontend/tests/**` 多处）只在两层同步平移时深度不变；若只移 frontend、extension 留根，这 10+ 处全部断 | 1.5 表格 |
| 风险：i18n 构建期检查依赖同级关系 | `ROOT/../extension/siril/frontend/locales` 与 `ROOT/src/i18n/locales` 在四目录同移下仍成立；若 extension 不移动，`build`/`watch` 会在 `buildStart` 直接失败（硬失败，不是警告） | `vite.config.mts:44-46,55-67` |
| 风险：`server.fs.allow` 放宽会削弱测试隔离面 | 现值为 frontend 父目录（仓库根）；改为 `'../..'` 后仍是仓库根，语义等价；若改为 `'..'`（=src/）则会挡住根 `locales/`、根 `tests/` 的引入 | `vitest.config.mts:23`、`Localization.test.ts:8-9` |
| 风险：打包产物路径漂移无自动告警 | 若 `outDir` 只改成 `'../js'` 的字面平移（漏掉一层），产物会落到 `src/js/`，`WEB_DIRECTORY="./js"` 静默加载旧产物，`check:build` 因读到旧 `js/main.js` 仍可能通过 | `vite.config.mts:107`、`check-build.mjs:3`、`__init__.py:5` |
| 前置条件 1 | 先确认 `src/` 是否也要收 `astrophoto`、`mcp`；本报告的最小改动集假定四目录同移（`frontend`、`extension` 同步平移是硬约束） | — |
| 前置条件 2 | 先确定 `locales/`、`js/`、`tests/`、`scripts/` 是否留在仓库根。现状 `locales/` 与根 `tests/` 被前端以相对路径使用（2 处），决定是否需要上面第 7 项改动 | 1.5 表格 |
| 前置条件 3 | pnpm 相关：`frontend/pnpm-workspace.yaml` 与 `pnpm-lock.yaml` 必须随包移动（`allowBuilds` 依赖 pnpm-workspace.yaml 位置）；仓库根无 workspace 文件，因此不需要重配 monorepo | `frontend/pnpm-workspace.yaml:1-3`、`check-build.mjs:8` |
| 未列入但需注意 | `frontend/vitest.config.mts:19` 的 `'../../../scripts/domWidget.js'` 别名当前**无任何来源 import**（`rg "scripts/domWidget"` 仅命中该行），属既有残留；移动时可顺带核对是否删除，但不是迁移必需 | `vitest.config.mts:19` |
| 与第二决策的关系（只记事实） | `tests/packaging/test_mcp_boundary.py:22-27` 现断言 `mcp/src` 不得 import `astrophoto`/`extension`；新导向放开"直连后端"时这条测试是首个必须改的约束。它按 `ROOT/"mcp/src/astrophoto_mcp"` 定位，`mcp` 移入 `src/mcp` 时该常量也要改 | `test_mcp_boundary.py:6-9,22-27` |

## 4) 未核实事项

1. **未核实**：`frontend/tests/host/*.mjs` 中其余 6 个脚本是否也都只使用包内路径。已逐一 grep `new URL(` 与 `readFile(new URL(...))`，仅 `siril-host.mjs:11`、`siril-presentation.mjs:8` 出现根目录逃离；未做运行时验证（需真实宿主，`COMFYUI_TEST_URL`）。
2. **未核实**：移动后 `pnpm -C src/frontend test`（`vite build && vitest run`）的实际通过情况。本次只读，未执行构建或测试。
3. **未核实**：`src/` 作为新顶层目录是否会与 `[tool.ruff] src = ["nodes","mcp/src","tests"]`（`pyproject.toml:85`）或 `pythonpath = [".","mcp/src"]`（`pyproject.toml:64`）产生冲突。`pyproject.toml` 的 `src` 配置项当前已指向不存在的 `nodes`，其有效性本身未核实。
4. **未核实**：pnpm 11 在包根搬迁后是否会因 `node_modules` 路径变化需要重新 `install`（`frontend/node_modules` 已存在，未验证其内容是否含绝对路径缓存）。
5. **未核实**：`js/` 产物是否需要在迁移同一次提交内重建以保持 `check:build`、`check:proxy` 与提交内容一致。当前 `js/main.js`、`js/assets/main.css` 已在工作树中被修改（`git status`），与本次迁移无关。
6. **未核实**：文档 30 处 `pnpm -C frontend` 之外，`.agents/` 下历史 Feature 记录中的路径引用是否需要同步（按项目规则历史记录不作为现行设计依据，因此未纳入改动统计）。
