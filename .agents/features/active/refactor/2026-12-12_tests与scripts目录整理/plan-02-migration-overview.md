# 测试组织迁移总览

本文件是 [plan-01](plan-01-tests-scripts-organization.md) 的执行编排：把已确认的 D1–D7 决策落成 5 个可按序提交的阶段。逐文件清单见 plan-01 第 5 节，本文件只说明**顺序、判据、验证与回滚点**。

已确认决策：D1 放 `src/` 内；D2 根 `tests/` 命名不改；D3 `test_siril_api.py` 进 siril tests；D4 `test_siril*` 整体移动；D5 共享 fixture 抽到 `tests/support/`；D6 删 `check_node.py`、移 `test_performance_report.py` 与 `pi_shell_probe/`；D7 允许包内测试文档。

## 1. 终态一眼图

```
现在                                          迁移后
tests/                                        tests/                     ← 只放项目级与跨 software（命名不变）
├── conftest.py          extension fixture    ├── conftest.py            ← 一行 import，实现已搬走
├── library_http_report.py                    ├── support/host_doubles.py ← 新增：fixture 实现
├── nodes/  8  ┐                              ├── library_http_report.py
├── backend/ 99 ├─ 混装 siril 用例            ├── nodes/     4            ← 只剩项目节点
├── integration/ 24                           ├── backend/   42           ← siril 用例已迁出
├── packaging/ 8                              ├── integration/ 23        ← 除 test_siril_api.py
├── mcp/ 31                                   ├── packaging/ 8
└── host/ 1（无归属）                          ├── mcp/ 31
                                              ├── host/ 1（补文档）
                                              ├── assets/   4            ← 新增：测试数据工具
                                              └── tools/    1            ← 新增：测试执行工具

（无）                                          src/astrophoto_software/siril/tests/   ← 新增
                                                ├── __init__.py           ← 必须有，否则与根 tests 撞名
                                                ├── conftest.py           ← import tests.support
                                                ├── README.md             ← Siril 测试文档
                                                ├── fixtures/siril_schema.json
                                                ├── units/       ~57      ← 原 tests/backend/test_siril*.py
                                                ├── integration/ 1        ← 原 test_siril_api.py
                                                └── nodes/       3        ← test_background / test_rgb_composition / test_registration 的 siril 段

scripts/ 11 脚本                                scripts/ 5 脚本            ← 只留常用工程脚本
└── pi_shell_probe/                           .agents/evidence/pi-mcp-probe/

src/frontend/tests/ 63 文件                     不变，只新增 tests/README.md
```

## 2. 五个阶段

| 阶段 | 目的 | 可独立提交 | 判据 |
| --- | --- | --- | --- |
| **S1 解耦** | 让共享 fixture 能被两棵树使用；先建目标目录骨架 | 是 | 全量 pytest 数字与迁移前**完全一致** |
| **S2 迁 software tests** | `test_siril*` 与 Siril 节点契约进入 `src/` 内 | 是 | 收集清单 diff 只允许路径前缀变化 |
| **S3 迁测试脚本与数据** | `scripts/` 只留工程脚本 | 是 | 5 处 `from scripts.X` 全部改完，脚本仍可执行 |
| **S4 文档收口** | 测试文档分层：项目级 / software / 前端 | 是 | 文档导航测试通过，命令块唯一 |
| **S5 端到端收口** | 确认无遗漏、无重复、范围未变 | 是 | 六项验证全绿并留证 |

### S1 解耦（先做，因为后面的移动都依赖它）

**动什么**
1. 新建 `tests/support/`：把 `tests/conftest.py:27-132` 的 `extension` fixture 实现搬入 `tests/support/host_doubles.py`，`tests/conftest.py` 改为 `from tests.support.host_doubles import extension  # noqa: F401`，`source_path` 留在根。
2. 新建 `src/astrophoto_software/siril/tests/` 骨架：`__init__.py`（空）、`conftest.py`（`from tests.support.host_doubles import extension`）、`README.md`（先写"迁移中"占位，S4 补全）、`fixtures/`、`units/`、`integration/`、`nodes/` 空目录（git 需要 `.gitkeep` 或等 S2 一起提交）。
3. 不动任何测试文件位置。

**为什么先做**：S2 一移动，Siril 节点测试立刻需要 `extension`；先解耦则 S2 只是纯移动，失败可整批回退。

**验证**
```sh
uv run pytest -q                      # 期望 1581 passed / 59 skipped，与迁移前一致
uv run pytest tests/nodes -q          # 期望 39 passed（fixture 仍可用）
uv run ruff check src tests scripts __init__.py
```

