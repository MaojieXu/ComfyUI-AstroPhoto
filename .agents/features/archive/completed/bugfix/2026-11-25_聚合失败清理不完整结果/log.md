# 聚合失败清理不完整结果

## 当前状态

- 状态：已完成（2026-12-06 本阶段实测通过）。
- 目标：聚合过程中出现来源缺失、来源被替换、复制失败或中断时明确报错、清理已产生的副本，不把不完整结果当作成功输出。
- 范围：聚合函数与工作目录租约的失败路径。
- 当前进度：实现存在且通过四个失败路径用例；本轮实际运行。
- 剩余工作：无（本场景范围内）。
- 待决定事项：无。

## 当前需求

- R1（已确认 2026-11-25）：缺失、不可读、空间不足或复制失败时明确报告并阻止不完整结果作为成功输出。来源：历史记录 2026-11-25-07 的 PRD.md 第 29-31 行（AC-04）。
- R2（已确认）：复制后检查来源变化，来源在复制期间被改写时拒绝结果。
- R3（已确认）：取消或中断后清理已复制的临时副本，工作目录不留半成品。
- R4（已确认边界）：清理自身失败时保留原始失败原因，不用清理错误掩盖主错误。

## 方案与决策

- 实现：aggregate() 在复制前后比对来源指纹，异常路径清空目标目录；租约 cleanup 与 scratch 清理分别保留主错误（tests/backend/test_aggregation.py 第 66-138 行）。
- 取舍：宁可失败也不交付可疑聚合目录，与「下游使用期间目录有效」的要求配套。

## 验收场景

### S1：失败与中断后不留半成品（关联 R1、R2、R3、R4）
- 前置条件：目标工作目录为空。
- 操作与输入：分别以缺失来源、复制过程中被改写来源、复制失败且清理失败、检查点抛出的中断调用聚合。
- 预期结果：缺失来源与来源变化抛出带码错误并清空目标；复制失败保留原始错误并记录清理失败；中断后目标目录为空。
- 当前验证：已执行。`pytest tests/backend/test_aggregation.py -q -p no:cacheprovider` 通过（含于 11 passed 的一次运行），覆盖 test_aggregate_cleans_partial_directory_on_interruption、test_aggregate_rejects_missing_input、test_aggregate_rejects_source_changed_after_copy、test_aggregate_preserves_copy_failure_when_cleanup_also_fails、test_scratch_preserves_body_failure_when_cleanup_also_fails。
- 未覆盖项：真实磁盘空间不足与真实进程被杀后的残留回收；宿主取消按钮的端到端行为。

## 影响文件

- 2026-12-06｜新增｜.agents/features/archive/completed/bugfix/2026-11-25_聚合失败清理不完整结果/log.md｜单一异常场景完成归档。
- 未改动：astrophoto/storage/aggregation.py、tests/backend/test_aggregation.py。

## 关键变化

- 2026-12-06：从旧 Feature 2026-11-25-07-agent-knowledge-software 的 FR-chat3-001（AC-04、AC-05）拆出异常场景。判为完成：需求已确认，当前版本有对应该场景的实测通过的失败路径用例；真实磁盘与真实取消属未覆盖项。
