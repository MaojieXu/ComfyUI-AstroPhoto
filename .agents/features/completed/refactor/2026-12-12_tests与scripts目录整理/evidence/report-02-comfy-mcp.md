# Code Context

## Files Retrieved
1. `reference/comfy-mcp/pyproject.toml` (lines 104-126) — dev extras, pytest addopts, markers
2. `reference/comfy-mcp/tests/conftest.py` (lines 1-55, 58-278, 280-1039) — 唯一 conftest，autouse 隔离 + 全部 fake
3. `reference/comfy-mcp/tests/contract/test_cli_contract.py` (lines 1-156) — 真实 comfy-cli 契约测试（无 ComfyUI）
4. `reference/comfy-mcp/tests/e2e/test_smoke.py` (lines 1-110, 全 266 行) — 真实 ComfyUI 端到端
5. `reference/comfy-mcp/tests/e2e/workflow_smoke.json` (line 1-20) — 唯一的静态测试工作流数据
6. `reference/comfy-mcp/.github/workflows/ci.yml` (lines 30-125) — PR 主流水线
7. `reference/comfy-mcp/.github/workflows/cli-contract.yml` (lines 1-34) — 定时契约流水线
8. `reference/comfy-mcp/scripts/smoke.sh` (lines 1-17) — e2e 一键入口
9. `reference/comfy-mcp/docs/agents/testing.md` (lines 1-44) — fixture 目录与两条 spawn 路径说明
10. `reference/comfy-mcp/AGENTS.md` (lines 145-175) — “Tests”规范条目
11. `reference/comfy-mcp/CONTRIBUTING.md` (lines 43-74) — 贡献者测试入口
12. `reference/comfy-mcp/tests/test_hygiene.py` (lines 1-25) 、`tests/test_packaging.py` (lines 1-30) — 跨文件“不变量测试”样例

## Key Code

### 1) tests/ 结构

```
tests/
  conftest.py                 # 1039 行，唯一 conftest，全部共享 fixture + fake
  test_*.py                   # 47 个扁平单元测试文件，与工具组一一对应
  contract/test_cli_contract.py   # 156 行，真实 comfy-cli 二进制契约
  e2e/test_smoke.py               # 266 行，真实 ComfyUI 冒烟
  e2e/workflow_smoke.json         # EmptyImage -> SaveImage 无模型工作流
```

- 单元测试**扁平放在 tests/ 根**，每个 MCP 工具组一个文件，没有按领域再分子目录（`ls tests`; `AGENTS.md:163-165`）。
- `tests/contract/` 只有一个文件，职责是“被测的 argv/envelope 契约对真实二进制是否仍成立”；`tests/e2e/` 只有一个文件 + 一个 workflow JSON。
- 没有 `tests/fixtures/` 数据目录、没有 `tests/utils/` 辅助包：所有共享代码都进 `conftest.py`。

### 2) pytest 配置（`pyproject.toml:116-126`）

```toml
[tool.pytest.ini_options]
addopts = "-m 'not e2e and not cli_contract'"
markers = [
    "e2e: live end-to-end smoke test; needs a running local ComfyUI + comfy-cli (deselected by default; run with -m e2e)",
    "cli_contract: live contract check against an installed comfy-cli binary (no ComfyUI needed)",
]
```

- **默认排除**默认 micropytest 只跑单元层；`-m e2e` / `-m cli_contract` 在命令行覆盖 addopts（注释在 `pyproject.toml:118-121`）。
- **只有两个 marker**，没有 slow/integration/unit 之类；层级是靠 marker 而不是目录树来切。
- **无 `--import-mode`**：`addopts` 里没有，README 也用 `pip install -e '.[dev]'`（`AGENTS.md:151`、`ci.yml:112`），靠 editable install 让 `comfy_mcp` 可导入；`src/` 布局见 `pyproject.toml:106-108`。
- conftest 层级**只有一层**：`tests/conftest.py`，`tests/contract/`、`tests/e2e/` 都没有自己的 conftest；`e2e`/`contract` 的跳过门用模块级 autouse fixture 实现（`test_smoke.py:92-97`、`test_cli_contract.py:22-25`）。
- 无 `pytest-xdist`、无覆盖率插件；dev 依赖只有 `pytest>=8`、`ruff>=0.16,<0.18`（`pyproject.toml:104`）。

