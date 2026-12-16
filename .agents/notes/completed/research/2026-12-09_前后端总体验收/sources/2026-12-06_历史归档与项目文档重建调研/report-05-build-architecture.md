# report-05-build-architecture

## 0. 元信息与分配区间

| 项 | 值 |
| --- | --- |
| lane | B18（调查 + 建档一体），对应 `guide_prompt-phase-05.md` 的「架构重设计与 HTTP」一行 |
| 配置 | 按 lane brief 为 `opencode-go/deepseek-v4.1-flash`、`PI_REASONING_LEVEL=high`；执行方无法自证实际模型，如需以宿主运行日志为准 |
| 时间 | 2026-12-06 夜至 2026-12-07 凌晨 |
| 基线 | 仓库 `ComfyUI_AstroPhoto`，HEAD `d9807ba`，工作树未提交（含其他 lane 的并行改动） |
| 源 1 | `.agents/features/archive/2026-12-04-01-architecture-redesign/`，13 篇 / 2,350 行，**全文通读 100%**（含此前只读 23% 的 `docs/migration-00-coordination.md` 1,302 行，本轮从头读完 §1–§7.7） |
| 源 2 | `.agents/features/archive/completed/refactor/2026-12-04_架构重设计与后端分层/log.md`，196 行，全文通读 |
| 参照 | `report-04-closeout-arch-http.md`、`report-04-closeout-storage.md`、`phase-05-lane-brief.md`、`guide_prompt-phase-05.md` |
| 写入范围 | 18 个新 Feature 目录、1 个附件搬迁、本报告；未改 `docs/`、`AGENTS.md`、业务代码、测试、`locales/`、`frontend/`、`mcp/`；未删除任何旧目录或 completed 日志 |
| 附件基线 | 源 1 无二进制附件（`report-04-closeout-arch-http.md` §1.3 的结论本轮复核成立）；可迁移的唯一「脚本/证据」是 Markdown 形式的首轮验收脚本 |

## 1. 逐场景落地表

一场景一 Feature。`SC-B18-xx` 为本 lane 编号；「并入已有」列为空表示新建。

