# 测试目录迁移探查（report-06：tests/ 与 mcp/tests 合并）

## 0. 基线声明

- 仓库根：`custom_nodes/ComfyUI_AstroPhoto`。
- 本节所有结论均取自**当前工作树**，包含未提交修改。`git status --short` 显示：`M README.md`、`M docs/development.md`、`M js/assets/main.css`、`M js/main.js`、`M scripts/start_astrophoto_dev_host.ps1`，另有未跟踪的 `.agents/features/active/refactor/`、`.agents/features/active/research/`。本次未改动上述文件。
- 本次只执行只读命令（`ls`/`find`/`wc`/`rg`/`sed`/`cat`/`git log`/`git status`/`.venv` 内只读 `python -c` 查询），除本报告外未创建、移动、修改任何文件。
- 迁移目标布局（方案 B，已定）：`astrophoto/`→`src/astrophoto/`；`mcp/src/astrophoto_mcp/`→`src/astrophoto/mcp/`；`mcp/tests/`→`tests/mcp/`；`extension/core/`→`src/plugin/`；`extension/siril/`→`src/software/siril/`；`extension/frontend-entry.ts`→`src/web/frontend-entry.ts`；`frontend/`→`src/web/`；`tests/` 留在根；`js/`、`locales/` 不动。

---

## 1. (a) `tests/` 各子目录文件数与用途

统计命令：`find tests -type f -not -path "*__pycache__*"` 分目录计数；`find tests -name "test_*.py" | wc -l`。

| 目录 | 文件数 | 其中 `test_*.py` | 用途（依据） |
| --- | --- | --- | --- |
| `tests/`（根） | 2 | 0 | `conftest.py`（117 行，唯一夹具源）、`library_http_report.py`（81 行，显式 `-p` 插件） |
| `tests/backend` | 99 | 99 | 领域单元测试；`tests/backend/test_siril*.py` 占绝大多数（SIRIL 命令数学），另有 storage/runlog/equipment/projects 等 |
| `tests/integration` | 24 | 24 | 真实 aiohttp 路由与 HTTP 集成；唯一 host 用例在 `tests/integration/test_host_runtime.py:10`（`@pytest.mark.host`，`test_host_runtime.py:12-14` 依赖 `COMFYUI_TEST_URL`） |
| `tests/nodes` | 9 | 8 | V3 节点 Schema/注册/预览；含唯一数据快照 `tests/nodes/siril_schema.json`（86162 字节） |
| `tests/packaging` | 9 | 9 | 发行构件、版本、文档入口、导入边界、API 清单快照 |
| `tests/host` | 1 | 0 | `tests/host/node_components_smoke.py`，手动脚本（入口为 `exercise()`/`__main__`，见 `:58-62`），不在 `testpaths` 中 |
| 合计 | 143 `.py` | 140 | — |

非 pytest Python 文件（3 个）：

1. `tests/library_http_report.py` — pytest 插件，模块 docstring `:1-5` 明确"Load with `-p tests.library_http_report`"；`pytest_addoption` 注册 `--library-http-report`（`:31-33`），`pytest_configure` 注册报告器（`:36-39`），另有 autouse 夹具 `:47`。硬编码 `Path(__file__).resolve().parents[1] / "docs/api/inventory.json"`（`:63`）。
2. `tests/host/node_components_smoke.py` — 真实宿主冒烟脚本；`root = Path(__file__).resolve().parents[2]`（`:17`），`sys.path.insert(0, str(root.parent))`（`:18`），随后 `importlib.import_module(f"{root.name}.astrophoto.workflow.node_definition")`（`:19`）。**迁移后此式失效**：方案 B 下 `astrophoto` 变为顶层包，且 `root.parent` 不再满足导入需要，必须改为注入 `root/src` 并 `import astrophoto.workflow.node_definition`。
3. `tests/nodes/siril_schema.json` — 供 `tests/nodes/test_background.py:32`、`tests/nodes/test_registration.py:173` 通过 `extension.root / "tests/nodes/siril_schema.json"` 读取，路径随 `tests/` 不动而保持有效。

