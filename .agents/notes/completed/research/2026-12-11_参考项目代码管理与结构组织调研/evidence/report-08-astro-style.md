# AstroPhoto 代码风格与工程门禁现状（只读调研）

范围：`ComfyUI_AstroPhoto` 仓库当前工作树。所有数字与结论均由只读命令（`find`、`wc`、`rg`、`cat`、`git status`）获得，未修改任何文件。

前置事实：工作树存在未提交修改（`git status --short`）：`README.md`、`docs/development.md`、`js/assets/main.css`、`js/main.js`、`scripts/start_astrophoto_dev_host.ps1`（后两者为构建产物/脚本），另有未跟踪目录 `.agents/features/active/refactor/`、`.agents/features/active/research/`。本报告依据工作树内容，非 `HEAD` 内容。

## 1) 目录职责表

| 路径 | 职责 | py/ts 文件数 | 行数量级 |
| --- | --- | --- | --- |
| `__init__.py` | V3 扩展入口，`comfy_entrypoint()` 返回 `AstroPhotoExtension`，`WEB_DIRECTORY = "./js"` | 1 py | 14 行 |
| `astrophoto/` | 业务后端：`core/`（配置、错误、路径）、`api/`（`RouteSpec` 注册分发、鉴权、错误）、`system/`（宿主状态、runlog、日志事件）、`storage/`（数据根、锁、任务、历史）、`database/`（SQLite 模型、连接、迁移）、`assets/`（8 个子域）、`equipment/`（devices、trains）、`workflow/`（画布命令、节点声明）、`host/`（V3 装配、Bundle、适配）、`app.py`（唯一组合根） | 174 py | 21,871 |
| `extension/` | 节点与 Siril 处理：`core/`（内置节点 + 注册）、`siril/`（受控 CLI 会话、命令表、预览/正式处理、`nodes/`、`frontend/`） | 104 py + 5 ts/vue | 14,497 py + 359 ts/vue |
| `mcp/src/astrophoto_mcp/` | 内置 FastMCP 服务：`protocol/`、`api/`、`operations/`、`tools/`、`runtime/`、`skills/`、`config.py`、`server.py`、`discovery.py` | 69 py | 4,244 |
| `tests/backend/` | 单元：领域规则、错误目录、runlog、存储、节点声明行为 | 99 py | 14,462 |
| `tests/nodes/` | 单元：Siril 节点 Schema 与注册（含 `siril_schema.json` 快照） | 8 py | 658 |
| `tests/integration/` | HTTP 集成（aiohttp 真实请求），`host` 标记的用例需真实宿主 | 24 py | 9,723 |
| `tests/packaging/` | 契约/发行：打包内容、版本、MCP 边界、架构边界、文档链接、翻译键 | 9 py | 733 |
| `tests/host/` | 真实宿主辅助（1 文件） | 1 py | 62 |
| `tests/conftest.py`、`tests/library_http_report.py` | 覆盖宿主 API 的窄 test double；CI 覆盖率插件 `-p tests.library_http_report` | 2 py | 198 |
| `mcp/tests/` | MCP 单元/契约：`domains/`(16)、`protocol/`(5)、`runtime/`(9) | 31 py | 3,595 |
| `frontend/src/` | `api/`、`bundles/`、`features/`(52 文件)、`host/`(20)、`i18n/`、`shared/`、`node_components/`、`vendor/comfyui/`、`styles/` | 114 ts/vue | 9,624 |
| `frontend/tests/` | `components/`(39)、`host/`(20 mjs Playwright)、`widgets/`(1)，加 `host.ts`/`setup.ts` | 63 文件 | — |
| `frontend/scripts/` | `check-build.mjs`、`check-proxy.mjs`、`check-design-tokens.mjs` | 3 mjs | — |
| `scripts/` | 维护脚本（见下） | 10 py + 1 ps1 | 1,408 py |
| `js/`、`locales/` | Vite 产物（`main.js`、`assets/main.css`）与中英文词条 | — | 产物，不手写 |
| `docs/`、`.agents/` | 长期文档（`architecture.md` 133 行、`development.md` 265 行）与 Agent 资料/Feature 记录 | — | — |
| `benchmark/`、`reference/` | 性能基准；上游参考代码（`reference/comfy-cli`、`ComfyUI_frontend` 等）。两者均被 `norecursedirs`/`extend-exclude` 排除 | — | — |
| `nodes/` | **不存在**（`ls nodes` → No such file or directory）。`docs/development.md:9,60,253` 与 `pyproject.toml` 的 `[tool.ruff] src` 仍把它当作目录 | 0 | 0 |

