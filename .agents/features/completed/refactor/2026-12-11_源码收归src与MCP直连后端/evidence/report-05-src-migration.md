# 源码收归 src/ 与 MCP 直连后端的机械影响面（只读探测）

探测时间：本次会话；分支 `main`，HEAD `105ae959`。工作树已有他人未提交改动（`README.md`、`docs/development.md`、`js/main.js`、`js/assets/main.css`、`scripts/start_astrophoto_dev_host.ps1` 为 M，`.agents/features/active/{refactor,research}/` 为未跟踪），本次未触碰任何文件。

## 1. 事实与证据

### 1.1 当前仓库顶层布局

| 路径 | 性质 | 证据 |
| --- | --- | --- |
| `__init__.py` | ComfyUI V3 扩展入口，`WEB_DIRECTORY = "./js"`，`from .astrophoto.host.extension import ...`、`from .extension.siril.bundle import SirilBundle` | `__init__.py:1-19` |
| `astrophoto/` | 业务后端，内部 633 处相对导入、0 处 `from astrophoto...` 绝对自引用 | `rg -c "^from \." astrophoto` = 633 个文件；`rg -c "^from astrophoto|^import astrophoto"` = 0 |
| `extension/` | `core/`、`siril/`、`frontend-entry.ts` | `ls extension` |
| `mcp/src/astrophoto_mcp/` | MCP 服务（多一层 `src/`） | `ls mcp/src` |
| `frontend/` | Vite/pnpm 前端包，`src/`、`tests/`、`scripts/`、配置 | `ls frontend` |
| `js/`、`locales/` | 构建产物与词条，均留在仓库根 | `pyproject.toml` `[tool.comfy] includes = ["js", "locales"]` |

### 1.2 逐项统计（`路径/文件名:行号`）