### 3) 共享 fixture / 测试数据 / 测试替身

`tests/conftest.py` 分两半：
- **12 个 autouse 隔离 fixture**（`conftest.py:58-278`）：`_skip_version_guard`（58）、`_skip_spend_gate_probe`（81）、`_skip_emit_workflow_capability_probe`（93）、`_skip_engine_auto_confirm_probe`（106）、`_skip_machine_snapshot_probe`（120）、`_skip_template_gallery_warm`（136）、`_clear_comfyui_target_env`（151）、`_isolate_comfy_desktop_discovery`（175）、`_clear_project_env`（199）、`_clear_columns_env`（215）、`_isolate_failure_log`（229）、`_clear_t2i_env`（252）。目的：把“进程级一次性探测”（版本守卫、spend gate、能力探测）和“环境变量”全部中和，测试之间零泄漏。
- **一对信封构造器 + 4 个 spawn 替身**：
  - `envelope(ok=, data=, error=, changed=)`（`conftest.py:290`）—— 唯一构造 `envelope/1` 的地方，“a schema bump has a single place to land”（docstring 291-303）。
  - `_canonical_run`（`conftest.py:426`）+ `CliReply`（413）—— 唯一 `subprocess.Popen` 替身，参数表镜像 `_run_comfy_raw` 的 kwargs。
  - `patched_run`（507）裸 `--json` 路径、`no_spawn`（567）断言“不该 spawn”、`patched_plain_run`（591）无信封的人类可读输出（`launch`/`stop`/`generate`）。
  - `patched_stream`（676）+ `stream_reader`（606）+ `_FakeProc`（628）—— `--json-stream` NDJSON 路径，管道用**真实的 `asyncio.StreamReader`**，因为 `_readline_unbounded` 的 buffer-limit 行为才是被测对象（conftest.py:38-42）。
  - `blocking_stream`（797）+ `_BlockingStreamProc`（724）—— 超时/挂死路径，`_BLOCKED_CHILD_EOF = 30.0`（721）。
  - `patched_async_run`（928）+ `_FakeAsyncRunProc`（855）—— 普通 JSON 的异步路径，支持 `stdout` 传 list 脚本化多次 spawn（供 `job("wait")` 轮询循环）。
- 模块 docstring（`conftest.py:1-43`）明确“本地 stub 只有在 fixture 真的建模不了时才允许”，并点名唯一豁免：`test_wrapper.py` 的 `_StderrBlockingProc`。
- **硬规则**：`AGENTS.md:167` “Mock comfy-cli via the shared fixtures in `tests/conftest.py`, never a hand-rolled stub.” 配套 fixture 目录在 `docs/agents/testing.md:1-44`。
- **测试数据**：只有 `tests/e2e/workflow_smoke.json`（EmptyImage→SaveImage，两节点、无 checkpoint）；其余全是代码内构造的 inline dict，无 golden 文件、无快照文件（`find tests -type f` 仅 4 项非 `.py`）。
- 反向依赖：mock 侧与真实侧共用 **同一个** 被测模块（`from comfy_mcp import server`），没有 fake server 进程、没有录制回放。

### 4) e2e 与单元测试的边界 / 运行方式

| 层 | 依赖 | 默认 | 触发 |
|---|---|---|---|
| 单元（47 文件） | 无（全 mock） | 跑 | `pytest -q` |
| contract | 真实 `comfy` 二进制，无 ComfyUI | 不跑 | `pytest tests/contract -m cli_contract` |
| e2e | 真实 ComfyUI + comfy-cli | 不跑 | `pytest tests/e2e -m e2e` / `./scripts/smoke.sh` |

- e2e 的**前置检查放在 fixture 里而不在 import 时**，因为“module import happens during collection even for deselected tests”（`test_smoke.py:87-91`）；`_skip_reason()`（76）分别检查 `shutil.which(server.COMFY_BIN)` 和 `GET /system_stats` 200（`test_smoke.py:64-73`）。
- 无前置时 **skip 而不是 fail**（`test_smoke.py:29-36`），所以 CI 上永远绿。
- e2e 断言的是**语义属性**而非固定清单：例如 `nodes(path)` 断言每步都写 `from_type`/`to_type`、相邻步首尾相接、存在 `KSampler -> VAEDecode`（`test_smoke.py:196-266`），显式声明“install-agnostic”，避免自定义节点导致假红。
- e2e docstring 说明为什么必须存在真跑：`generate_image` 与 `nodes(path)` 的 bug “No unit test could catch that — mocks happily accept an argv the real CLI rejects”（`test_smoke.py:10-28`）。
- contract 层同理，且专门有一条测试（`test_cloud_status_verb_exists_on_the_installed_comfy_cli`，`test_cli_contract.py:71-96`）用来纠正“文档/注释/测试都说上游没这个 verb，其实 86 天前就发了”的失败模式——即**文档里的版本声明必须有一条真命令去证伪**。

