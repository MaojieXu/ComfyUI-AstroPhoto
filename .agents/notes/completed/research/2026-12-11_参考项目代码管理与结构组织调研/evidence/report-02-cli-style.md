# comfy-cli 代码风格与工程门禁调研（只读）

被查仓库根：`custom_nodes/ComfyUI_AstroPhoto/reference/comfy-cli`（下称"仓库根"）。以下所有路径均为相对该根目录的路径。
本次仅执行只读命令（`ls`/`find`/`wc`/`rg`/`cat`/`git log`），未修改、未格式化、未移动任何文件。

---

## 1) 目录职责表

| 路径 | 职责 | py/ts 文件数 | 行数量级 |
|---|---|---|---|
| `comfy_cli/`（顶层散文件 70 个） | CLI 根装配（`cmdline.py` 3251 行）、懒加载（`_lazy.py`）、错误码注册表（`error_codes.py` 2324 行）、workflow 转换/打印/覆盖（`workflow_to_api.py` 3322、`workflow_print.py` 2360、`workflow_ops.py` 6083）、HTTP/凭证/路径/锁/日志等通用基础设施 | 70 py | 约 4.1 万行 |
| `comfy_cli/command/` | 每个 CLI 命令一组模块 + Typer surface（`build.py` 4197、`jobs.py` 3653、`workflow.py` 3408、`run/` 1943+…） | 63 py | 约 4.1 万行 |
| `comfy_cli/command/{generate,custom_nodes,run,models,github}/` | 子命令包：surface + 纯逻辑 helper 分文件（如 `run/` = `__init__.py`/`execution.py`/`loader.py`/`preflight.py`/`watcher.py`） | 11/8/5/3/1 py | 5056/3412/3321/4174/16 行 |
| `comfy_cli/cql/` | 自有查询/规则引擎（`engine.py` 7014、`promoted.py` 2493、`data/` 内 yaml/json 目录数据，`importlib.resources` 加载） | 10 py | 约 1.1 万行 |
| `comfy_cli/output/` | 输出层：`renderer.py`（pretty/json/ndjson 三态 + envelope）、`panels.py`、`progress.py`、`preview.py`、`sanitize.py`、`branding.py`、`glyphs.py`、`rich_compat.py` | 9 py | 约 2200 行 |
| `comfy_cli/cloud/`、`comfy_cli/auth/`、`comfy_cli/registry/`、`comfy_cli/agent/` | 云 API 客户端、OAuth 凭证、节点注册表查询、agent 面向的 `comfy discover`/help JSON | 5/3/4/2 py | 3228/559/1210/1032 行 |
| `comfy_cli/schemas/` | **93 个 JSON 输出 schema** + `error_codes.md`，随包发布，测试用 `jsonschema` 校验实际输出 | 1 py + 93 json | 6 行 py |
| `comfy_cli/skills/` | 25 个 bundled `SKILL.md` 目录（作为 package data glob 打包）+ `command.py`/`__init__.py` 加载器 | 2 py + 25 dir | 1551 行 |
| `tests/` | 与被测包镜像的目录树（`tests/comfy_cli/...`）+ `tests/e2e`、`tests/scripts`、`tests/uv`、`tests/data` | 389 py | 约 19.9 万行 |
| `scripts/` | 独立校验脚本：`check_adrs.py`、`check_changelog_placement.py`、`check_litegraph_parity.py`、`generate_partner_node_list.py` | 4 py | 1202 行 |
| `docs/` | 31 个 md：`adr/`（24 个 ADR + `TEMPLATE.md`）、`superpowers/specs/`（1 个方案草稿）、`json-output.md` 1295 行、`op-vocabulary-v1.md` 1912 行、`DESIGN-/PRD-uv-compile.md`、`TESTING-e2e.md` | 0 py / 0 ts | 约 8 千行 |
| 根配置文件 | `pyproject.toml` 131 行、`.coveragerc`、`codecov.yml`、`.pre-commit-config.yaml`、`.pylintrc`、`pyrightconfig.json`、`.coderabbit.yaml`、`pylock.toml`、`uv.lock` | — | — |

补充事实：仓库内 `.ts` 文件数 = 0，`.js` 文件数 = 0（纯 Python 项目）。`AGENTS.md` 114 行、`CONTRIBUTING.md` 303 行、`CLAUDE.md` 仅 2 行且内容为 `@AGENTS.md` 引用（`CLAUDE.md:1-2`）。