| # | 检查项 | 现状 | 收归 `src/` 后 | 证据 |
| --- | --- | --- | --- | --- |
| 1 | pyproject `packages` / `package-dir` | **不存在**（无 setuptools 打包段，`[tool.uv] package = false`） | 无需新增 | `pyproject.toml:39-40` |
| 2 | pytest `pythonpath` | `[".", "mcp/src"]` | 需改为 `["src"]` 或 `["src", "src/mcp/src"]`（取决于 `mcp/src` 是否保留嵌套） | `pyproject.toml:66` |
| 3 | pytest `testpaths` | `tests/nodes`、`tests/packaging`、`tests/backend`、`tests/integration` | **不变**（`tests/` 不移动） | `pyproject.toml:57-62` |
| 4 | pytest `confcutdir` | `--confcutdir=tests`，另有 `-p mcp` | 不变 | `pyproject.toml:64` |
| 5 | pytest `norecursedirs` | `["reference","frontend","mcp",".venv","dist"]` | 按 basename 匹配，`src/frontend`、`src/mcp` 仍命中；语义上建议改名，非必须 | `pyproject.toml:67` |
| 6 | Ruff `src` | `["nodes", "mcp/src", "tests"]`（`nodes` 已是不存在的目录） | 需改 `mcp/src` 项，并顺手清理 `nodes` | `pyproject.toml:80` |
| 7 | Ruff `extend-exclude` | `["reference", ".agents", ".codegraph"]` | **不需改**（不含被移动目录） | `pyproject.toml:81` |
| 8 | `requirements.txt` | 纯依赖列表，共 10 行，无任何路径 | 不需要改 | `requirements.txt:1-10` |
| 9 | `uv.lock` | `[tool.uv] package = false`；全库 `astrophoto` 出现 1 次，为 `name = "comfyui-astrophoto"`；无 `path =` 依赖 | 不需要改，也不需要重新 `uv lock` | `uv.lock:372`；`rg -c "path = " uv.lock` 无匹配 |
| 10 | 根 `__init__.py` | `from .astrophoto.host.extension import ...`；`WEB_DIRECTORY = "./js"` | `WEB_DIRECTORY` 不变（`js/` 留根）；两处相对导入需改为 `.src.astrophoto...` / `.src.extension...`，或改为先向 `sys.path` 注入 `src/` | `__init__.py:3`、`__init__.py:13` |
| 11 | `extension/core/_dependencies.py` | `if __package__ == "extension.core":`（绝对 `from astrophoto...`）else `from ...astrophoto...` | 比较字面量需改为 `src.extension.core` 类；else 分支相对层级从 3 点变 4 点 | `extension/core/_dependencies.py:8-19` |
| 12 | `extension/siril/_dependencies.py` | 同上，`if __package__ == "extension.siril":`，else 分支 12 条 `...astrophoto.*` | 同 #11 | `extension/siril/_dependencies.py:9-27` |
| 13 | `astrophoto/host/mcp_runtime.py` 对 `astrophoto_mcp` 的导入 | `sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "mcp" / "src"))`；失败分支报 `DEPENDENCY_MISSING`/`CODE_MISSING` | `parents[2]` 原指仓库根，移动后变成 `src/`，需 `parents[3]` 或改为基于注入的 `src` 根 | `astrophoto/host/mcp_runtime.py:151-154`、`:179-182` |
| 14 | `astrophoto/host/mcp_runtime.py` 依赖修复路径 | `Path(__file__).resolve().parents[2] / "requirements.txt"` | 同 #13，`requirements.txt` 留根 | `astrophoto/host/mcp_runtime.py:185` |
| 15 | `astrophoto/core/config.py` 读版本 | `Path(__file__).resolve().parents[2] / "pyproject.toml"` | `parents[2]` 变 `src/`，需 `parents[3]` | `astrophoto/core/config.py:29` |
| 16 | `mcp/src/astrophoto_mcp/__init__.py` 读版本 | `Path(__file__).resolve().parents[3] / 'pyproject.toml'` | 4 层深度变 5 层（`src/mcp/src/...`）或 4 层（若改为 `src/mcp/astrophoto_mcp/`） | `mcp/src/astrophoto_mcp/__init__.py:6` |
| 17 | `tests/conftest.py` 加载根包 | `root = parents[1]`；`spec_from_file_location(name, root/"__init__.py", submodule_search_locations=[str(root)])` | `root` 仍为仓库根，但 `.astrophoto` 不再在包目录内，需把 `src` 加入搜索路径或改入口 | `tests/conftest.py:99-102` |
| 18 | `tests/packaging/*` 的 `ROOT` | 5 个文件均为 `Path(__file__).resolve().parents[2]` | **不变**（`tests/` 不移动） | `test_node_inspector_contract.py:8`、`test_mcp_boundary.py:6`、`test_library_architecture.py:13`、`test_frontend_translation_keys.py:12`、`test_error_catalog_translations.py:7`、`test_document_navigation.py:7` |
| 19 | `tests/packaging` 内硬编码子路径 | `ROOT/"mcp/src/astrophoto_mcp"`、`ROOT/"frontend/src/node_components/preview"`、`ROOT/"astrophoto/assets"`、`ROOT/"astrophoto/equipment"`、`ROOT/"frontend/src/i18n/locales"`、`ROOT/"extension/siril/frontend/locales"`、`ROOT/"astrophoto/host/mcp_runtime.py"`、`"frontend/src"`/`"extension/siril/frontend"` 字符串 | 全部需改 | `test_mcp_boundary.py:7-9`；`test_node_inspector_contract.py:9`；`test_library_architecture.py:14`；`test_frontend_translation_keys.py:29,37,60,68`；`test_error_catalog_translations.py:11,17,23,28,33` |
| 20 | `tests/packaging/test_contents.py` 构件断言 | 泄漏参数 `"mcp/src/leaked.py"`、`"astrophoto/databases/assets.db"`；`parts[0] in {"reference","frontend","tests","benchmark"}`；`"mcp/src/astrophoto_mcp/server.py" in names`；`sys.path.insert(0, str(installed / "mcp" / "src"))`；约 32 条 `extension/...` 与若干 `astrophoto/...` 必备清单 | 全部需改（该文件是路径字面量密度最高处） | `tests/packaging/test_contents.py:30-38`、`:57-68`、`:106-136` |
| 21 | `scripts/*.py` 路径常量 | 9 个脚本统一 `ROOT = Path(__file__).resolve().parents[1]`（`scripts/` 不移动，`ROOT` 保持仓库根）；`api_inventory.py` 另有 `ROOT/'mcp/src/astrophoto_mcp/tools'` | `ROOT` 全部不变；仅 `api_inventory.py:98` 的硬编码子路径需改；`render_api_reference.py` 通过 `ROOT / item['source']` 生成链接，依赖 inventory 记录的相对路径 | `scripts/api_inventory.py:22,98`；`scripts/render_api_reference.py:9-13,98,127`；`scripts/release.py:19,62-145`；`scripts/check_node.py:12`；`scripts/node_locales.py:11`；`scripts/test_performance_report.py:16,22`；`scripts/seed_equipment_fixture.py:13` |
| 22 | `scripts/release.py` 构件白名单 | `required` 集合含约 16 条 `astrophoto/...`、11 条 `extension/...`、3 条 `mcp/src/...`；`allowed_roots = {"astrophoto","extension","js","locales","mcp"}`；按 `parts[0]` 分支校验 | 需整体重写为 `src/...` 前缀（影响面最大的一份脚本） | `scripts/release.py:83-141` |
| 23 | `.comfyignore` | `frontend/` 整目录忽略；`extension/*` + 逐条 `!extension/...` 反选；`mcp/*` + `!mcp/src/` + `!mcp/src/astrophoto_mcp/` | 移动后这些模式全部失配：要么误把源码排除出 Registry，要么误把 `src/frontend` 打进构件 | `.comfyignore:10`、`:16-30` |
| 24 | `docs/api/inventory.json` | 生成物，内含 `"source": "astrophoto/assets/imports/routes.py"` 等相对路径 | 必须重新生成 | `docs/api/inventory.json`（约 624 KB） |
| 25 | `extension/frontend-entry.ts` | `import { initializeFrontend } from '../frontend/src/main'`；`registerNodeComponents` 同源 | 路径层级变化 | `extension/frontend-entry.ts:2,4` |
| 26 | `frontend/vite.config.mts` | `entry: '../extension/frontend-entry.ts'`；`outDir: '../js'`；`ROOT/'src/i18n/locales'`；`'../extension/siril/frontend/locales'` | 全部需改；`outDir` 若随之变成 `../../js` 才指向仓库根 | `frontend/vite.config.mts:44,47,52-55,80,86` |
| 27 | `frontend/tsconfig.json` | `include` 含 `"../extension/**/*.ts|tsx|vue"`；**未**包含 `frontend/src` 之外的兄弟目录 | 需改 | `frontend/tsconfig.json:20-21` |
| 28 | `frontend/eslint.config.mjs` | `files: ['frontend/src/**/*.{ts,tsx,vue}', 'extension/**/*...']`；`frontend/src/vendor/**` | 需改 | `frontend/eslint.config.mjs:6,14` |
| 29 | `frontend/package.json` | `lint: cd .. && eslint --config frontend/eslint.config.mjs frontend/src extension` | 需改 | `frontend/package.json:31` |
| 30 | `frontend/scripts/*.mjs` | `new URL('../../js/main.js')`、`'../../js/assets/main.css'`、`'../../js/'`、`new URL('../../','...')`、`'../pnpm-lock.yaml'`；`design-tokens-baseline.json` 含 16 条 `frontend/src`、3 条 `extension/` | 全部需改 | `check-proxy.mjs:16-17`；`check-design-tokens.mjs:4`；`check-build.mjs:3,8` |
| 31 | `frontend/tests/host/*.mjs` | `new URL('../../../tests/nodes/siril_schema.json', import.meta.url)` | 层级 +1，需改为 `../../../../` 或改基准 | `siril-host.mjs:11`；`siril-presentation.mjs:8` |
| 32 | `.github/workflows/ci.yml` | `pnpm --dir frontend install`、`pnpm -C frontend ...`（5 处）、`ruff check astrophoto extension mcp/src mcp/tests scripts tests __init__.py` | 需改 | `.github/workflows/ci.yml:28-36` |
| 33 | `.pre-commit-config.yaml` | 仅 ruff 的 `--fix`/`ruff-format`，无路径参数 | 不需要改 | `.pre-commit-config.yaml:1-9` |
| 34 | `pyproject.toml [tool.comfy] includes` | `["js","locales"]`，两者留根 | 不需要改 | `pyproject.toml:52` |

