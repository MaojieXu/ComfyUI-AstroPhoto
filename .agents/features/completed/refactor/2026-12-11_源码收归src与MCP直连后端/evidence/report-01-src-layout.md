# 报告 01：四处源码布局与打包配置对比（src/ 收归与 MCP 直连的决策依据）

只读探查。所有路径相对 `custom_nodes/ComfyUI_AstroPhoto/`（下称"本仓库根"）或 `C:/Users/Administrator/Desktop/WorkSpace/ComfyUI-0.46.0`（下称"宿主根"）。

## 1. 事实与证据

### 1.1 四处源码布局

| 项目 | 源码根形态 | 证据 |
|---|---|---|
| (a) `reference/comfy-cli` | 顶层 `comfy_cli/`，**无 `src/`**；`tests/` 与包平级，且 `tests/comfy_cli/` 镜像包内部结构 | `ls reference/comfy-cli`（`comfy_cli`、`tests`、`pyproject.toml` 同层）；`ls reference/comfy-cli/tests` 含 `comfy_cli/`、`conftest.py` |
| (b) `reference/comfy-mcp` | **`src/comfy_mcp/`**；`tests/` 在仓库根，不镜像 `src/` | `ls reference/comfy-mcp`（`src`、`tests`）；`ls reference/comfy-mcp/src` → `comfy_mcp` |
| (c) `reference/ComfyUI_frontend` | **`src/`（根包自身）+ `packages/`（13 个）+ `apps/`（1 个）+ `tools/`**；三者是 pnpm workspace 成员，`src/` 不是 | `ls reference/ComfyUI_frontend`；`reference/ComfyUI_frontend/pnpm-workspace.yaml` 前 4 行：`packages: - apps/** - packages/** - tools/**` |
| (d) 宿主根 | **完全平铺**：`comfy/`、`comfy_api/`、`comfy_execution/`、`comfy_extras/`、`api_server/`、`app/`、`blueprints/`、`utils/`、`middleware/` 均为顶层包 | `ls C:/Users/Administrator/Desktop/WorkSpace/ComfyUI-0.46.0` |
| 本仓库当前 | `astrophoto/`、`extension/`、`frontend/`、`mcp/{src,tests}` 平铺在根，`__init__.py` 在根 | `ls` 本仓库根；`find mcp -maxdepth 2` → `mcp/src/astrophoto_mcp` |

### 1.2 打包/构建配置对照

| 项目 | Python 打包 | 关键行 |
|---|---|---|
| (a) comfy-cli | 有 `[build-system]`，setuptools；包发现显式 include 过滤 | `reference/comfy-cli/pyproject.toml:1-2`（`setuptools.build_meta`）、`:85-87`（`[tool.setuptools.packages.find] where=[ "." ] include=["comfy_cli*"]`）、`:89`（`package-data` 逐子包 glob） |
| (b) comfy-mcp | 有 `[build-system]`（setuptools>=77）；**唯一一行布局声明就是 `where = ["src"]`**，无 `package-dir`、无逐包列表 | `reference/comfy-mcp/pyproject.toml:109-114`；`:106-107`（`[project.scripts] comfy-mcp = "comfy_mcp.server:main"`） |
| (c) ComfyUI_frontend | 无 Python 打包；Node 侧 workspace 由 glob 决定，根包 `"private": true` | `reference/ComfyUI_frontend/package.json:1-4`；`pnpm-workspace.yaml`（`apps/**`、`packages/**`、`tools/**`） |
| (d) 宿主根 | **没有打包配置**：`pyproject.toml` 全文 75 行，只含 `[project]` 元数据 + `[tool.ruff]` + `[tool.pylint]`，无 `[build-system]`、无 `[tool.setuptools]`；测试路径靠 `pytest.ini` 的 `pythonpath = .` | `C:/.../ComfyUI-0.46.0/pyproject.toml`（75 行，grep `build-system\|setuptools\|hatch` 无命中）；`C:/.../ComfyUI-0.46.0/pytest.ini` |
| 本仓库当前 | **`[tool.uv] package = false`**——不是可安装发行版，导入完全靠 pytest 的 `pythonpath` | `pyproject.toml:38`；`pyproject.toml:64`（`pythonpath = [".", "mcp/src"]`）；`:65`（`norecursedirs = ["reference","frontend","mcp",".venv","dist"]`）；`:84`（`[tool.ruff] src = ["nodes", "mcp/src", "tests"]`） |

