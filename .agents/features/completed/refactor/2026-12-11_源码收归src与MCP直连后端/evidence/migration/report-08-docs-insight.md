# report-08 文档层迁移探查（源码收归 src）

## 0. 基准声明与范围

- 探查基准：`git status --porcelain` 显示工作树有未提交修改 —— `README.md`、`docs/development.md`、`js/assets/main.css`、`js/main.js`、`scripts/start_astrophoto_dev_host.ps1`（M），以及未跟踪的 `.agents/features/active/refactor/`、`.agents/features/active/research/`（`??`）。HEAD 为 `105ae959 Return to asset library after import`。**本报告全部结论以工作树内容为准**，行号均为当前工作树行号；若 HEAD 与工作树不同，以工作树为准。
- 本次只做只读探查（`ls`/`find`/`wc`/`grep`/`sed`/`cat`/`git status`/`git log`/`git ls-files`），未修改、移动、新建任何仓库文件，仅写出本报告。
- 迁移方案 B（已定）：`astrophoto/` → `src/astrophoto/`；`mcp/src/astrophoto_mcp/` → `src/astrophoto/mcp/`；`mcp/tests/` → `tests/mcp/`；`extension/core/` → `src/plugin/`；`extension/siril/` → `src/software/siril/`（内部零改动）；`extension/frontend-entry.ts` → `src/web/frontend-entry.ts`；`frontend/` → `src/web/`；`tests/` 保留在根；`js/`、`locales/` 不动。`pythonpath = ["src"]`，ruff `src = ["src", "tests"]`（现状见 `pyproject.toml:64`、`pyproject.toml:84`）。

## 1. (a) `docs/` 逐文件行数与被迁移路径出现次数

统计方式：`wc -l` 取行数；`grep -o "<字面量>" | wc -l` 取出现次数（每个位置计一次，含同一行的多次出现）。四列为字面量 `astrophoto/`、`extension/`、`mcp/src`、`frontend/src`。

| 文件 | 行数 | `astrophoto/` | `extension/` | `mcp/src` | `frontend/src/` |
| --- | ---: | ---: | ---: | ---: | ---: |
| `docs/architecture.md` | 133 | 22 | 7 | 2 | 3 |
| `docs/development.md` | 265 | 20 | 8 | 6 | 6 |
| `docs/README.md` | 103 | 8 | 4 | 1 | 2 |
| `docs/api/README.md` | 69 | 9 | 0 | 0 | 0 |
| `docs/api/http/contracts.md` | 225 | 7 | 0 | 0 | 0 |
| `docs/api/http/examples.md` | 40 | 8 | 0 | 0 | 0 |
| `docs/api/mcp/contracts.md` | 220 | 1 | 0 | 1 | 0 |
| `docs/api/mcp/examples.md` | 531 | 0 | 0 | 0 | 0 |
| `docs/modules/assets.md` | 109 | 2 | 0 | 0 | 1 |
| `docs/modules/diagnostics.md` | 150 | 11 | 0 | 1 | 4 |
| `docs/modules/equipment.md` | 68 | 5 | 0 | 0 | 1 |
| `docs/modules/frontend.md` | 80 | 0 | 3 | 0 | 10 |
| `docs/modules/frontend-components.md` | 81 | 0 | 1 | 0 | 5 |
| `docs/modules/frontend-design.md` | 175 | 0 | 1 | 0 | 7 |
| `docs/modules/mcp.md` | 67 | 6 | 0 | 2 | 0 |
| `docs/modules/nodes.md` | 180 | 0 | 76 | 0 | 0 |
| `docs/modules/siril.md` | 174 | 8 | 13 | 0 | 2 |
| `docs/modules/storage.md` | 181 | 12 | 0 | 0 | 2 |
| `docs/modules/workflow.md` | 81 | 3 | 2 | 0 | 3 |
| `docs/support/astrophoto-bug-report/SKILL.md` | 16 | 0 | 0 | 0 | 0 |
| **合计** | **2948** | **122** | **43** | **10** | **46** |

