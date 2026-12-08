# 主帧与图像结果单独选择相机

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：主帧与图像结果在没有组合时可直接指定相机并使用该相机预设；有组合时沿用组合相机。
- 当前进度：导入计划区分显式绑定与继承，冲突显式拒绝；用例本轮通过。
- 剩余工作与待决定：无。范围外：视频不参与拍摄预设见活动 `2026-12-05_视频不参与拍摄预设`。

## 当前需求

- R1（已确认，历史 DEV 决策 4）：主帧/图像结果无组合时可单独选相机；有组合时用组合相机。
- R2（已确认，现行实现）：显式指定的相机与继承的组合相机不一致时拒绝导入，报 `INVALID_LIBRARY_REFERENCE`，不静默择一。
- R3（已确认，现行实现）：绑定结果写入 `camera_id` 与 `camera_snapshot`，后续预设收录与比较都用该绑定。

## 方案与决策

- 分支在导入计划：请求含 `camera_id` 走 `camera_binding`，否则按组合快照 `inherited_camera_binding`（`astrophoto/assets/catalog/planning.py:38-48`）。
- 冲突判定只看「组合快照已带相机且与显式相机不同」一种情形，不引入第三种优先级。
- 绑定同时写当前相机与历史快照：前者供筛选与批量操作，后者供校准比较与设备删除后的解释。
- 该分支只对主帧与图像结果生效；子帧组、视频不进入相机绑定分支。

## 验收场景

### S1：显式相机导入与组合相机冲突（关联 R1、R2、R3）

- 前置条件：临时数据根，两台相机与一个使用其中一台的组合。
- 操作与输入：无组合时以 `camera_id` 导入一张主帧与一张图像结果；再以与组合不同的 `camera_id` 导入一份带组合的素材。
- 预期结果：前两者使用显式相机并在该相机下收录预设；冲突的第三人被拒绝并报 `INVALID_LIBRARY_REFERENCE`，不产生素材记录。
- 当前验证：本轮运行 `uv run pytest -q tests/backend/test_catalog_preset_collection.py`（含于 27 条 backend 批次）→ passed，`test_import_image_and_master_collect_with_explicit_camera` 覆盖显式相机与预设收录。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/backend/test_catalog_preset_collection.py` → 3 passed，退出码 0；该用例分别导入 `image_result` 与 `calibration_master`（`camera_id` 显式、无组合），并断言只收录一条属于该相机的预设。`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/integration/test_photography_library.py::test_mcp_master_explicit_unknown_camera_does_not_inherit_train_camera` → passed（3 条同批，退出码 0），断言带上组合但显式 `camera_id: null` 的导入预览返回 `INVALID_LIBRARY_REFERENCE`，且无组合导入时 `camera_snapshot` 为空。冲突分支仍是 `astrophoto/assets/catalog/planning.py:39-46` 的单一比较，无第三优先级。
- 未覆盖项：MCP 侧「未知相机不继承组合相机」的集成用例 `tests/integration/test_photography_library.py::test_mcp_master_explicit_unknown_camera_does_not_inherit_train_camera` 本轮未逐条复跑；界面相机选择的可见性。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-05_主帧图像结果单独选择相机/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜计划逻辑与用例都在源码内，无单属附件。
- 2026-12-07｜修改｜`.agents/features/archive/completed/feature/2026-12-05_主帧图像结果单独选择相机/log.md`｜追加复跑记录与关键变化；实现与规则未改。

## 关键变化

- 2026-12-05（历史）：主帧与图像结果允许无组合时单独选相机，冲突显式报错。
- 2026-12-06（本轮）：拆出单一场景建档，复跑 backend 用例 27 条通过，按已完成归档。
- 2026-12-07：复跑 3 条导入计划用例与原未跑的 MCP 冲突用例均通过，维持 completed。原「未逐条复跑」已补跑，冲突分支的实际断言是「带组合且显式 `camera_id: null`」，不是两个不同相机 ID；两者走 `planning.py:44-48` 同一比较。需求来源的「历史 DEV 决策 4」是项目内历史编号，DEV.md 中没有同号条目；实际用户确认在已归档的 `2026-12-05-03-library-integration/DEV.md` 修改记录与 `docs/equipment-presets.md` 的 R4（已确认目标）。
