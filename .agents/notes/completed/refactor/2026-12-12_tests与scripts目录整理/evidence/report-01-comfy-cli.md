# Code Context — comfy-cli 测试组织（只读探查）

根目录：`C:/Users/.../ComfyUI_AstroPhoto/reference/comfy-cli`

## 1. tests/ 目录结构

镜像被测包 `comfy_cli/`（70 个顶层模块，`comfy_cli/*.py`）的扁平结构：包内一个模块 → `tests/comfy_cli/test_<module>.py`；子包 → 同名子目录。

```
tests/
├── __init__.py                 # 使 tests 成为包（影响导入语义，见第 2 节）
├── conftest.py            (76 行, 4 个 autouse fixture)   全局环境卫生
├── test_file_utils_network.py  # 64KB，唯一的顶层顶层测试文件（tests/ 根）
├── data/                  (2 文件)  JSON 语料：一致性回放用
│   ├── edit_findings_conformance.json
│   └── selector_conformance.json
├── e2e/                   (3 test_*.py + verify_tracking_live.py + workflow.json)
│   tests/e2e/test_e2e.py, test_e2e_exec_helper.py, test_e2e_uv_compile.py
├── scripts/               (3 test_*.py)  对仓库 scripts/*.py 校验器的单元测试
├── uv/                    (2 test_*.py + mock_comfy/ + mock_requirements/) 依赖解析/编译
└── comfy_cli/             (120 test_*.py) 主体：与 comfy_cli/ 一一对应
    ├── conftest.py        (273 行, 10 autouse + 2 opt-in fixture)
    ├── fixtures/          (16 个数据文件 + crdt_insert/ gallery/ knowledge/ promoted_widget_labels/)
    ├── agent/ (1), auth/ (4), cloud/ (5), cql/ (25), jobs/ (1),
    ├── output/ (18), registry/ (2), skills/ (1 + skills/fixtures/)
    └── command/ (142)  ← 最大子目录，对应 comfy_cli/command/ 的扁平模块集
        ├── generate/ (19 + generate/fixtures/partner_nodes_object_info.json + conftest.py)
        ├── github/ (1), models/ (6), nodes/ (10)
```

规模：389 个 `.py`，5548 个 `def test_` 函数；`tests/comfy_cli/command` 4.8MB。

证据：
- 目录与文件数：`find tests -type d` / `find <dir> -maxdepth 1 -name "test_*.py" | wc -l`
- 测试函数量：`grep -rhoE "^def test_" tests --include=test_*.py | wc -l` → 5548
- `tests/__init__.py` 与 8 个子包 `__init__.py`：`find tests -name "__init__.py"` → `tests/__init__.py`、`tests/comfy_cli/{agent,auth,cloud,cql,jobs,output,skills}/__init__.py`、`tests/comfy_cli/command/generate/__init__.py`

## 2. pytest 与测试配置

**关键结论：仓库里没有任何 pytest 配置文件，也没有 `[tool.pytest.ini_options]`。**
- `grep -rn "tool.pytest\|pytest.ini\|\[pytest\]" --include=*.toml --include=*.cfg --include=*.ini .` → 无结果（`pyproject.toml` 只有 `[tool.setuptools.*]` 85/89、`[tool.ruff]` 99、`[tool.ruff.lint.mccabe]` 118、`[tool.ruff.lint.per-file-ignores]` 126）。
- 因此全部走 pytest 默认值：**import mode = `prepend`**，`testpaths` 未设（测试靠命令行参数定位），无 `addopts`，**无自定义 marker，也没有 `markers = [...]` 注册表**。
- 实际使用的 mark 只有 3 类，全部是内置：`parametrize` (1173 次)、`skipif` (80 次)、`usefixtures` (4 次)。`pytest.mark.[a-z_]+` 全量统计里没有任何自定义 marker。
- 无 `-m` 表达式过滤：`grep -rn 'pytest .*-m "' tests .github pyproject.toml` → 无结果。
- 测试依赖声明在 pyproject dev extra：`pyproject.toml:78`
  ```
  optional-dependencies.dev = [ "jsonschema", "pre-commit", "pytest", "pytest-cov", "ruff==0.15.15", "typer>=0.24,<0.29" ]
  ```