补充口径（决定改法）：上表含**markdown 相对链接**与**纯文本/代码串**两类。按文件给出的链接型路径数（即 Markdown 链接形态 `]` 紧跟 `(`，目标落在 `astrophoto/`、`extension/`、`mcp/src`、`frontend/src`、`mcp/tests` 下）：

| 文件 | 链接型路径数 | 说明 |
| --- | ---: | --- |
| `docs/modules/nodes.md` | 73 | 其中 72 条为指向 `../../extension/` 的 Markdown 链接（`docs/modules/nodes.md:11-15` 等节点表逐行源码列） |
| `docs/api/http/contracts.md` | 4 | `../../../tests/...`、`../../../astrophoto/assets/catalog/` 等 |
| `docs/api/mcp/contracts.md` | 4 | `../../../mcp/tests/...`、`../../../mcp/src/astrophoto_mcp/tools/projects.py`（`:152`） |
| `docs/development.md` | 7 | 例：`:207` `../astrophoto/core/error_catalog.py`、`:208` `../frontend/src/features/tasks/TaskPanel.vue` |
| `docs/modules/storage.md` | 5 | 例：`docs/modules/storage.md:19` `../../astrophoto/storage/lifecycle.py` |
| `docs/api/README.md` | 3 | `docs/api/README.md:52` `../../astrophoto/host/bootstrap.py`、`../../astrophoto/api/routes.py`、`../../astrophoto/api/security.py` |
| `docs/modules/equipment.md`、`docs/modules/frontend.md`、`docs/modules/frontend-design.md`、`docs/modules/workflow.md` | 各 2 | — |
| `docs/modules/mcp.md`、`docs/modules/siril.md` | 各 1 | — |
| 其余（architecture、docs/README、assets、diagnostics、frontend-components、examples 两页） | 0 | 全部为正文代码串 |

**关键约束（证据）：** `tests/packaging/test_document_navigation.py:9`、`:19-35` 会对 `README.md`、`AGENTS.md`、`mcp/README.md`、`benchmark/README.md` 及 `docs/**/*.md`、`.agents/skills/**/*.md`、`.agents/features/active/**/*.md` 里的每个相对链接做存在性断言（`if not path.exists(): errors.append(...)`）。因此**任何被迁移的目录只要在文档里以相对链接出现，链接就会变成死链**，这 100 条链接型路径必须逐一改写，不能只改正文文字。

## 2. (b) 三个主文档中含目录/路径的表格段落定位与判定

### 2.1 `docs/architecture.md`

| 表格/段落 | 行号范围 | 内容 | 判定 |
| --- | --- | --- | --- |
| 「组成与技术栈」表 | `docs/architecture.md:9-16`（表头 `:9-10`，数据行 `:11-16`） | 2 列：`\| 组成 \| 实际入口与作用 \|`；6 行，每行首列或次列含 `extension/core/`、`astrophoto/host/`、`astrophoto/api/`、`extension/siril/`、`extension/frontend-entry.ts`、`frontend/src/`、`mcp/src/astrophoto_mcp/` | **字符串替换即可**。列语义不随路径变化，仅替换 6 行内的路径字面量（注意 `:13` 的 `system/`、`storage/` 等是 `astrophoto/` 的省略前缀写法，替换后需保持一致，建议一并写全为 `src/astrophoto/system/` 等） |
| 「模块职责与依赖方向」表 | `docs/architecture.md:33-48`（表头 `:33-34`，数据行 `:35-48`） | 3 列：`\| 提供方 / 所有者 \| 责任和可依赖的边界 \| 主要消费者 \|`；14 行，首列几乎全是源码目录（`astrophoto/host/`、`astrophoto/core/`、`astrophoto/app.py`、`extension/core/`、`extension/siril`、`frontend/src/`、`mcp/src/astrophoto_mcp/`） | **字符串替换即可**（首列是「所有者路径」，映射后仍是路径；`extension/siril` 在 `:46` 无尾斜杠，须单独匹配） |
| 素材/设备调用边界段 | `docs/architecture.md:52`（普通段落，非表格） | 含 `astrophoto/assets/`、`astrophoto/equipment/devices/`、`trains/` | 字符串替换即可 |
| 其余正文路径 | `:23`、`:26`、`:79`、`:81`、`:83` | `astrophoto/host/`、`astrophoto/system/`、`astrophoto/workflow/results.py`、`extension/frontend-entry.ts` | 字符串替换即可 |
| 架构图 mermaid | `docs/architecture.md:105-133` | 无源码路径（只有中文标签与 `/astrophoto/v1` 之类的 HTTP 前缀） | 无需改动 |

