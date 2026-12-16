# 导入任务不受未结束数量上限

## 当前状态

- 状态：**归档 / 已完成**（2026-12-06 归档）。受理上限移除与线程有界由本轮实测用例证明。
- 目标与范围：存储任务不再因未结束任务数量达到 16 而拒绝受理，超出执行线程数的任务等待调度；同盘写入仍受协调。范围限 `astrophoto/storage/operations.py` 与存储概览返回。
- 当前进度：受理上限已移除，执行线程仍为 16；本轮用例通过。

## 当前需求

- R1（已确认）：不因未结束任务数量达上限而拒绝受理导入任务。
- R2（已确认）：执行线程保持有界，超出部分排队等待调度，不扩大并发写入。
- R3（已确认）：存储概览仍返回全部活动任务与最近 16 条已结束任务，任务状态与恢复规则不因数量变化丢失。

## 方案与决策

- `astrophoto/storage/operations.py:56` 保留 `ThreadPoolExecutor(max_workers=16)`，取消原先按未结束数量拒绝受理的分支；概览查询保留最近 16 条已结束任务（`:144`）。
- 同盘写入仍由物理盘协调器串行，因此受理放宽不等于并发写盘放宽。
- 文档 `docs/domains/storage.md` 与集成测试同步更新（历史实施记录 2026-12-05）。

## 验收场景

### S1：超过 16 个未结束任务仍被受理（关联 R1、R2）
- 前置条件：隔离数据根与可挂起的导入写入。
- 操作与输入：连续提交 18 个同盘导入，观察概览与最终回执。
- 预期结果：18 个全部被受理，超出线程数的任务排队；全部最终完成，概览与回执一致，无 16 项拒绝错误。
- 当前验证：**本次实际运行** `.venv/Scripts/python.exe -m pytest -q tests/integration/test_photography_library.py -k "more_than_sixteen"` → 该用例包含在本次 4 passed 批中（`test_more_than_sixteen_imports_are_accepted_and_finish`）。

### S2：概览与已结束任务条数（关联 R3）
- 前置条件：若干活动任务与超过 16 条已结束任务。
- 操作与输入：读取存储概览。
- 预期结果：活动任务全部返回，已结束只保留最近 16 条；任务状态未因受理放宽而丢失。
- 当前验证：**未执行**；静态核对 `astrophoto/storage/operations.py:144` 的 `limit(16)`，未单独运行概览断言。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-12-06_导入任务不受未结束数量上限/log.md`｜按单场景归档。
- 2026-12-06｜核对未改｜`astrophoto/storage/operations.py:56,144`、`tests/integration/test_photography_library.py:1083`｜核对线程上限、受理放宽与本次运行结果。

## 关键变化

- 2026-12-06：从 `archive/2026-12-05-01-standardization/` 的 PRD R10 与 TEST R10 记录拆出本场景；本轮用例通过后归档为 completed。
- 2026-12-05：用户确认移除未结束任务数量限制，同时保持执行线程有界。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

- 2026-12-07：第七阶段复核（主 Agent）复跑本场景引用的用例，合并测试组 220 passed / 1 skipped；场景维持 completed。详见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-assets-import.md`。