- 覆盖率配置独立文件 `.coveragerc`（`source = comfy_cli`、`omit = tests/*`、`exclude_lines` 清单、html/xml 输出），以及 `codecov.yml`（project target 70%、threshold 1%、`patch: false`）——即用**显式下限**代替 codecov 默认的 `auto` 硬棘轮。
- 无 asyncio 插件、无 `pytest_configure`/`pytest_collection_modifyitems`/`pytest_plugins` 钩子（`grep -rn "pytest_configure\|pytest_collection\|pytest_plugins\|pytest_addoption" tests` 只命中 `tests/conftest.py:54` 的一句 docstring 说明“为什么不用 pytest_configure”）。

## 3. 共享 fixture 与测试数据的组织

三层 conftest，全部 autouse 为主，**职责按“作用域”而非按“功能模块”切分**：

**(a) `tests/conftest.py` (76 行) — 进程环境消毒**
| 行 | fixture | 作用 |
|---|---|---|
| 6-17 | `_neutralize_forced_color` | 清 `FORCE_COLOR`/`NO_COLOR`/`CLICOLOR*`，让 rich 回落到真实 tty 检测，否则 pretty-mode 断言非确定失败 |
| 20-34 | `_no_cloud_model_asset_lookup` | 断网：`model_assets.set_lookup(None)`，测试自己装 lookup |
| 37-64 | `_neutralize_agent_attribution` | 清 `COMFY_USER_AGENT`/`AI_AGENT`/`CLAUDECODE`；docstring 明确写出**局限**：function 作用域，管不到 import/collection 期读取的值 |
| 66-75 | `_isolate_download_claims` | 经 env `COMFY_DOWNLOAD_CLAIMS_DIR` 指向 tmp_path（走 env 而非 monkeypatch 函数，让子进程看到同一目录） |

**(b) `tests/comfy_cli/conftest.py` (273 行) — 进程内单例与磁盘状态隔离（10 autouse + 2 opt-in）**
| 行 | fixture | 作用 |
|---|---|---|
| 6-17 | `_preserve_cwd` | 恢复 `os.chdir()` 副作用 |
| 20-35 | `_reset_renderer_singleton` | 前后都 `reset_renderer_for_testing()` |
| 38-55 | `_isolate_ambient_api_keys` | 清 `COMFY_CLOUD_API_KEY` 等 6 个 + `_flag_value` |
| 58-65 | `_assume_comfyui_installed` | 打桩 `local_hints._install_hint` |
| 68-104 | `_isolate_config_path` | 改写 `constants.DEFAULT_CONFIG` 全部 OS 键 + `COMFY_SECRETS_PATH` + `reset_singleton_for_testing(ConfigManager)`；注释记录真实故障（`where_default` 莫名消失） |
| 107-122 | `_isolate_object_info_cache_dir` | `XDG_CACHE_HOME` → tmp |
| 125-140 | `_isolate_jobs_state_dir` | `jobs_state.state_dir` → tmp |
| 143-168 | `_pin_usage_source_to_human` | 把 `usage_source` 钉到 "comfy-cli"，只 patch **导入它的模块**而不是 `caller.detect_caller`（避免连带改写 tracking/renderer） |
| 171-190 | `pretty_no_stdout` (opt-in) | teardown 断言 pretty 模式 stdout 为空 |
| 196-210 | `_isolate_comfy_desktop` | Desktop 检测指向空目录 |
| 213-273 | `comfy_desktop` (opt-in) | 构造一份“从 Desktop 1 迁到 Desktop 2”的真实磁盘布局，返回命名部件 dict |

**(c) `tests/comfy_cli/command/generate/conftest.py` (26 行)** — 唯一的子包级 conftest：`_auto_confirm_spend`（autouse）预授权付费门；注释写明同包 `test_spend_gate.py` **按名覆盖该 fixture** 来恢复门禁。这是本项目“子包级 conftest 只放该子包专属策略”的唯一实例。