**风险与检查**
- 探针已实测：`src/**/tests/conftest.py` 里 `from tests.support...` 能注册 fixture；`--confcutdir=tests` 不会阻止同目录 conftest 加载。
- 探针已实测：`src/**/tests/` 缺 `__init__.py` 会 `ImportPathMismatchError: ('tests.conftest', ...)`，错误指向根 tests，极易误判。**S1 就把 `__init__.py` 建好。**

### S2 迁 software tests

**动什么**（D4：整体移动，不拆 `test_siril.py`）
1. `tests/backend/test_siril*.py`（57 个）→ `src/astrophoto_software/siril/tests/units/`。含 `test_siril.py`（1 966 行）整体移走；其中 3 处项目层断言随文件一起搬（D4 已确认接受）。
2. `tests/integration/test_siril_api.py` → `.../tests/integration/`（D3）。
3. `tests/nodes/test_background.py`、`test_rgb_composition.py` → `.../tests/nodes/`（整体移）。
4. `tests/nodes/test_registration.py`：**不整体移**。它主体是项目节点注册、双语词条、文档覆盖，只有 `:147-176` 是 Siril 段。把该段拆出成 `.../tests/nodes/test_siril_registration.py`，原文件保留项目部分。这是唯一需要人工判断边界的文件。
5. `tests/nodes/siril_schema.json` → `.../tests/fixtures/siril_schema.json`，同步 5 处读取点：`tests/nodes/test_background.py:32`、`test_registration.py:173`、`test_rgb_composition.py:23`（改为 fixture 或 `__file__` 相对路径）、`src/frontend/tests/host/siril-host.mjs:11`、`siril-presentation.mjs:8`。
6. `pyproject.toml`：`testpaths` 增加 `src/astrophoto_software/siril/tests`。
7. `.comfyignore`：增加 `src/astrophoto_software/*/tests/`。
8. `tests/packaging/test_contents.py:29,35`：泄漏样本与 `"tests/"` 前缀断言补 software tests 路径。

**为什么这一步单独提交**：它是唯一"大量文件换位置 + 快照跨树读取"的阶段，混入脚本或文档改动会让收集清单 diff 无法解释。

**验证**
```sh
uv run pytest --collect-only -q | sort > .artifact/collect-s2.txt
diff .artifact/collect-s1.txt .artifact/collect-s2.txt   # 只允许路径前缀变化
uv run pytest --collect-only -q | sort | uniq -d          # 必须为空
uv run pytest -q                                          # 1581 / 59
uv run pytest src/astrophoto_software/siril/tests -q      # 只跑 software 层
uv run python scripts/release.py registry                  # 归档不含 .../tests/
uv run python -m zipfile -l dist/registry.zip | grep -c "/tests/"   # 期望 0
```

**必查的三处静默失败**
- 快照：前端 `.mjs` 的 `new URL('../../../../tests/nodes/siril_schema.json')` 改错 → 只在 `pnpm -C src/frontend test:siril-host` 时报 ENOENT，pytest 全绿也发现不了。
- 发行：`.comfyignore` 漏排 → `release.py check_registry` 的 `suffix != ".py"` 会因 `README.md` 报 `Unexpected Registry content`。
- 收集：`testpaths` 漏加 → software tests 不被 `uv run pytest` 收集，但单独跑又通过，最隐蔽。

### S3 迁测试脚本与数据

**动什么**
1. `scripts/generate_library_test_assets.py`、`verify_library_test_assets.py`、`import_library_test_assets.py`、`seed_equipment_fixture.py` → `tests/assets/`。后两者必须成对（`import_library_test_assets.py:22` 裸导入 `seed_equipment_fixture`）。
2. `scripts/test_performance_report.py` → `tests/tools/performance_report.py`，去掉 `test_` 前缀（当前只是靠 `testpaths` 限定才没被 pytest 收集）。
3. 删除 `scripts/check_node.py`（零调用方，功能被 pytest 选择器覆盖）。
4. `scripts/pi_shell_probe/` → `.agents/evidence/pi-mcp-probe/`。

**为什么在 S2 之后**：`check_node.py` 里硬编码 12 条 `tests/...` 路径，其中多条指向 S2 已移动的 Siril 测试。先挪测试再删它，避免中途修一份要删的文件。

**验证**
```sh
uv run pytest -q                                    # 1581 / 59，数字不变
uv run pytest tests/packaging -q                    # 35 passed（含改后的 import）
uv run python tests/assets/generate_library_test_assets.py .artifact/test-assets
uv run python tests/assets/verify_library_test_assets.py .artifact/test-assets
uv run ruff check src tests scripts __init__.py
```

**必查**：5 处 `from scripts.X` → `from tests.assets.X`（`tests/packaging/test_api_inventory.py:12,116,141`、`test_contents.py:12`、`test_versions.py:5`、`tests/nodes/test_registration.py:150`、`tests/integration/test_photography_library.py:1478`），以及 `docs/development.md:162-164` 的三条命令。

