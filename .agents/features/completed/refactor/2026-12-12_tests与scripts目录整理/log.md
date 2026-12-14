# tests 与 scripts 目录整理

## 当前状态

- 状态：**S1–S5 已提交，第二轮修正已复测并完成独立复核，已按用户要求归档**。D1–D7 保持有效。
- 目标与范围：整理测试、文档与脚本归属，保留现有覆盖和保留脚本的行为。D6 明确退役的入口除外。
- 当前进度：`9ec3ec40` 收集 1640 项，`ff95a297` 收集 1642 项，原有用例均能对应。第二轮修正新增 1 项校准候选 HTTP 测试，合计 1643 项，1584 通过、59 跳过，HTTP 覆盖 68/68。
- [方案审计报告](audit-01-plan-review.md) 对照 `dabc71a6`。实施后的第二轮审查对照 `9ec3ec40..ff95a297`。
- 当前无新增方向性决策。测试范围、产品架构或 D1–D7 如需变更，先交用户决定。
- 并行工作提示：其他 Feature 的未跟踪文档和暂缓记录移位不属于本次变更。

## 当前需求

- R1（2026-12-12 用户提出）：整理 `tests/` 的组织，使新增测试有唯一明确落点、共享设施不重复、层次边界可见。
- R2（2026-12-12 用户提出）：整理 `scripts/` 的组织，使每个脚本的职责、入口与调用方清晰，未被任何入口使用的脚本有明确处置。
- R3：新增一个测试文件时，不必先读多份文档即可判断它属于哪一层；新增一个脚本时，能按同一规则判断它该放哪里、由谁调用。
- R4（2026-12-12 用户确认）：修复第二轮审查的 2 项 P1、6 项 P2，补齐既有校准候选 HTTP 成功路径，不放宽覆盖要求。
- 约束：整理不得降低现有覆盖，不得让人工验证入口（真实宿主脚本、发行检查）失效；`uv run pytest`、Ruff、CI 的现有命令要么保持不变，要么同步更新。

## 方案与决策

### 现状基线（2026-12-12 静态核对，未运行测试）

**`tests/`（Git 跟踪 173 个 `.py`，另含 1 个快照）**

| 目录 | py | 行数 | 当前职责 |
| --- | --- | --- | --- |
| `tests/backend/` | 99 | 14 462 | 后端单元与契约测试，扁平存放，文件名 `test_<主题>.py` |
| `tests/integration/` | 24 | 9 869 | 跨组件、真实 aiohttp、可选真实宿主（`-m host`） |
| `tests/mcp/` | 31 | 3 685 | 原 `mcp/tests/`，已按 `domains/`、`protocol/`、`runtime/` 三层组织 |
| `tests/nodes/` | 8 | 658 | V3 节点声明、注册与 Schema |
| `tests/packaging/` | 8 | 710 | 发行边界、文档导航、API 清单 |
| `tests/host/` | 1 | 62 | 真实宿主平均节点冒烟脚本，不由 pytest 默认收集 |
| `tests/` 根 | 2 | — | `conftest.py`（宿主替身 fixture + `PYTHONPATH`）、`library_http_report.py`（opt-in 报告插件） |

观察到的具体问题：

- 分层判据不统一：`tests/mcp/` 按"被测量对象的内部结构"分（domains/protocol/runtime），其余目录按"测试种类"分（backend/integration/packaging）。两层判据混用，新增测试要先猜走哪套。
- `tests/backend/` 99 个文件扁平无分组，且文件名与源码模块**不是**一一对应（如 `test_asset_timestamps.py` 在 `src/astrophoto/assets/` 下无同名模块），无法从文件名反推落点。
- 同名主题跨层存在：Siril 相关测试分散在 `tests/backend/test_siril*.py`（57 个）、`tests/integration/test_siril_api.py`、`tests/nodes/`，而源码只有一个 `src/astrophoto_software/siril/`。
- 两棵 Python 测试树都需要宿主替身与子进程路径。MCP 日志隔离仍由自己的 conftest 管理。
- 根 Python 冒烟与前端浏览器脚本同名目录不同职责。前端两个 mjs 与三处 Python 测试读取同一份 Siril 快照。

