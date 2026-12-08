# 素材批量删除逐项确认

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：批量删除前逐项取影响快照，提交时逐项复核版本，单项失败不影响其他项。
- 当前进度：批量删除目标必须携带各项自己的影响版本，删除由受管删除协调器持有事务与文件恢复记录。
- 剩余工作与待决定：无。范围外：单条删除的影响说明与解绑要求见 `2026-12-06_素材导入与设备表单` 的删除场景。

## 当前需求

- R1（已确认，`docs/domains/assets.md:55`）：「删除前逐项查询影响，提交时复核影响版本」；单项业务失败不撤销其他项。
- R2（已确认，`docs/domains/assets.md:67-69`）：删除素材前先解除项目引用并列出受影响位置；来源原文件不由删除操作移除。
- R3（已确认，`docs/domains/assets.md`，受管删除段）：受管文件已移除而目录事务失败时，回执标明已移除文件与目录状态未确认，不盲目重试。

## 方案与决策

- 请求模型 `DeleteBatch`（`astrophoto/assets/library/batch.py:57-63`）：每项是 `DeleteTarget`，`impact_revision` 必填，缺版本无法构造请求。
- 影响与删除分两个入口：`impacts`（同文件 `:175-177`）逐项取快照，`delete`（`:180-187`）按 `item.impact_revision` 调 `managed_delete.remove_collection` 或 `remove_file`，版本失配返回冲突码而该条不删除。
- 两项都经 `_apply`（`:138-160`）逐项执行，`StorageError` 只落到该项回执；批量删除不会因一条失败回滚其他条。
- 受管删除协调器负责文件删除与恢复记录（`astrophoto/assets/library/managed_delete.py`），HTTP 层只解析目标与版本。

## 验收场景

### S1：批量删除逐项复核版本（关联 R1、R2）

- 前置条件：库内一个子帧组（含多个成员文件）与一个图像结果，均被同一项目引用。
- 操作与输入：逐项取影响快照，再逐项带 `impact_revision` 提交批量删除；其中一项在取快照后被修改，使版本失配。
- 预期结果：版本一致的两项被删除并返回 `succeeded`；失配项返回冲突码且该素材仍在；项目引用在删除前被要求解除；已删除项的受管文件不在库目录。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_photography_library.py::test_batch_library_routes_return_per_item_results` → **passed**；`uv run pytest -q tests/integration/test_unified_asset_removal.py` → **20 passed**（含删除影响、受管文件与部分删除回执）。
- 未覆盖项：受管文件删除成功而目录事务失败的回执形状只在域内用例覆盖；批量删除的真实宿主界面未预览。

- 2026-12-07 复核（第七阶段 C3）：`test_batch_library_routes_return_per_item_results` 通过（12 passed 批次），`tests/integration/test_unified_asset_removal.py` → 20 passed，退出码 0；补充运行 `tests/integration/test_direct_import.py::test_batch_edit_and_delete_preserve_partial_results` 与 `test_batch_delete_collection_members_uses_independent_confirmations` → passed，影响版本失配返回 `REVISION_CONFLICT` 且该素材保留由这两例断言（原日志未引用）。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-05_素材批量删除逐项确认/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜无单属附件。

## 关键变化

- 2026-12-05（历史）：批量删除引入逐项影响版本，替代共用一次确认。
- 2026-12-06（本轮）：拆出单一场景，复跑批量路由与统一删除用例共 21 条通过后按已完成归档。
