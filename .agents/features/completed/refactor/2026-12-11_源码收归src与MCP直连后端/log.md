# 源码收归 src 与 MCP 直连后端

## 当前状态

- 状态：活动（refactor）。原五步迁移已提交；本轮修复只读设备试点的两处回归并合并内置节点包。
- 目标与范围：
  - 需求 1：新建 `src/` 目录，把 `frontend/`、`astrophoto/`、`mcp/`、`extension/` 四个源码目录收进去，形成统一源码根。
  - 需求 2：允许 MCP 直接调用后端业务模块（不再强制经 HTTP），也允许 MCP 只作为一层薄包装存在。
- 前置记录：参考项目的结构与治理调研见 `.agents/features/active/research/2026-12-11_参考项目代码管理与结构组织调研/report-00-对比与治理建议.md`。
- 当前进度：完成两轮只读探查。第一轮 6 路（源码布局、comfy-mcp 薄壳、进程内直连、MCP 对 HTTP 的依赖面、src 迁移影响面、frontend 构建影响）；第二轮 9 路（Python 包根与导入、extension 拆分、MCP 导入形态、文件级 From→To、前端配置、tests 合并、发布与 CI、docs 路径、.agents 导航）。汇总产物：`overview.md`（需求基线）、`migration-plan.md`（按 Step 的迁移工程文档）、`evidence/migration/report-01..09`。
- 剩余工作：完成 8188 分支宿主及用户界面验收。本轮自动化结果见「关键变化」。
- 待决定事项：Q1–Q6 与 S2 只读设备查询已确定。

## 实施进度

按 `migration-plan.md` 的 Step 顺序执行，每步验证通过后提交再进入下一步。

| Step | 内容 | 状态 | 提交 | 验证结果 |
| --- | --- | --- | --- | --- |
| 0 | 基线与分支 | 已提交 | 33d3edff | pytest 收集 1255；nodes+backend 836 passed 57 skipped；packaging 33 passed；mcp 377 passed；integration 327 passed 1 skipped（exit=1，既有缺覆盖 `POST /catalog/calibration-candidates`）；ruff 通过；前端 typecheck/lint 通过、vitest 51 文件 424 测试通过、check:build/check:proxy 通过；`release.py check` 通过（0.0.1） |
| 1 | Python、前端与路径消费者同迁 | 已提交 | d154b966 | pytest nodes+backend+packaging 871 passed 57 skipped；integration 327 passed 1 skipped；mcp 377 passed；ruff 通过；前端 typecheck/lint 通过、vitest 51 文件 424 测试通过、check:build/check:proxy/check:design 通过；`release.py check` 与 `registry` 通过 |
| 2 | MCP、测试及配套文档迁移 | 已提交 | b318764c | collect 1633（基线 1255 + tests/mcp 377 + 新增 SQLite 断言 1）；pytest nodes+backend+packaging+mcp 1247 passed 57 skipped；integration 327 passed 1 skipped；ruff 通过；`release.py check` 与 `registry` 通过；真实宿主握手与工具发现未执行 |
| 3 | equipment_get 同实例直连试点 | 已提交 | 669ccf99 | 目标三组 73 passed；tests/mcp 380 passed；ruff 通过；真实宿主验收未执行（待用户） |
| 4 | 发行与文档收口 | 已提交 | a2108629 | 全量 pytest 1579 passed 59 skipped；ruff 通过；前端 typecheck/lint/check:build 通过（无前端改动，vitest 沿用 Step 1 结果）；`release.py check`、`registry`、`artifacts` 通过；inventory 重生成无差异；真实宿主验收未执行（待用户） |

状态取值：未开始 / 验证中 / 已提交 / 已回退。验证结果必须写实际用例数与结果，未执行写"未执行"。

## 当前需求