**`scripts/`（11 个脚本，1 466 行，扁平存放）**

| 脚本 | 行数 | 调用方 |
| --- | --- | --- |
| `release.py` | 197 | CI（`check`/`registry`/`artifacts`）、`tests/packaging/test_contents.py` 导入 |
| `import_library_test_assets.py` | 266 | `docs/development.md:164` |
| `generate_library_test_assets.py` | 180 | `docs/development.md:162` |
| `render_api_reference.py` | 150 | `docs/development.md`、`tests/packaging/test_api_inventory.py` |
| `api_inventory.py` | 133 | `docs/development.md`、`tests/packaging` |
| `test_performance_report.py` | 130 | 无代码、CI 或文档入口 |
| `seed_equipment_fixture.py` | 127 | `import_library_test_assets.py:22` 同级导入 |
| `check_node.py` | 94 | 无代码、CI 或文档入口 |
| `verify_library_test_assets.py` | 81 | `docs/development.md:163` |
| `node_locales.py` | 56 | `docs/development.md`、pytest 校验 |
| `start_astrophoto_dev_host.ps1` | 52 | `docs/development.md`、日常开发 |
| `pi_shell_probe/` | — | 目录内含 `requirement.md` 与 `test_pi_mcp.ps1`，无引用 |

观察到的具体问题：

- 四个用途混在同一层：发行（`release.py`）、派生与同步（`api_inventory`/`render_api_reference`/`node_locales`）、测试资产（`generate`/`verify`/`import`）、开发环境（`start_astrophoto_dev_host.ps1`、`check_node.py`）。
- 仓库内现行调用方未检出 `check_node.py` 和 `test_performance_report.py`，处置见 D6。
- `pi_shell_probe/` 是调查证据（Pi 客户端 MCP 探测），却放在可执行脚本目录。
- 脚本深度改变会影响 seed 与性能工具的路径，处理见迁移总览 S3。

### 历史承接

- 上一个已完成 Feature 遗留的 Q6：「`tests/` 是否改为镜像源码结构，另开 Feature」——本 Feature 即该承接项。见 [源码收归 src 与 MCP 直连后端](../../../completed/refactor/2026-12-11_源码收归src与MCP直连后端/log.md)。
- 项目 `AGENTS.md`「暂缓的测试组织」条目：每个源文件是否对应一个测试文件、历史测试是否迁移、跨模块集成测试如何映射，均未决定。本 Feature 负责给出决定。
- 参考调研的输入：[参考项目代码管理与结构组织调研](../../../completed/research/2026-12-11_参考项目代码管理与结构组织调研/log.md) 的 S1/S2 与 `evidence/report-02-cli-style.md`（comfy-cli 的 `tests/` 与 `src/` 对应关系）。

### 已确认的决策（2026-12-12）

- D1：software tests 放在 `src/astrophoto_software/<software>/tests/`，不放在根 `tests/` 的子树。
- D2：根 `tests/` 保持 `nodes/backend/integration/mcp/packaging` 命名，本次不改镜像结构。
- D3：`tests/integration/test_siril_api.py` 移入 software tests，不留在根。代价是"没有软件时不注册 Siril 路由"这条断言随文件一起离开根。
- D4：`test_siril*` 整体移动，不拆分 `test_siril.py`。其内已核实的项目层断言（`resolve_input`、`inspect_fits`、`storage.config`等）随文件进入 software tests；将来要纯化可再拆。
- D5：共享 fixture 抽到 `tests/support/host_doubles.py`，两棵树的 `conftest.py` 用 `from tests.support.host_doubles import extension, source_path` 引入；不复制第二份。
- D6：删除 `scripts/check_node.py`；`test_performance_report.py` 移入 `tests/tools/` 并去掉 `test_` 前缀；`scripts/pi_shell_probe/` 移入 `.agents/evidence/pi-mcp-probe/`。
- D7：允许包内测试文档（`src/astrophoto_software/siril/tests/README.md`、`src/frontend/tests/README.md`），`docs/` 只留索引与边界规则。

