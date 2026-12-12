# tests 与 scripts 目录整理

## 当前状态

- 状态：**方案已定稿，等待独立审计**。D1–D7 已确认，迁移分 5 个阶段但尚未开始；未改动任何业务代码、测试或脚本。
- 目标与范围：整理仓库根 `tests/` 与 `scripts/` 两个目录的组织方式——落点规则、分层边界、共享设施归属、退役项处置。不改变任何测试的覆盖内容，不改变脚本的实际行为。
- 当前进度：完成 9 路只读探查（当前 `tests/`、`scripts/`、前端、引用面、测试文档 + 4 个参考项目）；方案见 [plan-01](plan-01-tests-scripts-organization.md)，迁移编排见 [plan-02](plan-02-migration-overview.md)，探查原稿见 [evidence/](evidence/README.md)，审计任务见 [guide_prompt](guide_prompt.md)。整理未开始。
- 剩余工作：等审计报告 `audit-01-plan-review.md` 出来后，按用户决定处理发现，再按 [plan-02](plan-02-migration-overview.md) 的 S1–S5 分阶段实施。
- 待决定事项：无方向性待定项。审计发现的问题待用户决定修复或延期。

## 当前需求

- R1（2026-12-12 用户提出，目标待确认）：整理 `tests/` 的组织，使新增测试有唯一明确落点、共享设施不重复、层次边界可见。
- R2（2026-12-12 用户提出，目标待确认）：整理 `scripts/` 的组织，使每个脚本的职责、入口与调用方清晰，未被任何入口使用的脚本有明确处置。
- R3（判据待确认）：新增一个测试文件时，不必先读多份文档即可判断它属于哪一层；新增一个脚本时，能按同一规则判断它该放哪里、由谁调用。
- 约束：整理不得降低现有覆盖，不得让人工验证入口（真实宿主脚本、发行检查）失效；`uv run pytest`、Ruff、CI 的现有命令要么保持不变，要么同步更新。

## 方案与决策

### 现状基线（2026-12-12 静态核对，未运行测试）

**`tests/`（173 个 `.py`，355 个文件，≈29 400 行）**

| 目录 | py | 行数 | 当前职责 |
| --- | --- | --- | --- |
| `tests/backend/` | 99 | 14 462 | 后端单元与契约测试，扁平存放，文件名 `test_<主题>.py` |
| `tests/integration/` | 24 | 9 869 | 跨组件、真实 aiohttp、可选真实宿主（`-m host`） |
| `tests/mcp/` | 31 | 3 685 | 原 `mcp/tests/`，已按 `domains/`、`protocol/`、`runtime/` 三层组织 |
| `tests/nodes/` | 8 | 658 | V3 节点声明、注册与 Schema |
| `tests/packaging/` | 8 | 710 | 发行边界、文档导航、API 清单 |
| `tests/host/` | 1 | 62 | 真实宿主平均节点冒烟脚本（非 pytest 用例），另有 15 个 `.mjs`/`.ts` 由前端包驱动 |
| `tests/` 根 | 2 | — | `conftest.py`（宿主替身 fixture + `PYTHONPATH`）、`library_http_report.py`（opt-in 报告插件） |

观察到的具体问题：

- 分层判据不统一：`tests/mcp/` 按"被测量对象的内部结构"分（domains/protocol/runtime），其余目录按"测试种类"分（backend/integration/packaging）。两层判据混用，新增测试要先猜走哪套。
- `tests/backend/` 99 个文件扁平无分组，且文件名与源码模块**不是**一一对应（如 `test_asset_timestamps.py` 在 `src/astrophoto/assets/` 下无同名模块），无法从文件名反推落点。
- 同名主题跨层存在：Siril 相关测试分散在 `tests/backend/test_siril*.py`（58 个）、`tests/integration/test_siril_api.py`、`tests/nodes/`，而源码只有一个 `src/astrophoto_software/siril/`。
- 共享设施分散：`tests/conftest.py` 与 `tests/mcp/conftest.py` 各自维护夹具，`tests/host/` 的 `.mjs` 与 `tests/` 里的 pytest 用例共用同一批前端资产路径，但无登记处。
- `tests/host/` 混装两种东西：一个可执行冒烟脚本（`node_components_smoke.py`）和前端驱动脚本（`.mjs`/`.ts`），后者实际由 `src/frontend/tests/host/` 执行，两侧职责重叠。

**`scripts/`（11 个脚本，1 466 行，扁平存放）**

