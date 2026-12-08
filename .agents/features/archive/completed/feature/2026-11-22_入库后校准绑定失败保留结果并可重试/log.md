# 入库后校准绑定失败保留结果并可重试

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 建档归档）。
- 当前进度：实现与用例均存在，本轮复跑通过。
- 剩余工作与待决定：无。范围外：绑定的比较与差异规则见 `2026-11-22_校准绑定比较与差异提示`。

## 当前需求

- R1（已确认，历史 PRD FR-04 / AC-04 / FR-03）：绑定失败不得丢失已导入的素材与文件，「导入事实和素材 ID 可单独查询」。
- R2（已确认，任务契约）：终态任务若带 `binding_error` 或 `project_error`，阶段应呈现为部分完成而非成功（`astrophoto/storage/operations.py:31`）。
- R3（已确认）：重试入口只重做绑定，不重新导入、不改变已批准的导入参数。

## 方案与决策

- 绑定在嵌套事务内执行，失败只回滚绑定写入，导入事务照常提交（`astrophoto/assets/catalog/service.py:341-349`）。
- 失败回执保留原因与目标主帧：`finish_bindings` 返回 `{"code","master_ids","details"}`，导入回执写入 `binding_error`（`astrophoto/assets/imports/service.py:478`）。
- 直传路径同样记账：逐条目回执写 `binding_error`（`astrophoto/assets/direct_imports/service.py:466-472`），任务读取原样带回（`:226-240`）。
- 前端重试入口 `frontend/src/features/assets/RetryCalibrationBinding.vue` 在素材详情重做绑定、不重新上传；历史清理只移除路径与逐帧明细，不删素材与绑定（`astrophoto/storage/history.py:35,74`）。

## 验收场景

### S1：复制导入绑定失败保留发布结果（关联 R1、R2）

- 前置条件：子帧组已导入完成，目标主帧在绑定阶段不可用（已被删除或类型不兼容）。
- 操作与输入：完成导入，读取任务回执与素材详情，再对素材重试绑定。
- 预期结果：任务为部分完成并带 `binding_error`，素材与文件保留；重试只重做绑定。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_photography_library.py::test_copy_binding_failure_preserves_published_collection` → passed。未覆盖：界面 `RetryCalibrationBinding.vue` 的交互与提示。

### S2：路径导入绑定失败写进任务回执（关联 R1、R2）

- 前置条件：宿主路径导入，绑定阶段失败。
- 操作与输入：读取任务回执与素材记录，核对素材 ID 可单独查询。
- 预期结果：回执带 `binding_error`，素材与文件保留，任务阶段为部分完成。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_photography_library.py::test_path_import_binding_failure_is_retained_in_task_receipt` → passed。未覆盖：侧栏任务框中该回执的显示。

- 2026-12-07 复核（第七阶段 C3）：同批 12 例含本日志两例（`test_copy_binding_failure_preserves_published_collection`、`test_path_import_binding_failure_is_retained_in_task_receipt`）→ 12 passed，退出码 0。路径导入路径断言 `status=partial`；直接导入路径断言 `phase=completed` 与 `binding_error`，`status` 字段本身未断言。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-11-22_入库后校准绑定失败保留结果并可重试/log.md`｜本场景建档；无附件搬迁（无单属附件）。

## 关键变化

- 2026-11-22（历史）：DEV-118 确立「绑定失败保留导入结果、重试只重做绑定」，TC-115 标 Partial。
- 2026-12-06（本轮）：拆出单一场景，复跑复制与路径导入两条绑定失败用例，按已完成归档。
