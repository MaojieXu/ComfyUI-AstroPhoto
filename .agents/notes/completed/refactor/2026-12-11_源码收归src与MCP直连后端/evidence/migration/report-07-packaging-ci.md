# report-07 测试与发布：tests/packaging、release.py、.comfyignore、CI、API 清单

范围：`tests/packaging/`、`scripts/release.py`、`scripts/api_inventory.py`、`docs/api/inventory.json`、`.comfyignore`、`pyproject.toml`、`.github/workflows/`。全部只读命令（`ls`/`find`/`cat -n`/`rg`/`git status`，以及用 `pathspec` 在内存中验证 pattern 语义），未修改、未移动、未新建任何仓库文件（本报告除外）。

## 0. 前提与基准

- HEAD = `105ae959`。工作树有 5 个未提交修改（`git status --short`）：`README.md`、`docs/development.md`、`js/assets/main.css`、`js/main.js`、`scripts/start_astrophoto_dev_host.ps1`。**本报告一切结论以工作树为准**；其中 `js/` 与 `README.md` 只影响内容断言（`js/main.js` 导出名、文档链接），不影响本报告的路径结论。
- 迁移布局（方案 B，已定）见 `plan-01-src-migration.md:5-24`。本报告按该布局给出**必须同批修改的三处一致性点**：`.comfyignore` → `scripts/release.py::registry_files` → `scripts/release.py::check_registry`，外加断言它们的 `tests/packaging/test_contents.py`。
- 现状导入根：`pyproject.toml:64` `pythonpath = [".", "mcp/src"]`；`pyproject.toml:84` `src = ["nodes", "mcp/src", "tests"]`（`nodes` 已是陈旧目录名）；`pyproject.toml:65` `norecursedirs` 含 `frontend`、`mcp`。目标：`pythonpath = ["src"]`、`src = ["src", "tests"]`、`norecursedirs` 去掉 `mcp`/`frontend` 改列 `src/web`。

## (a) tests/packaging 每个文件的职责与断言判定依据

判定依据分三类：**L**＝字面路径/文件名字符串，**P**＝代码里拼出的路径前缀，**I**＝导入名/模块名。

| 文件 | 职责 | 判定依据（L/P/I） |
|---|---|---|
| `test_contents.py`（166 行） | 发行构件内容、漏包/多包、内置 HTTP+前端可加载 | L+P+I，见 (b) |
| `test_api_inventory.py`（183 行） | HTTP/MCP 运行时定义与 `docs/api/inventory.json` 漂移 | L（`docs/api/inventory.json`、`docs/api/http/contracts.md`、`docs/api/mcp/*.md`）+ I（`astrophoto_mcp.server`、`scripts.api_inventory`） |
| `test_library_architecture.py`（91 行） | 领域层不得依赖 DB/aiohttp，写操作在 `*writes.py` | P：`test_library_architecture.py:14` `DOMAINS = (ROOT/"astrophoto/assets", ROOT/"astrophoto/equipment")`；`:48` 用 `path.relative_to(ROOT)` 拼出 `astrophoto.assets.library.queries.` 之类的模块前缀与 `:54` 的元组比较 → **迁移后 `astrophoto.database.` 前缀判断仍成立（因为导入名不变），但 `persistence` 前缀会退化成 `src.astrophoto...`，断言静默失效**，必须改 `:14` |
| `test_document_navigation.py`（103 行） | 文档链接、Feature 目录规范、退役路径不复现 | L：`:8` `ENTRYPOINTS` 含 `mcp/README.md`、`benchmark/README.md`；`:86-90` 退役路径清单；`:92` `docs/architecture/*2026-11-27.md` |
| `test_error_catalog_translations.py`（42 行） | 后端/MCP 错误码都有中英文本 | L+I：`:11`、`:23`、`:40` `frontend/src/i18n/locales/{en,zh}/*.json`；`:17`、`:28` `extension/siril/frontend/locales/...`；`:33` `astrophoto/host/mcp_runtime.py` + `from astrophoto.core.error_catalog import ERRORS` |
| `test_frontend_translation_keys.py`（71 行） | 字面 i18n key 必须在所属字典存在 | L：`:29`、`:37`、`:60`、`:68` 的 `frontend/src`、`extension/siril/frontend`、`locales/{locale}/main.json` |
| `test_node_inspector_contract.py`（21 行） | 预览节点常量与前端渲染器一致 | L+I：`:6` 导入 `astrophoto.workflow.preview.definition`；`:9` `PREVIEW = ROOT/"frontend/src/node_components/preview"` |
| `test_versions.py`（19 行） | `pyproject.toml` 版本与 tag 同步 | I：`from scripts.release import ROOT, check_versions, sync_version`；不涉路径布局 |
| `test_mcp_boundary.py`（37 行） | MCP 源码不得导入 `astrophoto`/`extension`；sqlite 只允许任务索引 | L+I，见 (b) |

