# comfy-cli 代码组织调研（只读）

调研对象：`reference/comfy-cli`（GPL-3.0 第三方参考仓库，非本项目代码）。
所有行号/统计基于工作树 HEAD `b06d135d`，只运行了 `ls`/`find`/`wc`/`rg`/`git log`/读文件。

## 1) 目录职责表

| 路径 | 职责 | py/ts 文件数 | 行数量级 |
| --- | --- | --- | --- |
| `comfy_cli/`（根，扁平） | 顶层模块平铺，一个能力一个文件：`cmdline.py` 命令树、`workflow_ops.py` 工作流操作词汇、`workflow_to_api.py` UI→API 转换、`error_codes.py` 错误码注册表、`output/` 之外的渲染/交互、`tracking.py` 埋点、`file_utils.py`/`http.py`/`locking.py` 等基础设施 | py=70，ts=0，子包 9 | 40,833（中位数 293） |
| `comfy_cli/command/` | 全部 CLI 子命令实现；按命令族一文件一命令，嵌套命令用子包 | py=63，子包 5 | 41,241 |
| `comfy_cli/command/{custom_nodes,generate,github,models,run}/` | 复杂命令族的内部拆分（custom_nodes 8 py/3,412 行；generate 11 py/5,056 行；models 3 py/4,174 行；run 5 py/3,321 行；github 1 py/16 行） | 28 | 16,000 左右 |
| `comfy_cli/cloud/` | Comfy Cloud 客户端面：`command.py` 命令面、`oauth.py` 登录、`billing.py` 计费、`partner_token.py` 本机运行令牌 | py=5 | 3,228 |
| `comfy_cli/registry/` | 自定义节点注册表 API 与 `pyproject.toml` 解析/发布类型（`api.py`/`config_parser.py`/`types.py`） | py=4 | 1,210 |
| `comfy_cli/agent/` | 本机 agent 的权限文件读写与审批（`permissions.json`/`egress-allow.json`），安全边界模块 | py=2 | 1,032 |
| `comfy_cli/auth/` | 本地凭据存储（`secrets.json`，0600），`store.py` 数据、`command.py` 命令面 | py=3 | 559 |
| `comfy_cli/cql/` | CQL 图引擎：`object_info` 解析、兼容图、widget 顺序、提升参数；`engine.py` 单文件 7,014 行，`data/` 是纯数据 | py=10，1 数据子包 | 11,242 |
| `comfy_cli/output/` | 人类/Rich 与机器 JSON 双受众渲染：`renderer.py` 拥有 envelope 与 NDJSON、`panels.py`/`glyphs.py`/`branding.py` 版式、`sanitize.py` 脱敏 | py=9 | 2,174 |
| `comfy_cli/schemas/` | 93 个 JSON Schema + `error_codes.md`，作为 `importlib.resources` 包数据随发行走 | py=1（仅 docstring），json=93 | 6 行 py |
| `comfy_cli/skills/` | 23 个随包发行的 `SKILL.md` 技能包 + `command.py` 安装器（写入 Claude/Cursor/AGENTS.md） | py=2，技能目录 23 | 1,551 |
| `tests/` | pytest 测试：`tests/comfy_cli/`（122 个根级 test + 10 子目录）、`tests/e2e/`、`tests/data/`、`tests/scripts/`、`tests/uv/`；`tests/conftest.py` 76 行放全局隔离夹具 | 全仓 tests py=389（198,842 行） | 约 198,000 |
| `tests/comfy_cli/` | 与 `comfy_cli/` 同名镜像：根级 `test_<module>.py` 对应同包扁平模块 | 根级 122 | — |
| `tests/comfy_cli/command/` | 与 `comfy_cli/command/` 对应：149 个 test 文件 + `generate`/`github`/`models`/`nodes` 4 个子目录 + `*_support.py` 共享夹具模块 | 187 | — |
| `tests/e2e/` | 真实 `comfy install/launch/node` 端到端，默认关闭（`TEST_E2E=true`），附 `workflow.json` 与 `verify_tracking_live.py` | py=4 | 1,000 |
| `tests/data/` | 契约基准 JSON（`edit_findings_conformance.json`、`selector_conformance.json`），无 py | py=0 | — |
| `tests/scripts/` | 校验 `scripts/` 各检查脚本本身的测试 | py=3 | 523 |
| `tests/uv/` | uv/torch 编译相关，含 `mock_comfy`/`mock_requirements` 假宿主 | py=2，子目录 2 | 590 |
| `scripts/` | 仓库级校验与生成脚本：`check_adrs.py`、`check_changelog_placement.py`、`check_litegraph_parity.py`、`generate_partner_node_list.py` | py=4 | 1,202 |
| `docs/` | `adr/`（24 条 ADR + TEMPLATE）、`json-output.md` 输出契约、`op-vocabulary-v1.md` 操作词汇契约、`TESTING-e2e.md`、`DESIGN-uv-compile.md`/`PRD-uv-compile.md`、`superpowers/specs/` 设计稿 | py=0 | — |
| `.agents/checks/` | 两份给评审 agent 的检查规则：`adr-compliance.md`、`partial-change-completeness.md` | 2 md | — |

