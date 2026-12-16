# 方案 B 执行计划：src 作为唯一源码根

目标结构：

```
ComfyUI_AstroPhoto/
  __init__.py                 # 宿主入口：注入 src、装配、WEB_DIRECTORY
  src/
    __init__.py               # 新增，使 src 可作为子包解析
    astrophoto/               # 业务核心 + 两个通道适配器
      api/                    # 人通道（HTTP）
      mcp/                    # Agent 通道（原 mcp/src/astrophoto_mcp，压平）
      core/ database/ storage/ assets/ equipment/ workflow/ system/ host/
    plugin/                   # 宿主接缝（原 extension/core）
    software/                 # 软件适配器族（原 extension/siril）
      siril/
    web/                      # 前端源码（原 frontend）
  tests/                      # 全部 Python 测试，含原 mcp/tests
  js/  locales/               # 构建产物，位置不变
  docs/  scripts/  .agents/
```

## 0. 核心技术决策：导入根从"仓库根"改为"src"

这是整个方案唯一的技术要点，其余都是机械路径替换。

现状：仓库根是导入根。`astrophoto`、`extension`、`astrophoto_mcp` 都是顶层包名，靠 `pythonpath = [".", "mcp/src"]` 与宿主 spec 命名两套机制生效，因此两个 `_dependencies.py` 里存在双包根分支：

```python
# extension/core/_dependencies.py:8（现状）
if __package__ == "extension.core":
    from ...astrophoto.workflow... import ...
else:
    from astrophoto.workflow... import ...   # pytest 下的第二套
```

改为 src 作为导入根后，两套机制合一：

| | 现状 | 方案 B |
| --- | --- | --- |
| 宿主加载 | 包名 `custom_nodes_ComfyUI_AstroPhoto`，子包 `astrophoto.*` | 根 `__init__.py` 把 `src` 注入 `sys.path`，然后 `from astrophoto... import ...` |
| pytest | `pythonpath = [".", "mcp/src"]` | `pythonpath = ["src"]` |
| 跨包导入写法 | 相对导入（`...astrophoto`）+ 双包根分支 | **绝对导入**（`from astrophoto...`） |
| `_dependencies.py` 双分支 | 必需 | **删除**，两个文件各减 5/12 行 |

根 `__init__.py` 目标形态：

```python
"""ComfyUI extension entry point."""

import sys
from pathlib import Path

_SOURCE_ROOT = Path(__file__).resolve().parent / "src"
if str(_SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(_SOURCE_ROOT))

from astrophoto.host.extension import AstroPhotoExtension
from plugin.bundle import node_types          # noqa: F401  注册内置节点
from software.siril.bundle import SirilBundle

WEB_DIRECTORY = "./js"


async def comfy_entrypoint() -> AstroPhotoExtension:
    return AstroPhotoExtension(extensions=(SirilBundle(),))
```

`tests/conftest.py:99-102` 已经在用宿主同款方式加载根 `__init__.py`（`spec_from_file_location` + `submodule_search_locations=[root]`），所以**这一步会被现有测试直接验证**，不需要额外造验证手段。

风险：`astrophoto` / `plugin` / `software` 作为顶层名进入宿主 `sys.modules`。宿主已占用 `astrophoto` 以外的常见名，三者冲突概率低；`software` 最通用，若冲突可在加载前断言并给出明确错误。

## 1. 六步执行

每步结束跑一次验证命令，通过后再进入下一步。不一次性移动全部文件。

### 第 1 步：astrophoto → src/astrophoto（174 文件）

```sh
git mv astrophoto src/astrophoto
printf '"""AstroPhoto source root."""\n' > src/__init__.py
```

改动：

| 文件 | 改动 |
| --- | --- |
| `__init__.py` | 按上节改写（注入 src、绝对导入） |
| `src/astrophoto/core/config.py:29` | `parents[2]` → `parents[3]` |
| `pyproject.toml` | `pythonpath = ["src"]`；`norecursedirs` 去掉 `mcp`、`frontend`，加 `src/web`；`[tool.ruff] src = ["src", "tests"]` |
| `tests/conftest.py` | 不改（`root` 仍指仓库根，`__init__.py` 自己处理 src） |

`astrophoto/` 内部 633 处相对导入**零改动**（相对于包，位置无关）。

验证：

```sh
uv run pytest tests/nodes tests/backend -q
uv run python -c "import sys; sys.path.insert(0,'src'); import astrophoto.core.config as c; print(c.load_config())"
```

失败模式：`config.py` 未改层级 → 宿主启动抛 `ConfigurationError`；`src/__init__.py` 缺失 → 根导入失败，节点全不出现且只有一条 warning。

### 第 2 步：mcp → src/astrophoto/mcp（69 文件）

```sh
git mv mcp/src/astrophoto_mcp src/astrophoto/mcp
git mv mcp/tests tests/mcp
rmdir mcp/src mcp
```

改动：