### 1.3 `src/` 布局在 Python 侧实际解决了什么（逐条对应证据）

| 作用 | 证据 | 说明 |
|---|---|---|
| 包发现只需一条声明，不必逐个列包 | `reference/comfy-mcp/pyproject.toml:113-114` `where = ["src"]` | 对比 comfy-cli 必须写 `include = ["comfy_cli*"]`（`:86-87`），因为没有 `src/` 时 `where=["."]` 会扫到 `tests/`、`docs/`、`scripts/` |
| 强制"只有 src/ 里的东西可被导入" | 同上一行 | 根目录下的 `tests/`、`docs/`、`scripts/` 不进 `sys.path`，即使同名也不会被误导入 |
| 让测试跑的是"将被打包的那棵树" | comfy-mcp 无 `pythonpath`、无 conftest 注入 sys.path（`reference/comfy-mcp/pyproject.toml`、`mcp/tests/conftest.py` 之外的 conftest 见 `reference/comfy-mcp/tests/conftest.py`），导入来自安装后的发行版 | 对比本仓库：`pythonpath = [".", "mcp/src"]` 让测试与运行时共用同一份根目录源码，没有"安装件 vs 源码"两层 |
| 单一入口名 | comfy-mcp `[project.scripts]` 指向 `comfy_mcp.server:main` | `src/` 生效后入口名与目录名解耦 |

**结论性事实**：comfy-mcp 的 `src/` 只服务于"作为独立发行版安装"；comfy-cli 用 `include` 过滤 + 平铺 `comfy_cli/` 也达到了"不误扫其他目录"，宿主 ComfyUI 则完全不做包发现（不安装、从根目录直接跑）。三者对本仓库的约束力不同，见第 2 节。

### 1.4 宿主如何找到 `__init__.py` 与 `WEB_DIRECTORY`（本仓库必须满足的硬约束）

宿主 `nodes.py` 的自定义节点加载逻辑：

| 环节 | 事实 | 证据 |
|---|---|---|
| 扫描 | 遍历 `folder_paths.get_folder_paths("custom_nodes")` 的**直接子项**，目录型包按 `<dir>/__init__.py` 加载 | `C:/.../ComfyUI-0.46.0/nodes.py:2354-2365`（`init_external_custom_nodes`）、`:2271`（`os.path.join(module_path, "__init__.py")`） |
| 模块名 | `sys_module_name = module_path.replace(".", "_x_")`；`sys.modules[sys_module_name] = module` 后再 `exec_module` | `nodes.py:2262`、`:2275-2276` |
| 相对导入 | 本仓库根 `__init__.py` 用 `from .astrophoto.host.extension import ...`、`from .extension.siril.bundle import ...`；能成立是因为 spec 落在 `__init__.py` 上，包 `__path__` 即包目录 | 本仓库 `__init__.py:3,10`；`nodes.py:2271-2276` |
| `WEB_DIRECTORY` | 相对**包目录**（`module_dir`，即 `custom_nodes/<目录>`）解析，而不是相对 `__init__.py` 的 Python 包路径 | `nodes.py:2299-2303`（`os.path.join(module_dir, WEB_DIRECTORY)`）；本仓库 `__init__.py:5` `WEB_DIRECTORY = "./js"` |
| 备用 web 目录 | 若 `[tool.comfy].web` 存在则同样以 `<module_path>/<web>` 注册 | `nodes.py:2282-2296`；本仓库 `pyproject.toml:46-52` 的 `[tool.comfy]` **只有 `includes = ["js","locales"]`，没有 `web` 键**，故实际只走 `WEB_DIRECTORY` |
| 节点相对模块名 | `node_cls.RELATIVE_PYTHON_MODULE = "custom_nodes.<包名>"` | `nodes.py:2309`、`:2339` |