顶层模块规模分布（`comfy_cli/*.py`，70 文件，40,833 行）：

- 中位数 293 行；p25=166，p75=469；最小 0（`__init__.py`），最大 6,083。
- 分桶：<100 行 10 个；100–299 行 27 个；300–599 行 18 个；600–999 行 5 个；≥1000 行 10 个。
- Top 15（行数）：`workflow_ops.py` 6083、`workflow_to_api.py` 3322、`cmdline.py` 3251、`workflow_print.py` 2360、`error_codes.py` 2324、`knowledge.py` 1532、`download_state.py` 1441、`tracking.py` 1276、`file_utils.py` 1221、`fragments.py` 1064、`layout.py` 856、`comfy_client.py` 834、`credentials.py` 825、`builder_api.py` 775、`workflow_coverage.py` 671。
- 尾部（`comfy_cli/*.py` 最大 10 个之外的 `command/` 单文件同样偏大）：`command/build.py` 4197、`command/jobs.py` 3653、`command/workflow.py` 3408、`command/templates.py` 2677、`command/assets_library.py` 1813。
- 结论性观察：形态是「扁平 + 大文件」，即绝大多数能力仍是一个文件一个领域，超过 1000 行的 10 个文件都承载可被单独引用的契约（工作流操作词汇、错误码、命令树、转换器）。

## 2) 分层与边界规则

规则载体只有三类：`AGENTS.md`、`CONTRIBUTING.md`、`docs/adr/` 加 `.agents/checks/`。没有单独的架构文档，边界靠「模块 docstring 声明归属 + ADR 记录决定」表达。

1. 新功能放哪里（唯一明文路径）
   - `CONTRIBUTING.md:206-262`「Adding a new command」：顶层命令**必须**注册在 `comfy_cli/cmdline.py` 的 `_RootGroup.lazy_subcommands` 表，不用 `app.add_typer(...)`；表项顺序就是 `comfy --help` 顺序，新条目按显示位置插入而不是追加。命令组用 `LazySubcommand("comfy_cli.command.mything", help=...)`，单命令用 `LazyCommand(..., attr="do_thing_cmd")`。
   - 同一节给命令组骨架：`comfy_cli/command/<name>/__init__.py` 只写 `from .command import app`，`command.py` 里建 `typer.Typer()` 并挂 `@app.command()`。
   - `CONTRIBUTING.md:255-258`：重依赖（`torch`、`psutil`、HTTP 客户端）不得放模块作用域；`tests/comfy_cli/test_import_budget.py` 会把 `comfy --version` 拉起这些依赖判失败。
   - `AGENTS.md:58-65`「Conventions」复述同一规则：`typer` 管参数、`rich` 管输出，新命令注册在 `cmdline.py`，子命令放 `comfy_cli/command/<name>/`。
   - `comfy_cli/command/__init__.py:1-20` 追加一条：新增子包要同时加进 `_SUBMODULES` 和 `tests/comfy_cli/command/test_command_init.py:EXPECTED_SUBMODULES`，契约由该测试钉住。
   - `comfy_cli/discovery.py:24-31` 的 `COMMAND_SCHEMAS`：新命令输出结构化 envelope 时要在此登记 schema 名（原文「New commands should register here as they migrate」）。