## (b) test_contents.py 与 test_mcp_boundary.py 全文要点与字面路径断言

### b.1 `tests/packaging/test_contents.py`

结构：`shared_registry` module 级 fixture（`:16-18` 调用 `build_registry()` 真打一次 zip）＋ 5 个测试。

`test_local_observation_data_is_excluded_from_registry_and_git`（`:21-27`）：用 `pathspec.gitwildmatch` 读 `.comfyignore` 与 `.gitignore`，断言 `测试数据/observation/frame.fit` 被忽略（`:26`），并断言 `registry_files()` 无 `测试数据/` 前缀（`:27`）。迁移不改这两条。

`test_registry_archive`（`:30-43`），四参数化泄漏名（`:30`）：
```
["mcp/src/leaked.py", "mcp/tests/leaked.py", "astrophoto/databases/assets.db", "astrophoto/.astrophoto/config/settings.json"]
```
断言：
- `:33` `Path(name).parts[0] in {"reference","frontend","tests","benchmark"}` 不得出现在 `registry_files()`。**迁移后 `frontend` 已不存在（源码进 `src/web`），该分支变成永真；必须改成 `parts[0] in {"reference","tests","benchmark"}` 且增加 `not name.startswith("src/web/")`**。
- `:37` `"mcp/src/astrophoto_mcp/server.py" in names` → `"src/astrophoto/mcp/server.py"`。
- `:38` `"mcp/src/astrophoto_mcp/skills/astrophoto-management/SKILL.md"` → `"src/astrophoto/mcp/skills/astrophoto-management/SKILL.md"`。
- `:39` `"locales/zh/main.json"` 不变。
- `:40-43` 往 zip 追加泄漏文件后必须抛 `ValueError("Unexpected Registry ...")`；四个 leak 值全部要换成新布局下等价物，建议 `src/astrophoto/mcp/leaked.py`、`src/web/src/leaked.py`、`src/astrophoto/databases/assets.db`、`src/astrophoto/.astrophoto/config/settings.json`（后者依赖 `.comfyignore:60` 的 `.astrophoto/` 与 `release.py:125` 的 `private` 集合，两条任一命中即可）。

`test_registry_loads_library_http_and_declares_its_validator`（`:46-94`）：解压 Registry 到临时目录，校验 `requirements.txt` 与 `pyproject.toml` 依赖一致（`:52-55`），再在 `-I` 隔离子进程里跑内联 `smoke`（`:58-93`）。字面路径/导入名断言：
- `:68` `sys.path.insert(0, str(installed / "mcp" / "src"))` → `str(installed / "src")`；`:67` 的 `installed` 根仍需保留（`astrophoto.api` 与 `astrophoto.mcp` 同在 `src/` 下，两个 path 条目会合并成一条）。
- `:71` 伪造 `astrophoto-mcp` 分发缺失（`reject_old_distribution`）——迁移后 `astrophoto.mcp.__init__` 若改用 `astrophoto.core.config` 读版本，这条仍有意义，保留。
- `:75` `import astrophoto_mcp.server` → `import astrophoto.mcp.server`；`:76` `astrophoto_mcp.__version__` 对应改；`:77` `Path(astrophoto_mcp.server.__file__).is_relative_to(installed)` 改同。
- `:80` `from astrophoto_mcp.runtime.connections import ConnectionRegistry` → `from astrophoto.mcp.runtime.connections import ConnectionRegistry`；`:81` `create_http_app(...)` 调用不变。
- `:82-92` 的 `astrophoto.api`/`astrophoto.storage` 与路由集合断言（`direct-imports`、`equipment` 的 POST/DELETE 存在、PATCH 不存在）**不随布局变化**。

`test_built_frontend_external_urls_preserve_proxy_prefix`（`:97-102`）：读 `js/main.js`，断言唯一外部导入是 `"../../scripts/app.js"` 且 `urljoin` 后落在 `/proxy/scripts/`。`js/` 不动 → 不变；但它约束了前端 `outDir` 必须是仓库根 `js/`。