### 1.5 本仓库中会因 `src/` 位移而失效的硬编码路径（全部已核实）

| 文件:行 | 现状 | 移入 `src/` 后 |
|---|---|---|
| `astrophoto/core/config.py:29` | `Path(__file__).resolve().parents[2] / "pyproject.toml"` 读版本身份 | 变成 `src/pyproject.toml`，读不到（除非把 pyproject 也移入或改索引） |
| `astrophoto/host/mcp_runtime.py:151` | `parents[2] / "mcp" / "src"` 注入 `sys.path` 后 `from astrophoto_mcp.server import create_http_app` | `parents[2]` 变为 `src/`，需改为 `src/mcp/src` 或（若去掉内层 `src`）`src/mcp` |
| `astrophoto/host/mcp_runtime.py:185` | `parents[2] / "requirements.txt"` 用于 PowerShell 修复提示 | `requirements.txt` 在根，索引 +1 |
| `mcp/src/astrophoto_mcp/__init__.py:6` | `parents[3] / "pyproject.toml"` 读版本 | 深一层后索引 +1 |
| `scripts/release.py:19` | `ROOT = parents[1]`（仓库根） | 仍成立（脚本未移动），但其 `allowed_roots` 判断失效，见下行 |
| `scripts/release.py:120-133` | `allowed_roots = {"astrophoto","extension","js","locales","mcp"}` 并对 `parts[0]` 硬编码前缀判断（`astrophoto/*.py`、`mcp/src/astrophoto_mcp/`、`extension/...` 层级） | `parts[0]` 全变成 `src`，发行构件校验直接抛 `Unexpected Registry content` |
| `tests/packaging/test_contents.py:44-46,110-111` | 断言归档内存在 `mcp/src/astrophoto_mcp/server.py`、`astrophoto/databases` 等字面路径 | 全部需改字符串 |
| `tests/packaging/test_mcp_boundary.py:6-7` | `MCP = ROOT / "mcp/src/astrophoto_mcp"` | 路径需改；且其断言与 R2 直接冲突（见 2.2） |
| `frontend/vite.config.mts`（`outDir: '../js'`、`entry '../extension/frontend-entry.ts'`、i18n 读 `../extension/siril/frontend/locales`） | 相对 `frontend/` 上一级 | 若 `frontend/` 与 `extension/` 同步移入 `src/`，相对关系不变；`js/` 留在根则 `outDir` 需改为 `'../../js'` |
| `frontend/tsconfig.json`（`include` 里 `"../extension/**"`）、`frontend/eslint.config.mjs`（files 里 `'extension/**'`、lint 脚本 `cd .. && eslint ... frontend/src extension`）、`frontend/package.json` 的 `lint`/`test:*` 脚本 | 相对仓库根 | 全部需按新层级调整 |

同时 `js/`、`locales/` **不需要**移动：`WEB_DIRECTORY` 与 `[tool.comfy].includes` 都以包目录为基准（1.4），产物位置与源码位置本就解耦。

## 2. 对本需求的直接含义

### 2.1 R1（`src/` 收归四目录）