`scripts/` 用途（逐个 `head -6` 读取模块 docstring）：

| 脚本 | 用途 |
| --- | --- |
| `scripts/api_inventory.py` | 用 AST 检查已登记 HTTP 定义与 MCP schema，不发起业务调用 |
| `scripts/render_api_reference.py` | 由已入库清单渲染 `docs/api` 参考页 |
| `scripts/node_locales.py` | 同步中文节点/分类翻译与节点声明（目前只消费 Siril 注册表） |
| `scripts/check_node.py` | 运行 Siril 节点公开契约检查 + 单节点聚焦测试 |
| `scripts/release.py` | 生成并校验 Registry 构件（`sync`/`check`/`registry`/`artifacts`），从不发布 |
| `scripts/generate_library_test_assets.py`、`verify_library_test_assets.py`、`import_library_test_assets.py`、`seed_equipment_fixture.py` | 测试素材生成/校验/导入与设备 fixture 播种 |
| `scripts/test_performance_report.py` | 按测试文件统计墙钟、CPU、峰值内存 |
| `scripts/start_astrophoto_dev_host.ps1` | 检查 8188 后后台启动日常宿主，最多等 120 秒 |

## 2) 分层与边界规则

规则文件：

- `AGENTS.md`（139 行）：`## 架构与数据边界`（65-71）、`## Python 开发`+`### Python 代码风格`（34-60）、`### 暂缓的测试组织`（56-60）、`## 命令与验证`+`### Feature 测试阶段`（85-117）、`## 依赖与安装`（119-123）、`## Git 与协作`（125-131）。
- `docs/architecture.md`（133 行）：组成表、生命周期/数据流、`## 模块职责与依赖方向`（依赖只能指向表中允许的边界）、`### 素材与设备的调用边界`、`## 状态与数据所有权`。
- `docs/development.md`（265 行）：`## 仓库布局`（5-22）、`## 常用命令`（62-81）、`## 测试分层与验证责任`（83-129）、`## 新增或修改功能`+`### 跨边界检查`+`### 门禁与人工审查`+`### 完成定义`（181-233）。

原文要点（逐条附路径）：

1. 分层方向的硬约束（`docs/architecture.md` 组成表 + `docs/development.md:83-94` 五层表）：单元（`tests/nodes`、`tests/backend`、`mcp/tests`）→ HTTP 集成（`tests/integration` 非 host）→ 浏览器组件（`frontend/tests`）→ 真实宿主/外部软件（`host` 标记、`frontend/tests/host`）→ 打包与契约（`tests/packaging`、`scripts/api_inventory.py`）。每层都写了「不能单独证明」的范围。
2. 架构边界由测试执行，而非只写文档：
   - `tests/packaging/test_library_architecture.py:44-61`：注册的库 HTTP handler 不得导入 `astrophoto.database.*`/`sqlalchemy`/`sqlite3`/领域 `*queries`/`*writes`，也不得调用 `.session()`。
   - 同文件 `test_business_modules_are_independent_of_aiohttp`：领域模块（除 `routes.py`）不得导入 `aiohttp.*`。
   - `tests/packaging/test_mcp_boundary.py:23-36`：`mcp/src` 不得导入 `astrophoto`/`extension`；除 `runtime/task_origins.py` 外不得导入 `sqlite3`/`sqlalchemy`。
   - `tests/packaging/test_document_navigation.py:17-…`：README/AGENTS/MCP README/`docs/**`/`.agents/skills/**`/active Feature 的相对链接必须可解析，Feature 目录状态限 `active|abandoned|completed|paused`。