- R1：建立 `src/` 作为唯一源码根，收纳 `frontend/`、`astrophoto/`、`mcp/`、`extension/`。（用户已明确，2026-12-11）
- R2：MCP 允许直接从 backend 取数据与能力，也允许 MCP 只是薄包装层。（用户已明确，2026-12-11）
- R5：siril 部分本次**只移动位置**，不重构、不改名、不拆内部结构；其架构重设计延后。（用户已明确，2026-12-11）
- 约束：ComfyUI 以 `custom_nodes/<目录>/__init__.py` 加载扩展，任何布局改动必须保持宿主加载、`WEB_DIRECTORY`、发行构件（`[tool.comfy] includes`、`.comfyignore`）可用。
- 约束：本次只探查与设计；实施范围待用户选定后另行确认。

## 方案与决策

- 已确认的导向变更：原 `.agents/skills/mcp-develop/SKILL.md` 与 `tests/packaging/test_mcp_boundary.py` 强制 MCP 不导入 `astrophoto`/`extension`；R2 允许推翻该限制，但推翻方式（直接 import 业务模块 / 复用同一运行时对象 / 仅复用数据模型）待定。
- 延期事项（siril 重设计）：内容——去掉「只允许一个 ProcessingBundle」的限制、把 `host/extension.py` 对具体 bundle 的硬编码 import 改成注册入口、按软件拆分目录并验证「新增软件不改动已有软件」；原因——用户明确本次只移动、未来重设计；承接项——尚无承接 Feature，待用户立项后建，本 Feature 只负责把耦合证据留在 `log.md` 的「关键变化」中。
- siril 只移动：`src/extension/` 移动时不改名（Step 1），拆分 `plugin`/`software` 留到 Step 2。移动导致的最小改动是：两个 `_dependencies.py` 的双包根分支删除、`host/extension.py:11` 与 `extension/core/bundle.py:5` 改绝对导入、`siril/node.py:6-7` 与 `nodes/autostretch.py:78-81` 共 6 行四层/三层相对导入改绝对导入。**「siril 内部零改动」在第 1 轮探查后不成立**，已按 6 行 py + （若选 `src/web`）58 行 ts 计入计划。
- 导入根决策：根 `__init__.py` 向 `sys.path` 注入 `src/`，跨包一律绝对导入。这是唯一不产生「同一文件两份模块身份」的方案；因此两个 `_dependencies.py` 的 `if __package__` 双分支可整体删除。
- Step 划分：Step 0 基线与分支 → Step 1 astrophoto 与 extension 同批迁入 `src/` 并切换导入根（两者互为跨包相对导入，不能单独移动）→ Step 2 拆分 plugin/software → Step 3 MCP 与测试合并 → Step 4 前端 → Step 5 发布与 CI → Step 6 测试与文档收口。

## 验收场景

### S1：src 布局可用（关联 R1）

- 前置：四个目录已移入 `src/`。
- 预期结果：宿主能加载扩展（`custom_nodes/<目录>/__init__.py` 与 `WEB_DIRECTORY` 生效）、`uv run pytest` 各组通过、`pnpm -C src/frontend build` 产物仍进 `js/`、发行构件检查通过。
- 当前验证状态：节点测试 39 条通过，Registry 含 `src/astrophoto/nodes/` 的九个 Python 模块；真机待验收。

### S1b：文件级迁移清单可执行（关联 R1）

- 前置：`evidence/migration/report-04-move-python.md` 与 `report-05-move-web.md`。
- 预期结果：每个 Step 的 From → To 与文件修改清单完整，无遗漏的调用方或配置。
- 当前验证状态：已完成并经主 Agent 交叉核对；核对中推翻了三处早期判断（`pythonpath` 必须保留 `"."`、`mcp/__init__.py` 的 `parents[3]` 不需改、siril 内部并非零改动）。

### S2：MCP 直连后端可用（关联 R2）

- 前置：MCP 至少一条能力走进程内调用。
- 预期结果：该能力不再依赖 HTTP 自调用即可工作；错误码、事务边界与资源生命周期有明确归属；未直连的能力仍可用。
- 当前验证状态：关库等待在途设备查询及名称校验一致性两条回归通过。真实宿主验收待执行。

## 影响文件