2. 启动路径边界
   - `comfy_cli/_lazy.py:1-20` 说明 `LazyModule`/`LazyTyperGroup` 的用途：`cmdline.py` 保留扁平模块级名字（测试会 patch `comfy_cli.cmdline.xxx`），真正 import 推迟到首次使用，`comfy --help`/`--version` 与 `--help` 输出保持字节一致。
   - `tests/comfy_cli/test_import_budget.py:14-32` 的 `FORBIDDEN_AT_STARTUP` 是黑名单：`psutil`、`git`、`requests`、`comfy_cli.http`、`comfy_cli.command.{custom_nodes,install,run,transfer,project,nodes,launch}`、`comfy_cli.cloud.command`。这类「启动预算」是硬边界。
3. 输出与机器契约边界
   - `comfy_cli/output/__init__.py:1-31` 写明迁移策略：日志/提示可以换成 `comfy_cli.output.rprint`（JSON 模式转 stderr）；**主结果**打印未发 `renderer.emit(...)` 前不得迁移，否则 `comfy generate > out.txt` 会写空文件。JSON 模式只允许一行 envelope 在 stdout。
   - `comfy_cli/error_codes.py:1-19`：所有 `renderer.error(code=...)` 的码必须登记于此，两个方向由测试强制（`tests/comfy_cli/output/test_error_code_registry.py`），注册表 append-only，不得改名/复用/删除。
   - `docs/json-output.md` 与 `ADR-AUTOMATION-0003`（`docs/adr/AUTOMATION-0003-one-versioned-machine-output-dialect.md:60-64`）：「`comfy_cli/output/renderer.py` owns JSON and NDJSON emission」，`schemas/envelope.json` 定义终端 envelope，`schemas/error_codes.md` 定义错误码契约。
4. ADR 层的边界规则
   - `AGENTS.md:67-114`：`docs/adr/` 记录持久边界/不变量/数据归属/兼容契约/依赖选择；实现细节留在 PR。命名 `<DOMAIN>[-<SUBDOMAIN>]-<NNNN>-title.md`，状态 `Proposed/Accepted/Rejected/Deprecated/Superseded`，`python scripts/check_adrs.py` 校验；**有意不维护手工索引**，靠 `ls docs/adr/` 发现。
   - `.agents/checks/adr-compliance.md:15-22`：与 Accepted ADR 矛盾按 medium/high 拦；与 Proposed ADR 矛盾只作方向性 low；变更若建立了持久边界却没有 ADR，评审要求补 ADR 或说明为何属局部实现细节。
   - ADR 里出现「谁拥有」的原文样例：`PROJECT-SELECTION-0021:41`「`comfy_cli/cloud_project.py` owns the resolution」；`AUTOMATION-0003:61`「`output/renderer.py` owns…」。即「一个概念一个拥有者模块」。
5. 部分变动边界
   - `.agents/checks/partial-change-completeness.md`：本仓库的常规单位是「切片」；切片必须指名停在哪（issue/PR 号、`## Revisit triggers` 段、钉住未修行为的测试、代码处注释、或列出后续波次的文档），仅有散文式「暂不做」按 medium 拦。
6. 测试与源码的对应方式（可执行的边界）
   - 目录镜像：`tests/comfy_cli/` ↔ `comfy_cli/`，`tests/comfy_cli/command/` ↔ `comfy_cli/command/`，子包 `cloud`/`cql`/`output`/`agent`/`auth`/`registry`/`skills` 各自有同名目录。
   - 文件级镜像：`comfy_cli/output/renderer.py` ↔ `tests/comfy_cli/output/test_renderer.py`、`comfy_cli/error_codes.py` ↔ `tests/comfy_cli/output/test_error_code_registry.py`、`comfy_cli/discovery.py` ↔ `tests/comfy_cli/output/test_discovery.py`（放到了消费者侧目录，命名仍按模块名）。
   - 表面快照：`tests/comfy_cli/test_cli_surface.py` 用 `fixtures/cli_command_inventory.txt` 快照整个命令树，新增/隐藏/删除命令都会在 review 中显式 diff；`UPDATE_CLI_SNAPSHOT=1` 重生成。
   - 契约基准数据：`tests/data/*.json` 与 `docs/op-vocabulary-v1.md` 由 `tests/comfy_cli/test_op_vocabulary_contract.py` 对齐。
   - 检查脚本自测：`scripts/check_adrs.py` ↔ `tests/scripts/test_check_adrs.py`。
   - E2E 隔离：`tests/e2e/*` 全部用 `TEST_E2E` 开关跳过（`tests/e2e/test_e2e_uv_compile.py:44-48`），`docs/TESTING-e2e.md` 列出 `TEST_E2E*` 环境变量表。