| SC id | 场景名 | 目标路径（完整目录名） | 状态 | 六章节 | 附件搬入 | 并入已有 |
| --- | --- | --- | --- | --- | --- | --- |
| SC-B18-01 | 业务路由随能力且清单与注册一致 | `archive/completed/refactor/2026-12-04_业务路由随能力且清单与注册一致` | completed | 齐全（41 行） | 无 | 无 |
| SC-B18-02 | 业务能力不反向依赖宿主与 HTTP | `archive/completed/refactor/2026-12-04_业务能力不反向依赖宿主与HTTP` | completed | 齐全（41 行） | 无 | 无 |
| SC-B18-03 | 公共 HTTP 分派统一授权与错误响应 | `archive/completed/refactor/2026-12-04_公共HTTP分派统一授权与错误响应` | completed | 齐全（41 行） | 无 | 无 |
| SC-B18-04 | 日志按关联编号可查且故障有计数 | `archive/completed/refactor/2026-12-04_日志按关联编号可查且故障有计数` | completed | 齐全（43 行） | 无 | 无 |
| SC-B18-05 | 已有库缺配置或数据库报缺项并保留现场 | `archive/completed/refactor/2026-12-04_已有库缺配置或数据库时报缺项并保留现场` | completed | 齐全（41 行） | 无 | 无 |
| SC-B18-06 | 同宿主并发开库共享一次初始化 | `archive/completed/refactor/2026-12-04_同宿主并发开库共享一次初始化` | completed | 齐全（41 行） | 无 | 无 |
| SC-B18-07 | 公用节点统一归入公用节点组 | `archive/completed/refactor/2026-12-04_公用节点统一归入公用节点组` | completed | 齐全（41 行） | 无 | 无 |
| SC-B18-08 | 日志多进程同根轮转与总量保留 | `2026-12-04_日志多进程同根轮转与总量保留` | active-未验证 | 齐全（41 行） | 无 | 无 |
| SC-B18-09 | MCP 未开库时报告状态并引导开面板 | `2026-12-04_MCP未开库时报告状态并引导开面板` | active-未验证 | 齐全（43 行） | 无 | 无 |
| SC-B18-10 | 首轮端到端验收前端轮 | `2026-12-04_首轮端到端验收前端轮` | active-未验证 | 齐全（43 行） | `evidence/first-acceptance-story.md` | 无 |
| SC-B18-11 | 首轮端到端验收 MCP 协助轮 | `2026-12-04_首轮端到端验收MCP协助轮` | active-未验证 | 齐全（43 行） | 引用 SC-B18-10 的同一脚本 | 无 |
| SC-B18-12 | 正式结果经结果入库成为独立素材 | `2026-12-04_正式结果经结果入库成为独立素材` | active-未验证 | 齐全（43 行） | 无 | 无 |
| SC-B18-13 | OpenAPI 契约生成与 mypy 静态检查 | `2026-12-04_OpenAPI契约生成与mypy静态检查` | active-未实现 | 齐全（50 行） | 无 | 无 |
| SC-B18-14 | 目标数据根合并为单一 config | `2026-12-04_目标数据根合并为单一config` | active-待决定候选 | 齐全（42 行） | 无 | 无 |
| SC-B18-15 | 背景提取节点单图预览 | `2026-12-04_背景提取节点单图预览` | active-需用户界面验收 | 齐全（41 行） | 无 | 无 |
| SC-B18-16 | 公用节点预览失效与切换一致（R7-1/R7-2） | `2026-12-04_公用节点预览失效与切换一致` | active-未验证 | 齐全（40 行） | 无 | 无 |
| SC-B18-17 | 公用节点预览资源释放与不可用提示（R7-3/4/5） | `2026-12-04_公用节点预览资源释放与不可用提示` | active-未验证 | 齐全（41 行） | 无 | 无 |
| SC-B18-18 | 公用节点文件预览真实宿主验收 | `2026-12-04_公用节点文件预览真实宿主验收` | active-需用户界面验收 | 齐全（43 行） | 无 | 无 |
| SC-B18-19 | 子图内启动复制命中正确节点（审查相邻 P2） | — | active-未验证 | — | 无 | **并入已有**：`2026-11-28_启动复制按钮只执行当前节点` |

计数：新建活动 11、新建 completed 7、并入已有 1、未落地 7（§3）。SC-B18-16 合并审查 R7-1/R7-2，SC-B18-17 合并 R7-3/R7-4/R7-5，理由为同一组件、同一测试文件、同一未覆盖原因，已在各自 log 的「关键变化」注明合并依据。

## 2. 附件搬迁明细

| 旧路径 | 新路径 | 大小 | 所属场景 |
| --- | --- | --- | --- |
| `.agents/features/archive/2026-12-04-01-architecture-redesign/docs/first-acceptance-story.md` | `.agents/features/archive/paused/research/2026-12-04_首轮端到端验收前端轮/evidence/first-acceptance-story.md` | 8,806 B / 113 行 | SC-B18-10，SC-B18-11 引用同一份 |

- 用普通 `mv`（同文件系统重命名），未用 `git mv`。
- 搬迁后源目录剩 12 个文件 / 2,237 行（原 13 / 2,350）；旧目录本身未删除、未改名。
- 该文件在 `docs/` 下无入链，只有调研报告引用；completed 日志中的 `docs/first-acceptance-story.md` 引用是历史标识，已成为历史文本。
- 其余内容均为 Markdown 设计/计划/验证记录，非可搬迁附件；`.artifact/architecture-redesign-mermaid/` 与 `.artifact/migration/` 在仓库中已不存在（历史截图与产物丢失，未声称迁移）。

## 3. 未能落地的场景（原因）