- 2026-12-11｜新增｜同目录 `log.md`｜建立 Feature 记录。
- 2026-12-11｜新增｜同目录 `overview.md`｜需求总览 N1–N6 与结构约束 C1–C6。
- 2026-12-11｜新增｜同目录 `migration-plan.md`｜按 Step 0–6 编排的迁移工程文档（取代 `plan-01-src-migration.md`）。
- 2026-12-11｜新增｜同目录 `plan-01-src-migration.md`｜早期简版计划，已被 `migration-plan.md` 取代，保留作演进记录。
- 2026-12-11｜新增｜同目录 `evidence/report-01..06`（第一轮）｜源码布局、comfy-mcp 薄壳、进程内直连、MCP 依赖面、src 迁移影响面、frontend 构建影响。
- 2026-12-11｜新增｜同目录 `evidence/migration/report-01..09`（第二轮）｜Python 包根、extension 拆分、MCP 导入形态、文件级 From→To、前端配置、tests 合并、发布与 CI、docs 路径、.agents 导航。

- 2026-12-11｜移动｜内置节点归入 `astrophoto.nodes`。
  - `src/astrophoto_plugin/nodes/__init__.py` → `src/astrophoto/nodes/__init__.py`
  - `src/astrophoto_plugin/nodes/registry.py` → `src/astrophoto/nodes/registry.py`
  - `src/astrophoto_plugin/nodes/aggregate.py` → `src/astrophoto/nodes/aggregate.py`
  - `src/astrophoto_plugin/nodes/collect_result.py` → `src/astrophoto/nodes/collect_result.py`
  - `src/astrophoto_plugin/nodes/extract_files.py` → `src/astrophoto/nodes/extract_files.py`
  - `src/astrophoto_plugin/nodes/file_source.py` → `src/astrophoto/nodes/file_source.py`
  - `src/astrophoto_plugin/nodes/folder_source.py` → `src/astrophoto/nodes/folder_source.py`
  - `src/astrophoto_plugin/bundle.py` → `src/astrophoto/nodes/bundle.py`
  - `src/astrophoto_plugin/_dependencies.py` → `src/astrophoto/nodes/_dependencies.py`
- 2026-12-11｜删除｜`src/astrophoto_plugin/__init__.py`｜旧顶层包标记。
- 2026-12-11｜修改｜`src/astrophoto/host/extension.py`、`scripts/node_locales.py`、`scripts/release.py`｜更新内置节点入口、翻译生成和发行边界。
- 2026-12-11｜修改｜`src/astrophoto/host/mcp_runtime.py`、`src/astrophoto/equipment/http_errors.py`、`src/astrophoto/mcp/api/equipment/client.py`、`src/astrophoto/mcp/operations/equipment/records.py`、`src/astrophoto/mcp/runtime/runlog.py`｜持有存储租约，共用名称校验和错误映射，记录安全诊断。
- 2026-12-11｜修改｜`src/frontend/eslint.config.mjs`、`src/frontend/tsconfig.json`｜移除旧包的扫描路径。
- 2026-12-11｜修改｜`tests/integration/test_equipment_api.py`、`tests/integration/test_mcp_runtime.py`、`tests/integration/test_node_components.py`、`tests/nodes/test_sources.py`、`tests/packaging/test_contents.py`｜设备查询回归、节点引用和发行验证。
- 2026-12-11｜修改｜`docs/README.md`、`docs/architecture.md`、`docs/development.md`、`docs/modules/mcp.md`、`docs/modules/nodes.md`、`docs/modules/siril.md`、`docs/modules/workflow.md`｜更新源码定位与设备直连契约。
- 2026-12-11｜修改｜同目录 `migration-plan.md`、`log.md`｜补记实施后的目录调整及验证。

## 关键变化

