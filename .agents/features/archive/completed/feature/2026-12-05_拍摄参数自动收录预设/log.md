# 拍摄参数自动收录预设

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：导入子帧组、主帧与图像结果时按提供的拍摄参数自动收录预设，全未知或仅系统默认 binning 不收录。
- 当前进度：收录门控在预设服务与导入计划两处配合，用例本轮通过。
- 剩余工作与待决定：无。范围外：同一配置的匹配去重见 `2026-12-05_相机预设匹配去重`。

## 当前需求

- R1（已确认，历史 DEV 决策 3）：只有系统默认 binning 1×1 且用户未明确确认时不自动收录预设。
- R2（已确认，`docs/domains/equipment.md:23-27`）：导入时提供部分拍摄参数即按已知值收录；全部未知时不建立预设。
- R3（已确认，现行实现）：用户明确提交 `binning` 视为确认，后续再绑定相机时沿用该确认状态。

## 方案与决策

- 收录入口是 `presets.collect(..., automatic=True, binning_confirmed=...)`（`astrophoto/equipment/devices/presets.py:24-38`）：全空返回 `(None, False)`；自动模式且未确认、只有默认 binning 时同样返回 `(None, False)`。
- 导入计划决定确认状态：未提供 `binning` 且无来源时写入 `"1"` 并把 `binning_confirmed` 记为假；提供了 `binning` 或来源已确认则为真（`astrophoto/assets/catalog/planning.py:31-33`）。
- 收录与素材写入在同一写事务内，收录失败不会留下半条素材；默认值只影响是否收录，不改变素材保存的参数。

## 验收场景

### S1：部分未知收录、全未知不建、默认 binning 待确认（关联 R1、R2、R3）

- 前置条件：临时数据根，已有相机。
- 操作与输入：分别以「部分参数（含增益）」「空参数」「仅 binning=1 未确认」「binning=1 且明确确认」四种输入导入，随后读取该相机的预设与素材参数。
- 预期结果：部分参数收录一条预设；空参数不建预设；仅默认 binning 未确认时不收录；明确确认后收录；素材保存的 binning 与确认状态与输入一致。
- 当前验证：本轮运行 `uv run pytest -q tests/backend/test_catalog_preset_collection.py`（含于 27 条 backend 批次）→ passed，`test_preset_collection_preserves_default_origin_and_transaction` 与 `test_later_camera_binding_observes_original_binning_confirmation` 覆盖四种输入与后续绑定；`test_automatic_default_binning_and_concurrent_dedup` 直接断言 `collect(..., {})`、`collect(..., {"binning": "1"})` 返回 `(None, False)` 而确认后 `created=True`。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/backend/test_catalog_preset_collection.py` → 3 passed，退出码 0；`tests/backend/test_camera_presets.py` → 5 passed，退出码 0。部分参数收录由同批 `test_import_image_and_master_collect_with_explicit_camera`（导入 `gain=10` 后只收录一条该相机预设）覆盖，四类输入的分别归属：部分已知=该导入用例，全未知与默认 binning 未确认=第一条用例，明确确认=条一、三条用例。`astrophoto/assets/catalog/planning.py:31-33` 仍按是否提供 `binning` 或来源确认状态置位。
- 未覆盖项：HTTP 层导入同一门控的端到端观测；批量导入多条素材时的收录数量统计。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-05_拍摄参数自动收录预设/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜门控与用例都在源码内，无单属附件。
- 2026-12-07｜修改｜`.agents/features/archive/completed/feature/2026-12-05_拍摄参数自动收录预设/log.md`｜追加复跑记录与关键变化；实现与规则未改。

## 关键变化

- 2026-12-05（历史）：导入侧自动收录与「默认 binning 未确认不收录」规则落地。
- 2026-12-06（本轮）：拆出单一场景建档，复跑 backend 用例 27 条通过，按已完成归档。
- 2026-12-07：复跑 3 条导入计划用例与 5 条预设 backend 用例均通过，维持 completed。需求来源「历史 DEV 决策 3」是历史编号，实际用户确认在已归档 `2026-12-05-03-library-integration/DEV.md` 的修改记录（「用户确认只有系统默认 Binning 1×1 时不自动收录预设」）。未覆盖：HTTP 层导入同一门控的端到端观测与批量导入的收录数量统计。