### 2.2 `docs/development.md`

| 表格/段落 | 行号范围 | 内容 | 判定 |
| --- | --- | --- | --- |
| 「仓库布局」表 | `docs/development.md:8-20`（表头 `:8-9`，数据行 `:10-20`） | 2 列：`\| 路径 \| 开发入口 \|`；11 行，右列大量路径：`astrophoto/host/`…`mcp/src/astrophoto_mcp/`、`mcp/tests/`、`frontend/src/`、`frontend/tests/`、`frontend/scripts/`、`js/`、`locales/`、`tests/*` | **表格结构需重写（局部）**。这不是纯字符串替换：`:15` 一行同时承载三个将被拆散的目标（`extension/frontend-entry.ts`→`src/web/`，`extension/siril/`→`src/software/siril/`，`extension/siril/frontend/`→`src/software/siril/frontend/`）；`:19` 一行同时承载 `mcp/src/astrophoto_mcp/` 与 `mcp/tests/`，而两者迁往**不同父目录**（`src/astrophoto/mcp/` 与 `tests/mcp/`）。要继续保持「一行 = 一个可识别区域」的语义，必须把 `:15`、`:19` 拆行或重写行内描述；`:16`、`:17`（`frontend/src/`、`frontend/tests/`、`frontend/scripts/`）迁到 `src/web/` 后可整体前缀替换，但 `:18` 的 `js/`、`locales/` 不动，需要保留为独立行 |
| 环境基准表 | `docs/development.md:22-28` | 无源码路径（uv / ComfyUI / CI 版本） | 无需改动 |
| 「测试分层」表 | `docs/development.md:87-93`（表头 `:87-88`，数据行 `:89-93`） | 4 列；`:89` 含 `tests/nodes/`、`tests/backend/`、`mcp/tests/`；`:92` 含 `frontend/tests/host/`；`:93` 含 `tests/packaging/`、`scripts/api_inventory.py` | **字符串替换即可**（`mcp/tests/`→`tests/mcp/`、`frontend/tests/`→`src/web/tests/`；`tests/` 与 `scripts/` 不动） |
| 「素材库与设备库测试入口」表 | `docs/development.md:110-119`（表头 `:110-111`，数据行 `:112-119`） | 3 列，路径全在 `tests/integration/`、`tests/backend/`、`tests/packaging/` | **无需改动**（`tests/` 保留在根） |
| 「新增或修改功能」表 | `docs/development.md:186-191`（表头 `:186-187`，数据行 `:188-191`） | 3 列；`:188` `frontend/src/features/`，`:190` `extension/siril/registry.py`，`:191` `mcp/src/astrophoto_mcp/tools/` | **字符串替换即可** |

`docs/development.md` 其余含路径的正文/命令行（非表格）：

