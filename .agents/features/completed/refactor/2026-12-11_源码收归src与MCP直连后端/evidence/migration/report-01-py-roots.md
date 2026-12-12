# 报告 01：Python 包根与路径解析盘点（方案 B）

基线：当前工作树（HEAD `105ae959`）**含未提交修改**：`README.md`、`docs/development.md`、`js/assets/main.css`、`js/main.js`、`scripts/start_astrophoto_dev_host.ps1`（`git status --porcelain` 实测）。本报告全部结论基于工作树内容，不含 `git stash` 前状态。

只读盘点范围：`astrophoto/`、`extension/`、`mcp/`、`tests/`、`scripts/`、`benchmark/`、`__init__.py`、`pyproject.toml`、`frontend/` 中与路径解析相关的点。`reference/`、`dist/`、`build/`、`frontend/node_modules/` 未纳入。

规模（`find … -name '*.py' | wc -l`）：`astrophoto` 174、`extension/core` 10、`extension/siril` 93、`mcp/src/astrophoto_mcp` 69、`mcp/tests` 31、`tests` 143、`scripts` 10、`benchmark` 2、`frontend` 1。

---

## 1. 现状导入根与配置

| 机制 | 证据 | 方案 B 后 |
| --- | --- | --- |
| pytest 导入根 | `pyproject.toml:64` `pythonpath = [".", "mcp/src"]` | `["src"]` |
| ruff 源码根 | `pyproject.toml:84` `src = ["nodes", "mcp/src", "tests"]` | `["src", "tests"]`（`nodes` 目录在当前工作树不存在，属历史残留） |
| pytest 收集范围 | `pyproject.toml:56-61` `testpaths`（不含 mcp） | 需加入 `tests/mcp` |
| pytest 排除目录 | `pyproject.toml:65` `norecursedirs = [..., "mcp", ...]` | 见风险 R6（`"mcp"` 模式会命中 `tests/mcp`） |
| pytest addopts | `pyproject.toml:63` `-p mcp` | 未核实其用途；实测 `python -c "import mcp"` → `.venv\Lib\site-packages\mcp\__init__.py`（即 PyPI `mcp`，与 `mcp/` 目录无关） |
| 宿主加载 | `nodes.py:2271` 以 `os.path.join(module_path, "__init__.py")` 定位入口；`nodes.py:2264` 模块名为绝对路径（`module_path.replace(".", "_x_")`） | 根 `__init__.py` 保留，身份不变 |

实测结论（重要）：`importlib.util.spec_from_file_location` 对 `__init__.py` 会填充 `submodule_search_locations`（实测 `search == ['...\\ComfyUI_AstroPhoto']`），因此现状 `__init__.py` 的相对导入 `.astrophoto` 可用；一旦 `astrophoto` 移入 `src/`，相对导入失效，必须改为 `sys.path` 注入 `src` + 绝对导入。

---

## 2. (a) 按目录深度回溯仓库根的位置

### 2.1 会随迁移改变 N 的位置（必须改）

| 文件:行 | 当前表达式 | 当前 N | 目标 N | 用途 |
| --- | --- | --- | --- | --- |
| `astrophoto/core/config.py:29` | `parents[2] / "pyproject.toml"` | 2 | 3 | `load_config()` 读 `[project]` 的 name/version 作为 `AppConfig` |
| `astrophoto/host/mcp_runtime.py:151` | `parents[2] / "mcp" / "src"` | 2 | 见下 | 启动 MCP 前把 `mcp/src` 插入 `sys.path` |
| `astrophoto/host/mcp_runtime.py:185` | `parents[2] / "requirements.txt"` | 2 | 3 | 依赖缺失时构造 PowerShell 修复命令（`_powershell_repair_command`） |
| `tests/host/node_components_smoke.py:17-19` | `parents[2]` → `root`，`sys.path.insert(0, str(root.parent))`，`import_module(f"{root.name}.astrophoto.…")` | 2 | 语义失效 | 把 `custom_nodes/` 加入 sys.path 后按包名导入 `astrophoto.workflow.node_definition`；迁移后 `astrophoto` 不再属于 `<repo>.astrophoto` |

