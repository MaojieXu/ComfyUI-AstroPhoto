# 第七阶段 C5：http-mcp lane 报告

## 0. 元信息

| 项 | 值 |
| --- | --- |
| lane | 第七阶段 C5 http-mcp；清单 `.artifact/lane-http.txt`（21 份 `archive/completed` 日志） |
| 写入范围 | 上述 21 份 `log.md` 与本报告；未新增、移动或删除任何 Feature 目录 |
| 未写入 | `docs/`、`AGENTS.md`、`.agents/skills/`、业务代码、前端、翻译、测试、依赖与锁文件；未执行任何 `git add/commit/push/reset/stash/clean` |
| 仓库 HEAD | `d9807ba`；`git diff --cached --name-only` 为 0（无暂存） |
| 判定口径 | `guide_prompt-phase-07.md` 工作一与 `phase-07-lane-brief.md`：保留 `completed` 需同时满足「用户确认可定位、当前版本实现存在、本轮实跑通过、适用验收齐备」 |
| 执行时间 | 2026-12-07（本地） |

## 1. 范围与读取清单

全文读取：

- `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/` 的 `phase-07-lane-brief.md`、`guide_prompt-phase-07.md`、`report-06.md`、`report-06-references.md`。
- `.agents/skills/feature-lifespan/SKILL.md`。
- 清单内 21 份 `log.md`（逐份全文，见 §3 表）。

为核实需求确认、实现与用例，另读：

- 历史确认来源（工作树已删除，只能从 `git show HEAD:` 读取）：`2026-11-25-04-agent-asset-management/{01_PRD.md,00_FEATURE_INDEX.md,07_CLOSE.md}`、`2026-11-25-05-docs-reorganization/PRD.md`、`2026-11-25-06-v1-legacy-remediation/AUDIT.md`、`2026-12-01-01-library-equipment-http/{PRD.md,DEV.md}`、`2026-12-04-01-architecture-redesign/PRD.md`、`2026-12-05-03-library-integration/DEV.md`、`2026-12-05-05-backend-architecture/{PRD.md,DEV.md}`、`2026-12-05-02-mcp-lifecycle/{PRD.md,DEV.md}`。
- 实现：`astrophoto/api/{security,dispatch,routes,contract}.py`、`astrophoto/host/{mcp_runtime,extension,bootstrap}.py`、`astrophoto/equipment/devices/service.py`、`mcp/src/astrophoto_mcp/{server,discovery}.py`、`runtime/{task_origins,connections}.py`、`protocol/{confirmations,errors}.py`、`api/status.py`、`tools/equipment.py`、`operations/equipment/*.py`、`scripts/{api_inventory,render_api_reference}.py`。
- 测试：`tests/integration/{test_equipment_api,test_library_http_contracts,test_http_dispatch,test_mcp_runtime}.py`、`tests/backend/{test_agent_direct_rules,test_bundle_contract,test_asset_timestamps}.py`、`tests/packaging/{test_api_inventory,test_library_architecture,test_document_navigation}.py`、`tests/nodes/test_registration.py`、`mcp/tests/**`。
- 现行文档（只读）：`docs/architecture.md`、`docs/modules/{mcp,assets}.md`、`docs/api/README.md`、`docs/api/http/contracts.md`、`docs/api/inventory.json`。
- 并行 lane 的界面/客户端承接入口（只读）：`.agents/features/archive/paused/research/2026-12-06_MCP客户端连接与安装验收/`、`.agents/features/archive/paused/feature/2026-12-06_MCP状态点与连接详情/`。

## 2. 基线与命令

- 解释器：`uv run`（工作树 `.venv`，CPython 3.12）；所有 pytest 带 `-p no:cacheprovider`，MCP 侧加 `-c mcp/pyproject.toml`。
- 开工基线（第七阶段已记录）：根 `tests/backend tests/integration tests/nodes` 1057 passed / 1 failed（`test_storage.py` 的并发 staged-bytes 用例，与本 lane 无关）；`mcp/tests` 384 passed；`tests/packaging` 31 passed / 1 failed（`fits.emptyFolder`，HEAD 既有）。
- 本轮按「日志自己引用的测试」合并执行，未跑与本 lane 无关的用例。