| 行 | 内容摘要 | 判定 |
| --- | --- | --- |
| `:60` | 「`astrophoto/`、`extension/`、`nodes/` 的 Python 代码…必须重启宿主」 | 字符串替换即可（`nodes/` 不动） |
| `:70` | `uv run ruff check astrophoto extension mcp/src mcp/tests scripts tests __init__.py` | 命令行需整体改写为 `src tests` 口径（`pyproject.toml:84` 同步） |
| `:97`、`:98` | `uv run pytest tests/nodes tests/backend` / `uv run pytest tests/integration -m "not host"` | 无需改动 |
| `:99` | `uv run pytest mcp/tests` | 改为 `uv run pytest tests/mcp` |
| `:197`、`:199`、`:199` | `astrophoto/core/error_catalog.py`、`astrophoto.system.runlog`、`astrophoto/system/log_events.py` | 字符串替换即可 |
| `:207`、`:208` | 链接 `../astrophoto/core/error_catalog.py`、`../frontend/src/i18n/errorText.ts`、`../frontend/src/features/tasks/TaskPanel.vue` 等 | 链接目标需改写，否则 `test_document_navigation.py` 失败 |
| `:214` | 门禁 `uv run ruff check astrophoto extension mcp/src mcp/tests scripts tests __init__.py` | 同上命令行改写 |
| `:218` | `uv run pytest mcp/tests` | 改为 `tests/mcp` |
| `:226` | 「`test_mcp_boundary.py` 证明 `mcp/src` 不导入 `astrophoto`/`extension`」 | 语义需重述：迁移后 MCP 在 `src/astrophoto/mcp/`，与 `src/astrophoto/` 同树，「不导入 `astrophoto`」的表述不再成立，需按新边界改写 |
| `:236` | `astrophoto/workflow/node_definition.py`、`frontend/src/node_components/`、`extension/core/nodes/`、`extension/core/bundle.py`、`extension/siril/registry.py` | 字符串替换即可 |
| `:253` | 发行构件清单：`mcp/src/astrophoto_mcp/` 运行源码、根入口、`nodes/`、`astrophoto/` … | **需重述**：`.comfyignore`（见 §6 风险）与新路径的对应关系变化 |

### 2.3 `docs/README.md`

| 表格/段落 | 行号范围 | 内容 | 判定 |
| --- | --- | --- | --- |
| 「按任务进入」表 | `docs/README.md:6-20`（表头 `:6-7`，数据行 `:9-20`；`:8` 为空行） | 3 列：`\| 任务 \| 首先阅读 \| 主要落点与验证 \|`；12 行，第三列密集含源码路径（`:9` `astrophoto/assets/`、`:12` `extension/core/nodes/`+`extension/siril/nodes/`+`astrophoto/workflow/`+`frontend/src/node_components/`、`:16` `mcp/src/astrophoto_mcp/`+`mcp/tests/`、`:20` `astrophoto/`+`extension/`+`mcp/`） | **字符串替换即可**（列语义仍是「落点路径」，逐格替换；`:20` 的 `astrophoto/`、`extension/`、`mcp/` 是整树概括，替换后建议写成 `src/astrophoto/`、`src/plugin/`+`src/software/siril/`、`src/astrophoto/mcp/`，属于措辞级替换，非结构重排） |
| 「知识所有者」表 | `docs/README.md:24-33`（表头 `:24-25`，数据行 `:26-33`） | 3 列；只有 `docs/` 内部路径与 `modules/`，无源码路径 | **无需改动** |
| 「状态约定」表 | `docs/README.md:37-44` | 无源码路径 | 无需改动 |
| Feature 主题表 | `docs/README.md:55-69`（表头 `:55-56`，数据行 `:57-69`） | 路径全为 `.agents/features/...` | 无需改动（注意 `:53`、`:54` 提到的 `.agents/features/{active\|abandoned\|completed\|paused}/{工作性质}/{日期_名称}/log.md` 本次不迁） |
| 「接口」段 | `docs/README.md:85-92` | `uv run python scripts/render_api_reference.py --output .artifact/api-reference` | 无需改动（`scripts/` 不迁） |
| 「跨模块待核对项」表 | `docs/README.md:97-102`（表头 `:97-98`，数据行 `:99-102`） | 无源码路径（只有 `modules/*.md` 链接） | 无需改动 |

## 3. (c) `AGENTS.md` 与 `README.md`

### 3.1 `AGENTS.md`（139 行）