`mcp_runtime.py:151` 的目标形态不是改 N，而是**整块删除**：`src/astrophoto/mcp/` 与 `astrophoto` 同处 `src` 导入根，直接把 `mcp_runtime.py:154-155` 改为 `from astrophoto.mcp.server import create_http_app` / `from astrophoto.mcp.runtime.connections import ConnectionRegistry`，并同步 `mcp_runtime.py:180` 的错误判定前缀 `"astrophoto_mcp"` → `"astrophoto.mcp"`。

### 2.2 N 不变（路径层级恰好抵消）的位置

| 文件:行 | 表达式 | 迁移后 N | 说明 |
| --- | --- | --- | --- |
| `mcp/src/astrophoto_mcp/__init__.py:6` | `parents[3] / 'pyproject.toml'` | 3（不变） | 现 `mcp/src/astrophoto_mcp/__init__.py` 的 `parents[3]`＝仓库根；迁到 `src/astrophoto/mcp/__init__.py` 后 `parents[3]` 仍是仓库根，表达式可原样保留（`src`→`astrophoto`→`mcp`→根） |
| `tests/conftest.py:99` | `parents[1]` | 1 | `tests/` 留在根，`root` 仍是仓库根，用于 `spec_from_file_location(..., root / "__init__.py", submodule_search_locations=[str(root)])` |
| `tests/packaging/test_mcp_boundary.py:6`、`test_library_architecture.py:13`、`test_frontend_translation_keys.py:12`、`test_error_catalog_translations.py:7`、`test_document_navigation.py:7`、`test_node_inspector_contract.py:8` | `parents[2]` | 2 | `tests/packaging/*` → 根 |
| `tests/backend/test_error_catalog.py:8` | `parents[2]` | 2 | 同上 |
| `tests/library_http_report.py:63` | `parents[1] / "docs/api/inventory.json"` | 1 | 报告脚本 |
| `tests/integration/test_photography_library.py:1477` | `parents[2] / "scripts"` | 2 | `monkeypatch.syspath_prepend` 以便导入 `scripts.*` |
| `tests/backend/test_siril_process_tree.py:69` | `os.path.dirname(__file__)/../..` | — | 拼 root 写进子进程脚本 |
| `scripts/api_inventory.py:22`、`check_node.py:12`、`node_locales.py:11`、`release.py:19`、`render_api_reference.py:9`、`test_performance_report.py:16` | `parents[1]` | 1 | `ROOT`；脚本留在根，N 不变，但 `ROOT` 用法需改（见 2.3） |
| `benchmark/performance/preview_common.py:18`、`preview_half.py:21` | `parents[2]` | 2 | `ROOT`；`preview_common.py:103` 把它当 `PYTHONPATH` 传给子进程 |

### 2.3 N 不变但语义必须改的 sys.path / 相对路径插入点

| 文件:行 | 现状 | 迁移后 |
| --- | --- | --- |
| `scripts/seed_equipment_fixture.py:13` | `sys.path.insert(0, parents[1])` 后 `from astrophoto…`（14-19 行） | 需插入 `ROOT / "src"` |
| `scripts/release.py:20-21` | 把 `ROOT` 插入 sys.path | 依赖 `extension.core`（77 行）与 `astrophoto`，需改插入 `ROOT/"src"` 并把导入改为 `plugin` / `software.siril` |
| `benchmark/performance/preview_common.py:103` | `"PYTHONPATH": str(ROOT)` | 需 `str(ROOT / "src")`（子进程导入 `astrophoto`） |
| `tests/packaging/test_contents.py:67-68` | `sys.path.insert(0, installed)` + `installed/"mcp"/"src"` | 打包布局改变后需改为 `installed` + `installed/"src"` |
| `tests/packaging/test_contents.py:30,37-38` | 断言 `mcp/src/astrophoto_mcp/server.py`、`mcp/src/astrophoto_mcp/skills/astrophoto-management/SKILL.md` 在包内 | 路径需重算 |

