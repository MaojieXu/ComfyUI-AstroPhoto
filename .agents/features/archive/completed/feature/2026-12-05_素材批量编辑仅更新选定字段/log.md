# 素材批量编辑仅更新选定字段

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：一次请求编辑多条素材，只写请求里出现的字段，逐项返回结果。
- 当前进度：批量编辑按项复用单资源编辑，未提交字段不参与写入；共用修订号被请求模型直接拒绝。
- 剩余工作与待决定：无。范围外：批量删除的确认规则见 `2026-12-05_素材批量删除逐项确认`。

## 当前需求

- R1（已确认，`docs/domains/assets.md:55`）：「素材批量编辑和删除逐项执行并返回各自结果，单项业务失败不撤销其他成功项……批量编辑只提交选定字段，不接受共用修订号。」
- R2（已确认，`docs/domains/assets.md:66`）：单资源编辑在同一业务事务内更新分类记录、主帧用途、来源与设备绑定。
- R3（已确认，历史 PRD R1）：批量操作上限与单条操作共用同一字段校验。

## 方案与决策

- 请求模型 `EditRequest`（`astrophoto/assets/library/batch.py:43-52`）：`items` 为 1–100 个目标，`patch` 至少一个字段；`no_shared_revision` 校验器在 `patch` 含 `revision` 时抛 `ValueError`，由上层转 422。
- 每项按 `PATCH_MODELS[kind].model_validate(request.patch).model_dump(exclude_unset=True)` 解析（同文件 `:166-168`），因此只有请求中出现的字段进入写入；未提交字段保持原值。
- 带 `member_id` 的目标不允许整体编辑（同文件 `:165`），因为成员字段走单文件资源；选择器混用由 `Target.select_one`（`:26-36`）在解析阶段拒绝。
- 逐项执行体 `_apply`（同文件 `:138-160`）捕获 `StorageError` 写成 `{"status": "failed", "error": {...}}`，其余项继续；`resolve` 支持按名解析目标，解析后回填 `kind`/`id`。

## 验收场景

### S1：批量编辑只写选定字段（关联 R1、R2）

- 前置条件：库内有两条子帧组，各自 `notes` 与增益取值不同。
- 操作与输入：以只含 `notes` 的 `patch` 批量编辑两条；再提交含 `revision` 的 `patch`；再混入一个不存在名称的目标。
- 预期结果：两条的 `notes` 都更新，增益与帧类型不变；含 `revision` 的请求被拒（422）且不写库；不存在名称的那项返回失败码，另一项仍成功。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_photography_library.py::test_batch_library_routes_return_per_item_results` → **passed**（定向 7 条用例同批全绿），断言逐项回执与部分失败。
- 未覆盖项：`exclude_unset` 的字段级隔离没有单条专项断言；前端批量操作条未预览。

- 2026-12-07 复核（第七阶段 C3）：`test_batch_library_routes_return_per_item_results` 通过（12 passed 批次），退出码 0；补充运行 `test_batch_edit_and_delete_preserve_partial_results` → passed，断言只写入 `gain` 且 `notes` 保持原值，字段级隔离由该用例覆盖。含 `revision` 的 `patch` 被拒仍无断言，前端批量条未预览。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-05_素材批量编辑仅更新选定字段/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜无单属附件。

## 关键变化

- 2026-12-05（历史）：批量编辑从多条单资源调用改为一次请求逐项执行，并禁止共用修订号。
- 2026-12-06（本轮）：拆出单一场景，复跑批量路由集成用例通过后按已完成归档。
