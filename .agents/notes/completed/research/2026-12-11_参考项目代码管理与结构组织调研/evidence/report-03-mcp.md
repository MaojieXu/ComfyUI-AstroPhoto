# comfy-mcp 结构与边界调研（只读）

调研对象：`reference/comfy-mcp`（下称「仓库根」，路径均相对该目录）。全部结论来自只读命令（`ls`/`find`/`wc`/`rg`/`git log`/读取文件），未修改任何文件。

基线数据：`src/comfy_mcp` 13 个 py 文件 20,465 行；`tests` 47 个 py 文件 38,657 行、1,740 个 `def test_`；`docs` 3 个 md 共 335 行；`git log` 278 个提交。`server.py` 一个文件占 src 的 72%（14,810/20,465 行），所以「薄」指的是边界单一，不是代码量小。

## 1) 目录职责表

| 路径 | 职责 | py/ts 文件数 | 行数量级 |
|---|---|---|---|
| `src/comfy_mcp/server.py` | 唯一的 `MCPServer` 实例、42 个 `@mcp.tool()`、`_run_comfy`/`_run_comfy_raw`/`_run_comfy_streaming`/`_run_comfy_async` 全部 spawn 路径、envelope 解析、consent/elicitation 闸门 | 1 | 14,810 行 / 270 个函数 |
| `src/comfy_mcp/argv.py` | 送进 `subprocess` 前的 argv/路径/长度/NUL/前导 `-` 防御，按域分设 guard | 1 | 1,293 行 / 19 个函数 |
| `src/comfy_mcp/clitext.py` | comfy-cli 无 envelope 的**人类可读输出**解析（`Saved:` 块、install 失败、`plain_ok` 合成、缺 verb 探测） | 1 | 1,020 行 / 15 个函数 |
| `src/comfy_mcp/target.py` | 远端目标解析与脱敏（`COMFYUI_URL`/`HOST`/`PORT`）、`--host/--port` 转发、Comfy Desktop 端口锁发现 | 1 | 1,040 行 / 22 个函数 |
| `src/comfy_mcp/params.py` | `generate`/`run-template`/`set-slot`/`vary` 的参数与 slot 编组成 argv，公开类型 `SlotOverride`/`SlotVariants` | 1 | 505 行 / 10 个函数 |
| `src/comfy_mcp/failure_log.py` | `COMFY_MCP_DEBUG_LOG` 可选失败日志 + URL 凭据擦洗（`_scrub_text` 同时用于回给客户端） | 1 | 478 行 / 12 个函数 |
| `src/comfy_mcp/output_viewer.py` | MCP Apps HTML 资源 `ui://comfy-mcp/output-viewer`、`_meta.ui` 块、`build_apps()` | 1 | 360 行 / 1 个函数 |
| `src/comfy_mcp/instructions.py` | 握手文本单常量 `INSTRUCTIONS`，无函数 | 1 | 267 行 / 0 个函数 |
| `src/comfy_mcp/errors.py` | `ComfyCliError`、`error.details` 渲染与单字段字符上限、"nothing recorded" 判定 | 1 | 257 行 / 3 个函数 |
| `src/comfy_mcp/cli.py` | 控制台脚本自身的 `--help`/`--version` 文本与已安装版本查找（`server._server_version` 委托给它的 `_version`） | 1 | 191 行 / 4 个函数 |
| `src/comfy_mcp/tcc.py` | macOS 受保护目录（TCC）判定与指引文案 | 1 | 147 行 / 5 个函数 |
| `src/comfy_mcp/textutil.py` | 纯文本工具：`_tail`/`_stream_tail`/`_redact_url` | 1 | 94 行 / 3 个函数 |
| `src/comfy_mcp/__init__.py` | 只放 `__version__` | 1 | 3 行 |
| `tests/`（根层） | 45 个按工具组/关注点切分的单测文件 + `tests/conftest.py`（1,039 行共享 fake fixture） | 47 | 38,657 行 |
| `tests/contract/test_cli_contract.py` | 对**真实** comfy-cli 二进制的 argv/envelope 契约校验，`pytestmark = cli_contract` | 1 | 156 行 |
| `tests/e2e/test_smoke.py` + `workflow_smoke.json` | 对**运行中**本地 ComfyUI 的真实往返（起图→取 PNG），CI 中 clean skip | 1 + 1 json | 266 行 |
| `docs/agents/module-layout.md` | 逐模块「owns what」表，AGENTS.md 的展开细节 | 1 | 18 行 |
| `docs/agents/testing.md` | 共享 fixture 目录与两条 spawn 路径的存在理由 | 1 | 44 行 |
| `docs/research/mcp-apps-output-viewer-contract.md` | 跨仓库（local/cloud）MCP Apps 输出契约研究记录，含核对过的上游 PR 编号 | 1 | 273 行 |
| `scripts/smoke.sh` | 一行包装 `pytest tests/e2e -m e2e` | 1 | 15 行 |