---

## 3. (b) `astrophoto` 内部是否存在绝对自导入

实测 **0 处**：

- `rg -n "^\s*(from|import)\s+astrophoto(\.|\s|$)" astrophoto` → 0 行。
- 唯一命中 `astrophoto` 前缀的是跨包导入 `astrophoto/host/mcp_runtime.py:154-155` 的 `astrophoto_mcp`（2 行），属于 MCP 包导入，不是自导入。

因此 `astrophoto/` 内部可用 143 个文件级相对导入（`rg -c "^\s*from \." astrophoto | wc -l`＝143）原样搬迁，**目录整体改名不影响内部导入**，唯一例外是 `astrophoto/host/extension.py:11` 的跨包相对导入（见 4.2）。

---

## 4. (c)(d) 指向仓库根其他文件 / 跨包导入的清单

### 4.1 指到仓库根其他文件（pyproject.toml / requirements.txt / js / locales）

| 文件:行 | 目标 | 迁移后是否需改 |
| --- | --- | --- |
| `astrophoto/core/config.py:29` | `pyproject.toml`（`[project].name/version`） | 需改 N（2→3） |
| `astrophoto/host/mcp_runtime.py:185` | `requirements.txt` | 需改 N（2→3） |
| `mcp/src/astrophoto_mcp/__init__.py:6` | `pyproject.toml`（`[project].version`） | N 不变 |
| `__init__.py:5` | `WEB_DIRECTORY = "./js"` | 不变（见 6） |
| `pyproject.toml:52` | `[tool.comfy] includes = ["js", "locales"]` | 不变 |
| `scripts/node_locales.py:11-12` | `ROOT / "locales/zh"` | 不变（`locales/` 不动） |
| `frontend/vite.config.mts:44-46,91,107` | `../extension/siril/frontend/locales`、入口 `../extension/frontend-entry.ts`、`outDir: '../js'` | 需改（前端报告范围） |
| `frontend/tsconfig.json:26` | `include` 含 `../extension/**/*.ts` | 需改（前端报告范围） |
| `scripts/release.py:107-121` | 打包允许根 `{"astrophoto","extension","js","locales","mcp"}`、`mcp/src/astrophoto_mcp/...`、`extension/core`/`extension/siril` 仅 `.py` | 需整体重写为 `src/**` 布局 |
| `.comfyignore:19-31` | `extension/*`、`mcp/*` 的逐层白名单 | 需整体重写 |

`astrophoto/` 内部**没有**任何对 `js/`、`locales/`、`frontend/` 的路径解析（按 `rg` 检索 `js`/`locales` 于 `astrophoto` 无命中）。

### 4.2 `astrophoto` → 包外

| 位置 | 形式 | 说明 |
| --- | --- | --- |
| `astrophoto/host/extension.py:11` | `from ...extension.core.bundle import node_types as core_node_types` | 唯一 `astrophoto → extension` 依赖，包级循环（`extension/core/bundle.py:5` 反向依赖回 `...astrophoto.host.scientific_node`）。目标布局下需改为 `from plugin.bundle import node_types` |
| `astrophoto/host/mcp_runtime.py:154-155` | `from astrophoto_mcp.server import create_http_app`、`from astrophoto_mcp.runtime.connections import ConnectionRegistry` | 函数内延迟导入；目标：`astrophoto.mcp.*` |
| `astrophoto/host/mcp_runtime.py:180` | 字符串前缀 `"astrophoto_mcp"` | 用于 `ModuleNotFoundError.name` 判定 `CODE_MISSING` |

### 4.3 `extension/` → `astrophoto`（共 17 条绝对导入 + 18 条相对导入）