`.mjs` 说明：`tests/` 下**没有** `.mjs`。仓库内 `.mjs` 测试全部位于 `frontend/tests/host/`（`assets-host.mjs`、`canvas-bridge.mjs`、`equipment-host.mjs`、`host-runtime.mjs`、`review-fixes.mjs`、`siril-host.mjs`、`siril-presentation.mjs`、`storage-host.mjs`），随 `frontend/`→`src/web/` 迁移，但由 `frontend/vitest.config.mts:14-19` 与 `package.json` 脚本驱动，不进入 pytest 配置；`docs/development.md:91-92,179` 已把它们与 pytest 层分开描述。

---

## 2. (b) `tests/conftest.py` 完整加载逻辑

### 2.1 唯一的夹具 `extension`（`tests/conftest.py:12`）

流程（按行）：

1. `:14-17` 建 `tmp_path/home`，`monkeypatch` 设置 `HOME` 与 `USERPROFILE`。
2. `:50-66` 手工构造 `comfy_api.latest` 替身：`ComfyExtension`、`ComfyAPI()`（含 caching provider 注册/注销回调，`:52-60`）、`io`（`ComfyNode`/`Schema`/`Custom`/`Image.Output`/`NodeOutput`/`MultiType`/`Autogrow`/`Hidden`/`Combo`/`AnyType`）。
3. **sys.modules 注入（关键）**：
   - `:67` `sys.modules["comfy_api"] = ModuleType("comfy_api")`
   - `:68` `sys.modules["comfy_api.latest"] = latest`
   - `:69-74` `comfy_execution`（`__path__ = []`）+ `comfy_execution.graph_utils.ExecutionBlocker`
   - `:75-92` `folder_paths` 替身：`get_annotated_filepath`（`:88`，记录调用）、`get_temp_directory`（`:89`）、`get_system_user_directory`（`:90`，用 `home/"user"/"__"+name`）
   - `:76,91-92,98` `nodes` 替身：`LoadImage`、`NODE_CLASS_MAPPINGS = {}`（被节点测试当注册表断言，见 `tests/nodes/test_registration.py:137`）
   - `:93-96` `server.PromptServer.instance.routes` = `aiohttp.web.RouteTableDef()`
4. **模拟宿主加载根 `__init__.py`（`:99-105`）**：
   - `root = Path(__file__).resolve().parents[1]`（`:99`）——即仓库根；`tests/` 留在根，**该表达式迁移后仍然正确**。
   - 模块名固定为 `"astrophoto_extension_test"`（`:100`）；
   - `spec_from_file_location(name, root / "__init__.py", submodule_search_locations=[str(root)])`（`:101`）——把仓库根当作该"包"的搜索路径；
   - 先 `monkeypatch.setitem(sys.modules, name, module)`（`:103`）再 `spec.loader.exec_module(module)`（`:105`），因此 `__init__.py` 内 `from .astrophoto...` 之类的相对导入按 `astrophoto_extension_test.astrophoto...` 解析。
5. yield（`:106-107`）：`module`、`host`（含 `image/mask/calls/path`）、`root`、`routes`、`registry`、`home`。
6. teardown（`:108-117`）：先遍历 `routes`，对带 `astrophoto_runtime` 的路由执行 `runtime.lifecycle.close()` 与 `runtime.runlog.close()`（`:109-113`）；再删除 `sys.modules` 中所有 `astrophoto_extension_test.*` 前缀项（`:114-117`），避免子模块残留上一测试的 mock 宿主导入。

### 2.2 迁移对该逻辑的影响（必须改的点）

- 方案 B 下根 `__init__.py` 改为"向 `sys.path` 注入 `src/` 后绝对导入"。此时 `:101` 的 `submodule_search_locations=[str(root)]` 不再决定子模块解析：`exec_module` 内部 `import astrophoto.host.extension` 将从 `sys.path` 找顶层 `astrophoto`。
- 因此 `tests/nodes/test_node_definition.py:7,61,85`（`import_module(f"{extension.module.__name__}.astrophoto.workflow.node_definition")`）、`tests/packaging/test_api_inventory.py:26-28`、`tests/integration/test_node_components.py:25,68` 的"包名前缀 + 相对子模块"写法全部失效，须改为直接 `import astrophoto.workflow.node_definition` / `import software.siril.bundle`（或新的插件包名）。
- `:101` 里 `root / "__init__.py"` 保持有效；但为了保证 `exec_module` 内绝对导入可解析，需在 `:99` 之后显式把 `root / "src"` 加入 `sys.path`（可用 `monkeypatch.syspath_prepend`），否则 `astrophoto`/`plugin`/`software` 将只能依赖 `pythonpath` 配置。
- `:114-117` 的前缀清理需同时覆盖新顶层包（`astrophoto.*`、`plugin.*`、`software.*`）才等价于"不残留 mock 宿主导入"；否则 `tests/conftest.py:109-113` 之后的语义会退化。此点为设计判断项，见 §6 未核实 3。

