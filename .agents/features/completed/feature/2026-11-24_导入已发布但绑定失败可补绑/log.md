# 导入已发布但绑定失败可补绑

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：素材文件与登记已提交、校准或设备绑定失败时，导入结果保留可查，用户只补做绑定，不重复导入文件。
- 当前进度：失败信息写入导入回执，绑定可单独重试；本轮复跑通过。
- 剩余工作与待决定：无。
- 范围外：绑定规则与类型矩阵（属校准场景）、导入失败的事务回滚（属复制中断场景）。

## 当前需求

- R1（已确认，历史 PRD FR-06 统一素材导入体验）：若素材导入成功但校准绑定失败，必须明确区分结果并提供绑定重试，避免误导重复导入。
- R2（已确认，历史 TECH-008 类型驱动导入与绑定）：文件与登记已提交而绑定失败时返回可区分结果，支持绑定重试，不重新导入文件。
- R3（现行，`docs/domains/assets.md`）：绑定只记录关系，不改变校准状态；绑定失败不影响已发布的受管文件。

## 方案与决策

- 复制导入在发布事务后单独执行绑定，失败信息记入任务回执的 `binding_error`（`astrophoto/assets/catalog/service.py:336 finish_bindings`、`astrophoto/assets/imports/service.py:478`）。
- 直传路径把 `binding_error` 写入条目回执（`astrophoto/assets/direct_imports/writes.py:67-71`），查询任务时原样返回（`direct_imports/service.py:237`）。
- 补绑使用独立接口，前端以重试控件呈现（`frontend/src/features/assets/RetryCalibrationBinding.vue`）。
- 来源为 2026-11-24 源 Feature 的 PRD FR-06、TECH-008 与 DEV-034/040；属历史决策。

## 验收场景

### S1：发布成功后绑定失败保留结果并可补绑（关联 R1、R2）

- 前置条件：隔离数据根，一个含子帧组的复制导入计划，校准绑定目标被人为置为无效。
- 操作与输入：提交复制导入；读取任务回执；随后用有效目标补做绑定。
- 预期结果：文件与登记已存在且可读回；回执区分成功文件与失败绑定；补绑只新增关系，不重复发布文件。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_photography_library.py::test_copy_binding_failure_preserves_published_collection tests/integration/test_photography_library.py::test_path_import_binding_failure_is_retained_in_task_receipt`，与同批 14 项一并 **passed**；两条分别覆盖复制与宿主路径导入。
- 未覆盖项：前端重试控件的真实宿主操作；MCP 侧的任务轮询界面。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-11-24_导入已发布但绑定失败可补绑/log.md`｜单一场景归档。
- 2026-12-06｜无附件搬迁｜—｜证据在 `tests/integration/test_photography_library.py` 与本轮运行记录内。

## 关键变化

- 2026-11-24：DEV-040 起把绑定结果与文件发布分开汇报，DEV-093 保留差异不再阻止绑定。
- 2026-12-06：本场景自旧 Feature `2026-11-24_素材设备与存储整合` 的 S9 拆出（来源目录 `2026-11-24-03-asset-equipment-storage-integration`）。
- 2026-12-06：本轮复跑两条用例通过，判 completed。

- 2026-12-07：第七阶段复核（主 Agent）复跑本场景引用的用例，合并测试组 220 passed / 1 skipped；场景维持 completed。详见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-assets-import.md`。