`test_registry_archive_ships_core_siril_and_node_components_runtime`（`:110-165`）：
- `:111-112` `from extension.core.nodes.registry import NODE_DEFINITIONS`、`from extension.siril.registry import NODE_DEFINITIONS` → `from plugin.nodes.registry import ...`、`from software.siril.registry import ...`（依赖 `pythonpath=["src"]`）。
- `:115` `"extension/__init__.py" in files` → **`src/plugin/__init__.py`（注意：`extension/__init__.py` 在方案 B 中没有对应物；`src/__init__.py` 是新文件，需显式断言它在 `files` 与 `names` 中）**。
- `:116` `shipped = {name for name in files if name.startswith("extension/")}` → `startswith(("src/plugin/", "src/software/"))`。
- `:117-141` 23 个 `expected` 字面项逐一改前缀：`extension/core/X` → `src/plugin/X`（6 项，`__init__`/`bundle`/`_dependencies`/`nodes/__init__`/`nodes/registry`）；`extension/siril/X` → `src/software/siril/X`（17 项，含 `nodes/__init__.py`）。
- `:142-143` `definition.load.__module__.replace(".", "/") + ".py"` 与 `definition.backend.__module__` 同理：模块名变成 `software.siril.nodes.xxx` / `plugin.nodes.xxx`，**必须再前置 `"src/"`**，否则拼出的 `software/siril/nodes/x.py` 与归档内 `src/software/siril/nodes/x.py` 永远不等，测试直接红。建议改成 `"src/" + definition.load.__module__.replace(".", "/") + ".py"`。
- `:145-149` 三条 astrophoto 字面路径（`workflow/node_definition.py`、`workflow/preview/definition.py`、`host/scientific_node.py`）→ 加 `src/`。
- `:150-153` 「除 expected 外只允许 siril 文件」的循环：`removeprefix("extension/siril/")` 改 `"src/software/siril/"`；`startswith("extension/siril/")` 同改；`module.startswith("nodes/")` 层级判断仍成立（siril 内部零改动）。
- `:154` `extension/siril/frontend` → `src/software/siril/frontend`（这条是 .comfyignore 的回归点，见 (d)）。
- `:155` `extension/node_components/frontend` 该目录已不存在，迁移时应删除或替换为 `src/web/` 的反向断言。
- `:161` `not any(name.startswith("nodes/") ...)`：旧的「扁平 nodes/」守卫，迁移后语义变为「不得出现顶层 `nodes/`」，可保留并补 `not any(name.startswith("src/web/"))`。
- `:163-165` 注入 `extension/siril/frontend/AutoStretch.tsx` 必须抛 `Unexpected Registry content` → 注入 `src/software/siril/frontend/AutoStretch.tsx`。

### b.2 `tests/packaging/test_mcp_boundary.py`

全文 37 行，两个测试，判定全部按**导入名**加一条**字面路径**：
- `:7` `MCP = ROOT / "mcp/src/astrophoto_mcp"` → `ROOT / "src/astrophoto/mcp"`；`:9` `PRIVATE_INDEX = MCP / "runtime/task_origins.py"` 在内部零改动前提下路径自然成立。
- `:8` `TOOLS = MCP / "tools"` 定义后**从未使用**（死变量，迁移时可删）。
- `:22-28` 断言 `mcp/**` 下任何模块名都不得等于或以 `astrophoto`/`extension` 开头。**与 R2 直接冲突**：MCP 移入 `src/astrophoto/mcp` 后，允许直连业务模块意味着 `astrophoto.xxx` 将成为合法导入；此断言不应原样保留。两种处理：
  1. 删除整个文件（`plan-01-src-migration.md:112` 已如此判定为 R2 前置）；
  2. 保留文件、改判据为「MCP 不得导入宿主/扩展接缝」：禁 `plugin`、`software`、`comfy`、`server`、`folder_paths`、`nodes`，允许 `astrophoto.*`，并把 `MCP` 常量改成 `ROOT/"src/astrophoto/mcp"`。**R2 边界最终形态未定，属未核实项；定型前不要保留旧断言。**
- `:31-37` sqlite/sqlalchemy 只能出现在 `runtime/task_origins.py`。迁移后仍成立，改 `:7` 即可。

## (c) scripts/release.py：关键段与逐处改动

`ROOT = Path(__file__).resolve().parents[1]`（`:18`）＝仓库根，迁移后不变（`scripts/` 不动）。