1. **技术上不阻断宿主加载，但不是零成本。** 宿主只要求 `<包目录>/__init__.py` 存在且可导入（`nodes.py:2266-2276`），`src/` 本身对宿主透明；`WEB_DIRECTORY` 因为按包目录解析（`nodes.py:2299-2303`），只要 `js/` 不动就完全不受影响。真正的成本集中在 1.5 的 12 处路径与 3 类配置（pytest `pythonpath`、ruff `src`/`extend-exclude`、`.comfyignore` 逐条 `!extension/core/*.py` 白名单）。
2. **本仓库不会因此获得 comfy-mcp 的收益。** `[tool.uv] package = false`（`pyproject.toml:38`）意味着这里没有 `[tool.setuptools.packages.find]` 这样的包发现声明可简化；测试隔离靠的是 `pythonpath = [".", "mcp/src"]`（`:64`）与 `--import-mode=importlib`，不是"安装件 vs 源码"分层。收归 `src/` 后要做的是把 `pythonpath` 改成 `["src", "src/mcp/src"]`（或去掉内层 `src` 后 `["src"]`），并同步 `norecursedirs`（`:65`）与 ruff `src`（`:84`，其中 `nodes` 已是陈旧目录名）。
3. **它会实际解决的一件事**：根目录当前有 `reference/`、`tests/`、`scripts/`、`build/`、`dist/`、`js/` 与四个源码目录混排，`norecursedirs` 必须逐项排除（`:65` 已列出 `reference`、`frontend`、`mcp`）；收归后"可导入源码"与"其他目录"在物理上分开，`norecursedirs`/`extend-exclude` 这类枚举可以缩短。这是可验证的收益，但属于整洁性收益，不是功能性收益。
4. **一个必须显式决定的点**：`from .src.astrophoto...` 要求 `src/` 可作为子包解析。加 `src/__init__.py` 是最直接的（与 comfy-mcp 的 `src/` 无 `__init__.py` 形成对比——那边不需要，因为它是安装顶层；这边 `src/` 是**根包的子包**）。若不加入，需确认命名空间包子包在 `exec_module` 下的行为，属未核实项（见 4）。

### 2.2 R2（MCP 直连后端 / 薄包装）

1. **R2 与 R1 基本正交。** `src/` 只是路径问题；直连与否是导入边界问题。两者的交点只有一处：`astrophoto/host/mcp_runtime.py:151-154` 现在靠 `sys.path.insert` 找 `astrophoto_mcp`；若直连使 `astrophoto` 与 `astrophoto_mcp` 同处一个 `pythonpath` 根，这段 `sys.path` 注入可以删掉——这既是 R2 的收益，也是 R1 布局选择的判据（`astrophoto_mcp` 与 `astrophoto` 平级最省事）。
2. **现行门禁明确禁止 R2 的一种实现。** `tests/packaging/test_mcp_boundary.py:22-26` 断言 `mcp/src` 下任何模块都不得 `import astrophoto` / `extension`；`docs/development.md:226` 把它写成自动门禁条款，`docs/development.md:191` 与 `.agents/skills/mcp-develop/SKILL.md` 写"只经宿主和扩展公开 HTTP"。R2 若"直接 import 业务模块"，这条测试与文档必须同步改写，否则会红。
3. **现状确认 MCP 侧确实没有后端导入**：`rg "^(from|import) " mcp/src/astrophoto_mcp` 中无 `astrophoto`/`extension` 命中，`mcp/src/astrophoto_mcp/api/{http,comfy}.py`、`config.py:5` 走 `httpx`。因此 R2 是新增能力，不是放宽既有泄漏。
4. **"薄包装"在参考项目里有先例但形态不同**：comfy-mcp 自述 "a thin wrapper over comfy-cli"（`reference/comfy-mcp/pyproject.toml:3`），其做法是 **shell out 到 `comfy` 二进制**而不声明依赖（同文件 `dependencies` 后的长注释、`reference/comfy-mcp/tests/test_packaging.py:1-25` 固化了"不声明、在 README 说明"的决策）。这是"薄"的第三种形态（进程边界 + 运行期版本校验），可作为候选方案之一。

## 3. 代价、风险与前置条件