---

## 2) 分层与边界规则

规则载体有四处，且分工明确：`AGENTS.md`（面向 agent 的硬约束）、`CONTRIBUTING.md`（面向人的开发指南）、`docs/adr/`（架构决策）、`.agents/checks/`（评审轴）。

1. **命令注册与模块切分**：`AGENTS.md:61-62`「New commands are registered in `comfy_cli/cmdline.py`; subcommands live under `comfy_cli/command/<name>/`」。`CONTRIBUTING.md:208-224` 进一步规定用 `_RootGroup.lazy_subcommands` 表（`LazySubcommand`/`LazyCommand`）而非 `app.add_typer(...)`，表顺序即 `comfy --help` 顺序。
2. **启动期导入预算（真实存在的边界）**：`CONTRIBUTING.md:259-261`「Keep heavy imports (`torch`, `psutil`, the HTTP client, ...) out of module scope… `tests/comfy_cli/test_import_budget.py` fails if `comfy --version` starts importing them」。该测试以子进程 `python -X importtime -m comfy_cli --json --version` 测量，维护 `FORBIDDEN_AT_STARTUP` 黑名单（`tests/comfy_cli/test_import_budget.py:1-30`）；配套 `comfy_cli/_lazy.py` 与 `comfy_cli/command/__init__.py`。
3. **surface 与纯逻辑分离（明文写作惯例）**：模块 docstring 直接声明分层，例如 `comfy_cli/command/build.py:26-27`「Surface module (Typer + renderer) in the `command/project.py` style; the scan/hash logic is kept in pure helpers so it stays unit-testable.」，其下 `scan_models`/`scan_custom_nodes`/`find_comfy_python` 等均为可独立测试的纯函数（`comfy_cli/command/build.py:197,444,590`）。
4. **输出/错误契约归属**：`comfy_cli/output/renderer.py:1-14` docstring 明列 UX 契约（pretty 模式字节级兼容、JSON 单 envelope、NDJSON 逐行事件、错误必须带稳定 `code` 与 `hint`）；schema 版本常量 `ENVELOPE_SCHEMA`/`EVENT_SCHEMA` 明确 bump 规则（`comfy_cli/output/renderer.py:38-40`）。
5. **错误码契约**：`comfy_cli/error_codes.py:1-24` 声明"`renderer.error(code=…)` 抛出的每个 code 必须在此注册"，并点名两个双向守卫测试（`tests/comfy_cli/output/test_error_code_registry.py`）；注册表 append-only，"never rename, repurpose or remove one"。用法错误固定 exit code 2（`comfy_cli/error_codes.py:59-63`）。
6. **架构决策必须落 ADR**：`AGENTS.md:69-71`「Architectural decisions live in `docs/adr/`. Code changes must be consistent with accepted ADRs.」；`.agents/checks/adr-compliance.md:5-2x` 给出评价方法（排除 `TEMPLATE.md`、只读 Status/Decision/Consequences、Accepted 冲突 medium/high、Proposed 只作方向性 low、出现耐久边界而无 ADR 要求补记录）。`.coderabbit.yaml:1-30` 把同一规则复制为 `pre_merge_checks.custom_checks`（`mode: warning`）。
7. **部分变更的"边界诚实"规则**：`.agents/checks/partial-change-completeness.md` 要求每个只修一部分的改动必须指出停在哪（具名 issue/PR、ADR 的 `## Revisit triggers`、钉住未修行为的测试、代码处注释、或列举后续波次的计划文档），"prose without a resolvable artifact" 视同沉默（medium）。
8. **显式拒绝清单**：ADR 文件内有 `## What we reject` 章节作为长期禁令（`docs/adr/DEPENDENCIES-0019-load-comfy-sdk-only-inside-the-router-generate-path.md:34-38` 示例：禁止 module-scope `import comfy_sdk`）。ADR 数量与状态：24 个 ADR（`docs/adr/*.md` 共 25 个 md，其中 `TEMPLATE.md` 为模板），**7 Accepted / 17 Proposed**；单篇 65–380 行，合计 3085 行。
9. **ADR 校验是自动门禁**：`scripts/check_adrs.py:10-24` 强制文件名 `^([A-Z][A-Z0-9]*(?:-[A-Z][A-Z0-9]*)?-[0-9]{4})-([a-z0-9]+(?:-[a-z0-9]+)*)\.md$`、正文首行 `# ADR-<IDENTIFIER>: Title`、`Date:` 必须为真实日历日、`## Status` 取值限 `Proposed|Accepted|Rejected|Deprecated|Superseded`、identifier 全局唯一、同名 companion 目录必须存在对应 md、禁止 legacy 引用形式。
10. **文档与代码同仓不同层**：`docs/json-output.md:1-5`、`docs/op-vocabulary-v1.md:1-6`、`docs/DESIGN-uv-compile.md:1-5` 均在开头回链到对应 ADR，说明文档承载实现细节、ADR 承载边界决策。