**c.1 `registry_files`（`:62-71`）**
```python
def registry_files(root: Path = ROOT) -> list[str]:
    from pathspec import PathSpec
    spec = PathSpec.from_lines("gitwildmatch", (root / ".comfyignore").read_text(encoding="utf-8").splitlines())
    output = subprocess.check_output(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=root).decode("utf-8")
    files = {name for name in output.split("\0") if name and not spec.match_file(name) and (root / name).is_file()}
    if any((root / name).is_symlink() for name in files):
        raise ValueError("Registry input must not contain symbolic links")
    return sorted(files)
```
改：无。逻辑只依赖 `.comfyignore` 语义；**它是「.comfyignore 写错就漏包/多包」的唯一入口**。

**c.2 `check_registry` 头部导入（`:77`）**
```python
def check_registry(path: Path, version: str) -> list[str]:
    from extension.core.nodes.registry import NODE_DEFINITIONS as CORE_DEFINITIONS
```
→ `from plugin.nodes.registry import NODE_DEFINITIONS as CORE_DEFINITIONS`。注意 `release.py` 只有 `ROOT` 在 `sys.path`（`:19-21`），迁移后 `plugin`/`software` 在 `src/` 下，**还必须在 `:19-21` 追加 `sys.path.insert(0, str(ROOT/"src"))`**（或 `check_registry` 内局部插入），否则 CLI `python scripts/release.py registry` 报 `ModuleNotFoundError: plugin`。

**c.3 `required` 字面集合（`:80-111`）**：约 50 条字面路径，全部按前缀改：
- `astrophoto/...`（`:82-94`、`:98-99`）→ `src/astrophoto/...`（≈30 条）；
- `extension/__init__.py`（`:95`）→ 换成 `src/__init__.py`（`extension/__init__.py` 无对应物）；
- `extension/core/...`（`:96-97`）→ `src/plugin/...`（5 条）；
- `extension/siril/...`（`:95`、`:100-106`）→ `src/software/siril/...`（≈20 条，含 `resident_preview.py`、`memory_preview.py`、`preview_worker.py`、`session.py` 等只在 release.py 里出现、不在 test_contents 的 expected 中的项）；
- `mcp/src/astrophoto_mcp/__init__.py`、`server.py`（`:110`）、`mcp/src/astrophoto_mcp/skills/astrophoto-management/SKILL.md`（`:111`）→ `src/astrophoto/mcp/__init__.py`、`src/astrophoto/mcp/server.py`、`src/astrophoto/mcp/skills/astrophoto-management/SKILL.md`；
- `js/main.js`、`js/assets/main.css`、`locales/*.json`、`pyproject.toml`、`requirements.txt`、`LICENSE`、`README.md`（`:107-109`）不变。

**c.4 `library_modules`（`:112-114`）**
```python
required.update(f"astrophoto/{module}/routes.py" for module in library_modules)
```
→ `f"src/astrophoto/{module}/routes.py"`。

**c.5 模块名→路径映射（`:115`）**
```python
required.update(definition.backend.__module__.replace(".", "/") + ".py" for definition in CORE_DEFINITIONS)
```
`backend.__module__` 由 `astrophoto.assets...` 变为 `plugin.nodes.*`，**必须前置 `"src/"`**：`"src/" + definition.backend.__module__.replace(".", "/") + ".py"`。这是「代码拼路径」而非字面量，`rg` 搜不到，最易漏。

**c.6 `allowed_roots` / `allowed_files`（`:120-121`）**
```python
allowed_roots = {"astrophoto", "extension", "js", "locales", "mcp"}
allowed_files = {"__init__.py", "pyproject.toml", "requirements.txt", "LICENSE", "README.md"}
```
→ `allowed_roots = {"src", "js", "locales"}`。`allowed_files` 不变（根 `__init__.py` 仍在根）。

**c.7 `parts[0]` 校验块（`:122-137`）**，现状全文：
```python
for name in names:
    parts = Path(name).parts
    prohibited = {".pyc", ".db", ".sqlite", ".sqlite3", ".log", ".tmp"}
    private = {".astrophoto", "databases", "runtime", ".staging", "objects", "outputs", "backups"}
    suffix = Path(name).suffix
    if (".." in parts or "__pycache__" in parts or (private.intersection(parts) - ({"runtime"} if parts[0] == "mcp" else set()))
            or suffix in prohibited or name.endswith(("-wal", "-shm", "-journal", ".lock"))
            or (parts[0] == "astrophoto" and suffix != ".py")
            or (parts[0] == "mcp" and not (name.startswith("mcp/src/astrophoto_mcp/") and
                (suffix == ".py" or name.startswith("mcp/src/astrophoto_mcp/skills/"))))
            or (parts[0] == "extension" and name != "extension/__init__.py"
                and not (suffix == ".py" and (
                    parts[1:2] in {("core",), ("siril",)}
                    and (len(parts) == 3 or len(parts) == 4 and parts[2] == "nodes"))))
            or (name not in allowed_files and parts[0] not in allowed_roots)):
        raise ValueError(f"Unexpected Registry content: {name}")
```
每处迁移后的问题与建议改法：

