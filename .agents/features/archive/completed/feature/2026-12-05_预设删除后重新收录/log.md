# 预设删除后重新收录

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：某组拍摄参数的预设被删除后，再次以同一参数操作素材会重新收录为新预设，而不是残留引用。
- 当前进度：删除为物理删除，收录按当前表内容匹配；用例本轮通过。
- 剩余工作与待决定：无。范围外：匹配容差规则见 `2026-12-05_相机预设匹配去重`。

## 当前需求

- R1（已确认，历史 DEV 决策 1、2）：预设没有名称与软删除状态，删除即从表中移除；之后同一参数再次出现按新预设处理。
- R2（已确认，现行实现）：删除需带该预设的影响回执令牌，避免误删正在被引用的配置。
- R3（已确认，现行实现）：素材已保存的拍摄参数不因预设删除而改变，预设只影响后续导入的收录与批量应用。

## 方案与决策

- 删除是物理删除：`presets.remove` 校验相机与归属后调用 `writes.remove_preset`（`astrophoto/equipment/devices/presets.py:45-50`）。
- 收录只在现存预设集合内匹配（同文件 `:34-42`），因此删除后同一参数不再命中，转为新建。
- 因为预设不参与素材外键，删除不产生悬挂引用；素材参数与快照保留由素材侧字段持有。

## 验收场景

### S1：删除同参数预设后再次收录为新预设（关联 R1、R2、R3）

- 前置条件：一台相机，已存在增益 100、温度 −10 的预设；一条素材已按该参数保存。
- 操作与输入：取影响回执后删除该预设，再以相同参数创建一次预设，最后读取素材参数。
- 预期结果：删除成功且该预设不再出现在列表；再次创建返回 `created=true` 且 `preset.id` 与原预设不同；素材参数保持原值。
- 当前验证：本轮运行 `uv run pytest -q tests/backend/test_camera_presets.py`（含于 27 条 backend 批次）→ passed，`test_device_fields_and_presets_lifecycle` 在删除后再次 `create_preset(gain=100, temperature_c=-10)` 并断言 `created` 为真。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/backend/test_camera_presets.py` → 5 passed，退出码 0，删除后重收仍返回 `created=True`；`preset_deletion_impact` 令牌校验由同文件 `test_deletion_impact_rechecked_and_name_updates_are_transactional` 覆盖。“新预设 ID 不同”与“素材参数保持原值”无直接断言，分别由 `writes.insert_preset` 插入新行与预设不参与素材外键结构保证。
- 未覆盖项：删除时仍有素材「引用」该参数（无外键，故只有文档语义）的表现；界面删除预设后的列表刷新。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-05_预设删除后重新收录/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜服务与用例都在源码内，无单属附件。
- 2026-12-07｜修改｜`.agents/features/archive/completed/feature/2026-12-05_预设删除后重新收录/log.md`｜追加复跑记录与关键变化；实现与规则未改。

## 关键变化

- 2026-12-05（历史）：预设改为无名称、物理删除的独立记录。
- 2026-12-06（本轮）：拆出单一场景建档，复跑 backend 用例 27 条通过，按已完成归档。
- 2026-12-07：复跑 5 条预设用例通过，维持 completed。`astrophoto/equipment/devices/presets.py:45-50` 仍为物理删除，删除后收录不再命中。需求来源「历史 DEV 决策 1、2」为历史编号，实际确认在已归档 `2026-12-05-03-library-integration/docs/equipment-presets.md` 的 R4（「删除的配置再次出现在素材操作中时重新收录」）。未覆盖：删除预设后的界面列表刷新。