- `extension/core/_dependencies.py:8` 判定 `__package__ == "extension.core"`，之后 9-13 行 5 条绝对导入；`else` 分支 15-19 行 5 条 `...astrophoto` 相对导入。文件 docstring（1-6 行）说明这是"唯一解析两个包根的位置"。
- `extension/siril/_dependencies.py:9` 判定 `__package__ == "extension.siril"`，10-21 行 12 条绝对导入；23-34 行 12 条 `...astrophoto` 相对导入。
- `extension/core/bundle.py:5` `from ...astrophoto.host.scientific_node import ScientificNode`。
- 其余 `extension/**` 只通过 `from ._dependencies import …` 间接使用（如 `extension/siril/bundle.py:3`、`extension/core/nodes/collect_result.py:3`），无其它直连点。

方案 B 关键结论：`sys.path` 恒含 `src`，绝对导入在宿主与 pytest 两种加载路径下都成立，两个 `_dependencies.py` 的双分支（含 `__package__` 判定与 12/5 条相对导入）应整体删除，只留绝对导入；否则 `...astrophoto` 在 `src/plugin`、`src/software/siril` 下会越界（`...` 已越过顶层包）。

### 4.4 `mcp/` → 包外

**0 处**，且由测试强制：`tests/packaging/test_mcp_boundary.py:27-28` 断言 MCP 源码不得导入 `astrophoto*` 或 `extension*`。

⚠ 该断言与方案 B 直接冲突：`mcp` 包改名为 `src/astrophoto/mcp` 后，其内部导入必须写成 `astrophoto.mcp.*`，第 27 行必然失败（详见风险 R1）。

### 4.5 `tests/` / `scripts/` / `benchmark/` → 被测包

导入语句行数（`rg -n '^\s*(from|import) (astrophoto|astrophoto_mcp)\b'`）：`tests` 636、`mcp` 117、`extension` 17、`scripts` 8、`benchmark` 9、根 `__init__.py` 0。

- 导入 `astrophoto.*` 的测试文件：`tests/backend/*`（约 88 个）、`tests/integration/*`（约 24 个）、`tests/nodes/test_extract_failures.py:7-10`、`test_rgb_composition.py:40`、`tests/packaging/test_library_architecture.py:10`、`test_error_catalog_translations.py:5`、`test_node_inspector_contract.py:6`、`tests/library_http_report.py:14`。这些**写法不变**，只需 `pythonpath = ["src"]` 生效。
- 导入 `extension.*` 的测试与脚本（迁移后需改 `plugin.*` / `software.siril.*`）：`tests/integration/test_canvas_api.py:17-18`、`tests/integration/test_siril_api.py:15-17,24,84,283`、`tests/nodes/test_registration.py:147-148`、`tests/nodes/test_background.py:11`、`tests/nodes/test_rgb_composition.py:39`、`tests/packaging/test_contents.py:111-112`、`scripts/node_locales.py:7-9`、`scripts/check_node.py:10`、`scripts/api_inventory.py:20`、`scripts/release.py:77`。
- 通过宿主包名间接导入：`tests/conftest.py:100-103` 以 `astrophoto_extension_test` 名字加载根 `__init__.py`；`tests/nodes/test_sources.py:16,64-65`、`tests/integration/test_node_components.py:132,233,292` 用 `importlib.import_module(f"{module.__name__}.extension.core.nodes…")` 取模块。根 `__init__.py` 改用绝对导入后，`astrophoto` 会以顶层名进入 `sys.modules`，`astrophoto_extension_test.astrophoto.*` 不再存在（见风险 R3）。

---

## 5. (e) 各 `__init__.py` 内容与导出面