| 行 | 现状语义 | 迁移后 |
|---|---|---|
| `:127` | `parts[0] == "mcp"` 时豁免 `runtime` | **必须改成 `parts[:3] == ("src","astrophoto","mcp")`**，否则 `src/astrophoto/mcp/runtime/runlog.py` 等命中 `private` 的 `runtime` → 整个 Registry 校验失败 |
| `:129` | `parts[0]=="astrophoto"` 只允许 `.py` | 改 `parts[:2] == ("src","astrophoto")`，并放行 skills：`and not name.startswith("src/astrophoto/mcp/skills/")`（SKILL.md 是唯一允许的非 `.py`） |
| `:130-131` | `parts[0]=="mcp"` 必须落在 `mcp/src/astrophoto_mcp/` 且为 `.py` 或 skills | 新分支：`parts[:3] == ("src","astrophoto","mcp")` 要求 `suffix == ".py"` 或 `name.startswith("src/astrophoto/mcp/skills/")` |
| `:132-135` | `parts[0]=="extension"`，除 `extension/__init__.py` 外必须是 `.py` 且 `parts[1] in {core,siril}`、深度 3 或 4＋`nodes` | 拆成两条：`parts[:2] == ("src","plugin")` → `suffix==".py"` 且（`len(parts)==3` 或 `len(parts)==4 and parts[2]=="nodes"`）；`parts[:2] == ("src","software")` → `suffix==".py"` 且（`len(parts)==4` 或 `len(parts)==5 and parts[3]=="nodes"`，即 `src/software/siril/*.py`、`src/software/siril/nodes/*.py`） |
| `:136` | 根目录白名单 | 依赖 `:120` 的新 `allowed_roots`；`src/web/**` 会因 `parts[0]=="src"` 通过这里，**必须靠 `.comfyignore` 先排除**（见 d 与 b.1 建议补的 `src/web/` 断言） |
| `:118` | 只允许一个 `js/*.js` | 不变 |

**c.8 `build_registry`（`:146-172`）**：逐文件 `shutil.copyfile` → 覆写 `pyproject.toml`/`requirements.txt` → 临时 `git init`/`git add` → `zip_files(output, includes=runtime["tool"]["comfy"]["includes"])`。**无路径常量，零改动**；但语义依赖两点：(1) `pyproject.toml:52` `includes = ["js","locales"]` 仍正确（`js/`、`locales/` 不移动）；(2) 实测 `comfy_cli.file_utils.zip_files` 只读 stage 目录内的 `.comfyignore`（stage 无该文件，故不二次过滤），因此**归档内容完全由 `registry_files()` 的 `.comfyignore` 过滤决定**，`check_registry` 是唯一闸门。

**c.9 `main`（`:175-198`）**：`registry` 命令默认输出 `ROOT/"dist/registry.zip"`，`artifacts --registry` 是 CI 的两条命令，路径不变。

## (d) .comfyignore 全文逐条判定（65 行）