- 2026-12-11：用户提出需求 1（建 src 收纳四目录）与需求 2（MCP 允许直连后端或仅作薄包装），要求再次探查。据此新建本 Feature，并启动 6 路只读探查。
- 2026-12-11：用户要求 siril 部分本次只移动、未来重设计。核对的耦合证据：`extension/` 中通用部分（`core/` + `core/nodes/`，10 文件 303 行）仅占 2%，siril 占 98%（26 文件 5,078 行 + 67 节点文件 9,115 行）；`astrophoto/host/extension.py:29-31` 的 `if len(extensions) > 1: raise ValueError("Only one processing extension is supported")` 说明「多软件解耦」只有契约没有实现；反向依赖仅 1 处硬编码（`host/extension.py:11` 从 `...extension.core.bundle` 导入）；正向依赖仅 4 个文件 20 处，收口在两个 `_dependencies.py`。结论：耦合的形态是「结构只有一种软件的形状」，不是「代码到处 import」。
- 2026-12-11：已核对的现状约束：`pyproject.toml` 为 `[tool.uv] package = false`，靠 `[tool.pytest.ini_options] pythonpath = [".", "mcp/src"]` 导入；`norecursedirs` 排除 `frontend`、`mcp`；Ruff `src = ["nodes", "mcp/src", "tests"]`（`nodes` 为陈旧目录名）；根 `__init__.py` 以相对导入引用 `.astrophoto.host.extension` 与 `.extension.siril.bundle`，`WEB_DIRECTORY = "./js"`；`.comfyignore` 逐条裁剪 `frontend/`、`extension/*` 并保留 `extension/core/`；`scripts/release.py` 以 `Path(__file__).parents[1]` 作为仓库根。
- 2026-12-11：用户要求深入探查后编写迁移工程文档，限定只探查与写文档，不建分支、不移文件、不改代码、不提交。按要求启动 9 路并行只读探查（源码与依赖 ×3、文件迁移 ×2、测试 ×2、文档 ×2），全部返回后由主 Agent 交叉核对。
- 2026-12-11：交叉核对推翻三处早期判断。(1) `pythonpath` 不能只写 `["src"]`，必须 `["src", "."]`——7 处 `from scripts...` 与 `-p tests.library_http_report` 依赖根目录可导入；(2) `mcp/src/astrophoto_mcp/__init__.py` 的 `parents[3]` 移到 `src/astrophoto/mcp/__init__.py` 后仍指仓库根（实测 `parents` 链），无需改；(3) 「siril 内部零改动」不成立——`extension/siril/nodes/autostretch.py:78-81` 有四层相对导入、`siril/node.py:6-7` 有三层相对导入，在顶层包名下均越界，必须改绝对导入；若前端目录选 `src/web`，另有 58 行 ts 的目录段需替换。
- 2026-12-11：Step 顺序确定为「astrophoto 与 extension 同批移动」——两者互为跨包相对导入（`host/extension.py:11` ↔ `core/bundle.py:5`），单独移动任一侧都会让 `...` 层级指向不存在的包。`src/extension/` 在 Step 1 保留原名，Step 2 才拆为 `src/plugin` 与 `src/software/siril`。
- 2026-12-11：新增 `overview.md`（需求 N1–N6 与约束 C1–C6）与 `migration-plan.md`（Step 0–6 工程文档，含 6 个待决定问题 Q1–Q6）。`plan-01-src-migration.md` 作为演进记录保留，其结论以 `migration-plan.md` 为准。
- 2026-12-11：用户决定 Q1=`src/frontend`（不是 `src/web`）、Q2=`mcp/README.md` 删除并入 `docs/modules/mcp.md`、Q3=删除 `test_mcp_boundary.py`、Q5=`mcp/__init__.py` 复用 `astrophoto.core.config`、Q6=测试镜像结构另开 Feature。`migration-plan.md` 已按此修订：`src/web` 全部改为 `src/frontend`，`software/siril/frontend/*.ts` 的 58 行引用因此零改动；`ENTRYPOINTS` 移除 `mcp/README.md`；`docs/development.md:226` 与 `mcp-develop/SKILL.md` 需改为"当前无 MCP 导入边界自动门禁"。
- 2026-12-11：Q4 留待用户选择。实测当前 venv 与宿主 Python 环境均无 `plugin`/`software` 同名模块，`custom_nodes/` 下只有本项目；推荐保持顶层名并加启动断言（`importlib.util.find_spec` 检查占用，冲突时抛可诊断 `RuntimeError`）。
- 2026-12-11：用户决定 Q4=`astrophoto_plugin` / `astrophoto_software`（唯一命名空间前缀）。`migration-plan.md` 已全文修订：结构图、Step 2 目录与导入、Step 4 的 tsconfig/eslint/package.json、Step 5 的 `.comfyignore` 与 `release.py` 分支、Step 6 的文档路径。目录名与包名一致，`siril/frontend` 上溯三层仍是 `src/`，因此 Q1 的 58 行零改动结论不变。前缀本身保证唯一性，不需要启动断言。
- 2026-12-11：Q1–Q6 全部定案。最终结构：`src/{astrophoto, astrophoto_plugin, astrophoto_software/siril, frontend}` + 根 `tests/`、`js/`、`locales/`、`docs/`、`scripts/`。