---

## 3) 代码风格要点

**ruff 配置（唯一强制的静态检查）** — `pyproject.toml:89-125`：
- `target-version = "py310"`、`line-length = 120`。
- `lint.select = ["C901","E","ERA001","F","I","Q","RET504","UP","W"]`；`lint.extend-ignore = ["E501"]`（行长由 formatter 负责，lint 不查）。
- 复杂度是"棘轮"而非目标：`[tool.ruff.lint.mccabe] max-complexity = 48`，注释写明"48 是当前最差函数（`comfy_cli/command/run/__init__.py` 的 `execute`）"，规则是"只许降、不许升"。
- 唯一 `per-file-ignores` 为 `comfy_cli/utils.py = ["ERA001"]`，且带 TODO 与上游 PR 号（`pyproject.toml:120-125`）。

**命名**
- 错误码 `snake_case` 且匹配 `^[a-z][a-z0-9_]*$`（`comfy_cli/error_codes.py:19`）。
- 模块名按职责单词，无 `helpers`/`utils` 蔓延：顶层 70 个文件里 `utils.py` 仅一个，其余是 `hashing.py`/`locking.py`/`host_port.py`/`download_state.py`/`cancellation.py` 这类具体名。
- 私有 helper 用单下划线（`_sha256_file`、`_iter_model_files`、`_read_registry_pin`，`comfy_cli/command/build.py:151,162,251`）。
- 测试文件 `test_<被测对象>.py`，目录与包镜像。

**模块切分与规模（实测，非规则）**
- 没有单文件行数上限，实际分布很宽：`comfy_cli` 199 个 py 共 119,056 行，单文件中位 309 行、p90 1408 行、最大 `comfy_cli/cql/engine.py` 7014 行。巨型文件靠"一个文件一个明确领域"消化（`cql/engine.py`、`workflow_ops.py`、`command/build.py`）。**不存在"单文件 ≤ N 行"的成文约定**。
- 单函数规模约定只以复杂度形式存在（C901 ≤ 48），无函数行数规则。
- 目录即域：`output/`（呈现）、`cloud/`（云 API）、`cql/`（查询引擎）、`registry/`（注册表）、`skill` 数据 —— 与 `comfy_cli/command/` 的命令 surface 分层。

**类型与数据结构**
- 无 mypy/pyright 门禁（见第 6 节）。159/199 个模块带 `from __future__ import annotations`。
- `typing.Any` 出现 527 处在 `comfy_cli/`（无禁令）。
- 不可变值对象用 `@dataclass(frozen=True)`（`comfy_cli/error_codes.py:27-32` 的 `ErrorCode`）；pydantic 仅在 2 个文件出现（且 ADR-DEPENDENCIES-0019 因 Windows DLL 问题主动限制其在启动路径上的加载）。

**注释与文档**
- 每个模块一行到多段 docstring 说明"这个模块保证什么"，并常带契约与反例（`comfy_cli/output/renderer.py:1-14`、`comfy_cli/error_codes.py:1-24`、`comfy_cli/command/build.py:1-27`）。
- 注释解释"为什么"，且常带历史事故与 PR 号：`pyproject.toml:35-39`（mixpanel<5 的 os error 5 事故）、`scripts/check_changelog_placement.py:1-48`（整篇 docstring 解释为何比较 `HEAD^1` 而非 `origin/main`、以及两条刻意保留的缺口）。
- 校验脚本本身写"刻意窄"的边界说明（同上 docstring 的 "Two gaps are known and deliberate"）。