### S4 文档收口

**动什么**
1. 新增 `src/astrophoto_software/siril/tests/README.md`：如何跑、`ASTROPHOTO_SIRIL_TEST_CLI` 等环境变量、与项目级测试的边界、未覆盖项。
2. 新增 `src/frontend/tests/README.md`：Vitest browser mode 与 8 个 `.mjs` 真宿主脚本的命令、前置、环境变量；说明与根 `tests/host/` 只是撞名。
3. `docs/development.md`：分层章节只留"分层表 + 门控开关 + fixture 位置"；`:98-103` 与 `:216-227` 两份命令合并为一处；补 fixture 清单（`tests/support/`、`tests/mcp/conftest.py`、`src/frontend/tests/setup.ts`、`host/fixtures.ts`）与环境变量表（`COMFYUI_TEST_URL`、`ASTROPHOTO_SIRIL_TEST_CLI`、`ASTROPHOTO_TEST_SECOND_VOLUME`、`ASTROPHOTO_BASELINE_WORKFLOW`、`ASTROPHOTO_MIGRATION_EVIDENCE`）。
4. `AGENTS.md:96-105` 改为指向 `docs/development.md#测试分层与验证责任`，消除与它范围不一致（缺 `test`/`check:*`）。
5. `docs/README.md:9-17` 第三列去掉测试文件名，改为链接模块页。
6. `docs/modules/siril.md:114` 删除（与 `:174` 重复）；测试行改为指向包内 README。
7. `docs/modules/{assets,equipment,storage,workflow}.md` 的"自动化覆盖见下方测试入口"套话收敛为一句规则，写在 `docs/development.md`。
8. `docs/modules/frontend.md:73-80` 只留入口索引，细节链到包内 README。

**验证**
```sh
uv run pytest tests/packaging/test_document_navigation.py -q   # 4 passed
uv run pytest tests/packaging -q                               # 35 passed
```

### S5 端到端收口

六项验证，全部留证到 Feature 记录：

```sh
uv run pytest --collect-only -q | sort > .artifact/collect-final.txt
diff .artifact/collect-before.txt .artifact/collect-final.txt    # 只允许前缀变化
uv run pytest -q                                                 # 1581 / 59
uv run pytest --collect-only -q | sort | uniq -d                  # 空
uv run pytest tests/integration -m "not host" -q                  # 327 / 1
uv run pytest src/astrophoto_software/siril/tests -q
uv run ruff check src tests scripts __init__.py
uv run python scripts/release.py check && uv run python scripts/release.py registry
pnpm -C src/frontend typecheck && pnpm -C src/frontend lint
pnpm -C src/frontend exec vitest run                              # 51 文件 424 测试
```

## 3. 不动的部分（避免误伤）

- 根 `tests/` 的 `nodes/backend/integration/mcp/packaging` 命名（D2）。
- `tests/mcp/` 的结构与 `tests/mcp/conftest.py`。
- `tests/library_http_report.py` 与 `-p tests.library_http_report` 的模块名形态。
- `src/frontend/tests/` 的 63 个文件位置与 `vitest.config.mts`。
- `pyproject.toml` 的 `addopts`（`--import-mode=importlib --confcutdir=tests -p mcp`）与 `pythonpath = ["src", "."]`。
- `tests/packaging/` 的门禁职责。

## 4. 已知风险与回滚

| 风险 | 症状 | 回滚单位 |
| --- | --- | --- |
| `src/**/tests/__init__.py` 缺失 | collection 阶段 `ImportPathMismatchError: ('tests.conftest', ...)` | S1 内 |
| `testpaths` 漏加 | `uv run pytest` 不收集 software tests，单独跑却通过 | S2 内改配置即可，无需回退文件 |
| 快照相对路径改错 | `pnpm test:siril-host` ENOENT，pytest 全绿 | S2 内 |
| `.comfyignore` 漏排 | `release.py registry` 报 `Unexpected Registry content` | S2 内 |
| `from scripts.X` 漏改 | 5 个 packaging/节点测试 ImportError | S3 内 |
| `--confcutdir=tests` 与 `src/**/tests` 交互 | 若出现 conftest 未被加载，去掉该参数并验证收集数不变 | S1 内 |

每个阶段独立成一次提交，任一阶段失败只需回退该次提交。

## 5. 提交序列

```
S1  Extract the host test doubles into tests/support
S2  Move the Siril tests into its own package
S3  Move test asset and performance scripts out of scripts
S4  Reorganize the testing documentation
S5  Verify the test layout end to end
```

提交信息与仓库现有风格一致（动词开头），且只在对应阶段全部验证通过后提交。