### 1.3 源码路径在文档中的出现次数（`rg -o -F` 计数）

| 目录 | `astrophoto/` | `extension/` | `mcp/src` | `frontend/src` | 备注 |
| --- | --- | --- | --- | --- | --- |
| `docs/`（20 个 md + `inventory.json`） | 234（15 文件） | 130（10 文件） | 72（7 文件） | 46（12 文件） | 扣除生成物 `docs/api/inventory.json`（112 / 15 / 59 / 0）后，Prose 约为 **122 / 115 / 13 / 46** |
| `AGENTS.md` | 1 | 0 | 1 | 0 | `AGENTS.md:37`（`astrophoto/` 领域组织）、`AGENTS.md:104`（ruff 命令）；另有 `frontend/package.json` 一处 |
| `README.md` | 0 | 0 | 0 | 0 | 无反例可引 |
| `.agents/skills/`（10 个 md，6 个含路径） | 计入总计 | | | | 合计：`astrophoto/` 与 `extension/` 等共约 72 处，集中在 `comfy-frontend/references/host-routes.md`（32）、`components.md`（26） |
| `.agents/` 全目录（含历史 Feature） | 3251 | 1736 | 576 | 1692 | 绝大部分为已归档 Feature 记录，历史证据，不改写 |

`docs/` 内分布（前 6）：`astrophoto/` → `inventory.json` 112、`architecture.md` 17、`development.md` 14、`modules/storage.md` 9、`modules/diagnostics.md` 9、`README.md` 7；`extension/` → `modules/nodes.md` 73、`inventory.json` 15、`modules/siril.md` 10、`architecture.md` 6、`development.md` 4；`mcp/src` → `inventory.json` 59、`development.md` 6、`modules/mcp.md` 2、`architecture.md` 2；`frontend/src` → `modules/frontend.md` 7、`frontend-design.md` 6、`development.md` 5、`frontend-components.md` 4。