| 行 | 类型 | 内容 | 影响 |
| --- | --- | --- | --- |
| `:37` | 段落（工程风格） | 「按 `astrophoto/` 的领域与服务职责组织业务逻辑」 | 字符串替换即可（→ `src/astrophoto/`） |
| `:99` | 命令行 | `uv run pytest tests/nodes tests/backend` | 无需改动 |
| `:100` | 命令行 | `uv run pytest mcp/tests` | 改为 `tests/mcp` |
| `:101` | 命令行 | `uv run pytest tests/integration -m "not host"` | 无需改动 |
| `:104` | 命令行 | `uv run ruff check astrophoto extension nodes mcp/src mcp/tests scripts tests __init__.py` | 整体改写（`src tests` 必检；`nodes` 目录仍在根） |
| `:105` | 命令行 | `uv run pytest tests/packaging/test_document_navigation.py` | 无需改动（但此测试正是链接校验器） |
| `:7` | 段落 | `frontend/package.json` | 需改（→ `src/web/package.json`） |
| `:96`、`:97`、`:98`、`:102`、`:103`、`:110` | 命令行 | `pnpm -C frontend install/build/watch/typecheck/lint` | 全部需改为 `pnpm -C src/web ...`；`:110` 同时提到 `js/main.js`、`js/assets/main.css`（不迁） |
| `:39` | 段落 | 「遵循 `pyproject.toml` 的 Ruff 配置」 | 无需改动（`pyproject.toml` 在根） |

`AGENTS.md` **没有**表格结构中的路径，全部是正文代码串或命令行。

### 3.2 `README.md`（57 行，工作树已修改）

- **无源码树路径**（没有 `astrophoto/`、`extension/`、`mcp/src`、`frontend/src` 出现）。
- 受影响的只有 `pnpm -C frontend` 命令行：`README.md:33` `pnpm -C frontend install --frozen-lockfile`、`README.md:34` `pnpm -C frontend build`（`frontend/` → `src/web/`）。
- `README.md:27`、`:32` 的 `uv pip install --python ... -r requirements.txt` 不受源码布局影响（`requirements.txt` 在根）。
- `README.md:51-53` 三个链接均指向 `docs/`、`docs/development.md`、`docs/README.md`，不受影响。

## 4. (d) `docs/api/` 的 inventory 与示例页生成链

| 环节 | 证据 | 结论 |
| --- | --- | --- |
| 清单生成器 | `scripts/api_inventory.py:1`（docstring「Inspect registered HTTP definitions and MCP schemas without business calls.」）、`:18` `ROOT = Path(__file__).resolve().parents[1]` | 在**进程内**导入 `astrophoto.api.routes`、`astrophoto_mcp.server`、`extension.siril.bundle`（`scripts/api_inventory.py:19-21`）。这三个模块的导入路径在迁移后全部改变，脚本的 import 语句必须改（映射：`astrophoto.` → `astrophoto.`（`src/` 后仍是同名包，因 `pythonpath=["src"]`，**import 语句不变**）；`extension.siril.bundle` → `astrophoto... ` 不等价，仍是 `src/software/siril/bundle.py`，包名取决于是否新增包声明——见 §6 未核实） |
| 清单产物 | `docs/api/inventory.json`，由 `git ls-files docs/api/` 确认为**已检入**（tracked） | 检入。生成命令见 `docs/api/README.md:37`：`uv run python -m scripts.api_inventory --output docs/api/inventory.json` |
| 渲染器 | `scripts/render_api_reference.py:1`（「Render the registered HTTP and MCP APIs from the checked-in inventory.」）、`:9-13`（`DATA = ROOT/'docs/api/inventory.json'`、`CONTRACTS`、`MCP_CONTRACTS`、`MCP_EXAMPLES`） | 只读 `docs/api/inventory.json` 与三份手写 md，**不导入源码**，因此**渲染器本身不受迁移影响**。但 `:51` 的 `model_heading` 用 `qualified.removeprefix('astrophoto.')` 处理模块限定名，若 MCP 包限定名变化（`astrophoto_mcp.*` → `astrophoto.mcp.*`），生成页中的模型标题文本会变化 |
| 生成命令 | `docs/api/README.md:34-41` 三行：`uv run python -m scripts.api_inventory --output docs/api/inventory.json`、`uv run python scripts/render_api_reference.py --output build/api-reference`、`uv run pytest tests/packaging/test_api_inventory.py -q` | 命令本身不改路径 |
| 生成物是否检入 | `docs/api/README.md:24`「路由页、字段模型和分类 Schema 页不检入仓库」；`docs/api/README.md:44`（`.gitignore` 中）；`tests/packaging/test_api_inventory.py:154-156` 断言 `docs/api/http/routes.md` 与 `docs/api/mcp/<name>.md` 不存在 | **只有 `inventory.json` 检入；渲染页不检入** |
| 示例页 | `docs/api/http/examples.md:1-7`「本文仅提供调用示例…以 HTTP 契约为准」；`docs/api/mcp/examples.md:1-3` + `:5-20` 结构（`### tool-name` + ```json 代码块） | **手写维护，非生成**。证据：`tests/packaging/test_api_inventory.py:175-180` 读取 `docs/api/mcp/examples.md` 并把每个 `### name` + json 块解析成 `{工具名: 参数}`，断言键集合等于工具集合且每条按实际 Schema 校验——即示例页是**被校验的手写产物**，不是渲染器输出（`render_api_reference.py` 只 import 了它作为链接来源，`:13`） |
| 示例页中的源码路径 | `docs/api/http/contracts.md:42`（`../../../tests/integration/test_storage_api.py`）、`:79`（`../../../astrophoto/assets/catalog/`）、`:110`（`../../../astrophoto/assets/direct_imports/`）、`:175`（`../../../astrophoto/assets/projects/`）；`docs/api/mcp/contracts.md:18`、`:54`、`:116`（`../../../mcp/tests/...`）、`:152`（`../../../mcp/src/astrophoto_mcp/tools/projects.py`）；`docs/api/http/examples.md:40`（3 条 `../../../tests/integration/...`） | 共 8 条契约/示例页相对链接需改写（http/contracts 4 条、mcp/contracts 4 条、http/examples 3 条指向 `tests/` 不用改） |
| `docs/api/README.md` 内路径 | `:52` `../../astrophoto/host/bootstrap.py`、`../../astrophoto/api/routes.py`；`:55` `../../astrophoto/api/security.py`；另 `:12`、`:22-30`、`:48` 等正文代码串 | 3 条链接 + 正文替换 |

