# 项目与分类重叠路由顺序

## 当前状态

- 状态：已完成（`completed` / `refactor`，2026-12-06 单场景建档归档）。
- 目标：项目与子帧组专用的字面路径必须先于分类的通用 `/{resource}` 段注册，避免请求被通用段吞掉。
- 当前进度：顺序固定在聚合点注释处，HTTP 层用例本轮通过。
- 剩余工作与待决定：无。范围外：声明归属见 `2026-12-01_业务包自持HTTP路由声明`。

## 当前需求

- R1（已确认，历史 DEV 决策 5）：路由声明按顺序注册，项目与子帧组专用路径先于重叠的通用分类路径。
- R2（已确认，历史 PRD R1）：请求按声明的路径与状态回执，同一路径段在不同资源族间不得互相截获。

## 方案与决策

- 顺序在聚合点显式固定并保留原注释（`astrophoto/api/routes.py:58-62`）：先 `project_routes()`，再 `catalog_routes()`。
- 分类路由用通用 `/{resource}` 形态覆盖素材、主帧、子帧组等，项目路由用字面段区分；两者路径形状重叠时只有注册顺序能决定命中目标。
- 顺序是声明层的责任，业务层不再做二次路径判定，避免两套匹配规则。

## 验收场景

### S1：项目专用字面路径命中项目树（关联 R1、R2）

- 前置条件：aiohttp 测试服务器、临时 SQLite 与工作区，分类与项目路由同时注册。
- 操作与输入：对项目专用路径发起读取与改名请求，再按分类通用路径读取同名资源。
- 预期结果：项目请求返回项目树内容而非分类条目；改名只影响项目节点，素材与文件不变。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_library_http_contracts.py tests/integration/test_equipment_api.py` → **19 passed**，其中 `test_project_paths_resolve_to_the_project_tree` 覆盖项目路径解析与节点改名。未覆盖项：注册顺序被人为反转时的失败形态没有反向用例。
- 2026-12-07 复核：同一命令重跑 → 19 passed，exit 0；`test_project_paths_resolve_to_the_project_tree` 仍在 `tests/integration/test_library_http_contracts.py:236`，项目路由先于分类注册仍在 `astrophoto/api/routes.py:60-61`。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/refactor/2026-12-01_项目与分类重叠路由顺序/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜顺序与用例都在源码内，无单属附件。

## 关键变化

- 2026-12-01（历史）：分层重构时确立「专用字面路径先注册」并写入聚合点注释。
- 2026-12-06（本轮）：从聚合归档日志 `2026-12-01_素材设备HTTP分层` 的决策 5 与 S2 拆出单一场景，复跑 HTTP 契约用例 19 条通过，按已完成归档。
- 2026-12-07：第七阶段复核保留 completed，重跑 19 passed；顺序与用例位置未变，仍未补注册顺序反转的反向用例。