| 行 | 现状 | 迁移后 |
|---|---|---|
| 1 | 注释 `# Registry runtime only. Keep js/ and locales/.` | 仍准确，可补一句 `src/web` 与 siril 前端 locale 不发行 |
| 2-13 | `.git/`、`.github/`、`.agents/`、`.artifact/`、`.codegraph/`、`.codex/`、`.cursor/`、`.pi/`、`.venv/`、`.venv-backup-*/`、`.python-version`、`node_modules/` | 全部仍有效且必要（`node_modules/` 现在要盖住 `src/web/node_modules`） |
| 14 | `frontend/` | **失效**（目录改名为 `src/web`）→ `src/web/` |
| 15 | `extension/*` | **失效** → 删除。方案 B 无 `extension/`；`src/plugin`、`src/software` 需要**放行**，不能用同形 pattern |
| 16 | `!extension/__init__.py` | **失效** → 删除（`extension/__init__.py` 不再是被裁剪树里的例外；`src/__init__.py` 无需规则即放行） |
| 17-22 | `!extension/core/`、`extension/core/*`、`!extension/core/*.py`、`!extension/core/nodes/`、`extension/core/nodes/*`、`!extension/core/nodes/*.py` | **失效** → 删除。`src/plugin/**` 若不加任何 pattern 就全部进入 `registry_files()`，`.py` 唯一性由 `check_registry:132` 承担（与现状 `astrophoto/` 的处理方式一致） |
| 23-27 | `!extension/siril/`、`extension/siril/*`、`!extension/siril/*.py`、`!extension/siril/nodes/`、`!extension/siril/nodes/*.py` | **部分失效但语义必须保留**：它们真正的作用是排除 `extension/siril/frontend/locales/*.json`（12 个文件，`find extension/siril/frontend -type f | wc -l` = 12）。新写法：`src/software/siril/frontend/` 单独一行忽略，其余靠 `check_registry` 的 `.py` 规则 |
| 28-31 | `mcp/*`、`!mcp/src/`、`mcp/src/*`、`!mcp/src/astrophoto_mcp/` | **失效** → 删除；`src/astrophoto/mcp/**` 自然放行（`.py` + skills 由 `check_registry` 管，见 c.7） |
| 32-40 | `reference/`、`tests/`、`benchmark/`、`conftest.py`、`scripts/`、`docs/`、`doc/`、`dist/`、`build/` | 全部仍有效。`tests/` 自动覆盖新的 `tests/mcp/`；`conftest.py` 是 gitwildmatch 任意深度模式，仍覆盖 `tests/**/conftest.py` |
| 41-50 | `**/__pycache__/`、`*.pyc`、`*.db`、`*.sqlite`、`*.sqlite3`、`*.log`、`*.tmp`、`*.egg-info/`、`.pytest_cache/`、`.ruff_cache/` | 仍有效（作用于 `src/**`） |
| 51-59 | `AGENT.md`、`AGENTS.md`、`uv.lock`、`.gitignore`、`.gitattributes`、`.comfyignore`、`.editorconfig`、`.pre-commit-config.yaml`、`node.zip` | 仍有效 |
| 60-61 | `.astrophoto/`、`测试数据/` | 仍有效（任意深度，含 `src/astrophoto/.astrophoto/`） |
| 62-65 | `*.db-wal`、`*.db-shm`、`*.db-journal`、`*.lock` | 仍有效 |

**推荐最小改法**（已在内存中用 `pathspec.gitwildmatch` 验证）：删 15-31 行、14 行改 `src/web/`、新增 `src/software/siril/frontend/`。验证结果：`src/__init__.py`、`src/astrophoto/core/config.py`、`src/astrophoto/mcp/skills/astrophoto-management/SKILL.md`、`src/plugin/nodes/registry.py`、`src/software/siril/node.py` 均**不**被忽略；`src/web/src/main.ts`、`src/software/siril/frontend/locales/en/siril.json` 被忽略；`js/main.js`、`locales/zh/main.json` 不被忽略。**不要**尝试用 `src/astrophoto/**`＋`!src/astrophoto/**/*.py` 这类阶梯：实测该写法下 `src/astrophoto/mcp/skills/.../SKILL.md` 会被忽略（父目录被排除后否定规则无法回补），必须再补 `!src/astrophoto/**/` 与 `!src/astrophoto/mcp/skills/**`，可读性差且无必要。

## (e) .github/workflows 逐文件路径与命令

### `.github/workflows/ci.yml`（67 行，路径/命令出现处）
| 行 | 现状 | 迁移后 |
|---|---|---|
| 28 | `pnpm --dir frontend install --frozen-lockfile` | `pnpm --dir src/web install --frozen-lockfile` |
| 29 | `pnpm -C frontend typecheck` | `pnpm -C src/web typecheck` |
| 30 | `pnpm -C frontend lint` | `pnpm -C src/web lint` |
| 31 | `pnpm --dir frontend exec playwright install --with-deps chromium` | `pnpm --dir src/web exec ...` |
| 32-33 | `Frontend (Vitest Chromium)` / `pnpm -C frontend test` | `pnpm -C src/web test` |
| 34 | `pnpm -C frontend check:build` | `pnpm -C src/web check:build` |
| 35 | `pnpm -C frontend check:proxy` | `pnpm -C src/web check:proxy` |
| 36 | `uv run ruff check astrophoto extension mcp/src mcp/tests scripts tests __init__.py` | `uv run ruff check src tests scripts __init__.py`（与 `pyproject.toml:84` 同步） |
| 38 | `uv run pytest tests/nodes tests/backend` | 不变（`tests/` 留在根） |
| 41-44 | `uv run python -m pytest tests/integration -m "not host" -p tests.library_http_report --library-http-report ...` | 不变（`tests/library_http_report.py` 仍在 `tests/`） |
| 49-50 | artifact 名 `library-http-coverage-py3.12`、路径 `${{ runner.temp }}/library-http-coverage.json` | 不变 |
| 53 | `uv run pytest tests/packaging` | 不变 |
| 55 | `uv run pytest mcp/tests` | `uv run pytest tests/mcp`（或 `pytest tests/mcp` 并入第 53 行；`pyproject.toml:56-61` `testpaths` 未列它时裸 `pytest` 不会收集） |
| 56 | `uv run python scripts/release.py check` | 不变 |
| 57-58 | tag 时 `release.py check --tag "$GITHUB_REF_NAME"` | 不变 |
| 60-62 | `release.py registry` + `release.py artifacts --registry dist/registry.zip` | 命令不变；**语义变为对本报告 c.1-c.7 的验收** |
| 63-66 | upload `dist/registry.zip`，artifact 名 `distributions` | 不变 |