| 文件 | 行数 | 内容 | `__all__` |
| --- | --- | --- | --- |
| `__init__.py` | 14 | docstring；`from .astrophoto.host.extension import AstroPhotoExtension`；`WEB_DIRECTORY = "./js"`；`comfy_entrypoint()` 内延迟导入 `.extension.siril.bundle.SirilBundle` | `["comfy_entrypoint", "WEB_DIRECTORY"]` |
| `extension/__init__.py` | 1 | 仅 docstring | 无 |
| `extension/core/__init__.py` | 1 | 仅 docstring | 无 |
| `extension/core/nodes/__init__.py` | 1 | 仅 docstring | 无 |
| `extension/siril/__init__.py` | 1 | 仅 docstring | 无 |
| `extension/siril/nodes/__init__.py` | 1 | 仅 docstring | 无 |
| `astrophoto/__init__.py` | 1 | 仅 docstring（"导入本包不执行初始化"） | 无 |
| `astrophoto/api|assets|core|equipment|host|system|workflow` + 叶子包（`assets/*`、`equipment/*`、`workflow/*`）共 20 个 | 1 | 仅 docstring | 无 |
| `astrophoto/assets/imports/__init__.py` | 3 | docstring + `MAX_FILES = 10_000` | 无 |
| `astrophoto/database/__init__.py` | 5 | `from .manager import DatabaseManager`（**重导出**） | `["DatabaseManager"]` |
| `astrophoto/storage/__init__.py` | 5 | `from .runtime import StorageRuntime`（**重导出**） | `["StorageRuntime"]` |
| `mcp/src/astrophoto_mcp/__init__.py` | 7 | 读 `parents[3]/pyproject.toml` 得 `__version__` | 无 |
| `mcp/src/astrophoto_mcp/tools/library/__init__.py` | 17 | 5 个子注册函数聚合成 `register_library(server, client, origins=None)` | 无 |
| `mcp/src/astrophoto_mcp/{api,api/equipment,api/library,api/projects,operations,…,protocol,runtime,tools,schemas}` 共 11 个 | 1 | 仅 docstring | 无 |

- `extension/core/_dependencies.py:23-26`、`extension/siril/_dependencies.py:36-39` 各自声明 `__all__`（14 / 19 个名字），是包外唯一稳定导出面。
- `src/__init__.py` 为新增文件；现有代码无 `import src` 需求，但根 `__init__.py` 注入 `sys.path` 后 `src` 会成为可导入包名，注意不得出现 `src.astrophoto` 与 `astrophoto` 双重模块身份（风险 R4）。

---

## 6. (f) 宿主 `nodes.py` 对目录结构的硬约束

文件：`C:/Users/Administrator/Desktop/WorkSpace/ComfyUI-0.46.0/nodes.py`（宿主，非本仓库）。

1. `nodes.py:2368-2396`：只遍历 `custom_nodes` 的**直接子项**（`os.listdir` + `os.path.join(custom_node_path, possible_module)`），文件或目录都要判 `os.path.isfile`/后缀，`.disabled` 后缀跳过。→ 扩展必须保持"根目录下直接是 `__init__.py` 的单一目录"形态，`src/` 只能是其内部子目录。
2. `nodes.py:2264-2276`：`sys_module_name = module_path.replace(".", "_x_")`，`module_spec = spec_from_file_location(sys_module_name, os.path.join(module_path, "__init__.py"))`。→ 入口固定为 `<pack>/__init__.py`；模块名是绝对路径派生值，**不能**用 `from custom_nodes_X import ...` 之类主动导入，故根 `__init__.py` 只能靠 `sys.path` 注入 + 绝对导入访问子包。
3. `nodes.py:2298-2302`：`WEB_DIRECTORY` 相对 `module_dir`（即扩展根）解析，且目录必须存在。→ `WEB_DIRECTORY = "./js"` 在根 `__init__.py` 保留即可，`js/` 不移动。
4. `nodes.py:2316-2345`：V3 路径要求入口暴露可调用 `comfy_entrypoint`，返回值须是 `ComfyExtension` 实例，随后 `await extension.on_load()` 与 `get_node_list()`。
5. `nodes.py:2347`：既无 `NODE_CLASS_MAPPINGS` 也无 `comfy_entrypoint` 时整个包被跳过并告警。当前根 `__init__.py` 只提供 `comfy_entrypoint`。
6. `app/governance.py` 的 `pack_module_spec`（自定义节点策略下用 `_SourceOnlyLoader`，不读字节码）只在策略开启时替换 loader，不改变上述路径约定。

---

## 7. 风险与待确认