注：仓库无 ts/js 源码；`assets/logo.svg` 为唯一非代码资源。

## 2) 分层与边界规则

规则文件与原文要点：

- `AGENTS.md`（「The architecture rule — thin wrapper only」）：每个 tool 都是 `comfy --json --where local` 的透传；到 comfy-cli 的唯一通道是 `server.py` 的 `_run_comfy(*args)`；「Do not bypass it」。三条硬性 guardrail：一律透传、**No HTTP client**（不得 `httpx`/`requests`/`aiohttp`/`urllib` 直连服务器）、**No code from the cloud MCP**（不搬 `comfy-cloud-mcp-server` 的模式与依赖）。
- 允许的「组合透传」限定条件：价值在**顺序**而非新逻辑（`fetch_template` = `templates fetch` + `validate`；`download_model` = 后台提交 + 轮询）。反例判据写得明确：「Breaching it means deriving the answer here (parsing the graph, keeping a table of what is "supported")」。
- 唯一允许留在本仓库的非透传能力被显式列举：MCP 协议面（`_elicit_approval` 的每次调用确认、启动时的 `_machine_snapshot_block`、`@mcp.tool()` 的 `ToolAnnotations`、MCP Apps 资源）。项目锚定（`_project_root`/`COMFY_PROJECT`）被称为「same kind of adaptation」。
- 模块分层：`docs/agents/module-layout.md` 为 11 个叶子模块逐一列出所有权；`AGENTS.md` 规定「none imports `server`, so the dependency edges only ever point one way」。实测成立——`rg -n "import server" src/` 无命中；叶子之间只有 `target→textutil/errors`、`params→argv/errors`、`output_viewer→cli`、`errors→failure_log`、`clitext→failure_log/errors`、`argv→errors`、`failure_log→textutil` 这几条单向边。
- 打补丁的边界约定（`AGENTS.md`「Module layout」）：`server` 以**模块限定名**调用叶子（`failure_log._log_failure(...)`），不 re-export 行为，所以 monkeypatch 必须打拥有模块；「patching a moved name on `server` would silently patch nothing」。例外 carve-out 只给公开类型（`ComfyCliError`、`SlotOverride`、`SlotVariants`），理由是不带可变状态、`except`/签名站点太多。
- 州/所有权（`AGENTS.md`）：server 不持有 spend 同意状态，durable「always proceed」留在引擎侧；`comfy-cli` 故意不是声明依赖，理由与验证方式写在 `pyproject.toml` 的长注释里（运行时 `_check_comfy_version` + `_unwrap_envelope` 断言 envelope major）。
- 自动化强制到什么程度（这是本次最值得照抄/最该认清的部分）：
  - **有**自动检查的：42 个 tool 的 annotations 逐一钉死（`tests/test_tool_annotations.py:23` 的 `_EXPECTED` 表 + `test_every_tool_has_explicit_annotations`，个数经 AST 核对为 42，与 `server.py` 一致）；LLM 可见 payload 上限（`tests/test_payload_budget.py:157`，docstring+INSTRUCTIONS ≤ 15,750 估 token，用 AST 收集 `@mcp.tool` 函数）；单 tool docstring 预算（`tests/test_discovery.py:1500` `_NODES_DOC_BUDGET_TOKENS = 508`）；内部工单号禁令（`tests/test_hygiene.py`，扫 `README.md`/`AGENTS.md`/`docs/**/*.md`/`src/**/*.py`/`tests/**/*.py`）；comfy-cli 不得成为声明依赖（`tests/test_packaging.py:214`）；README 工具数与 live 工具集一致（`tests/test_tool_annotations.py:89` 附近的 `test_expected_table_matches_registered_tools`）；版本 hedge 文案（`tests/test_compat.py:1030+` 用 AST 拼隐式字符串拼接，扫 `server.py`/`target.py`/`README.md`）。
  - **无**自动检查的：「叶子不得 import server」「不得引入 HTTP client」「新功能必须放进 comfy-cli」三条**纯靠 review**，仓库里没有对应测试（`rg -n "import server" src/` 为空是**当前事实**，不是断言）。同一结论在 `tests/test_routing_instructions.py:400` 被间接印证：那里用「`hardware` 必须原样透传」的**单点**测试去代表 thin-wrapper guardrail，而不是通用扫描。