### 1.4 结构性文档段落（不是零散措辞，需按新树重写）

| 位置 | 内容 | 证据 |
| --- | --- | --- |
| `docs/architecture.md` 组件表 | 6 行按目录列职责（`extension/core/`、`astrophoto/host/`、`astrophoto/api/`、`extension/siril/`、`extension/frontend-entry.ts` + `frontend/src/`、`mcp/src/astrophoto_mcp/`） | `docs/architecture.md:11-16` |
| `docs/architecture.md` 职责表 | 约 14 行以目录名作主键 | `docs/architecture.md:35-48`、`:52` |
| `docs/development.md` 目录表 | 6 行目录职责 | `docs/development.md:10-19` |
| `docs/README.md` 任务索引 | 8 行按目录给出入口 | `docs/README.md:9-20` |
| `docs/architecture.md` mermaid | 图内是概念节点，未写源文件路径 | `docs/architecture.md:89-131` |

### 1.5 与第二个决策（MCP 直连后端）直接相关的事实

| 事实 | 证据 |
| --- | --- |
| `astrophoto_mcp` 当前**零**处导入 `astrophoto` 或 `extension` | `rg -c "from astrophoto" mcp/src` → 0；`docs/modules/mcp.md:25` 明文「MCP 不导入 `astrophoto` 或 `extension`」 |
| 该边界由打包测试强制 | `tests/packaging/test_mcp_boundary.py:15-22`（`assert module != "astrophoto" and not startswith("astrophoto.")`，`extension` 同理）；`docs/development.md:226` 声明其为自动门禁 |
| MCP 业务访问全部经 HTTPX | `mcp/src/astrophoto_mcp/api/{http,comfy,status,canvas,workflow,contracts,errors}.py`、`api/library/`、`api/equipment/`、`api/projects/`（`ls mcp/src/astrophoto_mcp/api`） |
| 分层已明确「tools → operations → api → protocol」 | `docs/modules/mcp.md:25` |
| 组件随单包交付、共用宿主 Python | `docs/modules/mcp.md:7`；`mcp_runtime.py:151-154` 以 `sys.path` 注入 `mcp/src` 后同进程导入 |
| 测试通过 `pythonpath` 同时看到三者 | `pyproject.toml:66`；157/174 个测试文件导入 `astrophoto`/`extension`（`rg -l` 计数） |