| 脚本 | 行数 | 调用方 |
| --- | --- | --- |
| `release.py` | 197 | CI（`check`/`registry`/`artifacts`）、`tests/packaging/test_contents.py` 导入 |
| `import_library_test_assets.py` | 266 | `docs/development.md:164` |
| `generate_library_test_assets.py` | 180 | `docs/development.md:162` |
| `render_api_reference.py` | 150 | `docs/development.md`、`tests/packaging/test_api_inventory.py` |
| `api_inventory.py` | 133 | `docs/development.md`、`tests/packaging` |
| `test_performance_report.py` | 130 | 无代码、CI 或文档入口 |
| `seed_equipment_fixture.py` | 127 | 无代码、CI 或文档入口 |
| `check_node.py` | 94 | 无代码、CI 或文档入口 |
| `verify_library_test_assets.py` | 81 | `docs/development.md:163` |
| `node_locales.py` | 56 | `docs/development.md`、pytest 校验 |
| `start_astrophoto_dev_host.ps1` | 52 | `docs/development.md`、日常开发 |
| `pi_shell_probe/` | — | 目录内含 `requirement.md` 与 `test_pi_mcp.ps1`，无引用 |

观察到的具体问题：

- 四个用途混在同一层：发行（`release.py`）、派生与同步（`api_inventory`/`render_api_reference`/`node_locales`）、测试资产（`generate`/`verify`/`import`）、开发环境（`start_astrophoto_dev_host.ps1`、`check_node.py`）。
- 三个脚本零引用：`check_node.py`、`seed_equipment_fixture.py`、`test_performance_report.py`。它们要么是退役残骸，要么是缺少文档入口的手动工具，当前无法从任何入口发现。
- `pi_shell_probe/` 是调查证据（Pi 客户端 MCP 探测），却放在可执行脚本目录。
- 脚本各自重复实现 `ROOT` 计算与 `sys.path` 注入（`src` 的注入在 6 个脚本里各写一遍）。

### 历史承接

- 上一个已完成 Feature 遗留的 Q6：「`tests/` 是否改为镜像源码结构，另开 Feature」——本 Feature 即该承接项。见 [源码收归 src 与 MCP 直连后端](../../../completed/refactor/2026-12-11_源码收归src与MCP直连后端/log.md)。
- 项目 `AGENTS.md`「暂缓的测试组织」条目：每个源文件是否对应一个测试文件、历史测试是否迁移、跨模块集成测试如何映射，均未决定。本 Feature 负责给出决定。
- 参考调研的输入：[参考项目代码管理与结构组织调研](../../../completed/research/2026-12-11_参考项目代码管理与结构组织调研/log.md) 的 S1/S2 与 `evidence/report-02-cli-style.md`（comfy-cli 的 `tests/` 与 `src/` 对应关系）。

### 候选方向（待用户选择，尚未实施）

- 方向 A：**按源码镜像**（`tests/astrophoto/...`、`tests/astrophoto_software/siril/...`、`tests/astrophoto/mcp/...`），跨模块集成另设 `tests/integration/`。优点是从文件名与目录能反推被测量对象；成本是 173 个文件几乎全要移动，且 `backend`/`nodes`/`packaging` 三类没有一一对应的源码目录。
- 方向 B：**保持按测试种类分层，只补落点规则与分组**。在 `tests/backend/` 内按领域加子目录（`assets/`、`equipment/`、`storage/`、`siril/`），写入一条可判定的落点规则，不追求镜像。成本低，但"放哪"仍要读规则。
- 方向 C：**双层**——`tests/unit/<源码路径镜像>` 与 `tests/integration/`。最一致，但改动量与方向 A 相当，且 `unit`/`integration` 的边界需要重新判每一个现有文件。

`scripts/` 的候选：按用途分目录（`release/`、`derive/`、`assets/`、`dev/`）并保留扁平入口 shim，或保持扁平只在文档里登记归属；三条零引用脚本的处置需逐个确认是删除还是补入口。

### 待确定事项

- Q1：`tests/` 选方向 A、B 还是 C？这决定后续全部工作量和验收判据。
- Q2：若选 A 或 C，`backend`/`nodes`/`packaging` 三类没有对应源码目录的测试放哪里（沿用同名目录，还是并入镜像树）？
- Q3：`tests/backend/` 99 个文件是否按领域拆分子目录？拆分以什么为判据（源码子包、还是测试主题）？
- Q4：`tests/host/` 如何处置——其中的 `.mjs`/`.ts` 与 `src/frontend/tests/host/` 职责重叠，是否合并到一侧？
- Q5：`scripts/` 是否按用途分目录？若分，CI 与 `docs/` 里的命令是全部改路径，还是保留扁平入口？
- Q6：`check_node.py`、`seed_equipment_fixture.py`、`test_performance_report.py` 三个零引用脚本：删除、补文档入口，还是移入 `.agents/` 作为开发工具？
- Q7：`scripts/pi_shell_probe/` 是否移出 `scripts/`（候选：`.agents/` 下的调查证据、或对应 Feature 的 `evidence/`）？

### 已确认的决策（2026-12-12）