## 5. (e) 其他含源码路径的文档

| 文件 | 行数 | 含路径位置 | 判定 |
| --- | ---: | --- | --- |
| `mcp/README.md` | 7 | `:7` `uv run pytest mcp/tests`；链接 `../docs/modules/mcp.md`、`../docs/api/mcp/contracts.md`（不迁） | 命令行改 `tests/mcp`。注意 `mcp/README.md` 在 `tests/packaging/test_document_navigation.py:9` 的 ENTRYPOINTS 中，链接必须继续可解析 |
| `benchmark/README.md` | 52 | 无 `astrophoto/`、`extension/`、`mcp/src`、`frontend/src`；`grep` 为空。`grep -nE 'astrophoto/\|extension/\|mcp/src\|frontend/src'` 零命中 | **无需改动**。但它在 `:9` ENTRYPOINTS 中，若日后新增链接需注意 |
| `frontend/FORM_DESIGN.md` | 35 | 全部路径指向 `../reference/ComfyUI_frontend/...`（`:14-17`、`:27`、`:31`、`:33`、`:35`），`reference/` 不迁 | **无需改动路径字面量**，但**文件本身随 `frontend/` → `src/web/` 移动**，其 `../reference/...` 相对深度不变（仍在仓库根下一层），因此链接仍有效 |
| `frontend/src/vendor/comfyui/README.md` | 19 | 未发现上述四类路径 | 随目录移动，内容无需改 |
| `mcp/src/astrophoto_mcp/skills/astrophoto-management/SKILL.md` | 35 | `grep` 四类路径零命中 | 随目录移动，内容无需改 |
| `docs/support/astrophoto-bug-report/SKILL.md` | 16 | 零命中 | 无需改动 |
| `tests/**/*.md` | 0 | `find tests -name "*.md"` 无结果 | 无 |
| `frontend/node_modules/**/*.md` | 大量 | 第三方包 README | 不相关，忽略 |
| `reference/deepseek-harness/**/*.md` | 大量 | 外部参考仓库 | 不相关（`pyproject.toml:65` `norecursedirs` 与 `:86` `extend-exclude` 已排除 `reference`） |

`docs/modules/*.md` 的表格判定（补充 2.1-2.3 未覆盖的模块页）：