## 2. 对本需求的直接含义

**A. 收归 `src/` 的机械成本集中在 4 个"路径真相源"，而不是散落各处。**

1. **包根解析点（3 处 `parents[N]` + 1 处根 `__init__.py`）**：`astrophoto/core/config.py:29`、`astrophoto/host/mcp_runtime.py:151,185`、`mcp/src/astrophoto_mcp/__init__.py:6`、`__init__.py:3,13`。这 5 个位置是运行时唯一按目录深度回溯仓库根的地方，全部会静默指向错误目录（`config.py` 会抛 `ConfigurationError`，`mcp_runtime.py` 会变成 `CODE_MISSING`）。
2. **双包根分支（2 个 `_dependencies.py`）**：`if __package__ == "extension.core"` 这类字面量比较在移动后必然落到 else 分支，相对层级也整体 +1。这两份文件是设计上"唯一解析两个包根的地方"，改动小但必须精确。
3. **Registry 构件白名单（`scripts/release.py` + `.comfyignore` + `tests/packaging/test_contents.py`）**：三处各自维护一份目录前缀清单（`astrophoto/`、`extension/`、`mcp/src/`），彼此不共享常量。这是本次唯一"改错就会漏打包或打进私料"的区域，且失败模式是发布期而非开发期。
4. **前端构建的相对路径**（`vite.config.mts` 的 `entry`/`outDir`/`i18n` 目录、3 个 `frontend/scripts/*.mjs`、`tsconfig` include、`eslint` globs、`package.json lint`、`extension/frontend-entry.ts` 的反向导入）。前端是双向依赖（`extension/frontend-entry.ts` 引 `../frontend/src/main`，`vite` 又引 `../extension/frontend-entry.ts`），移动任一侧都要同步两侧。

**B. 不会造成影响的部分（可明确排除）。**`requirements.txt` 与 `uv.lock` 完全无路径假设（`package = false`、无 `path =` 依赖），无需 `uv lock`。`[tool.comfy] includes`、`WEB_DIRECTORY = "./js"`、pytest `testpaths`、`confcutdir`、Ruff `extend-exclude`、`.pre-commit-config.yaml`、`tests/packaging` 的 `ROOT = parents[2]`、`scripts/*.py` 的 `ROOT = parents[1]` 都只依赖"目录名 + 深度"，而 `tests/`、`scripts/`、`js/`、`locales/` 不移动，故不变。