- CI 门禁（`.github/workflows/`）：
  - `ci.yml`：必跑 `test (py3.10)`/`test (py3.14)`，步骤为 `ruff check .`、`ruff format --check .`、`pytest -q`；`pull_request` 上**故意无 paths 过滤**（否则 required context 永不上报），Markdown-only 的判断放在 job 内部且每条分支 fail-open（`code=true`）；`git diff --no-renames` 是有意为之。
  - `cli-contract.yml`：每周一 + 手动的真二进制契约检查，**明确不作为 PR gate**（理由：失败代表 comfy-cli 漂移，不是本 PR 造成）。
  - `agents-md-integrity.yml`、`public-repo-hygiene.yml`：thin caller，checker 从固定 SHA 的共享 repo 加载，PR 无法通过改本仓库绕过。
  - `secret-scanning.yml`：diff 门 + 每周全历史重扫；`publish.yml`、`cla.yml`、`groom.yml`、`ci-cursor-review.yml`、`dependabot.yml`。
- `pyproject.toml` 的可审查性：依赖版本 rationale 写成源码注释（`mcp>=2.3,<3` 的每一段理由、`mcp-types` 为何不声明）；`[tool.ruff.lint] select` **显式钉死** 9 组规则（`E4,E7,E9,F,ASYNC,BLE,S110,I,RUF100`）并写明「ruff 0.16 默认从 59 涨到 413 条」引发 60 个告警的事故，结论是「Widening them is a deliberate decision, not something a linter release should make on our behalf」。
- 测试分层：`pyproject.toml` 用 `addopts = "-m 'not e2e and not cli_contract'"` 把需要真实环境的两个 marker 默认排除；`tests/contract` 只需二进制，`tests/e2e` 需二进制 + 活 ComfyUI 且**干净 skip**（`tests/e2e/test_smoke.py` 首段自述「CI stays green via skip, not failure」）。理由写在同一处：单测全 mock，所以 argv/envelope 契约只有 contract 层能验；mock 接得住的 argv 真 CLI 可能拒，所以 e2e 是回归守卫（其中两条用例明确记录过 mock 无法发现的真实事故）。

## 3) 代码风格要点