## 3) 代码风格要点

命名与模块切分：

- 模块名即领域名，扁平、`snake_case`、无前缀冗余：`error_codes.py`、`download_state.py`、`workspace_manager.py`、`workflow_to_api.py`。命令族用目录 + `command.py`（`cloud/command.py`、`auth/command.py`、`agent/command.py`），或 `command/<name>/__init__.py` 暴露 `app`。
- 子包 `__init__.py` 只做「公共面 + 惰性导出」：`registry/__init__.py` 显式 `__all__`，`cql/__init__.py` 只导出 `CQLRuntimeError`/`resilient_load_object_info`，`command/__init__.py` 用 PEP 562 `__getattr__`。
- `comfy_cli/typing.py` 只放 1 个 `PathLike` 别名；`_safe_exec.py` 明确「leaf 模块，不 import comfy_cli」以避免 `hardware`↔`cuda_detect` 循环。即允许存在极小的叶子模块来断环。
- 私有/跨界模块用下划线前缀：`_lazy.py`、`_safe_exec.py`、`command/_cloud_errors.py`。测试侧共享夹具用 `*_support.py`（`tests/comfy_cli/command/build_pull_support.py` 等）。

单文件与单函数规模：

- **没有单文件行数上限的明文规则**。实际分布见第 1 节：中位 293 行，但 10 个文件 ≥1000 行，`workflow_ops.py` 6,083 行、`cql/engine.py` 7,014 行仍共存。
- 单函数复杂度有硬闸门：`pyproject.toml:118-127` 开启 `C901`，`max-complexity = 48`，注释原文「Ratchet, not a target. 48 is the complexity of the single worst function in the tree today (`execute` in `comfy_cli/command/run/__init__.py`)… Lower it whenever the worst offender drops; never raise it.」——只许降不许升。
- 行宽：`pyproject.toml:102` `line-length = 120`，但 `E501` 在 `extend-ignore` 里（`pyproject.toml:112-114`），`.pylintrc` 也只写 `max-line-length=120`。即 120 是格式器目标而非 lint 失败点。

注释与文档约定：

- 模块 docstring 写「为什么存在/边界在哪」，不是功能复述。范例：`comfy_cli/_lazy.py:1-15`（启动成本与 patch 兼容）、`output/__init__.py:1-31`（迁移策略与已知未迁移路径）、`error_codes.py:1-19`（append-only 与两类测试）、`agent/__init__.py:1-20`（威胁模型：模型只能 append `pending`，人类才能批准）。
- 注释解释决策与代价，常带具体数字与日期：`pyproject.toml:124-127`、`comfy_cli/command/__init__.py:3-8`（「~200 ms and ~340 modules」）、`tests/conftest.py` 三个 autouse 夹具各有一段「为什么需要」的说明（含已知未覆盖范围的自述）。
- 允许注释掉的代码为零：`ERA001` 在 lint.select 中，唯一豁免在 `pyproject.toml:129-133` 并附 TODO 与 issue 号。
- lint 集合刻意收窄（`pyproject.toml:103-116`）：`C901,E,ERA001,F,I,Q,RET504,UP,W`，只有 isort、pyupgrade、quotes、mccabe 这四类风格强制。`ruff format` 由 pre-commit 跑（`.pre-commit-config.yaml:24-31`，钉 `v0.15.15`）。
- 提交信息：Conventional Commits + 区域 scope（`CONTRIBUTING.md:87-97`），PR squash 合并，title 即 commit subject；用户可见变化写 `CHANGELOG.md` 的 `## [Unreleased]`，脚本可见变化标 `**Breaking:**`（`CONTRIBUTING.md:99,105-123`）。