**测试数据：按“谁用谁放”，没有集中 data 根**
- 包内共享 JSON 语料：`tests/comfy_cli/fixtures/`（16 个文件，如 `sd15_object_info.json`、`subgraph_object_info.json`、`dynamic_combo_object_info.json`、`object_info_legacy_proxy.json`、`cli_command_inventory.txt`）——comfy-cli 的核心模式是**用真实 object_info 快照驱动解析/转换逻辑**。
- 子目录语料：`fixtures/gallery/`(11)、`fixtures/knowledge/`(2)、`fixtures/promoted_widget_labels/`(2)、`fixtures/crdt_insert/`(3)。
- 就近语料：`tests/comfy_cli/command/generate/fixtures/partner_nodes_object_info.json`、`tests/comfy_cli/skills/fixtures/custom_node_context_budget.json`。
- 跨层语料：`tests/data/`（只 2 个 JSON，README 式的“一致性回放”语料）：`tests/comfy_cli/test_selector_conformance.py:17` 与 `tests/comfy_cli/test_edit_findings_contract.py:36` 读它。
- 定位方式两种并存：`Path(__file__).parent / "fixtures" / ...`（`tests/comfy_cli/command/generate/test_emit.py:21`）与 `Path(__file__).resolve().parents[1] / "fixtures"`（`tests/comfy_cli/command/test_validate_command.py:26`）。少数地方用**仓库相对字符串**：`tests/comfy_cli/command/test_nodes_where_invalid.py:28` → `FIXTURE = "tests/comfy_cli/fixtures/nodes_path_object_info.json"`（依赖测试从仓库根运行）。
- 假工程树（非 JSON）：`tests/uv/mock_comfy/`（`pyproject.toml`/`setup.py`/`setup.cfg` + `custom_nodes/{x,y,z}`）、`tests/uv/mock_requirements/*.txt`。由 `tests/uv/test_uv.py:12-14` 用 `Path(__file__).parent` 引用为模板。

## 4. CI 分步运行测试

7 个含测试的 workflow，**按“验证目的”拆 job，而不是一个 giant matrix**：

| workflow | 关键行 | 命令 / 目的 |
|---|---|---|
| `.github/workflows/pytest.yml` | 27,32,37 | Python **3.10**（=pyproject 最低版）；`uv sync --extra dev --locked`；`uv run --locked --extra dev pytest --cov=comfy_cli --cov-report=xml .`（**全仓**，不是 `tests/`）；上传 Codecov |
| `pytest.yml` 第二 job `newest-typer` | 75,89 | Python 3.13，`uv pip install -e '.[dev]'` + `--upgrade typer click`（故意越过 pyproject 的 `typer<0.29` 上限），`pytest .`；注释声明“early signal，非 required check” |
| `build-and-test.yml` | 36-38,57,63,69,74,76,80,82 | matrix `os: [ubuntu, windows, macos]` × python 3.10；分 5 步跑**选定文件**：`test_cuda_detect_real.py` → `test_jobs_pid_alive.py` → `test_assets_library.py test_model_upload_resume.py` → e2e（`TEST_E2E=true`）→ `tests/uv/test_torch_backend_compile.py -xvs`（`TEST_TORCH_BACKEND=true`） |
| `run-on-gpu.yml` | 全部 | 自托管 GPU 池，PR 需 `gpu-ci` label 触发（`labeled` 事件 + head SHA checkout）；真硬件 CUDA 检测 + e2e，**e2e 失败后自动无 GPU 重试一次** |
| `adr-validation.yml` | 29,31 | `python scripts/check_adrs.py` 然后 `pytest tests/scripts/test_check_adrs.py`（校验器本身先被单测） |
| `litegraph-parity.yml` | — | 先跑离线 `pytest tests/comfy_cli/test_litegraph_parity.py -q`，再跑联网脚本；`continue-on-error` + 退出码 0/1/2 分派到 `$GITHUB_STEP_SUMMARY`（区分“drift”与“读不到上游”） |
| `test-windows.yml` / `test-mac.yml` | 全部 | 不跑 pytest，纯 `comfy install` + `comfy launch --quick-test-for-ci` 冒烟 |
| `ruff_check.yml` | 30-33 | `ruff check` + `ruff format --diff`（不是 `--check`） |

`--locked` 在多数 job 里用于“锁文件漂移即失败”。`PYTHONPATH: ${{ github.workspace }}` 在多个 e2e job 显式设置。

## 5. 测试辅助脚本

派生依赖方向很清楚：**校验器在 `scripts/`，测试在 `tests/scripts/`，CI 先跑脚本再跑脚本的测试。**