| 内容 | 未建目录的原因 | 处置建议 |
| --- | --- | --- |
| 一级模块职责文档一致性（五个模块 + 公共日志连线） | 现行 `docs/architecture/overview.md` 已改为「组成」六行表，`diagram.md` 不再画日志连线；术语已漂移，是否补图属文档重建范围，不是可独立验收的行为场景 | 由主 Agent 在 report-05 台账按 `docs` 重建结果裁定，或并入文档体系 lane |
| C1–C7 契约切面、8210–8217 端口分配、五个合入批次、子 Agent 交付格式 | 过程规程，没有「前置条件 + 操作 + 可观察预期」的用户或系统行为 | 已在 `docs/development/setup-and-testing.md` 与 `docs/architecture/ownership.md` 由第三阶段承接；本报告保留出处 |
| MCP `clients/` 目标树与独立 stdio 进程 | 已被 2026-12-05-02（内置 HTTP 服务）与 2026-12-05-03（`api/ + operations/ + protocol/`）取代，无待验收行为 | 台账记录为「已被取代」 |
| 66 个公开节点逐项迁移与科学约束（binning 清 WCS、split_cfa 奇数尺寸丢行列等） | 由既有 Siril 节点 Feature 群（`2026-11-28_*`、`2026-11-29_*`）逐节点承接 | 无需重复建档；`docs/domains/node-list.md` 与 `docs/domains/siril.md` 已保留约束 |
| 存储设计五个写作样板与 arc42 写作教程 | 方法论内容，无验收预期 | 保留在源文件历史中；主 Agent 删除旧目录前可将其要点并入文档重建 |
| `docs/architecture.md` 的四层设计模板（入口/用例/规则/持久化） | 文档内容，不是行为场景；`docs/architecture/ownership.md` 只述责任 | 同上 |
| 单一 `config/config.json`（另一面） | 已建档为 SC-B18-14（待决定），不重复计入未落地 | — |

## 4. 实际运行的命令

| 命令 | 结果 | 覆盖断言 |
| --- | --- | --- |
| `uv run pytest -q tests/packaging/test_api_inventory.py tests/packaging/test_library_architecture.py` | **11 passed** | 清单与注册一致、Schema 引用、渲染页同步；四条架构门禁 |
| `uv run pytest -q tests/integration/test_http_dispatch.py tests/nodes/test_registration.py` | **12 passed** | 调用方策略先于字段校验、分块 JSON 限额、错误分类、未开库时状态可用；五个通用节点分类与端口 |
| `uv run pytest -q tests/backend/test_runlog.py tests/integration/test_diagnostics.py` | **11 passed** | 保留与清理、数据根搬迁后重绑、无请求上下文写入、字段白名单、导出脱敏 |
| `uv run pytest -q tests/backend/test_runlog.py tests/integration/test_diagnostics.py tests/backend/test_node_result_intake.py` | **16 passed** | 追加结果入库四项（幂等、取消、发布对账、中断清理） |
| `uv run pytest -q tests/integration/test_storage_init.py tests/backend/test_storage_init.py` | **89 passed** | 开库缺项、并发共享、锁与恢复、关停顺序 |
| `uv run pytest -q tests/integration/test_storage_init.py::test_http_open_preserves_missing_or_invalid_settings_then_retries tests/integration/test_storage_init.py::test_open_reports_missing_database_or_default_workspace tests/integration/test_storage_init.py::test_http_open_waits_for_browser_and_shares_an_attempt` | **6 passed** | 缺设置/缺数据库报缺项并重试；并发共享一次尝试 |
| `uv run pytest -q tests/nodes/test_registration.py` | **6 passed** | 通用节点分类、端口类型、`main.js` 存在 |
| `uv run pytest -q tests/integration/test_mcp_runtime.py` | **6 passed** | 宿主注册且 `library_status == "not_open"`、实例头拒绝 |
| `uv run pytest -c mcp/pyproject.toml mcp/tests -q` | **384 passed** | 工具 Schema、状态提示 `next_action`、目标与协议 |
| `uv run pytest -q tests/integration/test_siril_api.py` | **3 passed, 1 skipped** | 正式结果下游共享；全尺寸入库+导出被跳过（需 `ASTROPHOTO_SIRIL_TEST_CLI`） |
| `uv run pytest -q tests/packaging/test_contents.py` | **3 passed, 6 failed** | 失败原因见 §5，与本 lane 场景无关 |