D5 原探针已清理。S1 保留软件测试包标记，S2 通过独立子进程和实际节点验证 fixture 可用性。

## 验收场景

### 场景 1：新增测试的落点唯一（关联 R1、R3）

- 前置：整理规则已写入 `docs/development.md` 的测试分层章节。
- 操作与输入：给出一组新增测试的描述（例如"Siril 会话超时"、"设备删除影响"、"MCP 分页"），按规则判断落点。
- 预期结果：同一描述只有一种落点结论；规则不需要引用第二个文件才能判定。
- 当前验证状态：已核对。Siril 会话超时归软件 `units/`，Siril 前端控件归 Vitest，设备删除影响查询归 `tests/integration/`，MCP 分页替身归 `tests/mcp/`。

### 场景 2：脚本归属与调用方可见（关联 R2、R3）

- 前置：`scripts/` 的每个脚本在文档中有入口，或有明确的删除记录。
- 操作与输入：从 `docs/development.md` 出发，找任一脚本的可执行命令。
- 预期结果：每个保留脚本都能从文档找到调用方式；零引用脚本不再存在，或被显式标注为内部工具并给出调用场景。
- 当前验证状态：已核对五个工程脚本及迁出的工具入口。宿主 Python 配合 ComfyUI 源码根和 `--cpu` 实测生成 64×64 RGB 预览。8 个浏览器脚本的参数、写入和清理按源码核对，未连接真实浏览器宿主执行。

### 场景 3：整理不降低覆盖（关联 R1、R2）

- 前置：所有移动、合并、删除完成。
- 操作与输入：`uv run pytest`、`uv run ruff check src tests scripts __init__.py`、`tests/packaging` 全组、CI 命令。
- 预期结果：所有原用例及断言均有对应，运行结果和跳过原因无未解释变化。注册拆分和泄漏样本各增 1 项，按审计基线预期 1642 项。
- 当前验证状态：迁移基线 1581 通过、59 跳过。`ff95a297` 复测 1583 通过、59 跳过。逐项映射无缺失，注册拆分前后 67 条断言一致。R4 增加一项后，全量 1584 通过、59 跳过，含打包组 36 项通过。

### 场景 4：复核审查修复和 HTTP 覆盖（关联 R4）

- 前置与操作：用隔离库创建两台相机的主帧，以第一台相机的组合发起 `POST /catalog/calibration-candidates`，每页一条。再提交互斥的 ID 与名称选择器。运行 CI 非宿主集成组及 HTTP 观察器。
- 预期与实测：查询返回 200，跨两页只返回同相机的两条候选，已选项仍在，冲突输入返回 422。331 通过、1 跳过、1 排除，68/68，退出码 0。报告位于 `.artifact/tests-layout/review/http.json`。
- 配置复测：两棵测试树正反顺序各 8 项通过，检查每项的 `PYTHONPATH` 只有一个仓库 `src` 且结束恢复。系统 mypy 1.10.0 对 64 个 Siril 测试模块应用豁免，93 个生产模块未应用。

## 影响文件

