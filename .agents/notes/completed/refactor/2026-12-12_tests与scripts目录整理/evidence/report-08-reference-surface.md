# tests/ 与 scripts/ 引用面只读盘点

仓库：`custom_nodes/ComfyUI_AstroPhoto`。全部为静态核对，未运行测试，未修改任何文件。
排除项：`reference/`、`.venv/`、`.git/`、`.artifact/`、`src/frontend/node_modules`、`.agents/features/**`（历史归档，不是现行契约）。

当前存在一个与本盘点直接相关的 Feature：`.agents/features/completed/refactor/2026-12-12_tests与scripts目录整理/log.md`（状态「已建立，未实施」，Q1–Q7 未定）。其基线表（`log.md:42-57`）本身已是 `scripts/` 各脚本与调用方的登记处，结构性移动时需同步该表。

---

## 1) `.github/workflows/*.yml` 的 pytest / ruff / pnpm / scripts 命令

| 文件:行 | 命令 | 依赖对象 |
| --- | --- | --- |
| `.github/workflows/ci.yml:36` | `uv run ruff check src tests scripts __init__.py` | 根 `tests/`、`scripts/` 作为 Ruff 目标路径 |
| `.github/workflows/ci.yml:38` | `uv run pytest tests/nodes tests/backend` | 两个目录路径 |
| `.github/workflows/ci.yml:42-44` | `uv run python -m pytest tests/integration -m "not host" -p tests.library_http_report --library-http-report "${{ runner.temp }}/library-http-coverage.json"` | `tests/integration` 路径 + **插件模块名 `tests.library_http_report`**（依赖 `pythonpath=["."]` 且 `tests/` 无 `__init__.py` 的命名空间包形态） |
| `.github/workflows/ci.yml:50` | artifact `path: ${{ runner.temp }}/library-http-coverage.json` | 仅临时目录，无仓库路径 |
| `.github/workflows/ci.yml:53` | `uv run pytest tests/packaging` | 目录路径 |
| `.github/workflows/ci.yml:55` | `uv run pytest tests/mcp` | 目录路径 |
| `.github/workflows/ci.yml:56` | `uv run python scripts/release.py check` | **脚本路径**（CLI 入口） |
| `.github/workflows/ci.yml:58` | `uv run python scripts/release.py check --tag "$GITHUB_REF_NAME"` | 同上 |
| `.github/workflows/ci.yml:61` | `uv run python scripts/release.py registry` | 同上 |
| `.github/workflows/ci.yml:62` | `uv run python scripts/release.py artifacts --registry dist/registry.zip` | 同上 |
| `.github/workflows/release.yml:35` | `uv run python scripts/release.py artifacts --registry dist/registry.zip` | 同上 |
| `.github/workflows/release.yml:36-40` | `python -m zipfile -e dist/registry.zip dist/registry`；`git -C dist/registry ...`；`../../.venv/bin/comfy node publish` | `dist/`，与本盘点无关 |
| `.github/workflows/ci.yml:28-35` | `pnpm --dir src/frontend install/typecheck/lint/test/check:build/check:proxy` | 指向 `src/frontend`，**不指向根 `tests/` 或 `scripts/`**（前端自带 `src/frontend/scripts/`、`src/frontend/tests/`） |
| `.github/workflows/ci.yml:31` | `pnpm --dir src/frontend exec playwright install --with-deps chromium` | 同上 |

结论：CI 有 10 处硬路径（`scripts/release.py` ×5、`tests/*` ×5 含 1 处模块名）。

## 2) `pyproject.toml` 的 pytest / ruff / mypy 配置