3. 组合根唯一：`docs/architecture.md` 写明 `astrophoto/app.py` 是唯一组合根，存储不导入素材/设备模块。
4. 节点/前端边界：`AGENTS.md:79-83` 用户可见前端改动由主 Agent 设计复核；`docs/development.md:234-238` 节点声明统一走 `astrophoto/workflow/node_definition.py`。
5. 错误与日志边界：`docs/development.md:197-204` 要求错误说明「操作/阶段/证据/编号」，日志唯一入口 `astrophoto.system.runlog`，事件登记在 `astrophoto/system/log_events.py`。
6. 阶段纪律（`AGENTS.md:87-96`）：业务实现阶段专注业务代码，测试补齐与全量运行放到 Feature 闭环阶段；不得把未执行标为通过。

### 门禁命令与依据（实际可执行）

| 命令 | 来源 | 配置文件支撑 | CI 执行 |
| --- | --- | --- | --- |
| `uv sync --frozen` | `AGENTS.md:105`、`docs/development.md:66` | `pyproject.toml`、`uv.lock` | 是（`ci.yml:27`） |
| `uv lock --check` | `docs/development.md:68` | `uv.lock` | 否 |
| `uv run ruff check astrophoto extension mcp/src mcp/tests scripts tests __init__.py` | `AGENTS.md:106-108`、`docs/development.md:69`、`211-222` | `pyproject.toml [tool.ruff]`（`line-length=140`、`target-version=py312`、`extend-exclude=["reference",".agents",".codegraph"]`、`select=["S102","S307","W293","F"]`、`inline-quotes=double`） | 是（`ci.yml:36`） |
| `uv run pytest tests/nodes tests/backend` | `AGENTS.md:109`、`docs/development.md:99-102`、`213` | `pyproject.toml [tool.pytest.ini_options]`（`testpaths`、`markers=host`、`addopts="--import-mode=importlib --confcutdir=tests -p mcp"`、`pythonpath=[".","mcp/src"]`、`norecursedirs`） | 是（`ci.yml:38`） |
| `uv run pytest tests/integration -m "not host"` | `AGENTS.md:110`、`docs/development.md:100`、`214` | 同上 + `-p tests.library_http_report`（CI 额外覆盖率报告，`ci.yml:41-46`） | 是 |
| `uv run pytest tests/packaging` | `docs/development.md:101`、`215` | 同上 | 是（`ci.yml:53`） |
| `uv run pytest mcp/tests` | `AGENTS.md:111`、`docs/development.md:102`、`216` | 同上（`-p mcp` 实际加载已安装的 `mcp` 2.3.0 SDK 插件，见 `.venv/Lib/site-packages/mcp`） | 是（`ci.yml:55`） |
| `pnpm -C frontend install --frozen-lockfile` | `AGENTS.md`、`docs/development.md:70` | `frontend/pnpm-lock.yaml`、`frontend/package.json`（`packageManager: pnpm@11.13.1`） | 是 |
| `pnpm -C frontend typecheck` | `AGENTS.md:115`、`docs/development.md:72`、`218` | `frontend/tsconfig.json`（`strict: true`，include `src/**` + `../extension/**`，排除 `../js`、`tests`）；脚本 `vue-tsc --noEmit` | 是（`ci.yml:29`） |
| `pnpm -C frontend lint` | `AGENTS.md:116`、`docs/development.md:73`、`219` | `frontend/eslint.config.mjs`（flat config：`js.recommended` + `ts.recommended` + `vue flat/essential`，`--max-warnings 0`，范围 `frontend/src` + `extension`） | 是（`ci.yml:30`） |
| `pnpm -C frontend test` | `docs/development.md:74`、`220` | `frontend/vitest.config.mts`（真实 Chromium + Playwright，`tests/**/*.test.ts`，含宿主别名替身） | 是（`ci.yml:32-33`） |
| `pnpm -C frontend build` / `watch` | `AGENTS.md:112-113`、`docs/development.md:75-79` | `frontend/vite.config.mts` | 否（CI 只跑 `check:build`） |
| `pnpm -C frontend check:build`、`check:proxy` | `docs/development.md:76-77`、`221-222` | `frontend/scripts/check-build.mjs`、`check-proxy.mjs` | 是（`ci.yml:34-35`） |
| `uv run python scripts/release.py check [--tag vX.Y.Z]` | `docs/development.md:245-251`、`253-259` | `scripts/release.py`、`.comfyignore`、`tests/packaging/test_contents.py` | 是（`ci.yml:56-63`） |
| `uv run pytest tests/packaging/test_document_navigation.py` | `AGENTS.md:118` | 同 pytest 配置 | 是（作为 `tests/packaging` 一部分） |
| `ruff-format` 校验 | 仅 `.pre-commit-config.yaml`（`ruff-pre-commit v0.17.5`，`ruff --fix` + `ruff-format`） | 无 `[tool.ruff.format]` 段，沿用默认格式 | **否**（CI 只跑 `ruff check`） |
| `mypy` | 仅 `pyproject.toml:67-77`（`strict = true`） | **无 mypy 依赖**（dev 组只有 `pytest`/`pathspec`/`tomli-w`/`ruff`/`comfy-cli`/`aiohttp`），全仓 `rg mypy` 只命中 pyproject 自身 | 否 |

