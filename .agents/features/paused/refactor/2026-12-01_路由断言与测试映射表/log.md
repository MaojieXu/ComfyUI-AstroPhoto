# 路由断言与测试映射表

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动，未验证（`active` / `refactor`，2026-12-06 建档）。
- 目标：每条已上线业务路由都能定位到一个「业务断言 + 具名 pytest 节点」，而不是只证明「到过成功状态」。
- 当前进度：历史对照表 61 行中 60 行的路由仍存在、1 行退役；53 行节点名未变可直接复跑，7 行因两个节点改名需改写。逐句断言等价性只做了定向核对。
- 剩余工作与待决定：是否按现行 86 条重建对照表（本阶段已产出逐行状态可作底稿）；至少 6 行断言文本需重写。需用户或主 Agent 决定是否重建。

## 当前需求

- R1（已确认，历史 PRD R4）：从一个公开路由可导航到实现与行为测试，逐项核对真实 HTTP 请求与断言。
- R2（已确认，历史 DEV 决策 8）：观察器只证明「到过声明的成功状态」，业务断言仍需逐路由文字描述。
- R3（候选，待决定）：对照表是否需要以 86 行形态长期维护，或改为按需在路由变更时补写。

## 方案与决策

- 历史载体是「方法 + 路径 → pytest 节点 → 业务断言 → 实机观测」四列三元组，作为证据附件迁入本目录 `evidence/http-behavior.md`（75 行，61 行数据）。
- 现行替代品各自不完整：`docs/api/http/contracts.md` 只有逐路由操作语义，`docs/development/testing.md` 只有文件级入口，观察器只记录成功状态，三者都不写「某个节点的哪条断言覆盖这条业务」。
- 逐行核对结论：60 行路由仍注册、1 行（`POST /assets/{id}/relocate`）已退役；两处 pytest 节点改名（`tests/integration/test_library_http_contracts.py` 与 `tests/integration/test_photography_library.py` 各一处）。
- 已知断言漂移：温度「不参与比较」与现行 ±1°C 规则相反；两行 `DELETE` 断言未写「须先取影响令牌」。

## 验收场景

### S1：按表逐行复跑并核对断言（关联 R1、R2）

- 前置条件：仓库根与独立 uv 环境；`evidence/http-behavior.md` 的 61 行数据。
- 操作与输入：按表中节点名逐条复跑对应 pytest 节点，再逐句比对断言文字与当前实现。
- 预期结果：每行都能定位到一个通过用例，且该用例的断言仍描述当前业务行为。
- 当前验证：本阶段调查按表复跑，60 行对应节点全部通过（53 行同名直跑，7 行先按改名后的节点跑）；本轮另跑 `uv run pytest -q tests/integration/test_library_http_contracts.py tests/integration/test_equipment_api.py` → **19 passed**、`uv run pytest -q tests/packaging/test_api_inventory.py tests/packaging/test_library_architecture.py` → **11 passed**，均为表中节点所在的文件。
- 未覆盖项：46 行只核对了「路由存在 + 节点存在 + 用例通过」，未逐句验证断言文字；8 条现行路由无任何 HTTP 层用例（见 `2026-12-01_HTTP成功路径覆盖门禁`）。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/refactor/2026-12-01_路由断言与测试映射表/log.md`｜本场景建档。
- 2026-12-06｜新增（迁入）｜`.agents/features/paused/refactor/2026-12-01_路由断言与测试映射表/evidence/http-behavior.md`｜61 行旧对照表，普通 `mv` 自 `archive/2026-12-01-01-library-equipment-http/assets/http-behavior.md`，原目录保留、其 `assets/` 现为空。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-01（历史）：对照表随分层重构建立，61 行对应 61 条路由。
- 2026-12-04（历史）：架构重构移除 `POST /assets/{id}/relocate`，表中该行失效且无决定记录。
- 2026-12-06（本轮）：拆出单一场景建档，附件迁入 evidence；确认 60/61 路由仍在、断言至少 6 行漂移，状态定为未验证而非完成。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
