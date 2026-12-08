# 主帧与图像结果分别入库

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 建档归档）。
- 当前进度：实现与用例均存在，本轮复跑通过。
- 剩余工作与待决定：无。范围外：入库后类型是否可互转见 `2026-11-22_主帧与图像结果类型入库后固定`（用户已决定禁止，当前实现未收紧）。

## 当前需求

- R1（已确认，历史 PRD FR-03 / AC-04 / AC-05）：素材按类别登记并「核对位置与科学属性」，主帧与图像结果属于不同类别。
- R2（已确认，`docs/domains/assets.md:35`）：「校准用途主帧共用素材身份，在库中按 `master_frame` 展示，可按 `image_result` 资源引用加入项目。」
- R3（已确认，`docs/domains/assets.md:60`）：普通主帧导入省略用途或传 null 表示未知，持久化时统一保存 `master_type: unknown`。

## 方案与决策

- 类别来自导入请求的 `asset_type`：`ImageImport` 固定 `image_result`，`OrdinaryMasterImport` 固定 `master_frame`（`astrophoto/assets/imports/schemas.py:41-70`），未声明的组合不被接受。
- 角色由类别推导而非手填：`import_attributes` 写 `role=processed` 或 `role=master_frame`（`astrophoto/assets/catalog/rules.py:135-142`）；反向读取按角色还原类别，主帧缺用途报 `RECOVERY_REQUIRED`（`:144-152`）。
- 列表按属性过滤：`role` 属 `AssetProperties` 字段，路由把查询参数收进 `attributes` 后由 `search_assets` 逐条比对（`astrophoto/assets/library/schemas.py:110-113`、`astrophoto/assets/library/queries.py:173-174`）。
- 主帧缺用途时补 `master_type: unknown`（`astrophoto/assets/library/service.py:123-127`）。

## 验收场景

### S1：两类分别入库并在各自列表出现（关联 R1、R2）

- 前置条件：隔离数据根，同一目录存在一份主帧与一份成品。
- 操作与输入：分别以 `asset_type=master_frame` 与 `image_result` 导入，再按 `role=master_frame` 与 `role=processed` 查询。
- 预期结果：两条记录 ID 不同，各自只出现在对应列表；主帧缺用途时读回 `master_type=unknown`。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_photography_library.py::test_copied_image_result_categories_are_separate` → passed。未覆盖：界面分类列表的分页与排序表现。

### S2：同一文件只生成一条记录（关联 R1）

- 前置条件：一份成品文件。
- 操作与输入：以复制方式导入为图像结果，读取分类资源与素材记录。
- 预期结果：只产生一条图像结果记录与一条素材记录，类别与角色映射唯一。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_photography_library.py::test_typed_copy_import_uses_one_image_result_record` → passed。未覆盖：批量导入下的同类断言。

- 2026-12-07 复核（第七阶段 C3）：`uv run pytest -q` 运行本日志两例（`test_copied_image_result_categories_are_separate`、`test_typed_copy_import_uses_one_image_result_record`），与同文件 10 例合并 → 12 passed，退出码 0。需求来源 `docs/domains/assets.md` 已随第六阶段迁移为 `docs/modules/assets.md`，对应段落仍在；界面分页与排序列仍未验收。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-11-22_主帧与图像结果分别入库/log.md`｜本场景建档；无附件搬迁（无单属附件，素材侧 JUnit 与多场景共享）。

## 关键变化

- 2026-11-22（历史）：FR-03/AC-04/AC-05 与 TC-115 确立类别分离与主帧身份。
- 2026-12-06（本轮）：拆出单一场景，复跑类别分离与单一记录两条用例，按已完成归档。
