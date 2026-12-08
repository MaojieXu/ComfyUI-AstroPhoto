# 素材设备快照不回写

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：素材保存的相机、组合成员与滤镜快照是历史事实，改设备资料或组合成员不回写已有素材。
- 当前进度：快照在绑定时写入，读取与比较都用快照；两条相关用例本轮通过。
- 剩余工作与待决定：无。范围外：重新绑定时生成新快照的路径属同一实现，不单列场景。

## 当前需求

- R1（已确认，`docs/domains/equipment.md:44-49`）：素材保留绑定时点的设备与组合快照，用于校准比较与历史解释。
- R2（已确认，`docs/domains/assets.md:35`）：比较读历史快照，历史改名或改参数不改变已有比较结果。
- R3（已确认，现行实现）：只有重新绑定（或重新指定相机/组合）才生成新快照，普通编辑设备不触发素材侧写入。

## 方案与决策

- 快照在导入计划阶段一次性写入 `equipment_snapshot`、`camera_snapshot`、`filter_snapshot`（`astrophoto/assets/catalog/planning.py:38-44`）；后续设备编辑不触碰素材列。
- 校准比较从快照取相机与成员，取不到可解释的快照时报 `RECOVERY_REQUIRED`，而不是回落到当前设备值（`astrophoto/assets/catalog/rules.py:85-100`）。
- 设备被删除后快照仍在素材行内，比较继续可用；这使「删设备」与「历史一致性」解耦。

## 验收场景

### S1：改设备与组合成员后素材快照不变（关联 R1、R2、R3）

- 前置条件：临时数据根，一条子帧组已绑定相机与组合，另有视频素材带滤镜。
- 操作与输入：修改相机资料与组合成员（含移除光学设备），随后读取素材快照并重跑校准比较。
- 预期结果：素材快照仍是绑定时的值；组合成员被移除后比较仍用历史成员，不改写素材；滤镜必须属于组合的校验仍在写入时生效。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_photography_library.py::test_video_filter_must_belong_to_train_and_snapshot_is_stable` → **1 passed**，`::test_removed_optical_devices_preserve_master_history_and_compare` → **1 passed**。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider` 同批运行上述两条与 `::test_mcp_master_explicit_unknown_camera_does_not_inherit_train_camera` → 3 passed，退出码 0。`test_video_filter_must_belong_to_train_and_snapshot_is_stable` 先以不属于组合的滤镜提交导入预览预期 422，再在导入后改滤镜名称，断言 `filter_snapshot.name` 与 `equipment_snapshot.components[0].name` 仍为旧值。
- 未覆盖项：批量重新绑定后在同一批内读取快照的时序；界面显示历史快照的位置与文案。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-05_素材设备快照不回写/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜实现与用例都在源码内，无单属附件。
- 2026-12-07｜修改｜`.agents/features/archive/completed/feature/2026-12-05_素材设备快照不回写/log.md`｜追加复跑记录与关键变化；实现与规则未改。

## 关键变化

- 2026-12-05（历史）：素材快照与当前设备值分离，比较统一走历史快照。
- 2026-12-06（本轮）：拆出单一场景建档，单节点复跑两条用例通过，按已完成归档。
- 2026-12-07：复跑 3 条集成用例通过，维持 completed。需求引用的 `docs/domains/equipment.md:44-49` 已迁移至 `docs/modules/equipment.md`「SQLite 基线」节（快照不被后续修改回写、比较从快照读取）。未覆盖：批量重新绑定后同批读取快照的时序与界面展示历史快照的位置。