## 3) 代码风格要点

命名与接口：

- 领域词汇统一，不为同一概念造同义词；沿用项目错误码（`AGENTS.md:26`、`50`）。
- 状态/结果用带标记联合类型，各状态只含自身字段；`typing.cast` 必须写明类型系统无法表达的不变量（`AGENTS.md:48`）。
- 禁用 `Any`/`any`，类型标注反映真实输入输出（`AGENTS.md:25`）。
- 不对内部已确认契约做重复运行时校验；校验只放 HTTP/MCP/文件/外部软件信任边界（`AGENTS.md:26-27`）。
- 单调用位置的单行辅助函数直接内联（`AGENTS.md:29`）。

模块切分：

- 按业务领域 + 职责切分文件，不按行数拆分也不为凑行数合并（`AGENTS.md:45`）。
- 领域包的实际切法（`astrophoto/assets/`）：`routes.py`（声明+解析）、`schemas.py`（Pydantic）、`service.py`（用例/事务）、`queries.py`（只读投影）、`writes.py`（持久写入）、`rules.py`/`planning.py`/`tree.py` 等纯规则。设备与组合同构（`astrophoto/equipment/devices/`、`trains/`）。
- 一个文件一个职责；集中处理带标记状态的 `match` 可作为例外（`AGENTS.md:45,49`）。

单文件与单函数规模：

- 函数只做一件事；约 40 行需要理由（`AGENTS.md:49`）。
- 无显式单文件行数上限。实际分布：`astrophoto/extension/mcp/src` 最大 5 个文件依次为 `extension/siril/previews.py`(1060)、`astrophoto/storage/reset.py`(778)、`astrophoto/assets/imports/service.py`(705)、`astrophoto/storage/lifecycle.py`(670)、`astrophoto/assets/direct_imports/service.py`(659)；平均每个 py 文件约 125 行（40,612 行 / 325 文件）。

注释与文档：