| 行 | 键 | 值 | 说明 |
| --- | --- | --- | --- |
| `pyproject.toml:56-62` | `tool.pytest.ini_options.testpaths` | `tests/nodes`, `tests/packaging`, `tests/backend`, `tests/integration`, `tests/mcp` | 5 个显式目录；`tests/host/` 故意不在内（非 pytest 用例） |
| `pyproject.toml:63` | `markers` | `host: ...` | 标记名，与目录无关 |
| `pyproject.toml:64` | `addopts` | `--import-mode=importlib --confcutdir=tests -p mcp` | `--confcutdir=tests` 是指向 `tests/` 的**目录路径**；`-p mcp` 是插件名（非本仓库目录） |
| `pyproject.toml:65` | `pythonpath` | `["src", "."]` | `"."` 是 `tests.xxx` 模块式引用（`-p tests.library_http_report`、`from scripts.release import`）能工作的前提 |
| `pyproject.toml:66` | `norecursedirs` | `["reference", "frontend", ".venv", "dist"]` | 未列 `tests`/`scripts`；注意其中 `frontend` 已是**陈旧项**（实际目录为 `src/frontend`） |
| `pyproject.toml:78` | `[[tool.mypy.overrides]] module` | `tests.*` | 模块前缀，绑定 `tests` 包名 |
| `pyproject.toml:85` | `[tool.ruff] src` | `["src", "tests"]` | Ruff 的 import 解析根；`tests` 被视为源码根（配合 `--import-mode=importlib` 的无 `__init__` 布局） |
| `pyproject.toml:87` | `extend-exclude` | `["reference", ".agents", ".codegraph"]` | 未排除 `tests`/`scripts` |
| `pyproject.toml:34-41` | `[dependency-groups].dev` | `pytest`, `ruff`, `pathspec`, `tomli-w`, `comfy-cli`, `aiohttp` | 与路径无关，但 `pathspec` 只被 `scripts/release.py` / `tests/packaging/test_contents.py` 使用 |

另：`.pre-commit-config.yaml:1-10` 仅 ruff/ruff-format，无显式路径参数（由 ruff 自身配置决定）。
`.comfyignore:17`（`tests/`）、`.comfyignore:20`（`scripts/`）、`.comfyignore:19`（`conftest.py`）是把两者排除出发行包的**唯一机制**——`scripts/release.py:66` 用 gitwildmatch 读这份文件，`tests/packaging/test_contents.py:35` 断言注册包内无 `tests/` 前缀。

## 3) `scripts/*.py` 与 `tests/packaging/*.py` 中的硬编码路径