## 4) 可迁移到 AstroPhoto 的做法

| 做法 | 证据 | 迁移成本 | 风险 |
| --- | --- | --- | --- |
| 命令/入口用「表驱动 + 惰性 import」，把注册表当唯一清单 | `CONTRIBUTING.md:206-262`、`comfy_cli/_lazy.py`、`cmdline.py:3160+` 的 `lazy_subcommands` | 低：AstroPhoto 的 V3 `on_load` 路由注册与节点注册可套用同形（一张表 + 首用导入） | 若表与实现漂移会静默丢命令；需配一个 inventory 快照测试（见下条）才能发现 |
| 表面快照测试锁住命令/接口清单 | `tests/comfy_cli/test_cli_surface.py:1-30` + `fixtures/cli_command_inventory.txt`，`UPDATE_CLI_SNAPSHOT=1` 重生成 | 低：AstroPhoto 已有 MCP 工具定义与 HTTP 路由，可各生成一份快照 | 快照更新变成惯例性 rubber stamp；需在 review 规则里要求快照 diff 必须解释 |
| 「一个概念一个拥有者模块」写进 ADR/文档核对句 | `docs/adr/PROJECT-SELECTION-0021:41`、`AUTOMATION-0003:61` | 中：AstroPhoto 需在 `docs/architecture.md` 与模块 docstring 里补「谁拥有 X」的句子，并让评审检查引用它 | 与现有 AGENTS.md「保持 `comfy/` 边界」规则重复度高，可能产生两套说法 |
| 错误码注册表 append-only + 双向测试 | `comfy_cli/error_codes.py:1-19`、`tests/comfy_cli/output/test_error_code_registry.py` | 中：AstroPhoto 已有错误契约（`docs/modules/diagnostics.md#错误契约`），需要落成代码级注册表 + 「注册但未使用/使用但未注册」双向测试 | 现有错误码散在节点/MCP/HTTP 三入口，收敛到单一注册表可能是大改，违反「最小改动」 |
| 部分变动的「停在哪」必须可解析 | `.agents/checks/partial-change-completeness.md:20-45` | 低：可整段借用作 review 规则文本 | 与 AstroPhoto「延期事项写进 Feature」规则重叠，需合并成一份避免双重标准 |
| 契约基准 JSON + 文档 + 测试三方对齐 | `tests/data/selector_conformance.json`、`docs/op-vocabulary-v1.md`、`test_op_vocabulary_contract.py` | 中高：需要 AstroPhoto 先有稳定词汇（如图操作/工作流编辑） | 过早冻结词汇会拖慢 v0.01 迭代；本项目明确「不为旧开发数据保留兼容层」，冻结的动机弱于 comfy-cli |
| 冻结函数复杂度上限并只许降 | `pyproject.toml:118-127`（`max-complexity = 48` ratchet） | 低：一条 ruff 配置 + 注释说明当前最差函数 | 48 是 comfy-cli 的现状值，直接抄会失去意义；必须按 AstroPhoto 实测最差值设定，且本项目 Ruff 配置在 `pyproject.toml` 需先核对 |
| 模块 docstring 写「为什么 + 已知未迁移/未覆盖」 | `output/__init__.py:1-31`、`tests/conftest.py` 夹具 docstring | 低：纯写作约定 | 容易膨胀成散文；需限制在一屏内 |
| 校验脚本放在 `scripts/`，并有 `tests/scripts/test_*.py` 自测 | `scripts/check_adrs.py`、`tests/scripts/test_check_adrs.py` | 低 | AstroPhoto 现有 `tests/packaging/test_document_navigation.py` 已是同类，可复用该位置而非新建 `scripts/` |

## 5) 不适合 AstroPhoto 的做法及原因