| # | 命令 | 退出码 | 结果 | 覆盖日志 |
| --- | --- | ---: | --- | --- |
| M1 | `uv run pytest -q tests/packaging/test_api_inventory.py tests/packaging/test_library_architecture.py` | 0 | 11 passed | 12、13、14、15、17、18、20 |
| M2 | `uv run pytest -q tests/packaging/test_document_navigation.py tests/packaging/test_api_inventory.py` | 0 | 11 passed（导航 4 + 清单 7） | 12 |
| M3 | `uv run pytest -q tests/integration/test_library_http_contracts.py tests/integration/test_equipment_api.py` | 0 | 19 passed | 5、16 |
| M4 | `uv run pytest -q tests/backend/test_agent_direct_rules.py tests/integration/test_http_dispatch.py` | 0 | 37 passed（31 + 6） | 4、19 |
| M5 | `uv run pytest -q tests/integration/test_http_dispatch.py tests/nodes/test_registration.py` | 0 | 12 passed（6 + 6） | 19 |
| M6 | `uv run pytest -q tests/integration/test_mcp_runtime.py` | 0 | 6 passed | 9 |
| M7 | `uv run pytest -q tests/backend/test_bundle_contract.py tests/packaging/test_library_architecture.py tests/backend/test_asset_timestamps.py` | 0 | 17 passed | 21 |
| M8 | `uv run pytest -q "tests/integration/test_equipment_api.py::test_equipment_mcp_crud_and_chat_deletion_against_public_http"` | 0 | 1 passed | 1 |
| M9 | `uv run pytest -q -c mcp/pyproject.toml mcp/tests` | 0 | 384 passed | 2、3、6、7、8、10、11（含 1 的 S2） |
| M10 | `uv run pytest -q -c mcp/pyproject.toml mcp/tests/protocol/discovery mcp/tests/protocol/skills` | 0 | 8 passed | 2、3 |
| M11 | `uv run pytest -q -c mcp/pyproject.toml mcp/tests/domains/equipment/test_equipment_names.py` | 0 | 10 passed | 1、8 |
| M12 | `uv run pytest -q -c mcp/pyproject.toml mcp/tests/runtime/host_binding/test_target_discovery.py mcp/tests/domains/library/test_import_recovery.py` | 0 | 6 passed | 7、8 |
| M13 | `uv run pytest -q -c mcp/pyproject.toml mcp/tests/protocol/connection mcp/tests/runtime` | 0 | 62 passed | 10 |
| M14 | `uv run pytest -c mcp/pyproject.toml mcp/tests -q -k "status or credential or contract"` | 0 | 65 passed、319 deselected | 11 |
| M15 | `uv run pytest -q -c mcp/pyproject.toml mcp/tests/domains/equipment/test_equipment.py` | 0 | 42 passed | 1（S2） |
| M16 | `uv run pytest -q -c mcp/pyproject.toml mcp/tests/domains/equipment/test_equipment.py -k validation_reasons_filter_untrusted_fields` | 0 | 1 passed、41 deselected | 1（S2） |
| M17 | `uv run pytest -q tests/packaging/test_api_inventory.py tests/packaging/test_library_architecture.py tests/packaging/test_document_navigation.py tests/integration/test_http_dispatch.py tests/integration/test_library_http_contracts.py tests/integration/test_equipment_api.py tests/integration/test_mcp_runtime.py tests/backend/test_agent_direct_rules.py tests/backend/test_bundle_contract.py tests/backend/test_asset_timestamps.py tests/nodes/test_registration.py` | 0 | 96 passed（合并去重后的根侧总证据） | 1、4、5、9、12–21 |
| P1 | `uv run python -c "import astrophoto.storage,sys;…"` | 0 | 只加载 `astrophoto.database.equipment_models` | 21（S1） |
| P2 | `uv run python -c` 统计 `docs/api/inventory.json` 的 `mcp.local` | 0 | 8 类 / 73 工具（9+2+11+7+20+2+10+12） | 6 |
| C1 | `python .agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/check-06-inventory.py` | 0 | 活动 273 / 归档 156；缺章节 0、零场景 0、失效本地链接 0、证据 130 | 全部日志结构 |
| C2 | `python .agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/check-06-references.py` | 0 | 610 个 md；相对链接 1451；失效 0、无效锚点 0；维护面待复查 0 | 引用 |