- **命名**：模块内一切私有名以 `_` 开头并由调用方「模块限定访问」（`argv._guard_workflow_path`、`clitext._synthesize_plain_result`），公开面只有类型（`AGENTS.md` carve-out）；工具函数名即 comfy 动词名的英语化（`_run_comfy_raw`、`_unwrap_envelope`、`_drain_capped_into`）。
- **模块切分原则**：不是按行数，而是按「谁拥有这个行为和它的状态」。`failure_log.py` 同时拥有 debug 日志配置、模块级状态和 URL 擦洗器（`docs/agents/module-layout.md`），理由是擦洗逻辑只有一份；`clitext.py` 的所有权被描述为「the documented cm-cli contract — move or edit byte-for-byte」。
- **单函数规模**：叶子模块普遍 20–100 行/函数（`argv` 最长 156 行，`clitext` 116，`target` 97）；`server.py` 明显更宽容（`_run_comfy_streaming` 441 行、`_unwrap_envelope` 262、`download_model` 219、`nodes` 211）。也就是说「按职责切文件、不按长度切函数」是实际做法，长函数集中在唯一的编排文件里。
- **docstring 分层**：模块 docstring 承担「本模块 owns 什么 + 边界声明 + 什么都不 import」的角色（`src/comfy_mcp/argv.py:1-18`、`errors.py:1-12`、`instructions.py:1-6` 是最清晰的三例，直接写「Nothing here imports ``server``」）。tool docstring 是**给 agent 的契约**，与给维护者的注释严格分开——`tests/test_payload_budget.py:178` 的报错文案原话：「Trim the docstring (agent contract only; maintainer rationale goes in comments)」。
- **注释风格**：只解释「为什么不明显」，且必须带具体事故或版本。典型句式是「这行原先是 X，因为 Y 事故改成 Z」，例如 `ci.yml` 里 `--no-renames` 的注释、`pyproject.toml` 里 ruff floor 的注释、`tests/test_hygiene.py` 里把正则拆开写的理由（「Kept as a fragment assembled at runtime so this file never contains a match for its own pattern」）。
- **测试写法**：`tests/conftest.py` 一个文件集中所有 fake spawn（`patched_run`/`patched_plain_run`/`patched_stream`/`blocking_stream`/`patched_async_run`），`AGENTS.md` 明令「never a hand-rolled stub」，并说明理由（spawn 签名一变只改一处）；`docs/agents/testing.md` 补充「本地 stub 仅在调用形态确实不同时才合法」；`tests/test_sdk_conformance.py` 反过来把 fake 对**真实 SDK 签名**做断言，防 fake 与真实实现一起漂移。
- **文档约定**：`AGENTS.md` 是唯一 agent 规则源，`CLAUDE.md` 只有一行 import shim（`@AGENTS.md`）；细节不堆在根文件，而是拆到 `docs/agents/`（`module-layout.md` 18 行、`testing.md` 44 行），`test_hygiene.py` 明确要求「ban has to follow the content out of the root file」，即拆出去的内容仍在检查范围内。
- **可读性成本被当作设计约束**：`tests/test_payload_budget.py` 顶部的注释记录了 15,000→15,750 的每一次抬升及理由，正常修改不应触发，抬升必须在同一 PR 说明。这是把「文档体积」纳入 CI 的具体手法。

## 4) 可迁移到 AstroPhoto 的做法

1. **「模块 docstring = 所有权声明 + 边界声明」**。每个叶子模块首行写清 owns 什么、不 import 谁（证据：`src/comfy_mcp/argv.py:1-18`、`errors.py:1-12`）。
   迁移成本：低（纯文本）；风险：低，但 AstroPhoto 已有 `docs/modules/*.md` 承载模块契约，若两处都写会漂移——迁移时应规定「docstring 只留一句话边界，细节指向 docs」，或反过来只保留一处。
2. **薄规则 + 可执行子集**：把不可自动化的架构规则集中在一个规则文件，同时为**能**机械化的子集各写一条测试（annotations 表、payload 预算、内部工单号、依赖禁令）。这比「全量 lint 架构」现实。
   迁移成本：中（要逐条判断哪些能机械化）；风险：把无法验证的规则写成测试会让规则失真（例如用「`hardware` 原样透传」代表整条 thin-wrapper 规则，见 `tests/test_routing_instructions.py:400`）；AstroPhoto 若照抄，需接受「部分规则只靠 review」这一事实并写进规则文件。
3. **CI 中 required context 与 paths 过滤的取舍**：`ci.yml` 顶部注释给了完整反面论证（path 过滤导致 required context 永不上报）；Markdown-only 判定放进 job 内部且四路 fail-open。
   迁移成本：低（只改 workflow）；风险：AstroPhoto 若尚未配置 branch protection required checks，这段复杂度没有收益，属于「先有保护再谈技巧」。