### 2.3 所有硬编码路径 / sys.modules 注入清单（本文件）

| 位置 | 内容 | 迁移影响 |
| --- | --- | --- |
| `tests/conftest.py:67-98` | 5 组 `monkeypatch.setitem(sys.modules, ...)` | 结构不变 |
| `tests/conftest.py:99` | `parents[1]` = 仓库根 | 不变（正确） |
| `tests/conftest.py:101` | `root / "__init__.py"` + `submodule_search_locations=[str(root)]` | 搜索路径语义变化，需追加 `src/` |
| `tests/conftest.py:100` | 名称 `astrophoto_extension_test` | 保留即可，但测试里拼接子模块名的写法要改 |

---

## 3. (c) `mcp/tests` 结构、与 `tests/` 的差异、合并处理

### 3.1 结构（31 个 `.py`：30 个 `test_*.py` + 1 个 `conftest.py`）

| 目录 | 文件数 |
| --- | --- |
| `mcp/tests/`（根） | 1（`conftest.py`，25 行） |
| `domains/canvas` | 1 |
| `domains/equipment` | 3 |
| `domains/library` | 7 |
| `domains/pagination` | 1 |
| `domains/projects` | 3 |
| `domains/workflow` | 1 |
| `protocol/connection` | 2 |
| `protocol/discovery` | 2 |
| `protocol/skills` | 1 |
| `runtime/configuration` | 1 |
| `runtime/host_binding` | 5 |
| `runtime/logging` | 3 |

无 `__init__.py`（与 `tests/` 一致，靠 `--import-mode=importlib` 生成模块名）。无 `.mjs`/二进制夹具，全部数据靠 `tmp_path` 与 `monkeypatch.setenv`。

### 3.2 与 `tests/` 的差异

1. **分层维度不同**：`tests/` 按验证层（backend/nodes/integration/packaging/host）划分；`mcp/tests/` 按 MCP 自身架构维（domains/protocol/runtime）划分，没有 host/integration 分层，也没有 `pytest.mark.host` 用例。
2. **导入根不同**：`mcp/tests` 全部 `from astrophoto_mcp...`（40 个文件、156 行，见 §4），不含 `from astrophoto...` 的业务导入；`tests/` 以 `from astrophoto...` 为主。
3. **夹具极少**：`tests/` 只有 1 个夹具，`mcp/tests/` 有 3 个；两处都没有目录级 `conftest` 之外的夹具层。
4. **环境隔离方式**：`mcp/tests` 通过环境变量 `ASTROPHOTO_MCP_LOG_DATA_ROOT`（`mcp/tests/conftest.py:9`、`mcp/tests/runtime/logging/test_log_handover.py:60`、`test_http_logging.py:14`），`tests/` 通过 `HOME`/`USERPROFILE`（`tests/conftest.py:16-17`）。
5. **无 `sys.modules` 注入**：`rg "sys\.modules|monkeypatch.setitem" mcp/tests` 无命中。

### 3.3 合并到 `tests/mcp` 时 `conftest.py` 的处理

**夹具名逐个比对（无冲突）**：

| `mcp/tests/conftest.py` 夹具 | 行 | `tests/conftest.py` 同名？ | 说明 |
| --- | --- | --- | --- |
| `isolated_log_root`（`autouse=True`） | `:7-9` | 无 | 只影响 `tests/mcp` 子树；`autouse` 不会波及 `tests/backend` 等 |
| `server` | `:12-15` | 无 | 返回 `create_server("http://127.0.0.1:1")` |
| `business_tools` | `:18-25` | 无 | 内层 `discover(client)` 闭包 |

| `tests/conftest.py` 夹具 | 行 | `mcp/tests` 同名？ |
| --- | --- | --- |
| `extension` | `:12-117` | 无 |

结论：**逐名无冲突**，`mcp/tests/conftest.py` 可原样移动到 `tests/mcp/conftest.py`，无需重命名。同名测试文件亦仅 2 个（`test_equipment.py`、`test_runlog.py`，由 `tests/backend` 与 `mcp/tests` 各持一个），因 `--import-mode=importlib` 按 rootdir 相对路径生成模块名（`tests.backend.test_equipment` vs `tests.mcp.domains.equipment.test_equipment`），不会互相覆盖。