| 文件:行 | 硬编码 | 用途 |
| --- | --- | --- |
| `scripts/release.py:19` | `ROOT = Path(__file__).resolve().parents[1]` | 自身在 `scripts/` 下一层；脚本移动即失效 |
| `scripts/release.py:20-21` | `sys.path.insert(0, str(ROOT / "src"))` | 注入 `src` |
| `scripts/release.py:66` | `(root / ".comfyignore")` | 读排除规则 |
| `scripts/api_inventory.py:18` | `ROOT = Path(__file__).resolve().parents[1]` | 同上 |
| `scripts/node_locales.py:8` | `ROOT = Path(__file__).resolve().parents[1]` | 同上 |
| `scripts/node_locales.py:56` | 报错文案 `"Run python -m scripts.node_locales to refresh ..."` | **模块路径字符串**（用户可见指引） |
| `scripts/render_api_reference.py:9` | `ROOT = Path(__file__).resolve().parents[1]` | 同上 |
| `scripts/check_node.py:10` | `ROOT = Path(__file__).resolve().parents[1]` | 同上 |
| `scripts/check_node.py:60` | `run(sys.executable, "-m", "scripts.node_locales", "--check")` | **subprocess 以模块名调用 `scripts/`** |
| `scripts/check_node.py:29-31` | `"tests/widgets/cropRegion.test.ts"`、`"tests/components/RunFileNode.test.ts"`、`"tests/components/ScientificNodes.test.ts"` | 实际应为 `src/frontend/tests/...`（因 `cwd=ROOT` + `pnpm -C src/frontend exec vitest run`，此三条路径**相对 `src/frontend` 解析**，形如 `tests/...` 但指向前端目录，易误判） |
| `scripts/check_node.py:65-66` | `"-m", "pytest", ..., "tests/nodes/test_registration.py", "tests/integration/test_siril_api.py"` | 根 `tests/` 路径 |
| `scripts/check_node.py:68` | `tests = [f"tests/backend/test_siril_{NODE_TESTS[...]}.py"]` | 拼接根 `tests/backend/` |
| `scripts/check_node.py:70,72,74,76,78,80,82` | `tests/nodes/test_rgb_composition.py`、`tests/backend/test_siril_green_reduction.py`、`tests/backend/test_siril_pcc.py`、`tests/nodes/test_background.py`、`tests/backend/test_siril_resampling.py`、`tests/nodes/test_cfa_extraction.py`、`tests/backend/test_siril_crop.py` | 根 `tests/` 路径 |
| `scripts/check_node.py:84` | `["tests/backend/test_siril.py", "-k", ...]` | 根 `tests/backend/` |
| `scripts/check_node.py:61,63` | `ROOT / ".artifact"`、`TemporaryDirectory(dir=artifacts)` | 与本盘点无关 |
| `scripts/test_performance_report.py:16` | `ROOT = Path(__file__).resolve().parents[1]` | 同上 |
| `scripts/test_performance_report.py:22` | `sorted((ROOT / "tests").rglob("test_*.py"))` | **对 `tests/` 递归枚举**；移动即空跑 |
| `scripts/test_performance_report.py:45` | `[sys.executable, "-m", "pytest", str(path), ...]` | 以路径调用（间接依赖上面的 `tests/`） |
| `scripts/generate_library_test_assets.py:1` | docstring `python scripts/generate_library_test_assets.py OUTPUT` | 用法字符串 |
| `scripts/seed_equipment_fixture.py:4` | docstring `python scripts/seed_equipment_fixture.py --database ...` | 用法字符串 |
| `scripts/import_library_test_assets.py:24` | `BASE = "http://127.0.0.1:8188/astrophoto/v1"` | 与路径无关（HTTP 基址） |
| `tests/packaging/test_api_inventory.py:12` | `from scripts.api_inventory import BASE, ROOT, http_inventory, registered_routes, schemas` | **import `scripts` 包** |
| `tests/packaging/test_api_inventory.py:116,141` | `from scripts import render_api_reference` | **import `scripts` 包** |
| `tests/packaging/test_api_inventory.py:16,32,42,85,120,122,127,153,155,160,174` | `(ROOT / 'docs/api/...')` | 用 `scripts.api_inventory.ROOT` 定位仓库根；`ROOT` 的定义来自 `scripts/` 的层级 |
| `tests/packaging/test_contents.py:12` | `from scripts.release import ROOT, build_registry, check_registry, check_versions, registry_files` | **import `scripts` 包** |
| `tests/packaging/test_contents.py:24` | `(ROOT / ignore)`（`.comfyignore`、`.gitignore`） | 同上 |
| `tests/packaging/test_contents.py:29` | 参数化泄漏样本 `"tests/mcp/leaked.py"` 等 | 字符串样本，用于验证排除规则 |
| `tests/packaging/test_contents.py:35` | `assert not any(name.startswith(("reference/", "src/frontend/", "tests/", "benchmark/")) ...)` | **把 `"tests/"` 前缀写死为排除断言** |
| `tests/packaging/test_contents.py:102,104` | `{"../../scripts/app.js"}`、`".../proxy/scripts/"` | 指宿主前端 `/scripts/app.js`，**与根 `scripts/` 同名但无关** |
| `tests/packaging/test_versions.py:5` | `from scripts.release import ROOT, check_versions, sync_version` | **import `scripts` 包** |
| `tests/packaging/test_versions.py:15` | `shutil.copyfile(ROOT / "pyproject.toml", ...)` | 间接依赖 `scripts.release.ROOT` |
| `tests/packaging/test_document_navigation.py:7` | `ROOT = Path(__file__).resolve().parents[2]` | 自身在 `tests/packaging/` 下；`parents[2]` 恰好等于仓库根，目录层级变化即失效（不通过 `scripts.release`） |
| `tests/packaging/test_document_navigation.py:8-9,21-23` | `README.md`、`AGENTS.md`、`benchmark/README.md`、`.agents/features`、`docs`、`.agents/skills` | 文档导航门禁的扫描根；**移动 `tests/` 内文件会改变所有入链目标** |
| `tests/packaging/test_document_navigation.py:50,83-92,98-102` | `.agents/skills/feature-lifespan/SKILL.md`、`docs/` 退役页检查 | 同上 |
| `tests/packaging/test_error_catalog_translations.py:7`、`test_frontend_translation_keys.py:12`、`test_library_architecture.py:10`、`test_node_inspector_contract.py:8` | `ROOT = Path(__file__).resolve().parents[2]` | 同 `parents[2]` 依赖（4 处） |
| `tests/nodes/test_background.py:32`、`test_registration.py:173`、`test_rgb_composition.py:23` | `(extension.root / "tests/nodes/siril_schema.json")` | **从 `tests/` 读数据快照，路径以仓库根为基准拼接**；`tests/nodes/siril_schema.json` 是唯一快照数据文件 |
| `tests/integration/test_photography_library.py:1478` | `from scripts.import_library_test_assets import make_tasks` | **import `scripts` 包**（跨层，非 packaging 测试） |
| `tests/nodes/test_registration.py:150` | `from scripts.node_locales import sync` | **import `scripts` 包**（跨层） |
| `tests/library_http_report.py:1-9` | 模块 docstring 与插件体，被 `-p tests.library_http_report` 加载 | 位置必须保持可从 `tests.` 前缀导入 |