### 5) CI 步骤

`ci.yml`：
1. 触发：`pull_request`（**故意不加 paths 过滤**）+ `push:main` 带 `paths-ignore: '**/*.md'`（`ci.yml:1-30`，同样原因写在 18-27 行注释里：必需状态上下文不能缺席）。
2. matrix `['3.10','3.14']`（`ci.yml:40-43`，最老+最新）。
3. `Detect non-docs changes`：在 job **内部**判定，且所有分支 fail-open 到 `code=true`（`ci.yml:63-98`）；`--no-renames` 是刻意的（`ci.yml:71-76`）。
4. `pip install -e '.[dev]'`（`ci.yml:112`）→ `ruff check .`（117）→ `ruff format --check .`（121）→ `pytest -q`（125）。

`cli-contract.yml`：`schedule: cron '0 7 * * 1'`（周一）+ `workflow_dispatch`（`cli-contract.yml:11-14`）；装 `-e '.[dev]'` 与**最新发布**的 `comfy-cli`（31），再 `pytest tests/contract -m cli_contract -q`（34）。注释明确“**不作为 PR 门禁**：失败意味着 comfy-cli 漂移，任何 PR 都修不了”（`cli-contract.yml:1-6`）。

其余 workflow（`public-repo-hygiene.yml`、`agents-md-integrity.yml`、`secret-scanning.yml`、`groom.yml`、`cla.yml`）不跑 pytest，是仓库卫生/合规门；`publish.yml` 只管打包发布。

### 6) 测试辅助脚本

- 唯一脚本：`scripts/smoke.sh`（17 行），`cd "$(dirname "$0")/.."` 后 `exec python -m pytest tests/e2e -m e2e "$@"`（`smoke.sh:15-17`）。
- 调用方：`CONTRIBUTING.md:57-60`（“opt-in end-to-end smoke test (`./scripts/smoke.sh`)”）、`README.md:1247`、`tests/e2e/test_smoke.py:35`（docstring 里作为等价命令）。
- `scripts/` 下没有别的测试 runner、没有生成 fixture 的脚本。

### 7) 测试文档位置

- `docs/agents/testing.md`（44 行）：fixture 目录 + 两条 spawn 路径的差异（同步 `Popen` vs `asyncio.create_subprocess_exec`）、`_STDERR_MAX_CHARS` 截断、`stdout_cap=`、为什么需要 `_run_comfy_async`（取消语义）。
- `AGENTS.md:159-171` “Tests” 段：硬规则 + 指向 `docs/agents/testing.md`。
- `CONTRIBUTING.md:52-68`：三条本地命令 + “每个工具组的测试在同一 PR 内” + e2e 说明。
- 无独立的 `tests/README.md`。

## Architecture

分层模型是 **“默认只跑 mock 层，真跑层靠 marker 显式点开”**：

```
pytest -q
  └─ addopts -m 'not e2e and not cli_contract'   (pyproject.toml:122)
       ├─ tests/test_*.py  ×47  ── conftest.py autouse 隔离(12) + envelope/fake spawn(6)
       ├─ tests/contract/*  ← 需真 comfy 二进制，scheduled CI
       └─ tests/e2e/*       ← 需真 ComfyUI + 二进制，手工/smoke.sh

CI(PR)  ── ruff check + ruff format --check + pytest (单元层)
CI(周一) ── pytest tests/contract -m cli_contract (对最新 comfy-cli)
```

共享边界在 `conftest.py`：被测模块与 mock 同一进程内并存，mock 的签名**镜像真实 spawn 的 kwargs**，因此 spawn 参数变化只需改一处（`conftest.py:426-440` docstring）。真跑层不复用任何 mock 代码，只复用 `server` 公开函数与 `server.COMFY_BIN` 常量、`_MIN_*_COMFY_CLI_STR` 版本下限常量（`test_cli_contract.py:96,110,138`），使“文档里的版本声明”有可执行证据。