**测试编写**
- 目录镜像被测包：`tests/comfy_cli/**` 对应 `comfy_cli/**`；另有 `tests/scripts/`（校验脚本的单测）、`tests/e2e/`、`tests/uv/`（含 `mock_comfy` 夹具树）。
- 无 `pytest.ini`/`[tool.pytest]`：pytest 全默认配置，靠"从仓库根跑 `pytest .`"发现；夹具集中在 `tests/conftest.py`，用 `autouse` fixture 做环境隔离（清除 `FORCE_COLOR`/`NO_COLOR`、禁用云端资产查询、清除 `COMFY_USER_AGENT`/`AI_AGENT`/`CLAUDECODE`），`tests/conftest.py:1-50`。
- E2E 默认关闭，用 `TEST_E2E=true` 开启并配 `skipif`（`tests/e2e/test_e2e.py:15`、`docs/TESTING-e2e.md:1-12`）。
- 契约守卫测试是主要风格：AST 扫描源码 vs 注册表双向校验（`tests/comfy_cli/output/test_error_code_registry.py:1-30`）、子进程 importtime 预算（`tests/comfy_cli/test_import_budget.py`）、懒导入守卫（`tests/comfy_cli/test_tracking_lazy_import.py`）。
- 输出 schema 用 `jsonschema.Draft202012Validator` 校验真实 CLI 输出（`tests/comfy_cli/agent/test_command.py:16,75`），`jsonschema` 是 dev-only 依赖（`pyproject.toml:78`）。
- 测试文件不忌规模：最大 `tests/comfy_cli/cql/test_engine.py` 6052 行、`tests/comfy_cli/jobs/test_jobs.py` 6023 行。

**提交与变更管理**
- Conventional Commits + squash merge：`CONTRIBUTING.md:88-98`，`git log --oneline` 全部符合 `feat(scope):`/`fix(scope):`/`docs(changelog):` 形式（如 `b06d135d feat(node): …`）。
- CHANGELOG：Keep a Changelog 格式，既有 `## [Unreleased]` 也有 `## [X.Y.Z] - YYYY-MM-DD`，每条带 `**Breaking:**` 标记规则（`CHANGELOG.md:1-34`、`CONTRIBUTING.md:102-112`），并由 `scripts/check_changelog_placement.py` + `changelog-placement.yml` 机械校验"新条目不得落进已发布小节"。

### 工程门禁：可执行检查命令表