合计：21 份日志引用的每组命令都在本轮重跑并复现原始计数（含 M14 的 65 / 319 与 M9 的 384）。未执行 `pnpm` 系列、真实宿主 8188、真实 MCP 客户端、Manager 装/卸。

## 3. 逐日志判定表

判定列口径：`确认` = 需求原文可在 Git 历史或现行文档定位；`实现` = 本轮在源码读到；`本轮验证` = §2 中实跑通过的用例；`适用验收` 说明真实宿主/客户端/界面的归属。21 份全部满足四项，**维持 completed，0 移回，0 拆分，0 改名**。

| # | 日志 | 确认（可定位来源） | 实现 | 本轮验证 | 适用验收 | 判定 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `feature/2026-11-22_MCP设备与组合工具复用公开接口` | `11-25-04/01_PRD.md:45-47,61`（FR-04/AC-06）+ `07_CLOSE.md` 用户确认关闭 | `tools/equipment.py`、`tools/equipment_groups.py`、`operations/equipment/`、`security.py:47-52,75-81` | M8 1 passed、M11 10 passed、M15 42 passed、M16 1 passed | 真实 stdio 客户端 → 活动 Feature `2026-12-06_MCP客户端连接与安装验收` | 维持 |
| 2 | `feature/2026-11-25_MCP工具按类别披露` | `11-25-04/01_PRD.md:112-119`（FR-04） | `discovery.py:22,41-45,65-71`、`server.py:35-50` | M10 8 passed（含 `test_category_catalog_and_direct_calls`、`test_proxy_preserves_structured_status_and_validation_error`） | 第三方客户端 instructions 注入未验收 | 维持 |
| 3 | `feature/2026-11-25_产品Skill随包可读取` | `11-25-04/01_PRD.md:99`、`03_TECH.md:11` | `server.py:114-115`、`skills/astrophoto-management/SKILL.md` | M10 8 passed（含 Skill 可发现与非法 Skill 启动失败） | 真实客户端资源浏览未验收 | 维持 |
| 4 | `feature/2026-11-25_本机直连不要求业务令牌` | `11-25-04/01_PRD.md:45-47,61`、`03_TECH.md:5` | `security.py` 回环策略、`dispatch.py:114-119` | M4 37 passed（`Authorization` 直连被拒等） | 真实客户端完整业务链未验收 | 维持 |
| 5 | `feature/2026-12-01_设备字段错误与MCP写入` | `12-01-01/PRD.md:11` + `DEV.md:30`「用户确认完整实施」 | `devices/schemas.py`、`api/errors.py`、`devices/service.py:32-44` | M3 19 passed | 中英文案、批量部分失败未验收 | 维持（更正用例归属） |
| 6 | `feature/2026-12-05_MCP与界面同等业务能力` | `11-25-04/01_PRD.md` R3「同等业务能力」 | `tools/`、`operations/`、`server.py` 分层 | M9 384 passed、P2 8 类/73 工具 | 真实客户端全业务联调 → 客户端验收 Feature | 维持 |
| 7 | `feature/2026-12-05_MCP任务来源索引行为不变` | `12-05-03/DEV.md:35,44`（路径/表结构/错误码不变） | `runtime/task_origins.py:12-13,20-28,31-41,49-74` | M12 6 passed + M9 384 | 真实数据根搬迁复查未跑 | 维持（更正表结构与行号） |
| 8 | `feature/2026-12-05_MCP删除确认与回执查询` | `12-05-02` 系列 PRD 与 `docs/architecture.md:59` | `protocol/confirmations.py:11,14-19,22-36`、`api/status.py:85-91` | M9 384；`test_equipment_names.py:218,256,261` 三码断言 | 600 秒真实过期、真实客户端交互未验收 | 维持（更正行号） |
| 9 | `feature/2026-12-06_MCP服务随扩展启停与端口冲突` | `12-05-02/PRD.md:40`「固定端口 8765」+ DEV 用户决定 | `host/mcp_runtime.py:18-19,98-111`、`host/extension.py:77-78,91,116`、`bootstrap.py:28-29` | M6 6 passed | 面板/真实宿主关停 → `2026-12-06_MCP状态点与连接详情` | 维持（S1/S2 不拆） |
| 10 | `feature/2026-12-06_MCP连接角色隔离与未知Agent` | `12-05-02/PRD.md:32`（`connect(role)` 与未知 Agent 同一需求句） | `runtime/connections.py`、`server.py:82-94` | M13 62 passed | 各客户端真实连接 → 客户端验收 Feature | 维持（`connect` 行号更正） |
| 11 | `refactor/2026-11-25_MCP连接状态结构化输出与无凭据` | `11-25-06/AUDIT.md:202,210`（F-chat1-013/014） | `tools/status.py`、`api/*` 无 token 参数 | M14 65 passed / 319 deselected | Desktop 端口锁未验收 | 维持 |
| 12 | `refactor/2026-11-25_接口清单生成与工具示例校验` | `11-25-05/PRD.md:61`「用户确认接口文档完整需求并要求实施」（FR-chat1-002） | `scripts/api_inventory.py`、`scripts/render_api_reference.py`、`test_api_inventory.py` | M2 11 passed（清单 7 + 导航 4） | 真实 Desktop 客户端调用未验收 | 维持（补生成页按需输出） |
| 13 | `refactor/2026-12-01_HTTP分层与事务门禁` | `12-01-01/PRD.md:11-12` + `DEV.md:30` | `test_library_architecture.py:39,61,70,85` | M1 11 passed | 静态门禁，界面不适用 | 维持（文档入口更正） |
| 14 | `refactor/2026-12-01_HTTP清单与参考页由声明生成` | 同上（R1 声明同时用于注册与文档） | `scripts/api_inventory.py:117`、`render_api_reference.py`、`test_api_inventory.py:15,20,114,138` | M1 11 passed | 真实宿主加载处理包后的组合未运行 | 维持（用例改名与输出目录更正） |
| 15 | `refactor/2026-12-01_业务包自持HTTP路由声明` | 同上（R1/R2、DEV 决策 2） | `api/contract.py:89`、`api/routes.py:35,54,60-61` | M1 11 passed | 同上 | 维持 |
| 16 | `refactor/2026-12-01_项目与分类重叠路由顺序` | 同上（DEV 决策 5） | `api/routes.py:60-61` | M3 19 passed（含 `test_project_paths_resolve_to_the_project_tree:236`） | 反转顺序的反向用例缺失（未覆盖项） | 维持 |
| 17 | `refactor/2026-12-04_业务能力不反向依赖宿主与HTTP` | `12-04-01/PRD.md` R1「业务接口随能力，公共治理集中」+ DEV | `test_library_architecture.py:39,61,70,85` | M1 11 passed | 静态门禁 | 维持 |
| 18 | `refactor/2026-12-04_业务路由随能力且清单与注册一致` | 同上 R1 + Pydantic 边界决定 | `api/routes.py:35,77`、`api/contract.py:89`、`inventory.json` | M1 11 passed | 运行中宿主注册表未比对 | 维持（快照口径更正） |
| 19 | `refactor/2026-12-04_公共HTTP分派统一授权与错误响应` | 同上 R1/R3 + 技术栈决定 | `api/dispatch.py:107-125` | M5 12 passed、M4 6 passed | 真实宿主代理前缀、WebSocket 帧限制未断言 | 维持 |
| 20 | `refactor/2026-12-05_MCP工具契约平移比对` | `11-25-05/PRD.md` FR-chat1-002 + 用户决定保留回归检查 | `test_api_inventory.py:85-112`（冻结 `:97`） | M1 7 passed | 反向验证（改描述即失败）未运行 | 维持（行号更正） |
| 21 | `refactor/2026-12-06_业务装配与应用组合根` | `12-05-05/PRD.md:13` + `DEV.md:18,105`「唯一组合根」 | `astrophoto/app.py`、`storage/runtime.py`、`host/bootstrap.py` | P1 探针 + M7 17 passed | 界面不适用 | 维持 |