## 4) `docs/**` 中对 tests/、scripts/ 的命令与相对链接

命令类：

| 文件:行 | 内容 |
| --- | --- |
| `docs/development.md:99` | `uv run pytest tests/nodes tests/backend` |
| `docs/development.md:100` | `uv run pytest tests/integration -m "not host"` |
| `docs/development.md:101` | `uv run pytest tests/packaging` |
| `docs/development.md:102` | `uv run pytest tests/mcp` |
| `docs/development.md:129` | `uv run pytest tests/integration -m "not host" -p tests.library_http_report --library-http-report .artifact/library-http-report.json`（**同时用目录路径与 `tests.` 模块名**） |
| `docs/development.md:175` | `uv run pytest tests/integration -m host` |
| `docs/development.md:162` | `.\.venv\Scripts\python.exe scripts/generate_library_test_assets.py .artifact/test-assets` |
| `docs/development.md:163` | `.\.venv\Scripts\python.exe scripts/verify_library_test_assets.py .artifact/test-assets` |
| `docs/development.md:164` | `.\.venv\Scripts\python.exe scripts/import_library_test_assets.py .artifact/test-assets --data-root ... --seed-equipment --execute` |
| `docs/development.md:218-221` | 四条 pytest 命令（与 99-102 重复，另一章节） |
| `docs/development.md:248` | `uv run python scripts/release.py sync 0.0.1` |
| `docs/development.md:250` | `uv run python scripts/release.py check --tag v0.0.1` |
| `docs/development.md:252` | `uv run python scripts/release.py registry` |
| `docs/development.md:253` | `uv run python scripts/release.py artifacts --registry dist/registry.zip` |
| `docs/README.md:77` | `uv run python scripts/render_api_reference.py --output .artifact/api-reference` |
| `docs/README.md:84` | `uv run pytest tests/packaging/test_document_navigation.py` |
| `docs/api/README.md:31` | `uv run python -m scripts.api_inventory --output docs/api/inventory.json`（**模块名形式**） |
| `docs/api/README.md:32` | `uv run python scripts/render_api_reference.py --output build/api-reference` |
| `docs/api/README.md:33` | `uv run pytest tests/packaging/test_api_inventory.py -q` |

链接类（相对链接，移动即 404，被 `test_document_navigation.py` 校验）：