- 每个公开类/函数/方法一行 docstring，说明作用或保证；注释解释不明显的原因，不复述代码（`AGENTS.md:47`）。
- 模块用途一行模块 docstring（例：`astrophoto/assets/library/service.py:1`、`scripts/*.py` 首行）。
- 导入一律模块作用域，避免内联导入（现有例外：`__init__.py:11` 在函数内导入 `SirilBundle` 以避免宿主加载期循环）。不追加无必要 `try/except`（`AGENTS.md:38-40`）。
- 长文档按「职责」分页：`docs/development.md` 首页只负责入口/命令/测试分层/门禁（见其首段）；业务规则在 `docs/modules/`；接口在 `docs/api/`。
- 格式基线：`.editorconfig`（4 空格、LF、UTF-8、去尾随空格、末行换行）；Ruff `line-length = 140`、`inline-quotes = "double"`（注：`Q` 规则未 select，该 quote 设置当前不生效）。

无需文档化即可观察到的其它约定：

- 测试文件统一 `tests/<层>/test_<行为>.py`，文件名描述行为而非模块名（如 `test_calibration_candidates.py`、`test_runlog_quiet.py`）。
- 边界测试用 AST 静态扫描而非运行期探针（`tests/packaging/test_library_architecture.py`、`test_mcp_boundary.py`）。

## 4) 可迁移到 AstroPhoto 的做法

以下均为 AstroPhoto 已有或部分已有、对参考项目同样成立的做法；「成本」指迁移到参考项目的成本，标注风险便于反向核对。

| # | 做法 | 证据 | 迁移成本 | 风险 |
| --- | --- | --- | --- | --- |
| 1 | 用 AST 静态测试固化架构边界（导入禁令、session 调用禁令），而不是靠人记 | `tests/packaging/test_library_architecture.py:44-61` | 低：一个 `ast.parse` 遍历 + 允许列表 | 白名单式 `startswith` 匹配需随新模块更新；会漏掉运行期动态导入 |
| 2 | 把「谁不能证明什么」写进分层表，按层选择验证而非"跑全量" | `docs/development.md:83-94` | 低：纯文档 | 表会随 CI 变化漂移，无自动校验 |
| 3 | 每个边界测试显式声明其局限（`test_mcp_boundary.py` 注释「不证明运行时没有绕过」） | `docs/development.md:224-229` | 低 | 需要审查者主动阅读，否则形同虚设 |
| 4 | 契约变更必须验证生产者与真实消费者，并禁止为过时测试保留废弃行为 | `docs/development.md:96`、`AGENTS.md:31` | 中：需要先有真实消费者测试入口 | 删除测试需授权，容易与"保历史"习惯冲突 |
| 5 | 端口/实例先核对再切换，不因占用自动换端口 | `AGENTS.md:114`、`scripts/start_astrophoto_dev_host.ps1` | 低 | 依赖具体宿主；参考项目若无固定端口则不适用 |
| 6 | 门禁命令集中为一处可复制清单，CI 与文档逐条对应 | `docs/development.md:211-222` vs `.github/workflows/ci.yml:27-56` | 低 | 文档与 CI 无自动一致性测试，已出现 `mypy`、`nodes/` 等悬空声明 |
| 7 | Feature 记录与长期文档分离，一次性证据留在 `log.md` | `AGENTS.md:75-77`、`docs/development.md:96` | 中：需要先有 Feature 目录约定 | 与参考项目现有 workflow 文档体系可能重复 |
| 8 | 领域包按 `routes/schemas/service/queries/writes` 六件套切分 | `astrophoto/assets/catalog/` 目录清单 | 中：既有模块需重排 | 小功能套六件套会过度拆分（`AGENTS.md:45` 已警告） |

## 5) 不适合 AstroPhoto 的做法及原因