## Start Here

`reference/comfy-mcp/tests/conftest.py:1-60`（模块 docstring + 第一个 autouse fixture）。它同时解释了 addopts 默认排除的**原因**（版本守卫会吃掉 stub）、两条 spawn 路径的分工、以及哪些 fixture 必须复用；随后跳 `pyproject.toml:116-126` 看唯一配置，再看 `docs/agents/testing.md` 的 fixture 目录。

---

## 对 AstroPhoto 的可借鉴点（5 行内）

1. **按 marker 而不是目录切层**：一条 `addopts = "-m 'not e2e and not cli_contract'"` 就保证默认测试不触网、不依赖宿主，同时保留 `-m e2e` 直跑；比在 `tests/integration -m "not host"` 之外再维护目录约定更省。
2. **“文档里的版本/能力声明必须有真命令去证伪”**：`test_cli_contract.py` 用 `--help` 退出码与 flag 存在性去校验 `_MIN_*` 常量，纠正了三处文件同声称错的事实——AstroPhoto 对宿主版本、ComfyUI API 能力的断言可直接抄这条。
3. **真跑层的前置检查放 fixture，不放 import**：`test_smoke.py:87-91` 的理由（collection 也会 import 被 deselect 的模块）对 AstroPhoto 的“真实宿主”测试同样成立。
4. **e2e 断言语义不变量而非固定清单**（每个 path 步首尾相接、canonical route 存在），自定义节点/设备差异不会假红；AstroPhoto 的真实素材/设备级测试应照此写属性断言。
5. **共享 fixture 单点化 + 唯一信封构造器**：`envelope()` 与 `_canonical_run` 让“契约变更只改一处”成立；对应到 AstroPhoto 即所有 MCP/HTTP 响应构造与外部软件 spawn 替身都收敛到一个 conftest，禁止散落手写 stub。

---

```acceptance-report
{
  "criteriaSatisfied": [
    {
      "id": "criterion-1",
      "status": "satisfied",
      "evidence": "7 个问题均给出 文件:行 证据，输出写入指定 task-2.md；未修改任何仓库文件（仅读取 + 探测 ls/find/grep）。"
    }
  ],
  "changedFiles": [],
  "testsAddedOrUpdated": [],
  "commandsRun": [
    {
      "command": "find/ls/grep over reference/comfy-mcp (read-only)",
      "result": "passed",
      "summary": "枚举 tests/、conftest fixture 行号、CI workflow 行号、pyproject pytest 配置"
    }
  ],
  "validationOutput": [
    "tests/ 共 47 个扁平 test_*.py + conftest.py(1039 行) + contract/1 文件 + e2e/1 文件+1 JSON",
    "pyproject.toml:122 addopts='-m \\'not e2e and not cli_contract\\''，markers 仅 e2e/cli_contract，无 --import-mode",
    "ci.yml:117/121/125 = ruff check / ruff format --check / pytest -q，matrix 3.10+3.14",
    "cli-contract.yml:13 cron '0 7 * * 1'，34 pytest tests/contract -m cli_contract -q"
  ],
  "residualRisks": [
    "未执行 pytest 本身（只读探查任务，且参考仓库为独立 Python 环境），结论来自配置与源码静态阅读。",
    "未检查 tests/*.py 中是否存在绕过 shared fixture 的手写 stub 的例外情况（仅核对了 AGENTS.md 声明的唯一豁免 test_wrapper.py::_StderrBlockingProc）。",
    "AstroPhoto 的 tests/integration -m 'not host' 现状未在本任务中核实，借鉴建议未做映射级验证。"
  ],
  "noStagedFiles": true,
  "diffSummary": "无代码变更；仅新增任务输出文档 task-2.md。",
  "reviewFindings": [
    "no blockers"
  ],
  "manualNotes": "参考仓库的关键特征：层级靠 pytest marker 而非目录；共享 fixture 全量集中在单一 1039 行 conftest.py；真跑层（contract/e2e）不复用 mock，只用模块级 autouse fixture 做前置 skip；测试数据仅一个 workflow JSON。"
}
```