未运行：`pnpm -C frontend test` / `typecheck` / `lint`（lane 限定）、真实宿主、真实 Siril、MCP 客户端（lane 限定）。

## 5. 未覆盖与风险

1. **`tests/packaging/test_contents.py` 6 项失败**：报错均为 `Unexpected Registry content: scen_tmp.py`。仓库根有未跟踪文件 `scen_tmp.py`（505 B，mtime 2026-12-06 23:45），非本 lane 产物，与架构源码无关。未删除（跨 lane 文件），请主 Agent 在收口时移走后再跑发行门禁，否则会把「发行边界」误判为回归。
2. **前端与真实宿主完全未覆盖**：SC-B18-15～18 全部依赖 `pnpm -C frontend test`（Chromium）或真实宿主；本 lane 只做静态核对，`frontend/tests/components/CommonNodePreview.test.ts`、`ScientificNodes.test.ts`、`RunFileNode.test.ts` 的现有用例未执行。
3. **真实全尺寸链路未覆盖**：`test_autostretch_v3_shares_full_size_result_with_collection_and_export` 因未设置 `ASTROPHOTO_SIRIL_TEST_CLI` 跳过（lane 禁止启动真实 Siril），SC-B18-12 因此不能判 completed。
4. **清单快照时点**：本轮路由集合取自 `docs/api/inventory.json`（mtime 2026-12-06 00:10），抽样与源码一致（`equipment/{id}/presets`、`library/named/append`、`library/batch-delete`、`diagnostics/export` 均在位），但不是运行中重新生成的清单。
5. **60 条映射表的归属**：证据附件已由另一 lane 迁入 `2026-12-01_路由断言与测试映射表/evidence/`，那个 Feature 拥有该场景与日志；本报告只做逐行核对并给出结论，未改他人日志。建议主 Agent 把 §6 的三类结论（改名、断言漂移、未覆盖）并入该 Feature，避免两处结论分叉。
6. **搬迁影响**：`first-acceptance-story.md` 已离开源目录，completed 日志中 `docs/first-acceptance-story.md` 的引用从此是历史标识；`docs/` 无入链，导航门禁不受影响（未验证 `tests/packaging/test_document_navigation.py`，由主 Agent 收口执行）。
7. **未验证的用户决定边界**：`docs/product/场景/AstroPhoto 数据目录 生命周期.md` 仍写 `config/config.json`，与实现不一致；SC-B18-14 按「候选待决定」处理，没有替用户选择方向。

## 6. 60 条 HTTP 路由—断言—pytest 映射核对表

对照表原件：`.agents/features/archive/paused/refactor/2026-12-01_路由断言与测试映射表/evidence/http-behavior.md`（61 行数据，含已退役 1 行）。核对基准：`docs/api/inventory.json` 的 149 条现行路由与各测试文件的 `def test_` 实际存在性。

