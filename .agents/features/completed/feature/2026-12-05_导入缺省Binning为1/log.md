# 导入缺省 Binning 为 1

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：导入请求省略 binning 时按 1×1 落库，同时标记该值不是用户确认值。
- 当前进度：默认值与来源确认标记在同一处生成，预设收录据此判断是否收录。
- 剩余工作与待决定：无。范围外：默认值是否收录为预设见 `2026-12-05_拍摄参数自动收录预设`。

## 当前需求

- R1（已确认，用户决定，历史 PRD 修改记录原文）：「用户决定导入时无法读到 Binning 默认 1×1。」
- R2（已确认，历史 PRD 修改记录）：「只有系统默认 Binning 1×1 时不自动收录预设」，默认与用户确认须可区分。
- R3（已确认，`docs/domains/assets.md:9`）：拍摄参数归子帧组，单帧只记录身份、Collection 与顺序。

## 方案与决策

- 默认值在 `astrophoto/assets/catalog/planning.py:31-33` 生成：来源为空且请求未给 `binning` 时写 `"1"`；`binning_confirmed` 取「请求体显式给了 binning」或「来源自带的确认标记」。
- 默认值与确认标记分开存放，收集预设时读 `binning_confirmed` 决定是否跳过（见 `astrophoto/assets/catalog/service.py` 的预设收集路径），避免把系统默认当成拍摄事实。
- 后续重新绑定相机或改写参数时沿用同一确认标记，不会把旧默认值升级为用户确认值。

## 验收场景

### S1：省略 binning 落为 1 且未确认（关联 R1、R2）

- 前置条件：已初始化的临时数据根，导入请求不带 binning 字段。
- 操作与输入：提交导入并读回子帧组拍摄参数；再以显式 binning 提交一次。
- 预期结果：省略时保存 `"1"` 且 `binning_confirmed` 为假，不因该默认值收录预设；显式提交时 `binning_confirmed` 为真，可参与预设收录。
- 当前验证：本轮运行 `uv run pytest -q tests/backend/test_calibration_rules.py tests/backend/test_calibration_candidates.py tests/backend/test_catalog_preset_collection.py tests/backend/test_projects.py` → **19 passed**，其中 `tests/backend/test_catalog_preset_collection.py::test_preset_collection_preserves_default_origin_and_transaction` 断言默认来源与事务边界。
- 未覆盖项：直传导入与子帧组重新绑定路径的默认值断言分散在其他用例，没有单条穷举。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-12-05_导入缺省Binning为1/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜无单属附件。

## 关键变化

- 2026-12-05（历史）：用户决定省略 binning 时按 1×1 记录，并要求区分系统默认与用户确认。
- 2026-12-06（本轮）：拆出单一场景，复跑预设收集用例通过后按已完成归档。

- 2026-12-07：第七阶段复核（主 Agent）复跑本场景引用的用例，合并测试组 220 passed / 1 skipped；场景维持 completed。详见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-assets-import.md`。