4. **测试分层用 marker + 默认排除**：`addopts = "-m 'not e2e and not cli_contract'"`，需要真实宿主的测试默认不跑、可显式跑、在 CI 中**skip 而非 fail**。
   迁移成本：低；风险：AstroPhoto 的 `tests/integration -m "not host"` 已是同类机制，照抄会重复；且「skip 而非 fail」若用于本应验证的能力，会静默退化（`tests/e2e/test_smoke.py` 自己承认依赖缺模型时是 fail 而非 skip，边界划得很细）。
5. **共享 fake 集中在 conftest 一个文件 + 「禁止手写 stub」明文规则 + 对真实 SDK 签名做一致性测试**（`docs/agents/testing.md`、`tests/test_sdk_conformance.py`）。
   迁移成本：中，AstroPhoto 的节点/后端测试 fake 需要先归拢；风险：1,039 行 conftest 本身会成为热点与耦合点，`test_sdk_conformance.py` 的 `_discover_fakes` 正是在补这个代价（复制体必须登记，否则漂移）。
6. **依赖 rationale 写进 `pyproject.toml` 注释，并用测试钉住跨文件一致性**（`pyproject.toml` 的 comfy-cli/`mcp-types` 长注释 + `tests/test_packaging.py:214`）。
   迁移成本：低；风险：注释越长越容易与代码漂移，comfy-mcp 用「测试钉住 README/AGENTS/pyproject 三处版本串」缓解——AstroPhoto 需要同类钉住，否则只是把说明变成陈旧文档。
7. **固定 rule selection，不让 linter 默认值替你决策**（`pyproject.toml` `select = [...]` 及其事故注释：ruff 0.16 默认 59→413 条导致 60 个告警、约 50 条无效 `# noqa`）。
   迁移成本：低（一次性）；风险：钉死后每次升级 ruff 需人工比对——AstroPhoto 的 `pyproject.toml` 现状需先核对是否已隐式继承默认规则。
8. **不放宽 `requires-python`/依赖上界，把 major 升级强制成可审查的 PR**（`mcp>=2.3,<3` 上界注释）。
   迁移成本：低；风险：上界会让安全修复无法自动流入，需要有定期人工评估的节奏。

## 5) 不适合 AstroPhoto 的做法及原因

1. **单文件 14,810 行的编排层**。`server.py` 占 src 的 72%，42 个 tool、4 条 spawn 路径、consent 闸门、envelope 解析全在一处。这在 comfy-mcp 是成立的设计（唯一入口、规则只需指向一个文件），但与 AstroPhoto `docs/architecture.md` 的分层约定（HTTP/节点/MCP 各自适配、领域规则不散落）方向相反：AstroPhoto 有真实领域层，照搬会把领域与服务规则吸进一个巨型入口文件。另外 `_run_comfy_streaming` 441 行已远超 AstroPhoto AGENTS.md 的「约 40 行需要理由」。
2. **超长 tool docstring 与固定 payload 预算的对抗**。comfy-mcp 用 AST 统计 docstring 字符并 ratchet 上限（15,750 估 token），代价是 `nodes` 这种工具的 docstring 有独立 508 token 上限（`tests/test_discovery.py:1500`）、每次增长都要在 PR 里辩护。AstroPhoto 的 MCP 工具面远小于 42 个且业务语义更重，抄这套会把「写清错误契约、写清参数语义」与「压缩描述」变成持续摩擦。
3. **「任何新功能都必须进上游 CLI」的极窄约束**。这条成立的前提是本仓库的全部价值都在适配层；AstroPhoto 的存储、素材管理、科学处理是**自有领域**，没有可推给上游的引擎，照搬会导致本仓库无法承载自己的业务。
4. **`docs/research/` 单文件契约研究 + 上游 PR 编号硬引用**（`docs/research/mcp-apps-output-viewer-contract.md` 引用 cloud PR #1894/#2005 与具体 SHA）。comfy-mcp 是双仓库同一组织下的并行开发；AstroPhoto 是单一本地项目，这类跨仓库契约研究的维护成本换不到对等收益，且引用的外部 PR 会随时间失效（AstroPhoto AGENTS.md 已明令禁止内部工单引用，方向一致但对象不同）。
5. **138 KB 的 README**（`README.md` 138,174 字节，24 个二级标题）。comfy-mcp 靠 `tests/test_packaging.py` 与 `tests/test_emit_partner_workflow.py:493` 把 README 当契约面来测，所以体量被合理化。AstroPhoto 的权威文档在 `docs/`，README 撑到这种体量会成为第二份说明书。
6. **`COMFY_MCP_DEBUG_LOG` 式的模块级可变状态**（`src/comfy_mcp/failure_log.py` 持有 `_FAILURE_LOG_PATH`、logger、线程锁）。AstroPhoto AGENTS.md 明确「Do not add global, module-level, class-level, singleton ... stores for tensors or other large memory」，虽然该条针对大内存，但模块级可变状态 + monkeypatch 测试的组合在有多会话/多数据根的产品里更难推理。
7. **多 spawn 路径并存**（同步 `Popen`、`_run_comfy_async`、`_run_comfy_streaming`、`_start_login` 四处）。`docs/agents/testing.md` 承认这是「deliberately」的、为「cancellation never reaches a `to_thread` worker」而加的，代价是 fixture 目录里五个 fake 和一条「本地 stub 仅在...才合法」的豁免规则。AstroPhoto 的外部软件适配器若只有少量调用点，不需要这种复杂度。