- 迁移计划审计：校正分步提交、测试隔离、前端与发行路径。S2 范围待用户决定，未实施迁移。

- 用户确认方案 B。迁移工程文档已按 Step 0–4 排列，Step 3 以 equipment_get 按名读取为 S2 试点。本轮仅修订文档。
- 2026-12-11：Step 0 完成。基线核对：Git 根即扩展目录，main 为 `105ae959`；原工作树保留 5 个未提交修改（`README.md`、`docs/development.md`、`js/main.js`、`js/assets/main.css`、`scripts/start_astrophoto_dev_host.ps1`）与另一个 `node-discovery` 工作树（detached `0cacc7e0`），均未触碰。在 `C:/Users/Administrator/Desktop/WorkSpace/worktrees/ComfyUI_AstroPhoto-rebuild` 从 main 创建 `feature/rebuild`，把 `refactor`、`research` 两个 Feature 目录带入新工作树，`uv sync --frozen` 与 `pnpm --dir frontend install --frozen-lockfile` 成功。
- 2026-12-11：Step 0 基线结果与本机环境补齐。首次 `tests/packaging` 有 2 failed，均因工作树缺少被 gitignore 的本地资源：`reference/`（944 MB 参考仓库，`.gitignore:103`）与 `.agents/features/paused`（空目录，git 不跟踪）。用 junction 链接 `reference` 并创建 `paused` 空目录后 33 passed。两者属既有仓库缺陷，不在本次迁移范围；干净 checkout 与 CI 仍会缺这两项，需另开工作处理。
- 2026-12-11：Step 0 既有失败记录。`uv run pytest tests/integration -m "not host" -p tests.library_http_report` 在干净 main 与 `feature/rebuild` 上同样报 `Library HTTP coverage: 67/68`，缺 `POST /catalog/calibration-candidates`，插件因此把退出码改为 1，尽管 327 passed、1 skipped。主工作树复现结果一致，确认与迁移无关。
- 2026-12-11：Step 0 产物不同步记录。`pnpm -C frontend test` 内含 `vite build`，会重写 `js/main.js`（131 行）与 `js/assets/main.css`（2 行），说明 HEAD `105ae959` 提交的 `js/` 产物与 `frontend/src` 不同步。原工作树同样存在未提交的同类差异（123 行 / 2 行），两份互不一致。已 `git restore js/` 使工作树保持干净，Step 0 提交不含构建产物；Step 1 前端迁移后重新构建的产物将与迁移改动一并提交，并在该步记录中说明既有前端差异的来源。
- 2026-12-11：Step 1 实施。移动 `astrophoto/`→`src/astrophoto/`、`extension/core/`→`src/astrophoto_plugin/`、`extension/siril/`→`src/astrophoto_software/siril/`、`frontend/`→`src/frontend/`、`extension/frontend-entry.ts`→`src/frontend/frontend-entry.ts`，删除 `extension/` 包标记并新建 `src/__init__.py`。根 `__init__.py` 注入 `src` 到 `sys.path` 后改绝对导入；`astrophoto/core/config.py` 与 `host/mcp_runtime.py` 的 `parents[2]` 改 `parents[3]`；两个 `_dependencies.py` 删除双包根分支。
- 2026-12-11：Step 1 与计划不符并已修正四处。(1) `tests/conftest.py` 不再清理任何源码包：合并为单一模块身份后，清理 `astrophoto*` 会让测试模块级导入与 fixture 重新加载得到两代模块，`isinstance(definition, RouteSpec)` 失效、monkeypatch 打在旧代上；改为只清理宿主包名 `astrophoto_extension_test.*`，并新增 session 级 `PYTHONPATH` 指向 `src`，使子进程能导入 `astrophoto`。(2) `scripts/{api_inventory,check_node,node_locales,release,seed_equipment_fixture}.py` 与 `benchmark/performance/preview_half.py` 需自行注入 `src`（`api_inventory` 暂连 `mcp/src`，Step 2 删除）。(3) `src/frontend/package.json` 的 lint 目标去掉 `src/astrophoto_plugin`（该目录只有 `.py`，ESLint 会因"全部文件被忽略"报错）。(4) `release.py::check_registry` 的路径校验按 `src/` 三段结构重写，新增拒绝 `src/leaked.py` 这类未归属包的文件，`tests/packaging/test_contents.py` 同步补两条注入用例。
- 2026-12-11：Step 1 前端验证两次失败的原因与结论。首次 `vitest` 失败 98 条主要是缓存未建立时的并发超时，另有 `Localization.test.ts` 的 `../../../locales/` 少一层（应为 `../../../../locales/`）、7 个测试文件的 `extension/siril/frontend` 未改、两个 `tests/host/*.mjs` 的 `siril_schema.json` 少一层。全部修正后重跑 51 文件 424 测试全过。
- 2026-12-11：Step 1 重新生成 `docs/api/inventory.json`（HTTP 127 条、MCP 59 条），`source` 字段与 `$ref` 模块路径更新为 `src/` 布局。`pnpm -C src/frontend test` 重建的 `js/main.js` 与 `js/assets/main.css` 一并提交，包含 Step 0 记录的既有前端差异。
- 2026-12-11：Step 2 实施。`mcp/src/astrophoto_mcp/`→`src/astrophoto/mcp/`、`mcp/tests/`→`tests/mcp/`，删除 `mcp/README.md`（连接与测试入口并入 `docs/modules/mcp.md`）与 `tests/packaging/test_mcp_boundary.py`（SQLite 所有权断言迁入 `test_library_architecture.py`）。`host/mcp_runtime.py` 删除 `mcp/src` 的 `sys.path` 注入并改用 `astrophoto.mcp`；`src/astrophoto/mcp/__init__.py` 改为复用 `astrophoto.core.config.load_config().version`。
- 2026-12-11：Step 2 与计划不符并已修正两处。(1) `tests/packaging/test_contents.py` 的安装件冒烟脚本原先把 `installed/mcp/src` 加入 `sys.path`，迁移后多余，仅保留 `installed/src`。(2) `scripts/test_performance_report.py` 的 `tests` 与 `tests/mcp` 会重复扫描，去掉后者。
- 2026-12-11：Step 2 验证。`pyproject.toml` 的 `pythonpath` 改为 `["src", "."]`、Ruff `src` 改为 `["src", "tests"]`、`testpaths` 增加 `tests/mcp`、`norecursedirs` 去掉已不存在的 `mcp`；`-p mcp` 保留（解析到已安装的 PyPI `mcp` 包，非插件）。`.comfyignore` 删除 `mcp/*` 阶梯，`release.py` 的路径校验改为允许 `src/astrophoto/mcp/skills/` 的非 `.py` 文件并对 MCP 子树豁免 `runtime` 私有目录。
- 2026-12-11：Step 3 实施（S2 试点）。`host/mcp_runtime.py` 新增 `equipment_lookup(runtime)`：按 `storage.workspaces.instance_id` 绑定实例，每次调用读当前 `runtime.storage`，经 `asyncio.to_thread` 调 `EquipmentService.resolve_name`，库未就绪或实例不符返回 `None`；`McpRuntime` 增加 `equipment_lookup` 并传给 `create_http_app`。`mcp/` 侧 `create_server`/`create_http_app` 增加同名参数，只有 `register_equipment` → `equipment_get` 收到；`records.get_equipment` 增加 `local` 参数，命中时复用 `device_view` 投影，`StorageError` 原样转 `ToolError` 且不回退 HTTP。
- 2026-12-11：Step 3 与计划不符并已修正两处。(1) `equipment_lookup` 不能放在 `host/extension.py`：该模块在导入期需要 `comfy_api`，集成测试无宿主替身时无法导入；已移到 `host/mcp_runtime.py`（同样拥有 `create_http_app` 调用点）。(2) 组合成员在 HTTP 契约里是 `camera_name` 而非 `camera`，测试按 wire 字段修正。
- 2026-12-11：Step 3 测试。`tests/mcp/domains/equipment/test_equipment.py` 增三条：同实例经注入服务且零 HTTP、注入服务拒绝时回退 HTTP 且本地只调一次、本地领域失败不重试 HTTP。`tests/integration/test_equipment_api.py` 增一条：与 HTTP `/equipment/resolve` 经 `device_view` 的投影逐字段相等、组合引用一致、错误码一致、读取前后 `updated_at_utc` 不变。`tests/integration/test_mcp_runtime.py` 增一条：两个实例同名设备互不可见、关闭存储后 lookup 返回 `None`。
- 2026-12-11：Step 3 文档更新：`AGENTS.md`、`docs/architecture.md`、`docs/development.md`、`docs/modules/mcp.md`（新增「同实例只读服务例外」）、`docs/api/mcp/contracts.md`、`.agents/skills/mcp-develop/SKILL.md` 写清只读、实例绑定、生命周期、权限与错误契约。
- 2026-12-11：Step 3 未覆盖：`equipment_get` 的真实数据比对（目标实例的具体设备记录、观察到的调用路径）未执行，属用户验收范围；自动化已证明零设备详情 HTTP 请求。
- 2026-12-11：Step 4 收口。`release.py check`/`registry`/`artifacts --registry dist/registry.zip` 全部通过，归档 358 个文件，含 `src/__init__.py`、`src/astrophoto/mcp/skills/astrophoto-management/SKILL.md`、`src/astrophoto{,_plugin,_software}/**`、`js/main.js`、`js/assets/main.css`、`locales/**`。注入 `src/leaked.py`、`src/frontend/src/leaked.py`、`src/astrophoto/databases/assets.db`、`src/astrophoto/.astrophoto/config/settings.json` 均被 `Unexpected Registry content` 拒绝。
- 2026-12-11：Step 4 全量验证。`uv run pytest` 1579 passed、59 skipped（= 基线 1573 + 新增 SQLite 门禁 1 + Step 3 新增 5）；`uv run pytest tests/integration -m "not host"` 327 passed、1 skipped；Ruff `src tests scripts __init__.py` 通过。前端本步无改动：typecheck、lint、check:build 通过，`js/` 相对 Step 1 提交无差异，vitest 51 文件 424 测试沿用 Step 1 结果。
- 2026-12-11：Step 4 安装件同源。`tests/packaging/test_contents.py` 的解压冒烟证明宿主 `astrophoto.api.routes` 与 MCP `astrophoto.mcp.server` 均从归档的 `src/` 加载（`is_relative_to(installed)`）。Siril 模块依赖宿主 `comfy_api`，只核对文件在归档内与路径归属，不导入。
- 2026-12-11：Step 4 未覆盖：真实宿主（8188）加载 `src/` 布局后的节点注册、`WEB_DIRECTORY` 资源加载、MCP 握手与 `equipment_get` 实际路径、前端界面预览，均需用户在真实宿主确认；本记录不将其视为通过。