1. **`pyproject.toml` 里保留 `[tool.mypy]` 但不装 mypy、CI 也不跑**（`pyproject.toml:67-77`；dev 依赖无 mypy）。属于死配置：读配置的人会以为存在类型门禁。要么接入 CI，要么删除。
2. **`[tool.ruff] src = ["nodes", "mcp/src", "tests"]` 指向不存在的 `nodes/`**（`pyproject.toml:83`；`ls nodes` 失败），且 `src` 里缺 `astrophoto`、`extension`、`scripts`——与实际 `ruff check` 目标不一致。同时 `docs/development.md:9,60,253` 仍把 `nodes/` 当作节点声明目录，而实际节点在 `extension/core/nodes/` 与 `extension/siril/nodes/`。这是文档与实现的双向漂移，不应复制。
3. **Ruff 规则集只有 `S102`/`S307`/`W293`/`F`**（`pyproject.toml:88-96`）：无 `E`/`I`/`Q`/`UP`/`B`。因此 `[tool.ruff.lint.flake8-quotes] inline-quotes = "double"` 当前不产生任何检查；导入顺序、未使用参数、可变默认值等也无人管。风格实际靠 `.pre-commit-config.yaml` 的 `ruff-format`（不在 CI 中），而 `AGENTS.md` 那套"稀疏注释、明确类型"规则无法被任何自动门禁验证。
4. **`ruff-format` 只在 pre-commit、CI 不校验格式**（`.pre-commit-config.yaml` vs `ci.yml`）。本地未装 pre-commit 的贡献者提交的格式差异不会被拦下；`AGENTS.md:117` 只要求"提交前修复相关检查"。
5. **`pytest` `addopts` 里的 `-p mcp`**（`pyproject.toml:74`）实际加载的是第三方 `mcp` 2.3.0 SDK 包（`.venv/Lib/site-packages/mcp`），仓库内没有 `mcp/__init__.py`（`mcp/` 只有 `README.md`）。这是隐式依赖第三方包作为 pytest 插件的耦合，不是项目自有约定，不宜模仿。
6. **文档正文中的路径无自动校验**：`test_document_navigation.py` 只校验 markdown 链接能否解析，不校验反引号路径是否存在，`nodes/` 这类漂移因此长期存活。
7. **`tests/` 单层体量失衡**：`tests/backend` 99 文件/14,462 行 vs `tests/nodes` 8 文件/658 行；`tests/integration` 单个目录 24 文件/9,723 行。分层名称是抽象的，实际校验强度集中在 backend 与 integration。
8. **`AGENTS.md:56-60` 明确"暂缓"的决定过多**（每文件对应测试、缓存弱引用/GC 测试、精确版本固定、Changelog 格式）。这些不是规范而是未决项，直接搬到另一仓库会制造同样的悬空约定。

## 6) 未核实事项

- 未实际运行任何门禁命令（`ruff check`、`pytest`、`pnpm lint/typecheck/test`）。本报告只陈述配置与已声明的命令，不声称它们当前通过。
- 未核实 `[tool.ruff] src` 中不存在的 `nodes` 是否会导致 ruff 报错或仅被忽略（未执行 ruff，也未查 Ruff 对不存在 `src` 目录的行为）。
- 未核实 `-p mcp` 的目的：无法确认是刻意使用 SDK 插件还是历史残留（无 `git log` 证据指出引入原因）。
- 未核实 `[tool.mypy]` 的引入与保留原因，以及是否存在 CI 之外的本地习惯用法。
- 未核实 `benchmark/performance` 的具体内容与是否被任何门禁消费（仅确认 `benchmark/README.md` 存在于 `test_document_navigation.py` 的 `ENTRYPOINTS`）。
- 未核实 `frontend/eslint.config.mjs` 中 `extension` 目录下 `.vue`/`.ts` 的实际覆盖是否与 `vite.config.mts` 的构建入口完全一致。
- 未核实未提交的 `docs/development.md` 修改是否已获用户确认（工作树中 `data root` 段落由重定向 `HOME`/`USERPROFILE` 改为 `ASTROPHOTO_DATA_HOME`），与 `AGENTS.md:69-70` 的"用户自行使用的数据根可丢弃"表述是否仍一致。
- 未核实 `docs/development.md:263` 引用之外的更多正文路径是否仍然存在（只抽查了 `tests/backend/test_storage_init.py`、`tests/integration/test_storage_init.py`，两者存在）。