| # | 方法与路径 | 路由 | 声明状态码 vs 现行 | pytest 节点与断言现状 |
| --- | --- | --- | --- | --- |
| 1 | `POST /assets/import` | 现行 | 一致 | 在位 |
| 2 | `POST /assets/import/preview` | 现行 | 一致 | 在位 |
| 3 | `GET /assets/imports/{id}` | 现行 | 一致 | 改名→`test_retry_queued_import_copies_file_and_preserves_original` |
| 4 | `POST /assets/imports/{id}/cancel` | 现行 | 一致 | 在位 |
| 5 | `POST /assets/imports/{id}/retry` | 现行 | 一致 | 改名→`test_retry_queued_import_copies_file_and_preserves_original` |
| 6 | `POST /assets/{id}/relocate` | 已退役 | — | 路由已退役，用例随之下线 |
| 7 | `GET /assets/{id}/path` | 现行 | 一致 | 改名→`test_retry_queued_import_copies_file_and_preserves_original` |
| 8 | `POST /library/direct-imports/preview` | 现行 | 一致 | 在位 |
| 9 | `POST /library/direct-imports` | 现行 | 一致 | 在位 |
| 10 | `GET /library/direct-imports/{id}` | 现行 | 一致 | 在位 |
| 11 | `DELETE /library/direct-imports/{id}` | 现行 | 一致 | 在位 |
| 12 | `PUT /library/direct-imports/{id}/files/{entry_id}` | 现行 | 一致 | 在位 |
| 13 | `POST /library/catalog-import` | 现行 | 一致 | 在位 |
| 14 | `GET /library/catalog-import/{id}` | 现行 | 一致 | 在位 |
| 15 | `POST /library/imports/{id}/retry-remaining` | 现行 | 一致 | 在位 |
| 16 | `GET /library/assets` | 现行 | 一致 | 改名→`test_copy_preview_snapshot_and_independent_identity` |
| 17 | `GET /library/assets/{id}` | 现行 | 一致 | 改名→`test_copy_preview_snapshot_and_independent_identity` |
| 18 | `GET /library/import-groups` | 现行 | 一致 | 在位 |
| 19 | `POST /library/assets` | 现行 | 一致 | 在位 |
| 20 | `PATCH /library/assets/{id}` | 现行 | 一致 | 改名→`test_copy_preview_snapshot_and_independent_identity` |
| 21 | `GET /library/assets/{id}/deletion-impact` | 现行 | 一致 | 在位 |
| 22 | `DELETE /library/assets/{id}` | 现行 | 一致 | 在位；断言未写影响令牌 |
| 23 | `GET /catalog/projects` | 现行 | 一致 | 在位 |
| 24 | `POST /catalog/projects` | 现行 | 一致 | 在位 |
| 25 | `GET /catalog/projects/{id}` | 现行 | 一致 | 在位 |
| 26 | `PATCH /catalog/projects/{id}` | 现行 | 一致 | 在位 |
| 27 | `DELETE /catalog/projects/{id}` | 现行 | 一致 | 在位 |
| 28 | `POST /catalog/projects/{id}/folders` | 现行 | 一致 | 在位 |
| 29 | `POST /catalog/source-folder` | 现行 | 一致 | 在位 |
| 30 | `POST /catalog/projects/{id}/nodes` | 现行 | 一致 | 在位 |
| 31 | `POST /catalog/projects/{id}/references` | 现行 | 一致 | 在位 |
| 32 | `GET /catalog/subframe_collection/{id}/files` | 现行 | 一致 | 在位 |
| 33 | `GET /catalog/subframe_collection/{id}/files/{file_id}` | 现行 | 一致 | 在位 |
| 34 | `GET /catalog/subframe_collection/{id}/files/{file_id}/deletion-impact` | 现行 | 一致 | 在位 |
| 35 | `POST /catalog/subframe_collection/{id}/files` | 现行 | 一致 | 在位 |
| 36 | `DELETE /catalog/subframe_collection/{id}/files/{file_id}` | 现行 | 一致 | 在位；断言未写影响令牌 |
| 37 | `PATCH /catalog/projects/{id}/nodes/{node_id}` | 现行 | 一致 | 在位 |
| 38 | `DELETE /catalog/projects/{id}/nodes/{node_id}` | 现行 | 一致 | 在位 |
| 39 | `POST /catalog/subframe_collection/{id}/bindings` | 现行 | 一致 | 在位 |
| 40 | `GET /catalog/subframe_collection/{id}/bindings` | 现行 | 一致 | 在位 |
| 41 | `DELETE /catalog/subframe_collection/{id}/bindings/{master_id}` | 现行 | 一致 | 在位 |
| 42 | `DELETE /catalog/subframe_collection/{id}` | 现行 | 一致 | 在位；断言未写影响令牌 |
| 43 | `GET /catalog/{resource}/{id}/deletion-impact` | 现行 | 一致 | 在位 |
| 44 | `GET /catalog/{resource}` | 现行 | 一致 | 在位 |
| 45 | `GET /catalog/{resource}/{id}` | 现行 | 一致 | 在位 |
| 46 | `PATCH /catalog/{resource}/{id}` | 现行 | 一致 | 在位 |
| 47 | `DELETE /catalog/{resource}/{id}` | 现行 | 一致 | 改名→`test_copy_preview_snapshot_and_independent_identity`；断言未写影响令牌 |
| 48 | `GET /equipment` | 现行 | 一致 | 在位 |
| 49 | `GET /equipment/{id}` | 现行 | 一致 | 在位 |
| 50 | `POST /equipment` | 现行 | 一致 | 在位 |
| 51 | `PATCH /equipment/{id}` | 现行 | 一致 | 在位 |
| 52 | `DELETE /equipment/{id}` | 现行 | 一致 | 在位；断言未写影响令牌 |
| 53 | `POST /equipment/{id}/archive` | 现行 | 一致 | 在位 |
| 54 | `POST /equipment/{id}/restore` | 现行 | 一致 | 在位 |
| 55 | `GET /optical-trains` | 现行 | 一致 | 在位 |
| 56 | `GET /optical-trains/{id}` | 现行 | 一致 | 在位 |
| 57 | `POST /optical-trains` | 现行 | 一致 | 在位 |
| 58 | `PATCH /optical-trains/{id}` | 现行 | 一致 | 在位 |
| 59 | `DELETE /optical-trains/{id}` | 现行 | 一致 | 在位；断言未写影响令牌 |
| 60 | `POST /optical-trains/{id}/archive` | 现行 | 一致 | 在位 |
| 61 | `POST /optical-trains/{id}/restore` | 现行 | 一致 | 在位 |