| 文件:行 | 表/行 | 判定 |
| --- | --- | --- |
| `docs/modules/assets.md:105-108` | 「业务模块 / 路由与模型 / 前端」3 行表 | 字符串替换即可 |
| `docs/modules/diagnostics.md:146-150` | 「错误目录 / 日志 / 前端上报…/ 兼容性 / 测试」5 行表，含 `mcp/src/astrophoto_mcp/runtime/runlog.py`、`mcp/tests/runtime/logging/` | 字符串替换即可（`mcp/tests/`→`tests/mcp/` 在同一格内与其他 `tests/` 并列，需注意保持一格内一致性） |
| `docs/modules/equipment.md:65-67` | 3 行表 | 字符串替换即可 |
| `docs/modules/frontend.md:77-79` | 「业务界面 / 宿主适配 / 主题与共用组件」3 行表，含 `extension/siril/frontend/`、`extension/frontend-entry.ts` | 字符串替换即可 |
| `docs/modules/frontend-components.md:57-58`、`:66` | 例外登记表 2 行 + 禁止项列表 | 字符串替换即可（`:66` 提到 `frontend/src/`、`extension/siril/frontend/`） |
| `docs/modules/frontend-design.md:159`、`:167-170` | 偏差表 1 行 + 3 行表；`:170` 指向 `reference/ComfyUI_frontend/...`（不迁） | 字符串替换即可（`frontend/src/`→`src/web/`） |
| `docs/modules/mcp.md:64-66` | 3 行表，含 `mcp/src/astrophoto_mcp/{server.py,protocol/,...}`、`mcp/tests/` | **字符串替换即可但需注意 `{...}` 花括号展开写法**：`mcp/src/astrophoto_mcp/{server.py,protocol/,api/,operations/,tools/,runtime/}` → `src/astrophoto/mcp/{...}`，目录名不变 |
| `docs/modules/nodes.md:11-...` | 节点表（71 节点），源码列 72 条指向 `../../extension/` 的 Markdown 链接 | **字符串替换即可**（机械替换 `../../extension/core/nodes/` → `../../src/plugin/nodes/`、`../../extension/siril/nodes/` → `../../src/software/siril/nodes/`），但必须全量跑 `test_document_navigation.py` 验证 |
| `docs/modules/siril.md:108-113` | 6 行表，混排 `extension/siril/*.py`、`astrophoto/assets/fits.py`、`astrophoto/workflow/preview/`、`extension/core/nodes/`、`frontend/src/node_components/` | 字符串替换即可 |
| `docs/modules/storage.md:178-180` | 3 行表 | 字符串替换即可 |
| `docs/modules/workflow.md:78-80` | 3 行表，含 `mcp/tests/domains/workflow/`、`frontend/tests/host/*.ts` | 字符串替换即可 |
| `docs/architecture.md:11` 等 | 见 §2.1 | — |

## 6. 风险与未核实

**已核实风险：**

1. **链接校验器是硬门禁。** `tests/packaging/test_document_navigation.py:19-35` 对 `docs/**`、`.agents/skills/**`、`.agents/features/active/**`、四个 ENTRYPOINTS（`README.md`、`AGENTS.md`、`mcp/README.md`、`benchmark/README.md`）中所有相对链接做 `path.exists()` 断言。§1 统计出的 100 条链接型路径全部会失效，必须与源码移动同批提交，否则该测试必然失败。
2. **`docs/development.md:8-20` 与 `docs/development.md:19` 不是纯字符串替换**：`extension/` 一个前缀映射到两个不同目标（`src/plugin/`、`src/software/siril/`、`src/web/frontend-entry.ts`），`mcp/src/astrophoto_mcp/`+`mcp/tests/` 又映射到两个不同父目录（`src/astrophoto/mcp/`、`tests/mcp/`）。任何「`extension/` → `src/`」的全局 sed 都会出错。
3. **`docs/development.md:226` 的语义失效**：原文以 `test_mcp_boundary.py`「证明 `mcp/src` 不导入 `astrophoto`/`extension`」作为自动门禁边界。迁移后 MCP 位于 `src/astrophoto/mcp/`，该表述与新布局矛盾，需要按新边界（MCP 不访问业务库/宿主内部实现）重述，而非替换路径。
4. **`pyproject.toml:64` `pythonpath = [".", "mcp/src"]` 与 `:84` `src = ["nodes", "mcp/src", "tests"]`** 是文档命令（`docs/development.md:70`、`:214`、`AGENTS.md:104`）的直接依据；文档里的 ruff 命令与配置必须同批一致，否则文档描述的命令跑不通。
5. **`.comfyignore:15-31` 是路径白名单**，迁移后 `extension/*`、`mcp/src/astrophoto_mcp/` 等规则全部失配，`docs/development.md:253` 对发行构件内容的描述会与真实构件不符。此项属于打包而非文档，但文档需要同步改述。
6. **`docs/api/inventory.json` 已检入**（`git ls-files` 确认），且 `tests/packaging/test_api_inventory.py:15-17` 断言「实际注册表 == 清单」。迁移后必须重跑 `uv run python -m scripts.api_inventory --output docs/api/inventory.json`，否则该测试失败——清单中的 `model` 限定名（形如 `astrophoto.xxx.Model`、`astrophoto_mcp.xxx`）会随包名改变。