| 文件 | 改动 |
| --- | --- |
| `src/astrophoto/host/mcp_runtime.py:151-156` | 删 `sys.path.insert` 与 `parents[2]/"mcp"/"src"`；`from astrophoto.mcp.server import create_http_app` |
| `src/astrophoto/host/mcp_runtime.py:185` | `parents[2]` → `parents[3]`（requirements 路径） |
| `src/astrophoto/mcp/**`（69 文件） | `astrophoto_mcp` → `astrophoto.mcp`（绝对导入）；`host/mcp_runtime.py` 的 `CODE_MISSING` 分支删除 |
| `src/astrophoto/mcp/__init__.py` | `parents[3]` 恰好仍正确；建议改为复用 `astrophoto.core.config` 的版本读取，删掉重复的 tomllib |
| `tests/packaging/test_mcp_boundary.py` | **删除**（R2 直接推翻其前提） |
| `pyproject.toml` | `norecursedirs` 无需再列 `mcp` |
| `.github/workflows/ci.yml` | `pytest mcp/tests` → `pytest tests/mcp` |

验证：

```sh
uv run pytest tests/mcp -q
uv run pytest tests/packaging -q
```

失败模式：`mcp_runtime.py` 的 `sys.path` 未删 → 仍可工作但留下死代码；69 文件的绝对导入漏改 → `ModuleNotFoundError: astrophoto_mcp`，由 `CODE_MISSING` 变成 `DEPENDENCY_MISSING` 提示（可诊断）。

### 第 3 步：extension 拆为 plugin + software（103 文件）

```sh
git mv extension/core src/plugin
git mv extension/siril src/software/siril
git rm extension/frontend-entry.ts        # 移到 src/web（第 4 步）
rmdir extension
```

改动：

| 文件 | 改动 |
| --- | --- |
| `src/astrophoto/host/extension.py:11` | `from ...extension.core.bundle import node_types` → `from plugin.bundle import node_types` |
| `src/plugin/_dependencies.py` | 删 `if __package__ == "extension.core"` 分支，全部改 `from astrophoto...` 绝对导入（5 行 else 分支删除） |
| `src/software/siril/_dependencies.py` | 同上（12 行 else 分支删除） |
| `src/plugin/**`、`src/software/siril/**` | 其余 import 不变：两者与 astrophoto 的跨包引用本来就走各自 `_dependencies.py` |

`extension/siril/` 内部 93 个文件**零改动**（与用户"只移动"的要求一致）。

验证：

```sh
uv run pytest tests/nodes -q
uv run pytest tests/packaging -q
```

失败模式：`host/extension.py` 漏改 → 宿主启动 ImportError；`_dependencies.py` 分支未删 → 落到 else 分支后可能导入错误模块，表现为节点注册缺失。

### 第 4 步：frontend → src/web（约 250 文件）

```sh
git mv frontend src/web
git mv extension/frontend-entry.ts src/web/frontend-entry.ts   # 若第 3 步已 rm 则先 git checkout
rm -rf src/web/node_modules
pnpm -C src/web install --frozen-lockfile
```

改动（前端双向依赖，两侧必须同批）：

| 文件 | 现状 | 目标 |
| --- | --- | --- |
| `src/web/vite.config.mts:91` | `new URL('../extension/frontend-entry.ts', ...)` | `new URL('./frontend-entry.ts', ...)` |
| 同文件 `:44-45` | `join(ROOT, '../extension/siril/frontend/locales/en')` | `join(ROOT, '../software/siril/frontend/locales/en')` |
| 同文件 `:107` | `outDir: '../js'` | `outDir: '../../js'` |
| 同文件 `:102` | `'comfy:app': '../../scripts/app.js'` | 不变（指向宿主运行时） |
| `src/web/frontend-entry.ts:2` | `./src/main`（原相对 extension/） | 不变（两者同目录树） |
| `src/web/tsconfig.json` | `include` 含 `../extension/**` | `../plugin/**`、`../software/**` |
| `src/web/eslint.config.mjs:6,14` | files 含 `extension/**` | `src/plugin/**`、`src/software/**` |
| `src/web/package.json:28` | `cd .. && eslint --config frontend/eslint.config.mjs frontend/src extension` | `cd ../.. && eslint --config src/web/eslint.config.mjs src/web/src src/plugin src/software` |
| `src/web/scripts/check-build.mjs:3,8` | `../pnpm-lock.yaml` | 不变（相对 scripts/ 仍是 src/web 内） |
| `src/web/scripts/check-proxy.mjs:16-17`、`check-design-tokens.mjs:4` | 含 `frontend/`、`extension/` | 改前缀 |
| `src/web/scripts/design-tokens-baseline.json` | 19 处路径键 | 批量替换 |
| `src/web/tests/host/siril-host.mjs:11`、`siril-presentation.mjs:8` | 含 `extension/siril` | `src/software/siril` |

验证：

```sh
pnpm -C src/web typecheck
pnpm -C src/web lint
pnpm -C src/web test
pnpm -C src/web check:build
pnpm -C src/web check:proxy
pnpm -C src/web watch      # 确认产物仍写进仓库根 js/
```