结论汇总：

- **路由**：60 条现行，1 条退役（`POST /assets/{id}/relocate`，业务改为存储位置重定位，另见 `2026-12-04_素材原件移动后重定位引用`）。
- **状态码**：60 条全部与现行 `RouteSpec` 声明一致，0 条漂移。
- **pytest 节点**：52 行节点在位可直接复跑；8 行因两处改名需改写——`test_retry_queued_import_and_relocate_its_reference` → `test_retry_queued_import_copies_file_and_preserves_original`（4 行，随 relocate 下线而缩窄），`test_copy_preview_snapshot_and_reference_independent_identity` → `test_copy_preview_snapshot_and_independent_identity`（4 行）。
- **业务断言漂移**：7 行需重写。1 行为语义相反——`POST /assets/import/preview` 写「温度不参与比较」，现行按 ±1°C 容差参与比较（`astrophoto/assets/catalog/rules.py:120`）；6 行删除类断言未写「须先取删除影响令牌」——`DELETE /library/assets/{id}`、`DELETE /catalog/{resource}/{id}`、`DELETE /catalog/subframe_collection/{id}/files/{file_id}`、`DELETE /catalog/subframe_collection/{id}`（`DeleteRequest.impact_revision`，`astrophoto/assets/library/managed_schemas.py:10-16`）、`DELETE /equipment/{id}`、`DELETE /optical-trains/{id}`（`DeleteConfirmation.token` 64 位十六进制，`astrophoto/equipment/schemas.py:75-77`）。
- **未覆盖**：现行 149 条路由中 89 条不在表内。按能力分组：storage 29、siril 15、equipment 12、library 11、canvas 7、workflow_preview 5、catalog 3、workflow 3、mcp 2、status 2。其中与素材设备 HTTP 同一分层直接相关、最该补的 26 条为 library 11、equipment 12、catalog 3（含新增的 `named/*`、`batch-*`、`resolve`、预设与 `by-name/*`、`calibration-*` 系列）；其余属存储生命周期、画布、Siril 与系统诊断，由各自能力用例承担。