**合并后必须注意的 3 点**：

1. `tests/conftest.py` 成为 `tests/mcp/` 的父级 conftest，其**模块级** `from aiohttp import web`（`tests/conftest.py:9`）会在运行 MCP 测试时也被执行。`aiohttp` 属 dev 依赖（`pyproject.toml:29`），当前可导入；若将来 MCP 单独运行时不装 aiohttp 会引入新耦合。
2. `extension` 夹具变为在 MCP 子树内可见，但非 `autouse`，不会被自动触发，行为不变；反之 MCP 的 `isolated_log_root`（autouse）仅作用于其自身目录。
3. `mcp/tests/conftest.py:3` 的 `from astrophoto_mcp.server import create_server` 与 `:4` 的 `from mcp.types import Tool` 需区分处理：前者改新包名（`astrophoto.mcp.server`），后者是**已安装的 mcp SDK**（`.venv/Lib/site-packages/mcp/__init__.py` 存在，`__path__` 指向 site-packages），不受迁移影响。

---

## 4. (d) 测试中硬编码包名 / 路径的位置

### 4.1 `astrophoto_mcp`（40 文件 / 156 行）

- `mcp/tests/**`：31 个文件全体（`mcp/tests/conftest.py:3`、`mcp/tests/runtime/logging/test_runlog.py:6-7,70`、`mcp/tests/runtime/logging/test_http_logging.py:8-9,29`、`mcp/tests/protocol/connection/test_http_sessions.py:7-8,13`、`mcp/tests/runtime/configuration/test_config.py:3`、`mcp/tests/domains/canvas/test_canvas_selection.py:7,68-69,98,111` 等）。
- `tests/` 侧 9 个文件：`tests/packaging/test_api_inventory.py:10`、`tests/packaging/test_contents.py:37-38,75-81`、`tests/packaging/test_mcp_boundary.py:7`、`tests/integration/test_catalog_pagination.py:18`、`tests/integration/test_equipment_api.py`、`tests/integration/test_library_mcp.py`、`tests/integration/test_mcp_runtime.py`、`tests/integration/test_photography_library.py`、`tests/integration/test_unified_asset_removal.py`。
- 迁移后统一替换为新模块路径（`src/astrophoto/mcp/` → `astrophoto.mcp.*`）。**注意语义冲突**：`tests/packaging/test_mcp_boundary.py:27` 目前断言 MCP 源码不得导入 `astrophoto` 或 `astrophoto.*`；迁移后 MCP 自身就在 `astrophoto.mcp` 下，该断言必须改为"禁止导入 `astrophoto` 的业务子包（如 `astrophoto.api`/`astrophoto.assets`…）"，`tests/packaging/test_mcp_boundary.py:23-28` 的 `MCP = ROOT / "mcp/src/astrophoto_mcp"`（`:7`）同步改路径。

### 4.2 `mcp/src`

- `tests/packaging/test_mcp_boundary.py:7`（`MCP = ROOT / "mcp/src/astrophoto_mcp"`）
- `tests/packaging/test_contents.py:30`（leak 参数 `"mcp/src/leaked.py"`、`"mcp/tests/leaked.py"`）
- `tests/packaging/test_contents.py:37-38`（断言 Registry 含 `mcp/src/astrophoto_mcp/server.py`、`.../skills/astrophoto-management/SKILL.md`）
- `tests/packaging/test_contents.py:67-68`（沙箱子进程 `sys.path.insert` 注入 `installed` 与 `installed / "mcp" / "src"`）
- `tests/packaging/test_contents.py:75-81`（沙箱内 `import astrophoto_mcp.server`、`from astrophoto_mcp.runtime.connections import ConnectionRegistry`）

### 4.3 `extension/`