- **R1（阻塞）** `tests/packaging/test_mcp_boundary.py:27-28` 明确禁止 MCP 源码导入 `astrophoto*`；`src/astrophoto/mcp` 方案下内部导入必然是 `astrophoto.mcp.*`。需把断言改为"允许 `astrophoto.mcp.*`，仍禁止 `astrophoto.<其他域>`、`extension.*`、`plugin.*`、`software.*`"，否则该测试必失败。
- **R2（阻塞）** `tests/packaging/test_library_architecture.py:14` 硬编码 `ROOT / "astrophoto/assets"`、`:54` 硬编码前缀 `"astrophoto.database."`；文件移动后 `path.relative_to(ROOT)` 得到 `src/astrophoto/...`，`:48` 生成的 persistence 名与 `:54` 的前缀不再一致，需同步更新。`tests/packaging/test_contents.py:30,37-38,111-139`、`scripts/release.py:78-121`、`.comfyignore` 同属打包契约，必须与移动同批修改。
- **R3** `tests/conftest.py:99-107` 以 `astrophoto_extension_test` 加载根 `__init__.py`；根改用绝对导入后，`astrophoto` 成为顶层模块，`tests/nodes/test_sources.py:64-65`、`tests/integration/test_node_components.py:132,233,292` 的 `f"{module.__name__}.astrophoto…"`/`….extension.core…` 导入路径全部失效，需改为顶层名。
- **R4** `src/__init__.py` 新增后，`src` 自身成为可导入包；任何 `import src.astrophoto` 都会造成与 `astrophoto` 并存的第二份模块对象（`astrophoto.database` 的单例语义、`sys.modules` 键、patch 目标都受影响）。建议在评审中显式约定"只允许绝对导入 `astrophoto.*`"。ruff `src = ["src","tests"]` 后 `isort` 风格的第一方判定也依赖此约定。
- **R5** `extension/siril` "内部零改动" 与 `_dependencies.py` 现状冲突：`extension/siril/_dependencies.py:9` 的 `__package__ == "extension.siril"` 判定与 23-34 行的 `...astrophoto` 相对导入在 `src/software/siril` 下必然要改（`extension/core/_dependencies.py:8,15-19` 同理）。若"零改动"指"不重命名内部模块、不拆文件"，则只改这两个 `_dependencies.py` 与 `bundle.py` 的相对导入即可；该口径**未核实**，需确认。
- **R6** `pyproject.toml:65` `norecursedirs` 含模式 `"mcp"`；`tests/mcp` 的目录名会命中该模式，`pytest`（从根递归 `tests/`）会跳过它，`pytest tests/mcp` 显式指定则不受影响。同时 `pyproject.toml:63` 的 `-p mcp` 会在 `pythonpath=["src"]` 下解析到 site-packages 的 `mcp`（已实测），与目录迁移无直接冲突但需一并复核。
- **R7** `astrophoto_mcp` 改名带来大量机械改动：全仓 166 行引用 `astrophoto_mcp`（`mcp` 117、`tests` 26、`scripts` 4 等），且 `mcp/src/astrophoto_mcp/skills/astrophoto-management/SKILL.md` 的位置被 `mcp/src/astrophoto_mcp/server.py:29`（`Path(__file__).with_name("skills")`，与文件同目录，随包移动安全）和 `scripts/release.py:104`（硬编码 `mcp/src/astrophoto_mcp/skills/...`）同时引用；后者需改。
- **R8** `astrophoto/software/` 是工作树中的空目录（`git ls-files astrophoto/software` 无输出）；`src/software/siril` 与之同名不同层，且 `astrophoto/software/*.py` 从未被导入（`from .software import SoftwareService` 指向 `extension/siril/software.py`）。建议迁移时确认该空目录应删除，避免与 `src/software/` 混淆。
- **R9（未核实）** `frontend/`→`src/web/` 与 `extension/frontend-entry.ts`→`src/web/frontend-entry.ts` 会改变 vite `ROOT` 相对关系（`frontend/vite.config.mts:44-46,91,107`、`frontend/tsconfig.json:26`、`frontend/package.json` lint 脚本 `cd .. && eslint … extension`）。本报告只记录引用点，具体方案不在 Python 包根范围，需前端报告确认。