- D1：software tests 放在 `src/astrophoto_software/<software>/tests/`，不放在根 `tests/` 的子树。
- D2：根 `tests/` 保持 `nodes/backend/integration/mcp/packaging` 命名，本次不改镜像结构。
- D3：`tests/integration/test_siril_api.py` 移入 software tests，不留在根。代价是"没有软件时不注册 Siril 路由"这条断言随文件一起离开根。
- D4：`test_siril*` 整体移动，不拆分 `test_siril.py`。其内 3 处项目层断言（`resolve_input`、`inspect_fits`、`storage.config`）随文件进入 software tests；将来要纯化可再拆。
- D5：共享 fixture 抽到 `tests/support/host_doubles.py`，两棵树的 `conftest.py` 用 `from tests.support.host_doubles import extension` 引入；不复制第二份。
- D6：删除 `scripts/check_node.py`；`test_performance_report.py` 移入 `tests/tools/` 并去掉 `test_` 前缀；`scripts/pi_shell_probe/` 移入 `.agents/evidence/pi-mcp-probe/`。
- D7：允许包内测试文档（`src/astrophoto_software/siril/tests/README.md`、`src/frontend/tests/README.md`），`docs/` 只留索引与边界规则。

D5 的两个技术前提已用 `.artifact/fixture-probe` 探针实测（已清理）：`src/**/tests/conftest.py` 里 `from tests.support... import` 可注册 fixture，`--confcutdir=tests` 不阻止同目录 conftest 加载；`src/**/tests/` 缺 `__init__.py` 会报 `ImportPathMismatchError: ('tests.conftest', ...)`。

## 验收场景

### S1：新增测试的落点唯一（关联 R1）

- 前置：整理规则已写入 `docs/development.md` 的测试分层章节。
- 操作与输入：给出一组新增测试的描述（例如"Siril 会话超时"、"设备删除影响"、"MCP 分页"），按规则判断落点。
- 预期结果：同一描述只有一种落点结论；规则不需要引用第二个文件才能判定。
- 当前验证状态：未执行（规则待 Q1 决定）。

### S2：脚本归属与调用方可见（关联 R2）

- 前置：`scripts/` 的每个脚本在文档中有入口，或有明确的删除记录。
- 操作与输入：从 `docs/development.md` 出发，找任一脚本的可执行命令。
- 预期结果：每个保留脚本都能从文档找到调用方式；零引用脚本不再存在，或被显式标注为内部工具并给出调用场景。
- 当前验证状态：未执行。

### S3：整理不降低覆盖（关联 R1、R2）

- 前置：所有移动、合并、删除完成。
- 操作与输入：`uv run pytest`、`uv run ruff check src tests scripts __init__.py`、`tests/packaging` 全组、CI 命令。
- 预期结果：用例总数与整理前一致（除非有明确记录的删除项），全部通过，无测试因路径变化被静默跳过。
- 当前验证状态：未执行。整理前基线：`uv run pytest` 1581 passed / 59 skipped。

## 影响文件

- 2026-12-12｜新增｜`.agents/features/active/refactor/2026-12-12_tests与scripts目录整理/log.md`｜建立本 Feature 记录。
- 2026-12-12｜新增｜同目录 `plan-01-tests-scripts-organization.md`｜方案正文（当前问题、参考项目对比、目标结构、职责边界、迁移清单、运行验证、D1–D7）。
- 2026-12-12｜新增｜同目录 `plan-02-migration-overview.md`｜迁移总览（S1–S5 阶段、判据、验证命令、静默失败点、回滚单位、提交序列）。
- 2026-12-12｜新增｜同目录 `evidence/report-01..09`｜9 份探查报告原稿（comfy-cli、comfy-mcp、ComfyUI_frontend、两个 monorepo、当前 tests、当前 scripts、前端测试、引用面、测试文档）。
- 2026-12-12｜新增｜同目录 `evidence/README.md`｜证据索引与已知偏差说明。
- 2026-12-12｜新增｜同目录 `guide_prompt.md`｜审计交接任务说明与核对清单。
- 2026-12-12｜修改｜同目录 `plan-01-tests-scripts-organization.md`｜把 7 处 `pytest_plugins` 表述改为 `from tests.support.host_doubles import extension`，并补实测依据。
- 暂无业务代码、测试或脚本变更。

## 关键变化