## 4. 场景粒度判断

- 21 份日志中 19 份只有一个 `###` 场景，无需拆分。
- #9 与 #10 各有两个 `###`，且第二个场景有独立前置、操作与可观察结果。判断为**不拆分**，理由分别写进了日志：
  - #9 S2「运行身份与私有路由」是 R3「MCP 固定操作启动它的实例」的机制断言，与 S1 共用同一组 6 项用例、同一实现文件（`mcp_runtime.py`/`bootstrap.py`），事件与观察是同一操作上下文的两面；面板与真实宿主部分已由活动 Feature 承接。
  - #10 S2「未知 Agent 不误归属」与 S1 出自 `2026-12-05-02-mcp-lifecycle/PRD.md:32` 的同一需求句，共用 `ConnectionRegistry` 与同一组 62 项用例。
- 这与 equipment lane 的判定口径一致（同一需求的正例/异常子断言、共用操作上下文不机械拆分），并避免为同一组用例制造两个只有断言差异的 Feature。

## 5. 实际修改（路径级）

全部为**修改**，无新增、移动或删除：

1. `.agents/features/archive/completed/feature/2026-11-22_MCP设备与组合工具复用公开接口/log.md`
2. `.agents/features/archive/completed/feature/2026-11-25_MCP工具按类别披露/log.md`
3. `.agents/features/archive/completed/feature/2026-11-25_产品Skill随包可读取/log.md`
4. `.agents/features/archive/completed/feature/2026-11-25_本机直连不要求业务令牌/log.md`
5. `.agents/features/archive/completed/feature/2026-12-01_设备字段错误与MCP写入/log.md`
6. `.agents/features/archive/completed/feature/2026-12-05_MCP与界面同等业务能力/log.md`
7. `.agents/features/archive/completed/feature/2026-12-05_MCP任务来源索引行为不变/log.md`
8. `.agents/features/archive/completed/feature/2026-12-05_MCP删除确认与回执查询/log.md`
9. `.agents/features/archive/completed/feature/2026-12-06_MCP服务随扩展启停与端口冲突/log.md`
10. `.agents/features/archive/completed/feature/2026-12-06_MCP连接角色隔离与未知Agent/log.md`
11. `.agents/features/archive/completed/refactor/2026-11-25_MCP连接状态结构化输出与无凭据/log.md`
12. `.agents/features/archive/completed/refactor/2026-11-25_接口清单生成与工具示例校验/log.md`
13. `.agents/features/archive/completed/refactor/2026-12-01_HTTP分层与事务门禁/log.md`
14. `.agents/features/archive/completed/refactor/2026-12-01_HTTP清单与参考页由声明生成/log.md`
15. `.agents/features/archive/completed/refactor/2026-12-01_业务包自持HTTP路由声明/log.md`
16. `.agents/features/archive/completed/refactor/2026-12-01_项目与分类重叠路由顺序/log.md`
17. `.agents/features/archive/completed/refactor/2026-12-04_业务能力不反向依赖宿主与HTTP/log.md`
18. `.agents/features/archive/completed/refactor/2026-12-04_业务路由随能力且清单与注册一致/log.md`
19. `.agents/features/archive/completed/refactor/2026-12-04_公共HTTP分派统一授权与错误响应/log.md`
20. `.agents/features/archive/completed/refactor/2026-12-05_MCP工具契约平移比对/log.md`
21. `.agents/features/archive/completed/refactor/2026-12-06_业务装配与应用组合根/log.md`
22. `.agents/features/archive/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-http-mcp.md`（本报告，新增）