| 命令 | 检查什么 | 在哪配置 | CI 何时跑 |
|---|---|---|---|
| `ruff check` | lint：C901/E/ERA001/F/I/Q/RET504/UP/W（E501 忽略），mccabe ≤48 | `pyproject.toml:89-118` | `ruff_check.yml`：push/PR → main |
| `ruff format --check`（CI 用 `ruff format --diff`） | 格式，line-length 120 | `pyproject.toml:92` | 同上 |
| `pre-commit run` | 上述 ruff（`--fix`）+ `check-yaml`/`check-toml`/`end-of-file-fixer`/`trailing-whitespace` + `pyproject-fmt` + `uv-lock`/`uv-export`/`uv-sync` + ADR 校验 | `.pre-commit-config.yaml:1-37`（ruff rev `v0.15.15`） | **仅本地**（人装 hook 后） |
| `pytest .` | 全量单测（默认跳过 e2e） | 无 pytest 配置文件；`tests/conftest.py` | `pytest.yml:build`：push/PR → main；`newest-typer` 车道另跑 |
| `pytest --cov=comfy_cli --cov-report=xml .` | 覆盖率采集；`source=comfy_cli`、`omit tests/*`、`ignore_errors=True` | `.coveragerc:1-20`；门槛 `target 70% / threshold 1%`、关闭 patch 覆盖 | `pytest.yml` → 上传 Codecov（`fail_ci_if_error: true`） |
| `uv sync --extra dev --locked` | 锁文件漂移即失败 | `uv.lock` | `pytest.yml`、`build-and-test.yml`、`adr-validation.yml`、`changelog-placement.yml` |
| `uv run --locked --extra dev pytest tests/e2e` | 真实 install/launch/node 的 E2E | `docs/TESTING-e2e.md` | `build-and-test.yml`（`TEST_E2E=true`，ubuntu/windows/macos × py3.10，仅 `comfy_cli/**`、`tests/e2e/**` 变更触发） |
| `python scripts/check_adrs.py` | ADR 文件名/首行/日期/状态/唯一 id/companion 目录/legacy 引用 | `scripts/check_adrs.py:10-24` | `adr-validation.yml`（push/PR → main）+ pre-commit；并有 `tests/scripts/test_check_adrs.py` |
| `python scripts/check_changelog_placement.py` | 新条目是否落在已发布小节（比较 PR merge 结果 `HEAD^1..HEAD`） | `scripts/check_changelog_placement.py` | `changelog-placement.yml`（仅 pull_request → main，`fetch-depth: 2`） |
| `pytest tests/comfy_cli/test_import_budget.py` | `comfy --version` 启动期不得导入 psutil/git/command 包等 | 测试内 `FORBIDDEN_AT_STARTUP` | 随 `pytest.yml` 全量 |
| `pytest tests/comfy_cli/test_litegraph_parity.py` / `python scripts/check_litegraph_parity.py` | 与上游 ComfyUI_frontend 的布局模型是否漂移 | `.github/workflows/litegraph-parity.yml:1-60` | 每周一 cron + 触碰 `comfy_cli/layout.py` 的 PR + 手动 |
| `pytest tests/comfy_cli/test_cuda_detect_real.py` / `tests/uv/test_torch_backend_compile.py` | GPU 相关真实检测 | workflow 内联 | `build-and-test.yml`（无 GPU 自动跳过）、`run-on-gpu.yml`（PR 打 `gpu-ci` 标签才跑） |
| 平台专项 | Windows `.pyd` 替换、mac 命令 | `test-windows.yml`、`test-mac.yml` | PR → main，路径过滤 `comfy_cli/**` 等 |
| AGENTS.md 完整性 | 共享 reusable workflow 校验 | `agents-md-integrity.yml` | push → main / 所有 PR |
| Cursor 多模型评审 / 代码卫生 / 未评审合并检测 | 标签触发的评审面板、公开仓库卫生、合并审计 | `ci-cursor-review.yml`、`public-repo-hygiene.yml`、`detect-unreviewed-merge.yml` | 分别按 label / PR / merge 事件 |
| （发布）`release: created` | 构建并发布 PyPI + `test-pip-installation` | `publish_package.yml:1-20` | 仅在 GitHub Release 创建时（草稿不触发） |

---

## 4) 可迁移到 AstroPhoto 的做法