### `.github/workflows/release.yml`（44 行）
| 行 | 现状 | 迁移后 |
|---|---|---|
| 16 | `uses: ./.github/workflows/ci.yml` | 不变 |
| 23-28 | checkout、`setup-uv@v6`（uv 0.13.8 / python 3.12）、`uv sync --frozen` | 不变（无路径） |
| 29-32 | `download-artifact@v4`，`name: distributions`，`path: dist` | 不变 |
| 35 | `uv run python scripts/release.py artifacts --registry dist/registry.zip` | 不变 |
| 36 | `python -m zipfile -e dist/registry.zip dist/registry` | 不变 |
| 37-38 | `git -C dist/registry init` / `git ... add .` | 不变 |
| 40 | `working-directory: dist/registry` | 不变 |
| 43 | `../../.venv/bin/comfy node publish --token ...` | 不变（但依赖 `uv sync` 把 `comfy-cli` 装进 `.venv`；`pyproject.toml:34` 现为 dev 组） |

CI 不直接引用 `.comfyignore`、`docs/api/inventory.json`、`tests/packaging` 内文件名之外的路径；`release.yml` 不含任何 `frontend`/`extension`/`mcp` 字样。

**CI 相邻风险（不属本报告范围但决定 CI 是否绿）**：`frontend/package.json:28` 的 `lint` 脚本 `cd .. && eslint --config frontend/eslint.config.mjs frontend/src extension` 与 `frontend/scripts/check-build.mjs:3` 的 `new URL('../../js/', import.meta.url)` 都按「`frontend/` 在仓库根下一层」写死。移到 `src/web/` 后 `../../js/` 会指向 `src/js/`（`check-build.mjs:3,6,7`）、`check-proxy.mjs:16-17` 同理，`plan-01-src-migration.md:230` 判为「不变」是错的，需要改 `../../../js/`。CI 第 34-35 行直接跑这两个脚本。

## (f) scripts/api_inventory.py 与 docs/api/inventory.json

**生成关系**：`api_inventory.py:124-131` `main()` 要求 `--output`，先 `asyncio.run(schemas())`（在进程内创建 MCP server 并调 `list_tool_categories`/`list_category_tools`，`:94-116`），再合并 `http_inventory()`（`:64-90`：进程内 `register_routes` 一个真实 `SirilBundle`，每个路由取 `handler.astrophoto_route` 契约），写 `json.dumps(..., ensure_ascii=False, indent=2, sort_keys=True)`。单文件同时承载 HTTP 与 MCP 两个口径；`docs/api/README.md:14,36` 定义其用途，`:31-33` 给出重生成命令。

**文件内路径字符串**：`docs/api/inventory.json` 共 186 条 ROOT 相对路径（`rg -o '"source": "[^"]+"'` 后按首段统计：`astrophoto/` 112、`extension/` 15、`mcp/` 59），与 `plan-01-src-migration.md:236` 的「186 处」一致。HTTP 行由 `api_inventory.py:74` `Path(inspect.getfile(action)).resolve().relative_to(ROOT)` 产生 → 迁移后变 `src/astrophoto/...`、`src/software/siril/...`；MCP 工具行由 `:98-101` 产生 → `src/astrophoto/mcp/tools/...`。

**迁移必须改的代码**：
- `:20-22` 导入：`from astrophoto.api.routes import BASE, register_routes` 不变；`from astrophoto_mcp.server import create_server` → `from astrophoto.mcp.server import create_server`；`from extension.siril.bundle import SirilBundle` → `from software.siril.bundle import SirilBundle`。
- `:98` `(ROOT / 'mcp/src/astrophoto_mcp/tools')` → `(ROOT / 'src/astrophoto/mcp/tools')`。`plan-01-src-migration.md:237` 写「`:98` 若含路径常量则同步」，实测**确实含**，是必改项。
- `:16` `ROOT = Path(__file__).resolve().parents[1]` 不变。
- `:24-27` `registered_routes()`、`:17-22` 的 `TypeAdapter` 命名、`:68-90` 的 `http_schemas` 生成逻辑均不依赖布局。

