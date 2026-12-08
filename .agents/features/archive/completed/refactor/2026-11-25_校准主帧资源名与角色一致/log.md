# 校准主帧资源名与角色一致

## 当前状态

- 状态：已完成（completed／refactor）。校准主帧在素材列表与详情返回稳定资源名，改角色导致分类矛盾的编辑被拒绝。
- 目标：`catalog_resource` 只返回稳定资源名，不泄漏 ORM 表名；校准主帧与普通主帧的分类不互相矛盾。
- 剩余工作与待决定事项：无。

## 当前需求

- R1（已确认，D4，来源 2026-11-25-06-v1-legacy-remediation）：`catalog_kind` 暴露内部表名的问题改为稳定资源名，前端据稳定名路由。
- R2（已确认，FR-chat1-002 AC-01／AC-03）：同一概念一个名称，内部列名到传输名的映射保留且命名准确。

## 方案与决策

- 资源名取值 subframe_collection／video／image_result／calibration_master，映射单一存放于目录模型常量，由目录与素材两个服务共用，避免两处各写一份。
- 素材查询优先命中校准主帧模型，使校准主帧的 `catalog_resource` 为 calibration_master；普通主帧保持 image_result。
- 素材编辑事务内校验最终 role 与校准登记的一致性，需要改分类时走目录编辑流程；读取端仍对实际损坏数据报错。

## 验收场景

### S1：校准主帧按稳定资源名打开

- 前置条件：数据根内存在带校准登记的素材。
- 操作与输入：运行 `tests/integration/test_photography_library.py::test_unified_calibration_master_import_binding_and_edit`；前端运行 `frontend/tests/components/AssetsLibrary.test.ts`。
- 预期结果：素材列表与详情返回 `catalog_resource=calibration_master`，前端打开校准详情；目录改用途后普通主帧回到 image_result。
- 当前验证：本轮实际运行该集成用例（与三条同类用例合并 4 passed）；前端 `vitest run tests/components/AssetsLibrary.test.ts` 89 passed。未覆盖项：真实宿主界面。

### S2：改角色造成分类矛盾时被拒绝

- 前置条件：同上，素材已登记为校准主帧。
- 操作与输入：PATCH 素材 attributes.role 改为 processed。
- 预期结果：返回 422，属性与修订不变，两类详情与筛选保持一致。
- 当前验证：包含在 S1 同一用例的断言中，本轮通过。未覆盖项：绕过接口直接改库的旧记录。

- 2026-12-07 复核（第七阶段 C3）：`test_unified_calibration_master_import_binding_and_edit` 通过（12 passed 批次），`pnpm -C frontend exec vitest run tests/components/AssetsLibrary.test.ts` → 89 passed，退出码 0；断言 `catalog_resource=calibration_master`、角色改 `processed` 返回 `INVALID_REQUEST` 且属性与分类修订不变。前端为无头 Chromium 用例，不是真实宿主预览。

## 影响文件

- 2026-11-25｜修改｜`astrophoto/assets/library.py`、`astrophoto/assets/catalog.py`、`astrophoto/database/catalog_models.py`、`frontend/src/features/assets/{AssetsPanel,CatalogDetails,CatalogProjects}.vue`｜资源名与角色校验。
- 2026-11-25｜修改｜`tests/integration/test_photography_library.py`、`frontend/tests/components/AssetsLibrary.test.ts`、`docs/api/http/contracts.md`｜回归与契约。
- 2026-12-06｜新增｜`.agents/features/archive/completed/refactor/2026-11-25_校准主帧资源名与角色一致/log.md`｜承接 F-chat1-012／020 与 chat6-F02、chat7-F02。

## 关键变化

- 2026-11-25：评审指出 `catalog_kind` 泄漏表名，改为稳定资源名；随后两轮评审分别发现资源名恒为 image_result 与角色漂移，实施后素材列表与详情均返回 calibration_master。
- 2026-12-06：拆出本场景，判定 completed 依据是本轮集成与 Chromium 用例通过。