1. **错误码注册表 + 双向守卫测试**。`comfy_cli/error_codes.py`（2324 行注册表，字段 `code/meaning/hint`）+ `tests/comfy_cli/output/test_error_code_registry.py`（AST 扫描源码 `renderer.error(code=…)` 与注册表互查）。AstroPhoto 已有错误契约文档（`docs/modules/diagnostics.md#错误契约`），缺的是"代码级可枚举注册表"。成本：1 个注册表模块 + 1 个 AST 扫描测试，约 1–2 天。风险：注册表 append-only 会累积历史码，需要像上游一样显式标注 retired 集合，否则扫描测试长期红。
2. **随包发布的输出 JSON schema + 用 jsonschema 校验真实输出**。`comfy_cli/schemas/` 93 个 schema 作为 package data（`pyproject.toml:82-86`），`jsonschema` 只在 dev extra。AstroPhoto 的 MCP 工具返回与 HTTP 响应都是强 schema 面，收益直接。成本：每新增一个对外响应 +1 个 schema 文件与 1 条断言；`jsonschema` 加入 dev 依赖。风险：schema 与实现双写会漂移，必须靠"校验真实输出"而非"校验手写样例"来防。
3. **启动期/导入期预算测试**。`tests/comfy_cli/test_import_budget.py` 用子进程 `-X importtime` + 禁用模块黑名单。对 AstroPhoto 的对应物是"打开面板/导入扩展时不得初始化存储、不得导入宿主重依赖"（AGENTS.md 已明文要求"模块导入不得初始化存储"，但当前无机械守卫）。成本：1 个测试文件 + 一份黑名单，半天。风险：黑名单需随依赖演进维护，且子进程测量在 CI 上偶发抖动，需要留阈值。
4. **ADR + 校验脚本 + 评审检查三者配套**。`docs/adr/` 24 篇、`scripts/check_adrs.py`（文件名/首行/真实日期/状态枚举/唯一 id/companion 目录）、`.agents/checks/adr-compliance.md`。AstroPhoto 已有 `docs/architecture.md` 与 `.agents/skills/*`，但没有"独立、带状态、带 supersede 链"的决策记录层。成本：模板 + 校验脚本（上游约 200 行）+ CI job，1–2 天。风险：若团队不写 ADR，门禁只校验模板空壳；且 AstroPhoto 是单人多 Agent 仓库，Acceptance 语义可能退化为形式。
5. **"部分变更必须命名其边界"的评审轴**。`.agents/checks/partial-change-completeness.md` 的判定为：边界必须是可解析工件（issue 号 / `## Revisit triggers` / 钉住未修行为的测试 / 代码处注释 / 枚举后续波次的计划），prose 不算。这与 AstroPhoto 的"延期事项写明内容、原因和承接项"规则同源，但上游给了更可执行的五类工件清单。成本：移植一份 md 规则，几乎零成本。风险：低；主要风险是规则过严导致小改动被反复要求补 issue。
6. **CHANGELOG 位置机械校验**。`scripts/check_changelog_placement.py` 只查"纯插入条目是否落进已发布小节"，并明确列出两条刻意保留的缺口。AstroPhoto 目前无 CHANGELOG；若要引入，建议直接采用 `## [Unreleased]` + 版本小节的 Keep a Changelog 骨架与这条校验。成本：脚本 ~250 行 + PR workflow。风险：需要 `fetch-depth: 2` 与 merge-ref 语义，若分支策略不是 PR merge 则整条失效。
7. **复杂度棘轮而非目标值**。`max-complexity = 48` 且注释规定"只降不升"。AstroPhoto 的 Python 侧目前无任何复杂度门禁，先设一个基于当前最差函数的棘轮值是最低成本的起点。成本：1 行配置 + 记录当前最差值。风险：ruff C901 只统计分支复杂度，无法约束"一个文件 7000 行"这类规模问题。
8. **"surface 模块 + 纯 helper"的明文写作惯例**。`comfy_cli/command/build.py:26-27` 把这条规则写进模块 docstring 本身，比写在贡献文档里更容易被读到。成本：零（写作约定）。风险：无机械校验，靠评审。
9. **测试目录镜像 + conftest 环境净化 autouse fixture**。`tests/conftest.py:1-50` 清除颜色/agent 归属等环境变量以保证"本地 = CI"。AstroPhoto 测试会读宿主环境，同类净化可消除"本机绿、CI 红"。成本：1 个 conftest fixture。风险：`autouse` 过度净化会掩盖真实的宿主环境差异，需要像上游那样写清 scope 与"本 fixture 不能保证什么"。

---

## 5) 不适合 AstroPhoto 的做法