- `scripts/check_adrs.py` — 由 `tests/scripts/test_check_adrs.py:10-20` 用 `importlib.util.spec_from_file_location` + `sys.modules[...]` 动态加载（因为 `scripts/` 不是包）；被 `.pre-commit-config.yaml` 的 local hook 与 `adr-validation.yml:29` 调用。
- `scripts/check_changelog_placement.py` — `tests/scripts/test_check_changelog_placement.py:7-18` 同样手法加载。
- `scripts/check_litegraph_parity.py` — `tests/comfy_cli/test_litegraph_parity.py:21-22` 加载；CI 里脚本与测试都跑。
- `scripts/check_cla_allowlist.py` — `tests/scripts/test_cla_allowlist.py`。
- 测试内部辅助：`tests/e2e/verify_tracking_live.py`（可执行，仅自身 docstring 第 24 行说明用法，无人自动调用）；`tests/e2e/test_e2e_exec_helper.py:1-10` 用 importlib 加载**另一个测试模块** `test_e2e_uv_compile.py` 来单测其 `exec` 辅助函数（无需 `TEST_E2E`）。
- 无 `tests/utils.py` / `helpers/` 之类的共享辅助包；跨测试复用一律靠 conftest fixture 或直读 `fixtures/`。

## 6. 测试文档

- `CONTRIBUTING.md:19-35` — “Before you open a pull request”：三条命令 `ruff check .` / `ruff format --check .` / `pytest`，并标注各自对应哪个 workflow（`pytest.yml`、`ruff_check.yml`），以及 `comfy_cli/**`/`tests/e2e/**` 变更额外触发 `build-and-test.yml`；`:35` “Coverage is reported to Codecov, so new code should come with tests.”
- `CONTRIBUTING.md:125-135` — “Running the unit tests”：`uv run --extra dev pytest --cov=comfy_cli --cov-report=xml .`
- `CONTRIBUTING.md:137-156` — “Running E2E tests”：`TEST_E2E=true pytest tests/e2e/`，pre-release 用 `TEST_E2E_COMFY_URL=...@branch`，指引到 `docs/TESTING-e2e.md`。
- `docs/TESTING-e2e.md` (145 行) — 唯一专门的测试文档：环境变量表（`TEST_E2E`、`TEST_E2E_COMFY_URL`、`TEST_E2E_COMFY_INSTALL_FLAGS`、`TEST_E2E_COMFY_LAUNCH_FLAGS_EXTRA`）、每个测试文件覆盖表、`#### Fixtures and isolation`（模块级 `workspace` fixture 共享一次安装；`_clean_test_packs` autouse；临时 workspace **不自动清理**）。
- `AGENTS.md:14-39`（Setup + “Verify your changes”，同三条命令）、`:63-66`（e2e 默认关闭）、`:80-101`（ADR 验证由 `scripts/check_adrs.py` + pytest + pre-commit + Actions 承担；“validator tests 是本仓库对共享 conformance 用例的原生回放”）。
- 没有 `docs/` 下的单元测试指南；`.agents/checks/*.md` 是评审规则（含 `.agents/checks/partial-change-completeness.md`），不含测试组织说明。

---

## 5 行内总结

1. 适用条件：单包 CLI + 大量**真实协议/JSON/文件系统**交互，测试靠环境隔离而非 mock 框架，所以选择“纯默认 pytest + 三层 conftest 全 autouse”。
2. 可迁移的核心经验：**绝对路径 `Path(__file__)` 定位语料 + 就近 `fixtures/`**，不建集中 data 根；每个 fixture 的 docstring 写明“不这么做会出现的真实故障”，这是这套 conftest 唯一能维护的原因。
3. 可迁移：**零 pytest 配置**——不注册 marker、不设 addopts、不改 import mode；`tests/` 保留 `__init__.py` 使模块路径唯一，代价是要守住“测试文件名不重名”。
4. 对 ComfyUI 自定义节点仓库需调整：节点仓库更适合按 `tests/nodes/`、`tests/backend/`、`tests/integration/` 分层（comfy-cli 的“镜像包结构”只在被镜像包本身扁平、模块数 70+ 时才划算）；e2e 应由 `TEST_E2E` 式 env gate 默认关闭，而不是靠 CI 分 job。
5. 该抄的最小骨架：根 `conftest.py` 只做环境消毒（颜色/agent-env/网络开关），业务级 `conftest.py` 只做单例重置与 tmp dir 重定向，`scripts/*.py` 校验器必须配 `tests/scripts/test_*.py` 并由 CI 先脚本后测试。