**C. 文档成本可分层。** 真正的机械同步只有两处文档命令：`AGENTS.md:104` 与 `docs/development.md:70,214` 的 `ruff check astrophoto extension mcp/src mcp/tests scripts tests __init__.py`（照抄即失败）。另需重算 `docs/api/inventory.json`（186 处路径）并重跑 `render_api_reference.py`。其余 `docs/` 约 122+115+13+46 处、`.agents/skills` 约 72 处属措辞/导航，可批量替换但有 5 个结构性段落（架构组件表、职责表、开发目录表、任务索引 4 张表）必须重写而非替换。`.agents/` 历史 Feature 共约 7255 处，属归档证据，按项目规则不应回改。

**D. 对 MCP 直连决策的含义：`src/` 化把"允许直连"的门槛降低，但它不是必要条件。**

- 现状下 MCP 若 `from astrophoto... import ...`，`pythonpath = [".", "mcp/src"]` 已让 `astrophoto` 可导入，技术上今天就能直连；阻碍是 `tests/packaging/test_mcp_boundary.py:15-22` 的显式禁令与 `docs/modules/mcp.md:25` 的成文契约，不是导入机制。
- 收归 `src/` 后两者变成兄弟目录（`src/astrophoto`、`src/mcp/...`），单一 `pythonpath = ["src"]` 同时覆盖，直连只需删/改边界测试 + 改 `docs/modules/mcp.md:25` + 决定 `astrophoto/api` 是否仍算唯一入口。
- 反向风险：`src/` 化后 `astrophoto` 与 `astrophoto_mcp` 同处一个 sys.path 根，"薄包装"与"直连"在代码上不可区分，边界只能靠测试与评审守住。若目标是"允许 MCP 只是薄包装"，建议至少保留一条 AST 级禁令（把现有 `test_mcp_boundary.py` 从"禁止导入 `astrophoto`"改为"禁止从 `astrophoto` 导入 `api/` 之外的内部模块"或"禁止导入 `astrophoto.database`/`storage`"），否则 `mcp/src` 与 `astrophoto/` 的架构分层（`docs/architecture.md:48`）会退化为约定。

## 3. 代价、风险与前置条件

### 3.1 必须同步修改的文件清单（机械修改，共 32 个文件）

| 类别 | 文件 | 需改动点 |
| --- | --- | --- |
| 包根解析 | `__init__.py` | 2 处相对导入 |
| 包根解析 | `astrophoto/core/config.py` | `:29` |
| 包根解析 | `astrophoto/host/mcp_runtime.py` | `:151`、`:185` |
| 包根解析 | `mcp/src/astrophoto_mcp/__init__.py` | `:6` |
| 双包根 | `extension/core/_dependencies.py` | `:8` + else 分支 5 行 |
| 双包根 | `extension/siril/_dependencies.py` | `:9` + else 分支 12 行 |
| 包根解析 | `tests/conftest.py` | `:99-102` |
| 配置 | `pyproject.toml` | `:66` `pythonpath`、`:80` `src` |
| 配置 | `.comfyignore` | `:10`、`:16-30` |
| 发布 | `scripts/release.py` | `:83-141` 白名单与前缀分支 |
| 生成 | `scripts/api_inventory.py` | `:98` |
| 生成物 | `docs/api/inventory.json` | 重新生成（186 处路径） |
| 打包测试 | `tests/packaging/test_contents.py` | `:30-38`、`:57-68`、`:106-136` |
| 打包测试 | `tests/packaging/test_mcp_boundary.py` | `:7-9` |
| 打包测试 | `tests/packaging/test_library_architecture.py` | `:14` |
| 打包测试 | `tests/packaging/test_node_inspector_contract.py` | `:9` |
| 打包测试 | `tests/packaging/test_frontend_translation_keys.py` | `:29,37,60,68` |
| 打包测试 | `tests/packaging/test_error_catalog_translations.py` | `:11,17,23,28,33` |
| 前端 | `extension/frontend-entry.ts` | `:2,4` |
| 前端 | `frontend/vite.config.mts` | `:44,47,52-55,80,86` |
| 前端 | `frontend/tsconfig.json` | `:20-21` |
| 前端 | `frontend/eslint.config.mjs` | `:6,14` |
| 前端 | `frontend/package.json` | `:31` |
| 前端 | `frontend/scripts/check-build.mjs` | `:3,8` |
| 前端 | `frontend/scripts/check-proxy.mjs` | `:16-17` |
| 前端 | `frontend/scripts/check-design-tokens.mjs` | `:4` |
| 前端 | `frontend/scripts/design-tokens-baseline.json` | 19 处路径键 |
| 前端测试 | `frontend/tests/host/siril-host.mjs` | `:11` |
| 前端测试 | `frontend/tests/host/siril-presentation.mjs` | `:8` |
| CI | `.github/workflows/ci.yml` | `:28-36` |
| 文档命令 | `AGENTS.md` `:104`、`docs/development.md` `:70,214` | ruff 路径参数（命令文本，写错即失败） |