| 项 | 内容 |
|---|---|
| 成本（R1） | 12 处硬编码路径（1.5 表）+ `pytest pythonpath`/`norecursedirs`/ruff `src`/`.comfyignore` 白名单/`scripts/release.py` 20 余条字面路径 + 3 个测试文件的字面断言 + 前端 `vite/tsconfig/eslint/package.json` 相对路径。全部是机械改动，但漏一处就是"测试绿、发行件坏"或"宿主能起、MCP 起不来" |
| 风险 1 | `scripts/release.py:120-133` 的 `allowed_roots` 与 `parts[0]` 判断会让发行构件在收归后**直接抛错**，这是好事（失败可见），但必须与迁移同批改 |
| 风险 2 | `.comfyignore` 现在是"逐文件白名单"（`!extension/core/*.py`、`!mcp/src/astrophoto_mcp/`）；收归后前缀全改，且它的通配语义与 `registry_files()`（`scripts/release.py:61-71`，git ls-files + pathspec 过滤）绑定，写错会静默打包多余文件或漏文件 |
| 风险 3 | `astrophoto/core/config.py:29` 与 `mcp/src/astrophoto_mcp/__init__.py:6` 都靠 `parents[N]` 读 `pyproject.toml` 版本；层级错位会让**运行时**抛 `ConfigurationError` 或 `FileNotFoundError`，且发生在宿主启动阶段 |
| 风险 4 | 宿主加载时的相对导入链（`__init__.py:3`）一旦改成 `.src.` 前缀，`src/` 的包语义必须成立（见 2.1 第 4 点，未核实）；这一处失败表现为"节点全部不出现 + 一条 warning"，不 crash，容易被忽略 |
| 前置条件 | (1) 选定 `src/` 内层布局（是否保留 `mcp/src` 二层、`astrophoto` 与 `astrophoto_mcp` 是否平级）；(2) 确认 `src/__init__.py` 取舍；(3) R2 若落地，先决定改写 `test_mcp_boundary.py` 的方式（删除 / 收窄为"不得直接访问 DB 与文件"之类新不变式），避免门禁与需求长期矛盾；(4) 1.5 的 12 处路径与 4 处配置作为一次原子提交，不做分批"先移文件后修路径" |
| 建议的可验证顺序 | 先移 `astrophoto/`+`extension/`（宿主加载与节点注册的主路径）→ 跑 `uv run pytest tests/nodes tests/backend` + 重启宿主确认节点与 `js` 资源；再移 `mcp/`→ 跑 `uv run pytest mcp/tests` 与 MCP 启动；最后移 `frontend/`→ `pnpm -C ... watch` 确认产物仍进根 `js/` 并刷新页面 |

## 4. 未核实事项

1. **`src/` 作为根包子包（不加 `__init__.py`）时，宿主 `spec_from_file_location` + `exec_module` 下 `from .src.astrophoto...` 是否可靠**——未实测。仅核实了宿主加载 `<dir>/__init__.py` 的方式（`nodes.py:2271-2276`），未运行过带 `src/` 的包。
2. **`governance` 自定义节点策略对 `src/` 目录的摘要计算**（`C:/.../ComfyUI-0.46.0/app/governance.py:123-141`、`_is_measured`）是否对新增层级有任何假设——只读到 `pack_module_spec`/`pack_digest` 入口，未确认 `_is_measured` 的路径规则。
3. **`comfy_config` 解析 `pyproject.toml` 时对 `[tool.comfy]` 的完整 schema**：本仓库没有 `web` 键（`pyproject.toml:46-52`），实测走的是 `WEB_DIRECTORY` 分支；未核实 `includes` 在宿主侧是否被读取，还是仅 comfy-cli 打包使用（`nodes.py:2282-2296` 只读 `tool_comfy.web`）。
4. **`pyproject.toml:63` 的 `addopts = "-p mcp"` 指向哪个插件**：`pythonpath` 里 `mcp/src` 下只有 `astrophoto_mcp`，未找到名为 `mcp` 的本地插件模块；环境内 `mcp-2.3.0.dist-info` 无 `pytest11` entry point（`grep` 无命中）。可能是 `sys.path` 上的 `mcp` 第三方包被当作插件加载，未进一步确认其影响。
5. **comfy-cli / comfy-mcp 的测试是否完全不依赖 `pythonpath`**：两个 pyproject 均无 `[tool.pytest.ini_options] pythonpath`（已读全文件），但未逐个确认 `tests/conftest.py` 是否注入 `sys.path`（仅确认文件存在）。
6. **`docs/development.md:60` 提到 `nodes/` 目录**，本仓库根实际无 `nodes/` 目录（`ls` 未见），ruff `src` 也含 `nodes`（`pyproject.toml:84`）。属既有陈旧引用，是否随本次迁移一并清理未决定。