- `tests/packaging/test_contents.py:111-112`（`from extension.core.nodes.registry import NODE_DEFINITIONS`、`from extension.siril.registry import NODE_DEFINITIONS`）
- `tests/packaging/test_contents.py:115-160`（约 40 行 `extension/...` 逐个文件名字面量清单，含 `"extension/__init__.py"`、`"extension/core/*"`、`"extension/siril/*"`，并以 `assert not [name for name in files if name.startswith("extension/siril/frontend")]` 收尾）
- `tests/packaging/test_contents.py:106-107`（注释自述"the migration added an `extension/` package"）
- `tests/packaging/test_frontend_translation_keys.py:37,68`（`extension/siril/frontend/locales/...`、`_used("extension/siril/frontend")`）
- `tests/packaging/test_error_catalog_translations.py:17,28`（`extension/siril/frontend/locales/{locale}/siril.json`、`.../en/siril.json`）
- `tests/packaging/test_mcp_boundary.py:28`（禁导入 `extension`）
- 直接导入：`tests/integration/test_canvas_api.py:17-18`（`from extension.siril import previews`、`from extension.siril.bundle import SirilBundle`）、`tests/backend/test_fits_png.py:10`（`from extension.siril.processing import prepare_fits`）、`tests/nodes/test_registration.py:147-148`（`from extension.siril.command_presentation import PRESENTATION, SEQUENCE_VARIANTS`、`from extension.siril.commands import COMMANDS, catalogue`）、`tests/nodes/test_background.py:11`（模块内 `from extension.siril.nodes.background import background_command`）
- **运行时拼路径**：`tests/backend/test_siril_process_tree.py:70-75` 生成子进程脚本，内容含 `sys.path.insert(0, <project>)` 与 `from extension.siril.process_tree import run_process_tree`；方案 B 后需改为注入 `<project>/src` 并 `from software.siril.process_tree import run_process_tree`。
- **AST 扫描根**：`tests/backend/test_error_catalog.py:8-10` 遍历 `("astrophoto", "extension", "nodes")`。注意根目录**没有** `nodes/` 目录，该项当前即为空扫描；迁移后应改为 `("src/astrophoto", "src/plugin", "src/software", "src/astrophoto/mcp")` 之类，且不要保留 `nodes`。

### 4.4 `frontend/`

- `tests/packaging/test_node_inspector_contract.py:9`（`PREVIEW = ROOT / "frontend/src/node_components/preview"`，用于读 `inspectorSections.ts`/`previewParameters.tsx`）
- `tests/packaging/test_frontend_translation_keys.py:29,60`（`ROOT / "frontend/src/i18n/locales"`、`_used("frontend/src")`）
- `tests/packaging/test_error_catalog_translations.py:11,23,40`（`frontend/src/i18n/locales/{locale}/sidebar.json|assets.json|mcp.json`）
- 迁移后全部变 `src/web/src/...`（或按最终 `src/web` 内部结构）。

### 4.5 `parents[...]`（10 处）

| 位置 | 值 | 迁移后 |
| --- | --- | --- |
| `tests/conftest.py:99` | `parents[1]` | 不变 |
| `tests/packaging/test_document_navigation.py:7` | `parents[2]` | 不变 |
| `tests/packaging/test_node_inspector_contract.py:8` | `parents[2]` | 不变（子路径改 `src/web`） |
| `tests/packaging/test_mcp_boundary.py:6` | `parents[2]` | 不变（子路径改 `src/astrophoto/mcp`） |
| `tests/packaging/test_library_architecture.py:13` | `parents[2]` | 不变（`DOMAINS` 在 `:14` 拼 `astrophoto/assets`、`astrophoto/equipment` → `src/astrophoto/...`） |
| `tests/packaging/test_frontend_translation_keys.py:12` | `parents[2]` | 不变 |
| `tests/packaging/test_error_catalog_translations.py:7` | `parents[2]` | 不变 |
| `tests/packaging/test_contents.py`（经 `scripts.release.ROOT`，`scripts/release.py:19` = `parents[1]`） | 仓库根 | 不变 |
| `tests/library_http_report.py:63` | `parents[1]` | 不变 |
| `tests/host/node_components_smoke.py:17` | `parents[2]` | 必须改（同 §1 第 2 条） |
| `tests/integration/test_photography_library.py:1477` | `parents[2] / "scripts"` | 不变（`scripts/` 留在根） |

> `tests/` 留在根的关键收益：上述 10 处里 9 处保持不变。这也是本方案测试侧改动面小的主因。

### 4.6 `scripts.*` 导入（依赖仓库根在 `sys.path`）

`tests/packaging/test_versions.py:5`、`tests/packaging/test_api_inventory.py:12,117,142`、`tests/packaging/test_contents.py:13`、`tests/nodes/test_registration.py:150`、`tests/integration/test_photography_library.py:1478`。当前靠 `pythonpath = [".", "mcp/src"]`（`pyproject.toml:64`）中的 `"."` 生效——**这是 (e) 的关键风险项**。