| 文件:行 | 链接目标 |
| --- | --- |
| `docs/development.md:61` | `../scripts/start_astrophoto_dev_host.ps1` |
| `docs/development.md:126` | `../tests/library_http_report.py` |
| `docs/development.md:210` | `../tests/packaging/test_error_catalog_translations.py` |
| `docs/development.md:258` | `../tests/packaging/test_contents.py` |
| `docs/api/README.md:14` | `../../scripts/api_inventory.py`、`../../scripts/render_api_reference.py` |
| `docs/api/http/contracts.md:42` | `../../../tests/integration/test_storage_api.py`、`test_storage_init.py` |
| `docs/api/http/contracts.md:73` | `../../../tests/integration/test_equipment_api.py` |
| `docs/api/http/contracts.md:110` | `../../../tests/integration/test_direct_import.py`、`test_photography_library.py` |
| `docs/api/http/contracts.md:175` | `../../../tests/integration/test_library_mcp.py` |
| `docs/api/http/examples.md:40` | `../../../tests/integration/test_equipment_api.py`、`test_photography_library.py`、`test_direct_import.py` |
| `docs/api/mcp/contracts.md:18` | `../../../tests/mcp/protocol/discovery/test_disclosure.py` |
| `docs/api/mcp/contracts.md:54` | `../../../tests/mcp/domains/equipment/test_equipment_names.py`、`../../../tests/integration/test_equipment_api.py` |
| `docs/api/mcp/contracts.md:116` | `../../../tests/mcp/domains/library/`（**目录链接**）、`../../../tests/integration/test_photography_library.py` |
| `docs/api/mcp/contracts.md:152` | `../../../tests/integration/test_library_mcp.py` |
| `docs/modules/equipment.md:52` | `../../tests/integration/test_equipment_api.py` |
| `docs/modules/nodes.md:3` | `../../tests/nodes/test_registration.py` |

纯文本描述（反引号/正文，不构成链接，不改不会让门禁失败）：

| 文件:行 | 内容 |
| --- | --- |
| `docs/development.md:17,19,20` | 目录职责表：`src/frontend/tests/`、`tests/mcp/`、`tests/nodes/`、`tests/backend/`、`tests/integration/`、`tests/packaging/` |
| `docs/development.md:21` | `pyproject.toml`、`scripts/`、`.github/workflows/` 归属说明 |
| `docs/development.md:92-96` | 测试分层表：`tests/nodes/`、`tests/backend/`、`tests/mcp/`、`tests/integration/`、`tests/packaging/`、`scripts/api_inventory.py` |
| `docs/development.md:105` | 「根 pytest 默认收集 nodes/backend/integration/packaging/mcp」「不扫描 `reference/`」 |
| `docs/development.md:115-122` | 逐条列出 `tests/integration/*.py`、`tests/backend/*.py`、`tests/packaging/*.py` 文件名 |
| `docs/development.md:182` | `test:host` 脚本位于 `src/frontend/tests/host/` |
| `docs/development.md:229` | `test_frontend_translation_keys.py`、`test_library_architecture.py`、`tests/backend/test_error_catalog.py`、`test_runlog.py` |
| `docs/development.md:268` | `tests/backend/test_storage_init.py`、`tests/integration/test_storage_api.py`、`test_storage_init.py` |
| `docs/README.md:9-17` | 任务索引表内 9 处 `tests/...` 路径 |
| `docs/README.md:19` | `scripts/release.py`、`tests/packaging/` |
| `docs/modules/assets.md:107` | `tests/integration/test_photography_library.py` 等 6 个文件名 |
| `docs/modules/diagnostics.md:150` | `tests/backend/test_runlog.py`、`test_error_catalog.py`、`tests/integration/test_diagnostics.py`、`tests/mcp/runtime/logging/`、`tests/packaging/test_error_catalog_translations.py` |
| `docs/modules/equipment.md:66` | `tests/integration/` 3 个文件名 |
| `docs/modules/frontend.md:48` | `scripts/node_locales.py` |
| `docs/modules/frontend.md:80` | `src/frontend/tests/...`（非根 `tests/`） |
| `docs/modules/mcp.md:25` | `tests/packaging/test_library_architecture.py` |
| `docs/modules/mcp.md:29,70,73` | `tests/integration/test_equipment_api.py`、`tests/mcp/...`、`tests/packaging/...`、`uv run pytest tests/mcp` |
| `docs/modules/nodes.md:180` | `tests/nodes/test_registration.py`、`tests/nodes/` |
| `docs/modules/siril.md:114,174` | `tests/backend/test_siril*.py`、`tests/integration/test_siril_api.py` |
| `docs/modules/storage.md:179` | 4 个 `tests/` 文件名 |
| `docs/modules/workflow.md:53,79` | `tests/nodes/`、`tests/integration/`、`tests/mcp/domains/workflow/` |