- 2026-12-12：用户要求新建 Feature，负责 `tests/` 与 `scripts/` 两个目录的相关整理。按创建前检索流程核对 `.agents/features/paused/`（仅「节点接口与扩展注册层重设计」，与本需求无重叠）与已完成的迁移 Feature、调研 Feature，确认本次承接其 Q6「tests 镜像结构另开 Feature」与 `AGENTS.md`「暂缓的测试组织」条目。
- 2026-12-12：现状盘点完成并写入基线，发现三类问题：分层判据不统一（`tests/mcp` 按对象结构分、其余按测试种类分）、`tests/backend` 99 个文件扁平且与源码无对应关系、`scripts/` 三个零引用脚本与一个调查证据目录混在可执行位置。整理方向与处置事项列为 Q1–Q7，未实施任何改动。
- 2026-12-12：9 路只读探查完成。参考项目实际为 5 个克隆，其中 comfy-cli、comfy-mcp、ComfyUI_frontend、deepseek-harness/pi 与本题相关；前三个是 ComfyUI 生态官方项目，后两个提供「每组件自带 tests/」的两种聚合方式（根配置 glob vs 根 projects 清单）。
- 2026-12-12：方案已交付 [plan-01](plan-01-tests-scripts-organization.md)，包含当前问题（8 条带证据）、4 项目对比、目标结构、职责边界、迁移清单、运行验证、D1–D7 待决定方向。关键结论：`tests/backend/test_siril.py`（1 966 行）是唯一需要人工判定拆分边界的文件；`tests/nodes/siril_schema.json` 被前端 `.mjs` 直接读取，移动时会静默 ENOENT；`scripts/import_library_test_assets.py` 与 `seed_equipment_fixture.py` 必须成对移动；`scripts/` 已被 5 处 pytest 直接 import，移动即崩。
- 2026-12-12：修正前期基线两处偏差。`tests/host/` 实际只有 1 个 `.py`（此前记为 15 个 `.mjs`/`.ts`，那是 `src/frontend/tests/host/`）；`seed_equipment_fixture.py` **有**调用方（被 `import_library_test_assets.py:22` 裸导入），`render_api_reference.py` 被 `tests/packaging/test_api_inventory.py:116,141` 导入，两者不属于零引用项。
- 2026-12-12：未实施任何移动。探查未运行参考项目的测试或 CI；`--confcutdir=tests` 对 `src/**/tests/conftest.py` 的发现行为、`test_siril.py` 的逐用例归属均待实施阶段核实。
- 2026-12-12：D1–D7 全部确认。新增 [plan-02](plan-02-migration-overview.md) 迁移总览：5 个阶段（S1 解耦 fixture → S2 迁 software tests → S3 迁测试脚本与数据 → S4 文档收口 → S5 端到端收口），每阶段含判据、验证命令、必查的静默失败点、回滚单位与提交信息。S2 中唯一需要人工判断边界的是 `tests/nodes/test_registration.py`：主体为项目节点注册与 Schema 快照，仅 `:147-176` 属 Siril，因此拆出该段落入 software tests，原文件保留。
- 2026-12-12：plan-02 记录的三个静默失败点（pytest 全绿也发现不了）：前端 `.mjs` 读快照的相对路径改错只在 `pnpm test:siril-host` 报 ENOENT；`.comfyignore` 漏排会让 `release.py registry` 因 `README.md` 报 `Unexpected Registry content`；`testpaths` 漏加会让 software tests 不被 `uv run pytest` 收集但单独跑仍通过。
- 2026-12-12：把 9 份探查报告原稿落盘到 `evidence/`（`report-01` 至 `report-09`），并写 `evidence/README.md` 标明知情边界：报告由子 Agent 独立完成、未经逐条复核；未运行参考项目的测试或 CI；`test_siril.py` 只抽样核对 6 处；`--confcutdir` 行为由主 Agent 的临时探针单独验证但探针已删除。
- 2026-12-12：落盘时把报告内「右方括号紧跟左圆括号」的形态统一拆开（插入一个空格）。原因是 `tests/packaging/test_document_navigation.py` 用 `re.findall(r'\]\(([^)]+)\)', ...)` 扫描 `.agents/features/active` 下全部 Markdown，会把证据引用语法当成真实链接并因目标不存在而失败。
- 2026-12-12：写审计交接说明 [guide_prompt](guide_prompt.md)，含 14 条核对清单（事实核验 4 条、清单完整性 2 条、决策一致性 3 条、验证充分性 3 条、项目规则一致性 2 条）。交付物为同目录 `audit-01-plan-review.md`，按 P0/P1/P2 分级，每条须给 `文件:行` 证据。
- 2026-12-12：自查发现方案自身一处技术错误并已修正。plan-01 原写"共享 fixture 通过 `pytest_plugins = ["tests.support.host_doubles"]` 复用"，但 `pytest_plugins` 只允许在 rootdir 顶层 conftest 声明，在 `tests/conftest.py` 与 `src/**/tests/conftest.py` 里都会失效。已改为两处 conftest 各写 `from tests.support.host_doubles import extension`，并把探针实测结论（import 可注册、`--confcutdir` 不阻止同目录 conftest、`src/**/tests/` 必须带 `__init__.py`）写进 §4。