### 3.2 只是文档措辞（可批量替换，不影响运行）

| 范围 | 数量 | 处理 |
| --- | --- | --- |
| `docs/*.md` 内联路径引用（19 个 md） | `astrophoto/` 122、`extension/` 115、`mcp/src` 13、`frontend/src` 46 | 替换字符串即可 |
| `docs/architecture.md`、`docs/development.md`、`docs/README.md` 的 4 张目录表 | 约 34 行 | 需重写行内容（主键是目录名） |
| `docs/README.md`、`docs/development.md:188-191`、`:207-208`、`:236` 的模块入口指向 | 约 25 处 | 替换 |
| `.agents/skills/` 6 个 md | 约 72 处 | 替换 |
| `README.md` | 0 | 无需改 |
| `.agents/features/`（含 `completed/`、`active/`） | 约 7255 处 | 历史证据，按项目规则不回改；仅本 Feature 自身文档写新路径 |

### 3.3 风险

1. **Registry 构件静默漏包**：`.comfyignore` 是 gitwildmatch 反选清单，移动后 `!extension/core/*.py` 这类规则不再命中 `src/extension/core/*.py`；`extension/*` 忽略规则也不再命中（`extension/` 前缀不再存在），结果可能是源码被**打进**构件（无害但违例）或 `src/` 整体被新规则忽略（发布缺文件）。`scripts/release.py:129-140` 的 `parts[0]` 分支会在 `check_registry` 抛 `Unexpected Registry content`，属可诊断失败，**不会**静默放过——这是主要安全网。证据：`scripts/release.py:113-140`、`tests/packaging/test_contents.py:30-38`。
2. **`mcp/src` 双层嵌套的歧义**：若按字面 `src/mcp/src/astrophoto_mcp/`，`parents[3]` 从仓库根变成 `src/`，且 `pythonpath` 需写 `src/mcp/src`；若顺手压平为 `src/mcp/astrophoto_mcp/`，则 `parents[3]` 恰好仍是仓库根，但 Registry 白名单、`test_contents.py:68` 的 `installed/"mcp"/"src"`、`docs/modules/mcp.md:7,25`、`docs/architecture.md:16` 全部要重算。**这两个方案的文件清单不同，需在动工前定死**。
3. **`frontend/` 移动会被 `[tool.comfy]` 与 `pnpm` 双重牵动**：`pyproject.toml:52` 的 `includes = ["js","locales"]` 不含 `frontend`（好），但 `frontend/package.json` 的 `lint` 脚本用 `cd .. && eslint --config frontend/eslint.config.mjs ...`，移动后 `cd ..` 的语义变为 `src/`，等于多一层跳转。证据：`frontend/package.json:31`。
4. **`docs/api/inventory.json` 是 624 KB 生成物**，改动会淹没 diff；建议与源码移动放在同一提交但单独说明。
5. **并行工作风险**：工作树已有 `docs/development.md`、`README.md`、`scripts/start_astrophoto_dev_host.ps1`、`js/` 的未提交修改，其中 `docs/development.md` 正是必改文件之一。动工前需确认这些改动的归属，否则会与本次路径替换冲突。