**未核实：**

- 迁移后 `src/software/siril/`、`src/plugin/`、`src/astrophoto/mcp/` 的**Python 包限定名**。方案只给了目录，没有说明 `src/software/__init__.py`、`src/plugin/__init__.py` 是否存在，也没说 import 是 `software.siril.*` 还是 `astrophoto.software.siril.*`。`docs/siril.md`、`docs/development.md:236`、`docs/architecture.md:14`、`:46` 的措辞取决于此，本报告未做判断。
- `src/web/` 下 `vite.config.ts`、`package.json`、`tsconfig.json` 中是否存在指向 `../js/`、`../locales/`、`../extension/` 的相对路径（`js/`、`locales/` 不迁，深度变化会影响这些配置）。本次未读前端配置，属未核实。
- `docs/development.md` 与 `AGENTS.md` 中 `pnpm -C frontend` 的**实际可执行性**：若 `pnpm-workspace.yaml` 或根级脚本引用 `frontend`，改名为 `src/web` 后是否仍可用，未核实。
- `frontend/FORM_DESIGN.md` 移动到 `src/web/FORM_DESIGN.md` 后，其 `../reference/ComfyUI_frontend/...` 链接深度是否仍成立：`frontend/` 与 `src/web/` 都在仓库根下一层，理论上等价，但未实际验证 `src/web` 是否被计为两层（是），故按「仍有效」推断，标为未核实。
- `reference/` 目录在 `.gitignore` 与 `pyproject.toml` 排除列表中的状态（`pyproject.toml:65`、`:86`），以及它是否被仓库跟踪，未逐一核实；本报告只说它不在迁移范围。
- `.agents/features/active/refactor/2026-12-11_源码收归src与MCP直连后端/` 自身的其他 evidence 文件是否已描述同一结论，未核对（避免与其他 report 重复）。

## 7. 迁移执行清单（文档侧，按依赖顺序）

1. 先定包限定名（§6 未核实第 1 条），再动文档文字。
2. 全量改写 100 条链接型路径（§1 表二），优先 `docs/modules/nodes.md`（73 条）与 `docs/api/*/contracts.md`（8 条）。
3. 重写 `docs/development.md:8-20` 的「仓库布局」表（拆 `:15`、`:19`）。
4. 改写全部 `ruff`/`pytest`/`pnpm` 命令行：`docs/development.md:70`、`:99`、`:214`、`:218`、`AGENTS.md:96-104`、`mcp/README.md:7`、`README.md:33-34`。
5. 重述 `docs/development.md:226`（MCP 边界门禁）与 `:253`（发行构件清单）。
6. 重新生成 `docs/api/inventory.json` 并确认 `tests/packaging/test_api_inventory.py` 通过。
7. 收尾：`uv run pytest tests/packaging/test_document_navigation.py`、`uv run pytest tests/packaging/test_api_inventory.py`、`uv run pytest tests/packaging/test_contents.py`。