- 2026-12-11：用户要求修复设备直连的关库竞态和名称校验差异，并将内置节点包并入 src/astrophoto。五个节点声明、注册表及宿主装配归入 src/astrophoto/nodes，跟进脚本、打包断言与文档路径。equipment_get 在工作线程内持有存储租约并复用 NameLookup 的名称校验与公开 MCP 错误映射。
- 2026-12-11：本轮复测。定向设备回归 2 passed，节点 39 passed，Ruff、前端 typecheck/lint、node_locales --check 和 357 文件 Registry 构件验证通过。Windows 沙箱内全量 1565 passed、59 skipped、7 failed、9 errors，其中错误来自实际 Siril 子进程、文件链接权限及临时 Git 索引。沙箱外复跑七条非发行失败用例全部通过，发行组 35 passed 覆盖九条出错用例。8188 使用原工作树的数据根，迁移分支尚未在真实宿主验收。
- 2026-12-12：main 已推进到 `6f9471b3`（`Fix equipment lookup and consolidate core nodes`），`feature/rebuild` 与之同一提交。主工作树同步到最新 main 并清理旧布局残留：`extension/`、`astrophoto/`、`mcp/` 仅剩 `__pycache__`，`frontend/` 仅剩 `node_modules`、`.vitest` 截图、空目录树与 `debug.log`，连同根 `dist/`、`build/`、`debug.log` 一并删除。`frontend/` 起初无法删除，原因是迁移前启动的 `pnpm -C frontend watch`（PID 19932/26480）仍以其为工作目录；停止该失效进程后可删除。
- 2026-12-12：真实宿主验证通过。`uv sync --frozen` 与 `pnpm --dir src/frontend install --frozen-lockfile` 成功；按 `scripts/start_astrophoto_dev_host.ps1` 重启宿主（PID 37660，`main.py --cpu --listen 127.0.0.1 --port 8188`）后：`/astrophoto/v1/status` 返回 `extension.id=ComfyUI_AstroPhoto`、`node_registered=true`、`routes_registered=true`、`storage.status=ready`；`/object_info` 含 71 个 AstroPhoto 节点（内置 5 个 + Siril 66 个）；`/extensions/ComfyUI_AstroPhoto/main.js` 200（1.43 MB）、`assets/main.css` 200（54 KB）；MCP `http://127.0.0.1:8765/mcp` 握手成功，初始只暴露 4 个发现入口，`list_category_tools(equipment)` 返回 10 个工具且含 `equipment_get`。根 `locales/` 由 ComfyUI 服务端读取（`app/custom_node_manager.py`），不提供静态 URL，故直接请求 404 属预期。
- 2026-12-12：仍未覆盖：`equipment_get` 在真实宿主的具体设备上与原 HTTP 投影的逐字段比对、前端界面人工预览。两者都需要用户在真实使用场景确认。
- 2026-12-12：归档前独立只读审查。结论：`equipment_get` 直连路径（实例绑定、库关闭重开、错误码一致性、`asyncio.to_thread` 租约）、发行过滤链、`tests/conftest.py` 的模块身份决策均正确；发现 2 条 P1 与 4 条 P2，全部为迁移遗漏而非设计问题。
- 2026-12-12：修复审查发现，提交 `af40a555 Fix paths missed by the src migration`。P1：`.github/workflows/ci.yml` 的 6 处 `frontend` 参数改为 `src/frontend`（否则 CI 与 tag 发布在 `pnpm` 阶段即失败）；`tests/backend/test_error_catalog.py` 的扫描根从已不存在的 `("astrophoto","extension","nodes")` 改为 `("src/astrophoto","src/astrophoto_software")`，此前 `rglob` 为空导致"未登记 StorageError 码"检查永久通过，现实测扫描 345 个 Python 文件。P2：`tests/host/node_components_smoke.py` 改为注入 `src` 并用顶层包名；`scripts/check_node.py` 的 vitest 目标改为 `src/frontend`；9 个文档与项目 Skill 文件的 `frontend/{tests,scripts,node_modules}` 补 `src/`；`docs/README.md` 与 `docs/development.md` 的陈旧布局描述改为当前状态。
- 2026-12-12：核对当日 `6f9471b3 Fix equipment lookup and consolidate core nodes` 已把 `src/astrophoto_plugin/` 合并进 `src/astrophoto/nodes/`，`release.py::shipped_sources` 同步为 `{"astrophoto", "astrophoto_software"}`；本记录与文档不再引用 `astrophoto_plugin`。
- 2026-12-12：归档验证。`uv run pytest` 1581 passed / 59 skipped；`tests/packaging` 35 passed；`uv run ruff check src tests scripts __init__.py` 通过；前端 typecheck、lint、`check:design` 通过（`vitest` 51 文件 424 测试沿用 Step 1 结果，本步无前端源码改动）；`release.py check` 通过。真实宿主验证见 2026-12-12 条目（71 个节点、状态接口、MCP 握手与工具发现）。
- 2026-12-12：按用户要求归档到 `completed/refactor/`。