失败模式：`outDir` 未改 → 产物写到 `src/js/`，宿主 `WEB_DIRECTORY="./js"` 加载不到（页面空白但无报错）；`tsconfig` include 未改 → typecheck 漏检 plugin/software 的 ts。

### 第 5 步：发布与构件（三处白名单必须同批改）

| 文件 | 改动 |
| --- | --- |
| `.comfyignore` | `extension/*`、`!extension/core/*.py`、`!mcp/src/astrophoto_mcp/` 等前缀全部重写为 `src/extension`→`src/plugin`、`src/software`；`frontend/` → `src/web/` |
| `scripts/release.py:120-140` | `allowed_roots` 与 `parts[0]` 前缀分支按新布局重写（`src/astrophoto/...`、`src/plugin/...`、`src/software/...`） |
| `tests/packaging/test_contents.py:30-38,57-68,106-136` | 归档内字面路径（含 `mcp/src/astrophoto_mcp/server.py`、`installed/"mcp"/"src"`） |
| `docs/api/inventory.json` | 重新生成（186 处路径） |
| `scripts/api_inventory.py:98` | 若含路径常量则同步 |

验证（**唯一能验证构件正确的手段**）：

```sh
uv run python scripts/release.py registry
uv run python scripts/release.py artifacts
uv run pytest tests/packaging -q
```

失败模式：`release.py` 会抛 `Unexpected Registry content`（可诊断，不静默）。`.comfyignore` 若写错而 `release.py` 恰好放过，会漏包或多包——所以必须跑 `registry` 与 `artifacts` 两条。

### 第 6 步：测试路径与文档

| 文件 | 改动 |
| --- | --- |
| `tests/packaging/test_library_architecture.py:14` | `DOMAINS` 路径加 `src/` |
| `tests/packaging/test_node_inspector_contract.py:9` | 同上 |
| `tests/packaging/test_frontend_translation_keys.py:29,37,60,68` | 前端与 locales 路径 |
| `tests/packaging/test_error_catalog_translations.py:11-33` | 5 处 |
| `AGENTS.md:104-118` | ruff / pytest 命令里的路径参数（照抄会直接失败） |
| `docs/development.md:70,214` | 同上 |
| `docs/`（19 个 md，约 300 处内联路径） | 批量替换：`astrophoto/` 122、`extension/` 115、`mcp/src` 13、`frontend/src` 46 |
| `docs/architecture.md`、`docs/development.md`、`docs/README.md` 的 4 张目录表 | **重写行内容**（主键是目录名，不能只替换字符串） |
| `.agents/skills/`（6 个 md，约 72 处） | 批量替换 |

验证：

```sh
uv run pytest tests/packaging/test_document_navigation.py
```

## 2. 一次性改完的清单（遗漏即静默失败）

| 类别 | 位置 | 失败表现 |
| --- | --- | --- |
| 包根解析 | 根 `__init__.py`、`astrophoto/core/config.py:29`、`host/mcp_runtime.py:151,185` | 宿主启动报错 / MCP 起不来 |
| 双包根 | `src/plugin/_dependencies.py`、`src/software/siril/_dependencies.py` | 导入错误模块，节点缺失 |
| 发布白名单 | `.comfyignore`、`scripts/release.py`、`tests/packaging/test_contents.py` | 构件漏包/多包（发布期才暴露） |
| 导入根 | `pyproject.toml` 的 `pythonpath`、`[tool.ruff] src` | 测试全红 / ruff 扫不到 |
| 前端双侧 | `vite.config.mts`、`frontend-entry.ts`、`tsconfig`、`eslint`、`package.json` | 产物路径错 / 类型检查漏检 |
| 文档命令 | `AGENTS.md`、`docs/development.md` 的 ruff 与 pytest 命令行 | 命令照抄即失败 |

## 3. 前置条件与顺序约束

1. **工作树先清干净**：当前有 5 个未提交修改（`README.md`、`docs/development.md`、`js/assets/main.css`、`js/main.js`、`scripts/start_astrophoto_dev_host.ps1`），其中 `docs/development.md` 是第 6 步的必改文件。需先确认归属并提交，否则路径替换会与之冲突。
2. **第 1、2 步先做**，因为它们验证"导入根"这一核心假设；第 3、4 步只依赖它。
3. **第 5 步必须与第 1–4 步同批完成**，不能"先移文件、下次再修发布"——中间态会通过开发测试但在发行时失败。
4. 每步结束后建议单独提交，便于回退；提交信息按项目约定。

## 4. 不做的事

- 不改 `astrophoto/` 内部的文件命名与目录划分（属于另一个 Feature 的命名规范化）。
- 不拆 `software/siril/` 内部结构，不修 `len(extensions) > 1`（用户已明确延后）。
- 不改 MCP 的调用方式（直连属于 R2，与本计划正交；`test_mcp_boundary.py` 的删除是 R2 的前置，但重写新断言另属一项）。
- 不动 `js/`、`locales/`（宿主按包目录加载，与源码位置解耦）。
- 不移动 `benchmark/`、`tests/`（第 1 步只移动 `astrophoto`）。