1. **把 `.pylintrc` 和 `pyrightconfig.json` 留在仓库但不接线**。`.pylintrc` 只有 `max-line-length=120`；`pyrightconfig.json` 只有 `pythonPlatform/venvPath/venv` 三项，无 `include`/`typeCheckingMode`/`strict`；`rg` 在 `.github/` 内找不到任何 `pylint|mypy|pyright` 调用（唯一命中是 `cla.yml:151` 的 "copyright" 误匹配）。AstroPhoto 若引入类型检查，应真正跑 `vue-tsc`/`pyright` 并纳入门禁，而不是留一个空配置制造"已经检查过"的错觉。
2. **单文件数千行的巨型模块**（`cql/engine.py` 7014 行、`workflow_ops.py` 6083 行、`command/build.py` 4197 行）。这是 CLI 项目靠"一文件一域"承载的产品形态，AstroPhoto 的项目规则明确要求"当文件同时承担不同职责时按职责拆分"，直接照搬会与既有约定冲突。
3. **18/24 篇 ADR 长期停留在 Proposed**。状态语义（"Proposed 只是方向性指导"）在 `adr-compliance.md:5-11` 与 `.coderabbit.yaml` 中反复出现，说明实际执行中大部分决策从未被 Accept。AstroPhoto 若引入 ADR，应先定"何时必须 Accepted"，否则状态机沦为噪声。
4. **`docs/superpowers/` 这种孤岛目录**。仅 1 个文件 `docs/superpowers/specs/2026-06-14-keyframe-relay-video-design.md`（200 行，内容是一次视频技法的方案草稿，与 CLI 代码无关），且 `comfy_cli/output/branding.py:54` 引用了一个**不存在**的 `docs/superpowers/plans/2026-05-19-cli-ux-consistency.md`（`ls docs/superpowers` 只有 `specs/`）。这是"历史方案沉淀目录"退化的实例；AstroPhoto 已有 `.agents/features/` 体系，不需要平行目录。
5. **`Any` 的宽松使用与无类型门禁并存**（`comfy_cli/` 内 `Any` 相关出现 527 处，无 mypy/pyright 门禁）。AstroPhoto 项目规则明文"除非绝对必要不使用 `Any`"，照搬这等宽松度会直接违规。
6. **依赖 `uv` 工具链强绑定 + 运行时依赖里塞开发工具**：`ruff`、`uv>=0.11.15`、`pre-commit` 相关流程与 `uv.lock`/`pylock.toml` 双锁文件（`pyproject.toml:41-77`、pre-commit 的 `uv-lock`/`uv-export`/`uv-sync` hook）。AstroPhoto 已用 `uv`，但把 `ruff` 同时列为运行时依赖与 dev pin（`ruff==0.15.15`）会在宿主环境里多装一份工具链，与"不向宿主同步整套开发依赖"的规则冲突。
7. **依赖 GitHub 平台特性的门禁**（label 触发的 `run-on-gpu.yml`/`ci-cursor-review.yml`、reusable workflow 的 SHA pin、`detect-unreviewed-merge`、CLA bot）。这些在 AstroPhoto 的个人项目与本地开发主机上没有对应物，成本远大于收益。
8. **测试体量不设限**（单测试文件 6000 行）。AstroPhoto 目前按节点/后端/集成分层组织，直接把上游"镜像大文件"的做法搬来会与"按职责拆分"的规则冲突，也会拖慢拆分重构。

---

## 6) 未核实事项

1. **`.pylintrc`/`pyrightconfig.json` 是否被任何本地工具链使用**：CI 与 pre-commit 内均无调用（`rg -n "pylint|mypy|pyright" .github/` 无命中，pre-commit 仅 ruff/pyproject-fmt/uv/pre-commit-hooks）。仓库内仅 2 处 `# pylint: disable` 注释（`comfy_cli/command/custom_nodes/bisect_custom_nodes.py:85`、`comfy_cli/workspace_manager.py:112`）。无法确认是否有维护者在 IDE 之外手动运行，故只能断定"无自动门禁"。
2. **`pyproject.toml` 是否有 hidden 的 pytest 配置来源**：已确认不存在 `pytest.ini`/`tox.ini`/`setup.cfg`/`[tool.pytest]`；但未验证是否存在未跟踪或被 `.gitignore` 排除的本地配置。`.coveragerc` 的 `ignore_errors = True` 会掩盖覆盖率采集失败，实际覆盖率数字未在本仓库核对（需 Codecov 后台）。
3. **`docs/superpowers/` 的既定用途**：仓库内无任何文档描述该目录（`rg superpowers` 仅命中 `comfy_cli/output/branding.py:54` 的失效引用与目录自身）。因此"用途"只能由内容推断为"设计草稿沉淀"，无权威说明。
4. **`newest-typer` 车道是否真为"非必需检查"**：`pytest.yml:40-53` 注释自述"not a required check"，但仓库的 branch protection 设置无法从代码确认。
5. **ADR companion 目录的实际约定**：`scripts/check_adrs.py:70-73` 校验"companion 目录必须有同名 md"，但当前 `docs/adr/` 下没有任何子目录（`ls -d */` 报错）。上游 AGENTS.md 提到的 companion 用途（承载 ADR 附属资料）在本仓库无现存样例，无法核实其实际写法。
6. **覆盖率 70% 门槛的真实达成情况**：`codecov.yml:1-16` 声明 floor 70% / threshold 1%，但本次只读探查未运行测试，无法确认当前实测值。
7. **`pylock.toml` 的消费方**：由 pre-commit `uv-export --output-file=pylock.toml` 生成，但未核实是否有其他工具（如依赖审计）读取它。