1. **扁平 + 超大单文件（`workflow_ops.py` 6,083 / `cql/engine.py` 7,014 行）**。comfy-cli 的规模由十年累积的 CLI 表面撑起；AstroPhoto 的 AGENTS.md 明确要求「按业务领域和模块职责组织文件……当文件同时承担不同职责时按职责拆分」，且 v0.01 阶段鼓励直接重排。照抄大文件会与本项目规则直接冲突。
2. **`max-complexity = 48` 这类按现状设闸**。它是「不许更糟」的棘轮，绑死在 comfy-cli 特定最差函数上；AstroPhoto 项目规则要求「是否有必要保留运行时/算法检查要有依据」，但不要求这种宽松阈值，直接抄等于放弃约束。
3. **`comfy_cli/schemas/` 的 93 个 JSON Schema 包数据 + `COMMAND_SCHEMAS` 手工映射**。comfy-cli 服务的是外部 agent 消费的稳定 CLI 方言；AstroPhoto 是单一扩展 + 内置 MCP，MCP 工具定义本身就是 schema 来源（项目规则：MCP 参考 `.agents/skills/agent-experience/SKILL.md`）。再建一份平行 JSON Schema 会产生双份真源。
4. **`cmdline.py` 单文件 3,251 行承载全部内联命令 + 惰性表**。comfy-cli 这么做是为了让 `patch("comfy_cli.cmdline.xxx")` 这类测试保持有效（`_lazy.py:8-11` 明说）。AstroPhoto 的 V3 节点/路由注册没有这个 patch 兼容包袱，复制会引入无收益的间接层。
5. **`skills/` 多宿主安装器（写 Claude/Cursor/AGENTS.md 三处）**。`comfy_cli/skills/__init__.py:1-18` 的动机是「用一条命令教会用户机器上所有 agent 驱动 comfy」，属于 CLI 产品化动作；AstroPhoto 的 MCP 已在宿主内提供服务，向用户机器写第三方 agent 配置属于项目规则里「只在用户明确要求时改动用户环境」之外的范围。
6. **`tracking.py`（1,276 行）+ `mixpanel`/`posthog` 依赖与遥测 ADR**。AstroPhoto 所在的 ComfyUI 根 AGENTS.md 明确「Do not add opt-in, opt-out, anonymized, aggregated, diagnostic, or user-triggered internet request paths」，遥测整套不可迁移。
7. **ADR 数量与形式（24 条，含跨仓库绑定义务）**。`CONVERSION-0004` 的 Decision 直接约束另外两个仓库；AstroPhoto 是单仓单扩展，且已有 `docs/` + Feature 双层文档体系，24 条 ADR 级流程会与「文档从 `docs/README.md` 任务索引选择」的现有习惯争夺入口。
8. **`docs/superpowers/specs/` 这类外部产物落 repo**。属于该仓库与特定工具链的约定，AstroPhoto 已有 `.agents/features/active/` 承接，不需要第二套。

## 6) 未核实事项

- 未核实 CI 是否把 ADR 校验设为必需合并门禁。`AGENTS.md:110-112` 自己写明「A workflow run is not itself proof that the ADR check is configured as a required merge gate」；本次未读 `.github/workflows/*` 的分支保护配置（分支保护不在仓库内）。
- 未核实 `comfy_cli/command/` 的 63 个模块与 `tests/comfy_cli/command/` 的 149 个 test 文件是否**逐文件**一一对应。只抽验了 `output/`、`cql/`、`cloud/` 三处的命名镜像，未做全量映射。
- 未核实 `tests/uv/mock_comfy`、`tests/uv/mock_requirements` 的具体替身范围（只看到目录存在与 py 文件数）。
- 未核实 `comfy_cli/workflow_ops.py`(6,083)、`cql/engine.py`(7,014)、`cmdline.py`(3,251) 是否曾被提议拆分、以及拆分被拒的理由；`docs/adr/` 中未见相关记录，`git log` 只看了最近 15 条（`b06d135d` 起），未搜全文历史。
- 未核实 `docs/adr` 的 24 条 ADR 中是否有显式记录「禁止新增顶层模块」或目录布局约束的条目；按 `rg "belongs|boundary|owner|ownership"` 只找到「行为拥有者」语句，未找到目录级规则。
- 未核实 `.claude/`、`.coderabbit.yaml`、`codecov.yml`、`pyrightconfig.json` 的实际约束强度（本次只确认文件存在，未读内容）。
- 未核实 `comfy_cli/schemas/error_codes.md` 与 `comfy_cli/error_codes.py` 之间是否有自动一致性测试（只确认 `test_error_code_registry.py` 校验注册表与调用点，未确认 markdown 文档是否在测试范围内）。