- 2026-12-12｜新增｜`.agents/features/completed/refactor/2026-12-12_tests与scripts目录整理/log.md`｜建立本 Feature 记录。
- 2026-12-12｜新增｜同目录 `plan-01-tests-scripts-organization.md`｜方案正文（当前问题、参考项目对比、目标结构、职责边界、迁移清单、运行验证、D1–D7）。
- 2026-12-12｜新增｜同目录 `plan-02-migration-overview.md`｜迁移总览（S1–S5 阶段、判据、验证命令、静默失败点、回滚单位、提交序列）。
- 2026-12-12｜新增｜同目录 `evidence/report-01..09`｜9 份探查报告原稿（comfy-cli、comfy-mcp、ComfyUI_frontend、两个 monorepo、当前 tests、当前 scripts、前端测试、引用面、测试文档）。
- 2026-12-12｜新增｜同目录 `evidence/README.md`｜证据索引与已知偏差说明。
- 2026-12-12｜新增｜同目录 `guide_prompt.md`｜审计交接任务说明与核对清单。
- 2026-12-12｜修改｜同目录 `plan-01-tests-scripts-organization.md`｜把 7 处 `pytest_plugins` 表述改为 `from tests.support.host_doubles import extension`，并补实测依据。
- 2026-12-12｜新增｜同目录 `audit-01-plan-review.md`｜原方案逐项核验、影响、修订与未验证范围。
- 2026-12-12｜修改｜同目录 `plan-01-tests-scripts-organization.md`、`plan-02-migration-overview.md`、`log.md`｜统一决策、迁移范围、阶段依赖、CI 与验收。
- 2026-12-12｜新增｜`tests/support/__init__.py`、`tests/support/host_doubles.py`｜S1：`source_path`、`extension` 两个 fixture 的实现，仓库根改用 `parents[2]`。
- 2026-12-12｜修改｜`tests/conftest.py`｜S1：改为从 `tests.support.host_doubles` 导入两个 fixture，不再保留实现。
- 2026-12-12｜新增｜`src/astrophoto_software/siril/tests/__init__.py`、`src/astrophoto_software/siril/tests/conftest.py`｜S1：Siril 测试树骨架与显式 fixture 导入。
- 2026-12-12｜删除｜`src/astrophoto_software/siril/tests/__init__.py`｜S2：包标记会让 pytest 导入祖先包并执行仓库根入口，见「关键变化」。
- 2026-12-12｜移动｜`tests/backend/test_siril*.py`（57）、`tests/integration/test_siril_api.py`、`tests/nodes/{test_background,test_rgb_composition,test_cfa_extraction,test_resampling_registration}.py`、`tests/nodes/siril_schema.json`｜S2：分别到 `src/astrophoto_software/siril/tests/{units,integration,nodes,fixtures}`。
- 2026-12-12｜修改｜`tests/nodes/test_registration.py`、新增 `src/astrophoto_software/siril/tests/nodes/test_siril_registration.py`｜S2：按函数边界拆分，断言集合前后逐条一致（67 = 67）。
- 2026-12-12｜修改｜`pyproject.toml`｜S2：`testpaths` 增加 Siril 测试树；`mypy` 给软件测试补原有豁免。
- 2026-12-12｜修改｜`.github/workflows/ci.yml`｜S2：单元任务加 units/nodes，集成任务加 software integration。
- 2026-12-12｜修改｜`scripts/release.py`、`tests/packaging/test_contents.py`｜S2：按路径段拒绝 software 下的 tests；新增泄漏参数；同步 `src/__init__.py` 移除。
- 2026-12-12｜删除｜`scripts/check_node.py`｜S2：D6 提前执行，避免中间提交留下失效路径。
- 2026-12-12｜删除｜`src/__init__.py`｜S2：包标记导致 pytest 导入祖先包时执行仓库根入口。
- 2026-12-12｜修改｜`tests/backend/test_error_catalog.py`｜S2：生产扫描跳过软件测试子树，扫描集合仍为 345 个生产文件。
- 2026-12-12｜修改｜`tests/nodes/*`、`src/frontend/tests/host/*.mjs`、`docs/{README.md,modules/*.md}`｜S2：快照路径与文档入口同步。
- 2026-12-12｜移动｜`scripts/{generate,verify,import}_library_test_assets.py`、`scripts/seed_equipment_fixture.py`｜S3：到 `tests/assets/`，原名不变。
- 2026-12-12｜移动｜`scripts/test_performance_report.py`｜S3：到 `tests/tools/performance_report.py`，去掉 `test_` 前缀。
- 2026-12-12｜移动｜`scripts/pi_shell_probe/`｜S3：到 `.agents/evidence/pi-mcp-probe/`。
- 2026-12-12｜修改｜`tests/integration/test_photography_library.py`、`docs/development.md`｜S3：改为 `tests/assets` 路径注入与新命令。
- 2026-12-12｜修改｜`docs/development.md`｜S4：分层章节只留分层表、落点规则、门控开关、共享 fixture 与工程脚本表；命令合并到「常用命令」；素材表降级为案例索引；补 `tests/host/node_components_smoke.py` 入口。
- 2026-12-12｜新增｜`src/astrophoto_software/siril/tests/README.md`、`src/frontend/tests/README.md`｜S4：包内测试文档。
- 2026-12-12｜修改｜`docs/README.md`、`docs/modules/{siril,nodes,workflow,assets,equipment,storage,frontend}.md`｜S4：去掉文件名清单，指向模块测试行与包内 README；删除 `siril.md` 重复证据行。
- 2026-12-12｜修改｜`AGENTS.md`｜S4：命令块收敛为常用门禁并指向开发指南。
- 2026-12-12｜修改｜`tests/packaging/test_document_navigation.py`｜S4：把两份包内 README 纳入出链检查。
- 2026-12-12｜修改｜本文件｜S5：记录端到端验证结果、偏差与未验证项。