改动内容分三类，均在日志内原位追加，不改写原有历史段落：

1. **每份日志的 `当前验证` 追加 2026-12-07 复核行**：命令、退出码、passed 计数、当前实现行号与未覆盖项。
2. **事实更正**（写成新行，原文保留；同时进 `关键变化`）：
   - #1：错误字段透传的直接用例是 `mcp/tests/domains/equipment/test_equipment.py::test_validation_reasons_filter_untrusted_fields`，原记在 `test_equipment_names.py`。
   - #5：`:129-133` 的重复名断言属 `test_named_train_members_use_the_same_role_and_name_checks_as_ids`；「删除仍需令牌」改为「删除仍须先取影响令牌」。
   - #7：表结构为 `tasks (task TEXT PRIMARY KEY, identity TEXT NOT NULL, operation TEXT NOT NULL)`，路径/表结构行号为 `:12-13`（原 `:13,14` 且缺列类型）。
   - #8：`confirmations.py` 当前行号 `preview :14-19`、`confirm :22-36`（原 `:13,17-25,28-44`，后半段已越过文件末尾）；目标绑定出处补 `api/status.py:85-91`。
   - #9/#10：S1/S2 不拆分的理由与用例位置。
   - #14/#18：渲染新鲜度用例已改名 `test_rendered_reference_is_stable_and_stays_out_of_docs`；生成页改为按需输出、不检入 `docs/`。
   - #18：`docs/api/inventory.json` 改为「仓库快照，由清单门禁证明与进程内注册一致」（原「2026-12-06 00:10 的快照」）。
   - #20：冻结字段行号 `:97`（原 `:99`）。