## 5) `.agents/skills/**`

| 文件:行 | 内容 | 类型 |
| --- | --- | --- |
| `.agents/skills/http-develop/references/development-workflow.md:22` | `] (../../../../tests/integration/test_http_dispatch.py)` | 链接 |
| `.agents/skills/http-develop/references/development-workflow.md:25` | `] (../../../../tests/packaging/test_api_inventory.py)`、`test_library_architecture.py` | 链接 |
| `.agents/skills/http-develop/references/development-workflow.md:41` | `] (../../../../tests/integration/test_equipment_api.py)`（另有 `src/frontend/tests/...`） | 链接 |
| `.agents/skills/http-develop/references/development-workflow.md:44-45` | `pnpm ... tests/components/Library.test.ts`、`uv run pytest -q tests/integration/test_equipment_api.py` | 命令 |
| `.agents/skills/http-develop/references/development-workflow.md:58` | `] (../../../../tests/integration/test_direct_import.py)` | 链接 |
| `.agents/skills/http-develop/references/development-workflow.md:61` | `uv run pytest -q tests/integration/test_direct_import.py::...::...`（两处 node id） | 命令 |
| `.agents/skills/mcp-develop/SKILL.md:21` | ``tests/packaging/test_library_architecture.py`` | 纯文本 |
| `.agents/skills/comfy-frontend/SKILL.md:73` | ``scripts/siril_locales.py``（**陈旧名**，实际为 `scripts/node_locales.py`） | 纯文本，已失效 |
| `.agents/skills/comfy-frontend/SKILL.md:77` | `pnpm ... vitest run tests/components/SourceSync.test.ts`（前端内路径） | 命令，非根 `tests/` |
| `.agents/skills/comfy-frontend/references/host-routes.md:50` | `] (../../../../scripts/node_locales.py)`（锚文本仍写 `siril_locales.py`） | 链接（目标正确，标签陈旧） |

`.agents/skills` 内只有 `http-develop` 与本盘点的根 `tests/` 强绑定；`comfy-frontend` 的两处 `scripts/` 是文字/链接层面的陈旧名。

## 6) `AGENTS.md`、`README.md`

| 文件:行 | 内容 | 类型 |
| --- | --- | --- |
| `AGENTS.md:99` | `uv run pytest tests/nodes tests/backend` | 命令 |
| `AGENTS.md:100` | `uv run pytest tests/mcp` | 命令 |
| `AGENTS.md:101` | `uv run pytest tests/integration -m "not host"` | 命令 |
| `AGENTS.md:104` | `uv run ruff check src tests scripts __init__.py` | 命令 |
| `AGENTS.md:105` | `uv run pytest tests/packaging/test_document_navigation.py` | 命令 |
| `AGENTS.md:39` | 「pytest 的覆盖范围按『Feature 测试阶段』执行」 | 纯文本，无路径 |
| `AGENTS.md`「暂缓的测试组织」小节 | 「每个源文件对应一个测试文件…现有测试按节点、后端、集成等层次及行为组织」 | 纯文本组织约定，与结构移动直接相关（该条已被 active Feature 的 Q6 承接） |
| `README.md` | **零处** `tests/`、`scripts/`、`pytest` 引用（`grep` 无命中） | — |

`README.md` 被 `tests/packaging/test_document_navigation.py:8` 当作入口扫描，但它自身不含指向 `tests/` 或 `scripts/` 的链接。

## 7) import / subprocess 调用 `scripts/` 下模块的代码