- 2026-12-12｜修改｜`docs/development.md`、`src/frontend/tests/README.md`、`src/astrophoto_software/siril/tests/README.md`｜P1-01/02、P2-03/04/05，修正宿主命令、脚本副作用、测试分工和环境条件。
- 2026-12-12｜修改｜`pyproject.toml`、`tests/support/host_doubles.py`｜P2-01/02，匹配实际模块名、避免重复注入源码路径。
- 2026-12-12｜修改｜`tests/integration/test_calibration_ownership.py`、`.agents/features/completed/refactor/2026-12-12_tests与scripts目录整理/log.md`｜补校准候选 HTTP 测试和 P2-06 验收状态。

## 关键变化

- 2026-12-12：用户明确要求归档，由 active/refactor 移至 completed/refactor；既有延期和未验证事项保持原记录。
以下按时间保留历史记录。早期数量、候选和推断以最新审计及修订方案为准。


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
- 2026-12-12：按用户要求直接修订流程和歧义，不变更 D1–D7。见 [审计报告](audit-01-plan-review.md)。原指南的只读限制适用于审计取证，后续授权只扩展到文档修订。
- 2026-12-12：S1 建立基线并完成共享 fixture 抽取。基线留证在 `.artifact/tests-layout/before/`（收集、`-v -rs` 运行、JUnit XML、Ruff），S1 留证在 `.artifact/tests-layout/s1/`。两次均 1640 项收集、1581 passed / 59 skipped，XML 逐项结果一致。唯一 nodeid 差异是 `tests/backend/test_equipment_simple.py::test_invalid_persisted_train_references_require_recovery[camera_id-<uuid>]` 的参数 ID 含进程内随机 UUID，用例本身未变。`uv run pytest tests/nodes -q` 39 项通过；`uv run pytest --fixtures src/astrophoto_software/siril/tests` 显示两个 fixture 均来自 `tests/support/host_doubles.py`。
- 2026-12-12：S1 未改动任何既有测试文件。空目录 `src/astrophoto_software/siril/tests/` 目前无用例，按计划在 S2 用真实用例独立验证 fixture 与子进程路径。
- 2026-12-12：S2 迁移完成。57 个 `test_siril*.py` → `siril/tests/units`，`test_siril_api.py` → `siril/tests/integration`，4 个节点文件 → `siril/tests/nodes`，`siril_schema.json` → `siril/tests/fixtures`。`test_registration.py` 按函数拆分：根保留全节点中英文本、目录、装配与唯一性、Core 与前端产物、全局词条同步（3 项）；新 `siril/tests/nodes/test_siril_registration.py` 接收 3 个节点函数（4 项）并新建 `test_siril_registration_and_definition`（1 项）。拆分前后断言集合逐条比对为 67 = 67，无增删。
- 2026-12-12：S2 逐项对照基线。1640 → 1642 项；原 1640 项全部映射到新路径，映射后缺失 0、重复 0；新增项恰好两个（注册拆分 1、泄漏参数 1）；59 项跳过的原因与数量逐条相同；JUnit XML 逐项结果无变化。分组收集：nodes 27、backend 559、integration 326（含 1 项 host）、mcp 380、packaging 36、Siril units 295、nodes 13、integration 6。
- 2026-12-12：S2 的 CI 分组校验：单元命令 894 项、集成命令（`-m "not host"`）331 项、Siril 树独立 314 项，单元与集成无交集。HTTP 观察器在 `9ec3ec40` 的临时 worktree 与迁移后各跑一次：68 条路由与逐路由命中用例集合完全一致，缺失项仍是迁移前就缺的 `POST /catalog/calibration-candidates`（67/68）。
- 2026-12-12：S2 发现并修复一个方案未覆盖的收集缺陷。`src/__init__.py` 使 pytest 把 `src` 当成祖先包，导入时按 `ComfyUI_AstroPhoto.src` 解析并执行仓库根 `__init__.py`，于是单独运行 `pytest src/astrophoto_software/siril/tests` 的 314 项全部在 setup 阶段因缺少 `comfy_api` 失败；全量运行能通过只是因为先前的用例已把 `astrophoto.host.extension` 留在 `sys.modules`。删除仅含 docstring 的 `src/__init__.py` 后，Siril 树独立运行 259 passed / 55 skipped，单文件在新进程 6 项通过。同步修改 `scripts/release.py` 的 required 集与 src 分支检查、`tests/packaging/test_contents.py` 的断言；发行包 356 个成员，不含任何测试目录，345 个生产 `.py` 全部在内。
- 2026-12-12：S2 期间 `tests/packaging` 出现 1–2 项失败，原因是并行工作新增的未跟踪 Feature 记录（`completed/refactor/2026-12-12_后端架构精简与MCP深度整合`、`active/research/2026-12-11_工作流管理架构探查`）缺链接或缺少必需章节，与该迁移无关；这些路径在基线 `9ec3ec40` 不存在，未暂存、未修改。
- 2026-12-12：S2 未验证项：真实宿主上的 `siril-host.mjs` / `siril-presentation.mjs`（缺 `COMFYUI_TEST_URL`、`ASTROPHOTO_SIRIL_TEST_CLI`、FITS 与证据目录）。两个脚本的新快照 URL 已用 node 直接解析，命中同一文件、66 个键、内容哈希一致。
- 2026-12-12：S3 完成。四个测试数据脚本移入 `tests/assets/`（`seed_equipment_fixture.py` 的根路径改为 `parents[2] / "src"`，两个用法串同步），`test_performance_report.py` 移入 `tests/tools/performance_report.py`（根路径 `parents[2]`，扫描 `tests/` 与 `src/astrophoto_software/` 两棵树），`pi_shell_probe/` 移入 `.agents/evidence/pi-mcp-probe/`。根 `scripts/` 只剩 `release.py`、`api_inventory.py`、`render_api_reference.py`、`node_locales.py`、`start_astrophoto_dev_host.ps1` 五个工程脚本。
- 2026-12-12：S3 只改了一处 pytest 的脚本导入（`tests/integration/test_photography_library.py` 的 `syspath_prepend` 与 `make_tasks` 来源）。其余六处 `from scripts.*`（`test_api_inventory.py:12,116,141`、`test_contents.py:12`、`test_versions.py:5`、`tests/nodes/test_registration.py:150`）仍指向未移动的工程脚本，保持不变并通过。
- 2026-12-12：S3 验证：资产脚本生成 71 个合成文件并通过校验；两个脚本的 `--help` 可启动；性能工具对两棵树各跑一次，分别命中 `src/astrophoto_software/siril/tests/units/test_siril_session_cleanup.py` 与 `tests/packaging/test_document_navigation.py`，状态 ok；工具的文件清单一共 170 个，与 pytest 收集到的 170 个文件完全一致（双向差集为空）。全量 1582 passed / 59 skipped，另有 1 项失败仍是并行工作的未跟踪 Feature 记录所致。
- 2026-12-12：S3 未验证项：`import_library_test_assets.py --execute` 与 `seed_equipment_fixture.py` 的真实写库路径需要在已核实的隔离宿主与数据根上进行，本轮只验证了启动、导入与 `--help`。
- 2026-12-12：S4 完成。`docs/development.md` 的测试章节改为「分层表 + 落点规则 + 门控开关 + 共享 fixture + 工程脚本表 + 案例索引」，四处门禁命令副本合并为一处（`## 常用命令`），`AGENTS.md` 只保留常用门禁并指向该节。新增 `src/astrophoto_software/siril/tests/README.md`（运行方式、接缝、环境变量、快照维护、未覆盖项）与 `src/frontend/tests/README.md`（Vitest 与 8 个 `.mjs` 宿主脚本、逐脚本环境变量与副作用、与根 `tests/host/` 的消歧）。两份 README 纳入 `test_document_navigation.py` 的出链检查。
- 2026-12-12：S4 同步的引用：`docs/README.md` 第三列去掉测试文件名改为模块测试行链接；`docs/modules/siril.md` 删除与测试行重复的证据行；`assets`、`equipment`、`storage`、`workflow` 四处“自动化覆盖见下方测试入口”统一指向开发指南的分层章节；`docs/modules/frontend.md` 只留索引；`.agents/skills/comfy-frontend/references/host-routes.md` 的 `siril_locales.py` 标签更正为 `node_locales.py`。`docs/development.md` 的仓库布局与路由观察器命令同步到两棵测试树。
- 2026-12-12：S4 验收场景 1（新增测试落点唯一）：按落点规则逐条代入「Siril 会话超时」「设备删除影响」「MCP 分页」，分别落入 `siril/tests/units/`、`tests/integration/test_equipment_api.py`、`tests/mcp/`，各自只有一种结论，且规则本身不要求再读第二个文件。场景 2（脚本归属可见）：根 `scripts/` 五个脚本在 `docs/development.md` 都有命令与用途行，`api_inventory.py` 与 `render_api_reference.py` 另在 `docs/api/README.md` 有完整命令；`tests/assets/` 与 `tests/tools/performance_report.py` 有入口；`pi_shell_probe` 已移出可执行目录。
- 2026-12-12：S5 端到端验收。收集 1642 项；干净检出 `b75d2141` 全量 1583 passed / 59 skipped，Ruff 通过，`tests/packaging` 36 项通过，`tests/mcp` 380 项通过。当前工作树的全量结果为 1582 passed / 59 skipped / 1 failed，失败项是并行工作未跟踪的 `active/research/2026-12-11_工作流管理架构探查/log.md` 缺少「关键变化」章节，该路径在基线 `9ec3ec40` 不存在，本次未读取内容、未改动。
- 2026-12-12：S5 覆盖映射复核。基线 1640 项按 From → To 映射后与最终 1642 项比对：未解释缺失 0、重复 0、新增恰好 2 项（`test_siril_registration_and_definition` 与泄漏参数 `[src/astrophoto_software/siril/tests/units/test_leak.py]`）。59 项跳过的原因与数量逐条相同。`test_registration.py` 拆分前后的断言集合为 67 = 67。
- 2026-12-12：S5 发行与 HTTP 边界。`release.py check`、`registry`、`artifacts` 均通过；Registry 356 个成员，无任何 `tests/` 路径，345 个生产 `.py` 全部在内。HTTP 观察器在基线与最终各跑一次：68 条路由、逐路由命中用例集合完全一致；67/68 覆盖，缺失项仍是迁移前就缺的 `POST /catalog/calibration-candidates`，该命令在基线上同样返回非零。
- 2026-12-12：S5 前端。`typecheck`、`lint`、`test`（51 个文件 / 424 项）、`check:build`、`check:proxy`、`check:design` 全部通过；重新构建后 `js/` 内容与提交版本一致（仅换行符差异，已还原工作树）。
- 2026-12-12：本轮实际偏差，均已在对应阶段记录。一、删除仅含 docstring 的 `src/__init__.py`：该包标记会让 pytest 把 `src` 当祖先包导入并执行仓库根入口，导致 Siril 测试树单独运行时 314 项全部失败；同步修改 `scripts/release.py` 与 `tests/packaging/test_contents.py`。二、`scripts/check_node.py` 在 S2 而非 S3 删除，避免中间提交留下指向已移动测试的失效路径。
- 2026-12-12：未验证事项，需宿主或外部环境：`src/frontend/tests/host/` 的 8 个真实宿主脚本（缺 `COMFYUI_TEST_URL` 与隔离宿主）、真实 Siril 1.4.5 CLI 用例（缺 `ASTROPHOTO_SIRIL_TEST_CLI`）、第二磁盘与备份盘门控（缺 `ASTROPHOTO_TEST_SECOND_VOLUME`、`ASTROPHOTO_TEST_BACKUP_VOLUME`）、`import_library_test_assets.py --execute` 与 `seed_equipment_fixture.py` 的真实写库路径、`tests/host/node_components_smoke.py`、CI 与真实 Registry 安装。
- 2026-12-12：独立审查（只读）结论 OK with notes：7 项检查通过、1 项因审查方无 shell 无法读取已提交区间而未能验证提交边界（由主 Agent 用 `git show --stat` 逐提交核对，各提交只含本阶段文件与本 Feature 记录）。无 P0/P1。审查无法独立复核「拆分前后 67 = 67 断言」，该项已由主 Agent 用旧 blob 的 assert 集合比对完成。
- 2026-12-12：审查发现 3 处新增文档的事实错误并已修正。一、`siril/tests/README.md` 把 `ASTROPHOTO_SIRIL_ASTROMETRY` 列为测试跳过门控，实际是宿主生产配置（`session.py:116`），测试用 monkeypatch 注入（`test_siril_platesolving.py:52,59`）；二、同文件把 `ASTROPHOTO_TEST_ENV` 说成隔离开关，实际只是子进程环境白名单用例里的字面样例；三、`frontend/tests/README.md` 笼统写「拒绝非 localhost」，实际 `storage-host.mjs:9` 与 `assets-host.mjs:11` 只接受 `127.0.0.1`，已在总述与表格标注。
- 2026-12-12：同时修正审查指出的既有失效引用 `.agents/skills/comfy-frontend/SKILL.md:73` 的 `scripts/siril_locales.py` → `scripts/node_locales.py`（本次未改动该行，属顺手修正的同路径错误）。
- 2026-12-12：用户批准全部第二轮修正和 HTTP 缺口修复。复测时另一活动 Feature 的分步文档未写完，导航检查首次失败。待并行工作补全链接后，在同一工作树执行 `uv run --frozen pytest -q --tb=short -p no:cacheprovider --junitxml=.artifact/tests-layout/review/results.xml`，1584 通过、59 跳过，另有一条 Astropy 日期转换警告。非宿主 HTTP 集成组使用 CI 的路由观察器，新增 POST 命中 200，退出码 0，未改观察器和 CI 判据。
- 2026-12-12：Ruff、前端 typecheck、lint、Vitest（51 文件、424 项）、check:build、check:proxy、check:design 通过。前端使用现有产物和常规用户环境中的 Chromium。宿主执行器平均节点冒烟通过。未执行 8 个真实浏览器宿主脚本、完整 Siril CLI 矩阵、跨盘与备份卷实测、真实写库脚本、远程 CI 或 Registry 安装。部分固定安装路径的 Siril 用例实际运行，未设置 CLI 变量不代表全部跳过。
- 2026-12-12：两位独立审查者复核测试配置、HTTP 用例和文档。按反馈补充 `canvas-bridge.mjs --node-discovery-only` 清空画布、创建草稿、修改节点与连线的行为，以及完整模式验证已完成任务不可取消，复核通过。mypy 仅核对测试规则作用范围和样例，未将全库类型检查列为通过。
