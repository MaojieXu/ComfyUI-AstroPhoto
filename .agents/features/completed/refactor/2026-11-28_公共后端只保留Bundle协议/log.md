# 公共后端只保留 Bundle 协议

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- **状态**：活动、待验收（2026-12-07 从 `archive/completed/refactor/2026-11-28_公共节点树与处理Bundle边界/` 拆出并移回）。缺失项：该约束的来源是历史 PRD R31/R32 的工程约束，原文件无 `@chat1` 标记，没有可定位的用户确认；原归档日志自述未运行 pytest。
- **目标与范围**：公共后端只保留 Bundle 协议接口，不引用具体 Bundle 实现类型。
- **实际结果**：`astrophoto/` 与 `nodes/` 中不出现 `SirilBundle`、`extension.siril`、`SoftwareService`、`PreviewService` 等具体实现名；`tests/packaging/test_contents.py:159-174` 用禁用名单扫描公共后端源码。
- **剩余工作**：用户确认该架构约束（或补一份当代决定）后可按本轮打包用例归档。
- **来源**：历史 Feature `2026-11-28-02-autostretch-node` 的 `TEST.md` R31 打包边界失败项。

## 当前需求

- R1（工程约束，来自 R31/R32，无 `@chat1` 标记）：公共后端只保留 Bundle 协议，不引用具体 Bundle 实现。

## 方案与决策

- 具体 Bundle 由扩展装配时注入，公共后端只依赖协议；约束写成 `tests/packaging/test_contents.py` 的禁用名单断言，而不是评审约定。
- 影响：新增处理 Bundle 时不能把实现类型带入公共后端。
- 2026-12-07：不保留原 completed 状态，因为约束来源缺用户确认；实现与断言本身没有变化。

## 验收场景

### S1：公共后端只保留 Bundle 协议（关联 R1）
- 前置条件：源码树可读。
- 操作与输入：运行打包边界用例；检查 `astrophoto/`、`nodes/` 是否引用具体 Bundle 类型。
- 预期结果：扫描的公共后端源码（各 30 个以上文件）均不含禁用名单中的具体实现名。
- 当前验证：2026-12-07 复核 `uv run pytest -q tests/packaging/test_contents.py` → **9 passed**（退出码 0），其中 `test_public_sources_stay_independent_of_the_processing_bundle`（`:145`）的后端扫描为 `:159-174`。
- 未覆盖：用户对该架构约束的确认；运行时注入的 Bundle 参数行为（属其他 Feature 的契约范围）。

## 影响文件

- 2026-12-07｜移动｜`.agents/features/archive/completed/refactor/2026-11-28_公共节点树与处理Bundle边界/log.md` → `.agents/features/2026-11-28_公共后端只保留Bundle协议/log.md`｜拆出后端边界场景并移回活动目录。
- 未改动：`astrophoto/`、`nodes/`、`tests/packaging/test_contents.py`、历史源目录。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-11-28：`TEST.md` 记录公共节点树包边界用例失败，列为待修复。
- 2026-12-06：静态核对显示公共后端无具体 Bundle 引用，打包用例含禁用名单断言，提取为归档日志并判 completed。
- 2026-12-07：第七阶段复核确认该约束只有历史 PRD R31/R32 依据、无 `@chat1` 标记，原日志也未运行 pytest；拆出本场景为活动 Feature，本轮复跑打包用例 9 passed。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/refactor/2026-11-28_公共后端只保留Bundle协议` → `completed/refactor/2026-11-28_公共后端只保留Bundle协议`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：公共后端只保留 Bundle 协议仍是 `docs/architecture.md` 的依赖方向约束。
- 已完成与证据：本文件记录 2026-12-07 从合并 Feature 拆出并移回的核对。
- 未完成与遗留：该约束的来源是历史 PRD R31/R32，需用户确认或补一份当代决定
- 未执行验证：打包用例未运行
- 承接：与 `completed/refactor/2026-11-28_公共节点树无Siril特判` 同一约束，后续承接待定