## 6) 未核实事项

- **任务的模块清单与实际不一致**：任务提到 `server、params、clitext、target、errors、failure_log、instructions、argv、cli`（9 个），实际 `src/comfy_mcp` 有 13 个 py 文件，多出 `output_viewer.py`、`tcc.py`、`textutil.py`、`__init__.py`。未核实任务清单是否取自旧版本或有意省略。
- **「`_run_comfy` 是唯一 spawn 通道」的实际程度**：`AGENTS.md` 的措辞是唯一通道，但 `rg -n "Popen|create_subprocess_exec" src/comfy_mcp/*.py` 显示 `server.py` 内有 4 个实际 spawn 点（`1551`、`2682`、`3068`、`4183`）。这些是否都经由 `_run_comfy_raw`/`_run_comfy_async`/`_run_comfy_streaming`/`_start_login` 包装、是否构成对规则的例外，本次未逐条读完四段上下文，未核实。
- **工具数口径**：AST 统计 `@mcp.tool()` 为 42，`tests/test_tool_annotations.py` 的 `_EXPECTED` 也是 42，但 `tests/test_payload_budget.py:24` 的注释写「40 tool docstrings」并允许 `tool_count >= 35`。是否只是注释陈旧，未核实。
- **`ARG` 规则与测试 fake 的冲突解决方式**：`pyproject.toml` 说 `ARG` 会报 306 处且「finds no defects」，故不启用；这 306 处是否全部位于 tests、src 是否另有豁免，未核实。
- **`.github/workflows/agents-md-integrity.yml` 与 `public-repo-hygiene.yml` 的实际检查内容**：checker 在 `Comfy-Org/github-workflows` 的固定 SHA 里，本仓库不可见，因此「AGENTS.md 结构完整性」到底检查什么（是否包含 thin-wrapper 规则的机械化校验）**无法确认**。这是判断「架构规则有没有被强制」的关键缺口，建议在能访问该共享仓库时补查。
- **`tests/` 1,740 个测试的通过状态**：本次为只读探查，未运行 pytest/ruff，因此所有「CI 会拦截」的结论都是**配置层面**的推断，不是实测结果。
- **`server.py` 中 42 个 tool 是否都只做透传**：抽样读了 `server_info`（`3564` 起）与 `_run_comfy`（`1619`），未见派生逻辑；其余 40 个未逐个核验，因此「没有衍生判定的例外」这一说法未核实。