---

## 5. (e) `[tool.pytest.ini_options]` 迁移后取值

现状（`pyproject.toml:54-65`）：`minversion = "8.0"`、`testpaths` 四项（`:54-61`）、`markers`（`:62`）、`addopts`（`:63`）、`pythonpath`（`:64`）、`norecursedirs`（`:65`）。

| 键 | 现状 | 迁移后取值 | 理由 / 风险 |
| --- | --- | --- | --- |
| `minversion` | `"8.0"` | 不变 | 与 `pyproject.toml:33` 的 `pytest>=8,<9` 一致 |
| `testpaths` | `tests/nodes`、`tests/packaging`、`tests/backend`、`tests/integration` | 追加 `"tests/mcp"`，其余 4 项不变 | `mcp/tests` 并入 `tests/mcp` 后若无此项，`uv run pytest` 裸跑将不再收集 MCP 用例（当前同样不收集，`pyproject.toml:54-61` 无 `mcp/tests`） |
| `markers` | `host` | 不变 | `tests/integration/test_host_runtime.py:10` 唯一使用点不迁移 |
| `addopts` | `--import-mode=importlib --confcutdir=tests -p mcp` | 保留前两项；`-p mcp` 建议删除 | `--import-mode=importlib` 避免同名文件冲突（§3.3）；`--confcutdir=tests` 在 `tests/mcp` 下仍有效（MCP conftest 在 `tests/` 之内）。`-p mcp` 由 `git log -S` 定位到提交 `fbfffe05`（`git show fbfffe05 -- pyproject.toml` 同时新增 `pythonpath = [".", "mcp/src"]`），用途不明；`.venv` 内 `pytest11` 入口点只有 `anyio`、`platformdirs`，`mcp` 不提供任何 hook，故它是空导入，迁移后随 `mcp/` 目录消失而更无意义 |
| `pythonpath` | `[".", "mcp/src"]` | **`["src", "."]`（不能只用 `["src"]`）** | 若按目标写成 `["src"]`，立即打断两类导入：7 处 `from scripts...`（§4.6）与 `-p tests.library_http_report`（`docs/development.md:126`、`.github/workflows/ci.yml:43`，插件名要求根目录可导入 `tests` 命名空间包）。`"mcp/src"` 被 `"src"` 取代（MCP 已在 `src/astrophoto/mcp`） |
| `norecursedirs` | `["reference", "frontend", "mcp", ".venv", "dist"]` | `["reference", "web", ".venv", "dist", "build"]` 之类，**必须删掉 `"mcp"`** | `norecursedirs` 按**目录基名**匹配。合并后存在 `tests/mcp`，若保留 `"mcp"`，`uv run pytest tests/mcp` 乃至全量递归都会把该目录剪掉（静默收集 0 条）。`"frontend"` 项同理失效（改 `src/web`，但 `testpaths` 已限定范围，可只留 `"reference"`、`.venv`、`dist`）。`build/`、`dist/` 存在于仓库根（`ls` 可见 `build`、`dist`） |
| `confcutdir`（在 `addopts` 内） | `tests` | 不变 | 仍需阻止向上加载更外层 conftest；`tests/mcp/conftest.py` 位于 `tests/` 内，会被正常加载 |
| `[tool.mypy] files` | `"."`（`:68`） | 建议改 `["src", "tests", "scripts", "__init__.py"]` | 非 pytest 配置，但 `files = "."` 会连 `reference/` 一起检查；迁移是顺手收敛的时机 |
| `[tool.ruff] src` | `["nodes", "mcp/src", "tests"]`（`:84`） | `["src", "tests"]` | 与任务给定一致。注意现值里的 `"nodes"` 是**不存在的目录**（仓库根无 `nodes/`），属可删的死项；`"mcp/src"` 由 `"src"` 覆盖 |
| `[tool.ruff] extend-exclude` | `["reference", ".agents", ".codegraph"]`（`:86`） | 不变 | 无迁移影响 |

### 5.1 需要同步 CI 的位置（`.github/workflows/ci.yml`，均以工作树为准）