| 文件:行 | 形式 | 具体 |
| --- | --- | --- |
| `tests/packaging/test_api_inventory.py:12` | `from` import | `from scripts.api_inventory import BASE, ROOT, http_inventory, registered_routes, schemas` |
| `tests/packaging/test_api_inventory.py:116` | `from` import（函数内） | `from scripts import render_api_reference` |
| `tests/packaging/test_api_inventory.py:141` | `from` import（函数内） | `from scripts import render_api_reference` |
| `tests/packaging/test_contents.py:12` | `from` import | `from scripts.release import ROOT, build_registry, check_registry, check_versions, registry_files` |
| `tests/packaging/test_versions.py:5` | `from` import | `from scripts.release import ROOT, check_versions, sync_version` |
| `tests/integration/test_photography_library.py:1478` | `from` import（函数内） | `from scripts.import_library_test_assets import make_tasks` |
| `tests/nodes/test_registration.py:150` | `from` import（函数内） | `from scripts.node_locales import sync` |
| `scripts/check_node.py:60` | subprocess `-m` | `run(sys.executable, "-m", "scripts.node_locales", "--check")` |
| `scripts/check_node.py:65,85` | subprocess `-m pytest` | 以 `cwd=ROOT` 跑 `tests/...` 路径 |
| `scripts/test_performance_report.py:44-48` | subprocess `-m pytest` | 遍历 `(ROOT / "tests")` 后逐文件运行 |
| `docs/api/README.md:31` | 文档中的 `-m` 形式 | `uv run python -m scripts.api_inventory ...` |

所有 `from scripts...` 依赖 `pyproject.toml:65` 的 `pythonpath=["."]`；`scripts/` 无 `__init__.py`（命名空间包，与 `tests/` 同构）。**这些 import 是移动 `scripts/` 后最先崩的一类引用。**

补充（超出 7 类但同一失败模式）：`src/frontend/tests/host/siril-host.mjs:11` 与 `siril-presentation.mjs:8` 用 `new URL('../../../../tests/nodes/siril_schema.json', import.meta.url)` 读根 `tests/` 下的快照——非 Python，不受 Ruff/pytest 覆盖，移动 `tests/nodes/` 后只在 `pnpm -C src/frontend test:siril-host` 时报 ENOENT。

---

## 结论（6 行内）

1. 结构性移动必须同步（硬失败）：`pyproject.toml:56-66,78,85`；`ci.yml:36,38,42-44,53,55` + `release.yml:35` 的 5 处 `scripts/release.py`；全部 7 处 `from scripts...` import 与 `scripts/check_node.py:60`、`scripts/test_performance_report.py:22`。
2. 必须同步（路径算术）：7 处脚本 `ROOT = parents[1]` 与 5 处测试 `parents[2]`；`scripts/check_node.py:65-84` 的 12 条 `tests/...` 参数；`tests/nodes/*.py` 3 处 `extension.root / "tests/nodes/siril_schema.json"`；`src/frontend/tests/host/*.mjs` 2 处 `../../../../tests/nodes/`。
3. 必须同步（门禁机制）：`.comfyignore:17,20` 与 `test_contents.py:29,35` 的 `"tests/"` 前缀断言；`-p tests.library_http_report` 的模块名形态（依赖 `pythonpath="."` 与 `tests/` 无 `__init__.py`）。
4. 必须同步（文档链接，被 `test_document_navigation.py` 校验）：`docs/` 16 条 + `.agents/skills/http-develop/` 4 条相对链接，以及 `docs/development.md:99-102,129,162-164,175,218-221,248-253`、`docs/README.md:77,84`、`docs/api/README.md:31-33` 的命令。
5. 可延后（纯文本，无门禁）：`AGENTS.md:99-105` 命令清单、`docs/development.md:17-21,92-96,105,115-122,182,229,268`、`docs/README.md:9-19`、各 `docs/modules/*.md` 的反引号文件名、`.agents/skills/**` 的 3 处纯文本。
6. 建议同批修掉两处已知陈旧项：`pyproject.toml:66` 的 `frontend`（应为 `src/frontend`）与 `.agents/skills/comfy-frontend` 的 `scripts/siril_locales.py`（实际 `scripts/node_locales.py`）。