3. **文档入口更新**（`docs/` 已在第六阶段重组，原引用指向不存在的页面）：`docs/architecture/ownership.md` → `docs/architecture.md` 的模块表、`状态与数据所有权`、`素材与设备的调用边界`；`docs/domains/assets.md`、`docs/integrations/mcp.md` → `docs/api/http/contracts.md:192`、`docs/modules/mcp.md:13,23`。

## 6. 测试结果

见 §2。汇总：根侧 M1–M8、M17 全部 0 failed、0 skipped，合计覆盖 96 条（M17 去重）；MCP 侧 M9–M16 全部 0 failed、0 skipped，覆盖 384 条（M10–M16 为其中的定向子集）。本轮未新增或修改任何测试文件。

结构检查：C1 报活动 273 / 归档 156 份日志，缺章节 0、零场景 0、失效本地链接 0；C2 报 610 个 md、1451 条相对链接、失效 0、无效锚点 0、维护面待复查 0。

## 7. 对第六阶段结论的更正与补充

- `report-06.md` §5 记「未逐份复核 133 份 completed 的测试实跑；只覆盖 V2 的 3 份与 V3 的 49 份」。本 lane 补齐 21 份（HTTP/MCP 域），本轮开工时 `archive/completed` 实有 128 份（其他 lane 已移出 3 份活动、2 份拆分），因此 133 是第六阶段收工快照，不再是当前分母。
- `report-06-references.md` §5.2 的 8 处维护面旧路径与本 lane 无交集（清单内 21 份日志不含那 8 处）。
- 本 lane 未发现与第六阶段结论冲突的判定；上文 §5 的更正均是第六阶段之后代码/文档演进造成的漂移（用例改名、生成页退出 `docs/`、行号位移），不是第六阶段的错误结论。

## 8. 未覆盖与阻碍

1. **真实宿主与真实客户端**：未启动 8188 宿主、未用 Codex/Pi/DeepSeek Harness/WorkBuddy 连接 8765、未跑 Manager 装/卸。相关验收由活动 Feature `2026-12-06_MCP客户端连接与安装验收` 与 `2026-12-06_MCP状态点与连接详情` 承接，本 lane 未把它们写成通过。
2. **真实界面**：MCP 状态点、悬停详情、故障指引的宿主预览未执行；HTTP 侧 21 份场景的可观察预期都在接口/进程内注册层，界面验收对本 lane 不适用（与 equipment lane 同口径）。
3. **替身与进程内注册**：MCP 用例多为替身或进程内注册；`docs/api/inventory.json` 只证明与进程内注册一致，不等于运行中宿主的路由表。
4. **未做的反向验证**：#16 的注册顺序反转、#20 的「改描述即失败」仍未执行，日志保持原「未覆盖」表述。
5. **行号会继续漂移**：本报告与日志中的 `:行` 均为 2026-12-07 工作树值，后续编辑会使它们再次偏移；以文件与用例名为准。

## 9. 执行披露

- 目标模型 `opencode-go/deepseek-v4.1-flash`、推理等级 `high`；本节按派发配置披露，子 Agent 无法自证运行标识。
- 本 lane 为上一轮 C5 在 `429 rate_limit_error` 下无产出后的重试；上一轮未写入任何文件（本轮复核时 21 份日志的 `2026-12-07` 行均为本轮新增）。
- 并行：同一工作树上有其他 lane 在写 `docs/`、Feature 迁移与报告；本 lane 只编辑清单内 21 份日志与本报告，未遇到目标被他人改写或无法判断归属的情况。
- 失败与重试：本轮无 429、无命令失败；所有 pytest 首次运行即通过，未出现需要重跑的断言失败。
- 一个编辑调用（#8 的多行替换）首次未匹配（CRLF 文件的多行 oldText），改为一处一行后成功；未留下半成品改动。
- `git diff --cached --name-only` 为 0；未暂存、未提交、未推送。