### 3.4 前置条件

- 先定死两件事：(a) `mcp` 是否保留 `src/` 嵌套；(b) 根 `__init__.py` 采用"相对导入加一层"还是"向 `sys.path` 注入 `src`"。这两个选择决定 3.1 中至少 6 个文件的具体改法。
- 需要能跑完整门禁：`uv run pytest tests/nodes tests/backend`、`tests/packaging`、`tests/integration`、`mcp/tests`、`pnpm -C frontend typecheck/lint/test/check:build/check:proxy`、`uv run python scripts/release.py registry` + `artifacts`（后者是唯一能验证 `.comfyignore` 与白名单同步的手段，证据：`.github/workflows/ci.yml:34-42`）。
- 前端产物 `js/main.js`、`js/assets/main.css` 由 `pnpm -C frontend watch` 生成且当前有未提交改动（`git status`），移动后必须重新构建并确认 `check-build.mjs`、`check-proxy.mjs` 通过。

## 4. 未核实事项

1. **未核实**：ComfyUI 宿主以何种模块名加载本扩展时，根 `__init__.py` 中 `.src.astrophoto...` 的相对导入是否在所有宿主加载路径下成立（宿主仓库不在本工作区，未读取 `nodes.py` / `custom_nodes` 加载实现）。仅确认 `tests/conftest.py:99-102` 是其中一种加载方式。
2. **未核实**：`pyproject.toml:80` `src = ["nodes", ...]` 中的 `nodes` 是否曾存在、是否有外部脚本依赖；只确认当前工作树无 `nodes/` 目录（`ls` 结果）。
3. **未核实**：`.comfyignore` 中无前导斜杠的模式在 `pathspec` 的 `gitwildmatch` 实现下对 `src/frontend/...` 的匹配行为（`frontend/` 是否匹配任意层级）。只确认 `scripts/release.py:65-66` 使用 `PathSpec.from_lines("gitwildmatch", ...)` 与 `spec.match_file(name)`，未实测匹配结果。
4. **未核实**：`docs/api/inventory.json` 中 186 处路径里有多少来自 `mcp/src/...`（59）会随 `mcp` 嵌套方案改变层数；仅按字符串计数，未逐条比对生成逻辑。
5. **未核实**：`.agents/features/` 中是否存在被 `tests/packaging/test_document_navigation.py` 校验的、指向被移动目录的相对链接（该测试遍历 `.agents/features/active/**.md` 的 `](...)` 链接并解析；`docs/` 与 `.agents/skills` 也在其检查范围内）。已读 `test_document_navigation.py:1-30`，未逐条运行其链接解析。
6. **未核实**：`uv.lock` 是否因 `pyproject.toml` 的非依赖字段变动而需要重新生成；只确认锁文件内无 `path =` 依赖且 `[tool.uv] package = false`，未运行 `uv lock --check`。
7. **未核实**：前端 `js/main.js` 内的 48 处 `astrophoto/` 是运行时 HTTP 路由前缀还是构建期嵌入的源码路径，未逐条阅读；若含源码路径则 `check-build.mjs` 的断言可能需要额外调整。
8. **未核实**：把 `mcp/src` 与 `astrophoto` 放到同一 sys.path 根后，是否存在同名模块遮蔽（如 `api`、`core`、`runtime` 等通用顶层名）。仅从目录名观察到 `astrophoto_mcp/api`、`astrophoto/api`、`astrophoto/core`、`astrophoto_mcp/runtime` 等潜在同名概念，但它们是包内模块而非顶层模块，实际遮蔽需实测 `sys.path` 解析。
