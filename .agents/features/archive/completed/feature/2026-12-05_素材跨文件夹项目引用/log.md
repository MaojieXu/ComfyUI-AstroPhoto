# 素材跨文件夹项目引用

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：同一素材可引用到同一项目的多个文件夹，但同一文件夹内不重复引用同一资源。
- 当前进度：引用建立时在写事务内按父节点核对名称与资源重复，重复即整批回滚。
- 剩余工作与待决定：无。范围外：引用重命名见 `2026-12-05_项目引用重命名`。

## 当前需求

- R1（已确认，`docs/domains/assets.md:72-75`）：「同一素材可以放在同一项目的多个文件夹；同一文件夹内不重复引用同一资源，同一父节点内名称唯一。」
- R2（已确认，用户决定 `phase-04-decisions.md` 第 2 项）：跨文件夹重复引用允许，同文件夹重复引用拒绝。
- R3（已确认，`docs/domains/assets.md:68`）：批量添加引用时项目服务持有写事务，核对数量、类型、存在性、树位置与重复；任一项失败整批回滚。

## 方案与决策

- 唯一性判定落在 `_store_node`（`astrophoto/assets/projects/service.py:104-115`）：同父节点同名返回 `REVISION_CONFLICT`（带 `name`），同父节点同 `kind` 同 `resource_id` 返回 `REVISION_CONFLICT`（带 `existing_path`）。
- 判定以 `parent_id` 为范围，因此不同文件夹引用同一素材不会冲突；同一文件夹第二次引用直接失败。
- 引用写入经 `add_references_in_session`（同文件 `:171-198`）：按名解析素材后落节点，调用方持有事务，失败整批回滚（`add_references` `:166-169`）。
- 主帧以 `image_result` 资源身份参与引用（`:50-52` 的 kind 映射在导入侧同样如此），因此校准主帧与图像结果共用同一引用规则。

## 验收场景

### S1：跨文件夹可引用、同文件夹不可重复（关联 R1、R2、R3）

- 前置条件：一个项目含文件夹 A 与 B，库中有一个子帧组素材。
- 操作与输入：分别把该素材加入 A 与 B；再向 A 重复加入一次；另提交一批含不存在素材的引用。
- 预期结果：前两次成功，项目树出现两处引用；向 A 重复加入返回 `REVISION_CONFLICT` 并给出既有路径；含不存在素材的整批引用全部回滚，A、B 均无新增。
- 当前验证：本轮运行 `uv run pytest -q tests/backend/test_calibration_rules.py tests/backend/test_calibration_candidates.py tests/backend/test_catalog_preset_collection.py tests/backend/test_projects.py` → **19 passed**，其中 `tests/backend/test_projects.py::test_references_are_unique_per_folder_and_names_resolve_in_transaction` 覆盖跨文件夹成功、同文件夹冲突与事务内按名解析。
- 未覆盖项：整批回滚在 HTTP 层的回执形状另有覆盖（`2026-12-01_项目批量引用整批回滚`），本场景未重复运行；界面上的冲突提示未预览。

- 2026-12-07 复核（第七阶段 C3）：四个 backend 文件合并运行 → 19 passed，退出码 0；`test_references_are_unique_per_folder_and_names_resolve_in_transaction` 断言跨文件夹成功、同文件夹 `REVISION_CONFLICT` 与事务内按名解析。整批回滚由 `2026-12-01_项目批量引用整批回滚` 的 27 passed 覆盖。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-12-05_素材跨文件夹项目引用/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜无单属附件。

## 关键变化

- 2026-12-05（历史）：用户确认「同一素材可入多个文件夹、同文件夹不重复」，引用唯一性以文件夹为范围。
- 2026-12-06（本轮）：拆出单一场景，复跑项目域用例通过后按已完成归档。