| 行 | 现值 | 迁移后 |
| --- | --- | --- |
| `:36` | `uv run ruff check astrophoto extension mcp/src mcp/tests scripts tests __init__.py` | `uv run ruff check src scripts tests __init__.py` |
| `:38` | `uv run pytest tests/nodes tests/backend` | 不变 |
| `:42-44` | `uv run python -m pytest tests/integration -m "not host" -p tests.library_http_report --library-http-report ...` | 命令不变，但**依赖 `pythonpath` 含 `"."`**（`-p tests.library_http_report` 需要 `tests` 可导入） |
| `:53` | `uv run pytest tests/packaging` | 不变 |
| `:55` | `uv run pytest mcp/tests` | `uv run pytest tests/mcp` |
| `:29-35,57-62` | `pnpm -C frontend ...`、`scripts/release.py` | 前端命令改 `-C src/web`；`scripts/release.py` 需 `allowed_roots` 覆盖 `src`（`scripts/release.py:120` 现为 `{"astrophoto", "extension", "js", "locales", "mcp"}`，`:130-136` 的 mcp/extension 分支同步重写）——超出本报告范围，见 §6 未核实 5 |

同源的文档/脚本硬编码（也需同步，均属本轮迁移的连带清单）：

- `docs/development.md:96-99,102,126,172,215-218`（`uv run pytest mcp/tests`、`tests.library_http_report`）
- `docs/development.md:17,91-92,179`（`frontend/tests/`、`frontend/scripts/`）
- `mcp/README.md:11`（`uv run pytest mcp/tests`；该文件被 `tests/packaging/test_document_navigation.py:8` 作为 ENTRYPOINT 校验存在）
- `scripts/test_performance_report.py:22`（`(ROOT / "tests").rglob` + `(ROOT / "mcp/tests").rglob` → 后者应删除或改 `tests/mcp`）
- `scripts/check_node.py:63-83`（`tests/nodes/...`、`tests/backend/test_siril_*.py` 字面量，路径不变，无需改）

---

## 6. 未核实与风险

1. **【未核实】** `addopts = "... -p mcp"`（`pyproject.toml:63`）的真实意图。仅确认：来自提交 `fbfffe05`；`mcp` 不是 pytest 插件（`.venv` 内 `pytest11` 仅 `anyio`/`platformdirs`）；`import mcp` 解析到 site-packages 的 SDK。删除属低风险清理，但删除前未运行测试验证，故列为待确认。
2. **风险（高）**：`pythonpath` 若严格按"只留 `src`"实施，7 处 `from scripts...` 与 `-p tests.library_http_report` 会当场失败；CI 的 `:42-44` 与 `docs/development.md:126` 都依赖后者。
3. **【未核实】** 合并后 `tests/conftest.py:114-117` 的 `sys.modules` 前缀清理是否仍能"清除上一测试的 mock 宿主导入"。方案 B 下子模块以顶层名（`astrophoto.*`/`plugin.*`/`software.*`）进入 `sys.modules`，仅删 `astrophoto_extension_test.*` 不再覆盖它们；是否需要在 teardown 显式清理新前缀，取决于新 `__init__.py` 的注入方式，未实测。
4. **风险（中）**：`tests/packaging/test_contents.py:110-161` 是"逐文件名"的 Registry 内容断言（含 `extension/` 前缀扫描与 `definition.load.__module__`/`definition.backend.__module__` 反推路径，`:144-145`）。方案 B 改变所有模块的 `__module__`，这段断言需要成组重写而非替换前缀；`tests/packaging/test_contents.py:33`（`parts[0]` 不得为 `frontend`/`tests`/`reference`/`benchmark`）也需加 `src` 相关预期。
5. **跨报告依赖**：`scripts/release.py:110-136`（`allowed_roots`、mcp/extension 分支）与 `scripts/api_inventory.py`、`scripts/node_locales.py` 的路径假设不在本报告核实范围，但它们决定 `tests/packaging` 能否通过。
6. **【未核实】** `tests/integration/test_equipment_api.py`、`test_library_mcp.py`、`test_mcp_runtime.py`、`test_photography_library.py`、`test_unified_asset_removal.py` 中 `astrophoto_mcp` 的具体行号未逐一展开（`rg -c` 仅给出文件级命中），改动时需逐文件确认是否含字符串形式的模块名（如 `monkeypatch` 目标、子进程脚本）。
7. **观察**：`tests/backend/test_error_catalog.py:10` 的 `"nodes"` 与 `pyproject.toml:84` 的 `"nodes"` 都指向不存在的根目录，属迁移前既有死项，建议一并删除而非原样搬运。