**重新生成命令**（`docs/api/README.md:31-33`，仓库根执行）：
```sh
uv run python -m scripts.api_inventory --output docs/api/inventory.json
uv run python scripts/render_api_reference.py --output build/api-reference
uv run pytest tests/packaging/test_api_inventory.py -q
```
**为什么必须重生成**：`tests/packaging/test_api_inventory.py:16-17` 用 `http_inventory() == snapshot['http'|'http_schemas']` 做**逐字段相等**（含 `source`），路径不更新即红；`test_api_inventory.py:97-103` 显式把 MCP 的 `source`/`source_line` 排除在比较外（注释「source/source_line follow file moves」），故 MCP 侧旧 source 不会红，但 `render_api_reference.py:98,127` 会用它拼 Markdown 链接，`test_api_inventory.py:157-161` 校验生成页链接可达 —— 所以仍需重生成。另外 `tests/packaging/test_api_inventory.py:26-31` 通过 `f"{package}.extension.siril.bundle"`、`f"{package}.astrophoto.api.routes"` 走「根 `__init__.py` 作为包」的加载方式取模块；迁移后根 `__init__.py` 改为注入 `src/` 并绝对导入，`astrophoto_extension_test.extension` 子模块不再存在，**这两行必须改成 `import_module("software.siril.bundle")` / `import_module("astrophoto.api.routes")`**。

## 执行顺序与验证

1. 先落 `pyproject.toml:64,65,84`（`pythonpath=["src"]`、`norecursedirs` 去 `mcp`/`frontend` 加 `src/web`、ruff `src=["src","tests"]`），否则任何 `pytest`/`ruff` 都跑不起来。
2. 同批改 `scripts/release.py`（c.2-c.7）与 `.comfyignore`（d）——**中间态会通过开发测试但发行期才失败**（plan-01:262 已列此约束）。
3. 同批改 `tests/packaging/test_contents.py`（b.1）、`test_library_architecture.py:14`、`test_node_inspector_contract.py:9`、`test_error_catalog_translations.py:11,17,23,28,33,40`、`test_frontend_translation_keys.py:29,37,60,68`、`test_document_navigation.py:8`（`mcp/README.md` → `src/astrophoto/mcp/README.md`），以及 `test_api_inventory.py:26-31`。
4. 处置 `test_mcp_boundary.py`（b.2，随 R2 决策）。
5. 重生成 `docs/api/inventory.json`（f）。
6. 验证：
```sh
uv run python scripts/release.py registry
uv run python scripts/release.py artifacts --registry dist/registry.zip
uv run pytest tests/packaging -q
uv run pytest tests/mcp -q
uv run ruff check src tests scripts __init__.py
```

## 未核实与风险

- **未核实**：`pyproject.toml:63` `addopts = "... -p mcp"` 到底加载哪个 `mcp`：实测 `import mcp` 解析到 `.venv/Lib/site-packages/mcp/__init__.py`（`mcp-types` 提供），但仓库根现有无 `__init__.py` 的 `mcp/` 目录在 `pythonpath=["."]` 下也是一个 namespace 候选。迁移删掉该目录后行为应不变（常规包优先于 namespace 包），但需用 `uv run pytest --collect-only -q` 复核。
- **未核实**：`test_mcp_boundary.py` 的最终形态（删除 vs 改写）取决于 R2 边界决策，`log.md:26` 仍记为待定；本报告两种处理都已给出。
- **风险**：`check_registry` 的 `private` 集合含 `runtime`（`.py:125`），旧代码只对 `parts[0]=="mcp"` 豁免；迁移后 `src/astrophoto/mcp/runtime/*` 若无对应豁免，Registry 构建必失败（可在 step 5 的第一条命令暴露，不会静默）。
- **风险**：`scripts/test_performance_report.py:22` 仍用 `ROOT/"mcp/tests"`；不在 CI，但属同批应改的路径引用（本报告范围外，仅记录）。
- **风险**：`.comfyignore` 不再逐层裁剪 `src/plugin`/`src/software` 后，非 `.py` 垃圾文件会进入 `registry_files()` 输出，由 `check_registry` 以 `Unexpected Registry content` 拒绝（可诊断、非静默），但需要 `test_contents.py` 的 `parts[0]=="src"` 新断言兜住 `src/web` 泄漏。
