# 单一 canonical 导入类型与非法角色拒绝

## 当前状态

- 状态：已完成（completed／refactor）。导入类型在请求、回执、目录与 MCP 中同名同值，旧别名与非法角色被拒绝。
- 目标：同一概念在 HTTP、MCP、前端与文档中只有一个名称；缺失角色或非法角色不被静默降级。
- 剩余工作与待决定事项：无。

## 当前需求

- R1（已确认，D4，来源 2026-11-25-06-v1-legacy-remediation）：每个概念只保留一个 canonical API 名，清理 `asset_id`／`output_id`、`asset_type`／`result_type`、`type`／`master_type` 等同义别名，同步 HTTP、MCP、前端、文档与测试。
- R2（已确认，来源 2026-11-25-05-docs-reorganization 的 FR-chat1-002 AC-02）：逐接口契约不伪造字段，无法确认的信息标缺口。

## 方案与决策

- 输出统一 `asset_type`（值域 subframe_collection／video／image_result／master_frame）与 `master_type`；导入请求同样使用这两个名字，`result_type` 不再作为请求字段。
- 导入计划内冻结一次最终类型，属性、回执与目录条目复用该值；`image_result_type` 严格读取 role，缺失或非法即报错，不再默认 master_frame。
- 模型列名到属性名的映射（`catalog.CAPTURE`）保留并改名，属正确映射而非旧字段别名。

## 验收场景

### S1：导入只返回 canonical 类型且回执与目录一致

- 前置条件：隔离数据根与宿主应用。
- 操作与输入：运行 `tests/integration/test_photography_library.py::test_image_result_import_uses_one_asset_type_and_rejects_invalid_roles`。
- 预期结果：默认与显式分类都只出现 asset_type／master_type；提交旧字段返回 422；非法 role 的编辑与收录被拒绝且目录仍可读。
- 当前验证：本轮实际运行，与其他三条选择器合并 4 passed。未覆盖项：SQLite 直插的旧记录（本轮不构造）。

### S2：维护脚本使用 canonical 校准字段

- 前置条件：仓库生成器产出的合成夹具可用。
- 操作与输入：运行 `tests/integration/test_photography_library.py::test_fixture_import_plans_calibration_master_with_canonical_field`。
- 预期结果：脚本计划提交 master_type 时预检 200、单文件无错误；替换为旧 type 时 422。
- 当前验证：同一批 4 passed 中包含本用例。未覆盖项：真实夹具落盘后的完整导入流程。

## 影响文件

- 2026-11-25｜修改｜`astrophoto/api/catalog.py`、`astrophoto/assets/{catalog,imports,library,projects}.py`、`mcp/src/astrophoto_mcp/tools/{catalog,catalog_client,projects}.py`、`frontend/src/features/assets/{ImportAssets,CatalogEditor,CatalogDetails,CatalogCalibration}.vue`、`scripts/import_library_test_assets.py`｜canonical 字段与角色校验。
- 2026-11-25｜修改｜`docs/api/http/{contracts,catalog-contracts}.md`、`docs/api/mcp/contracts.md`、`docs/domains/assets.md`｜契约与文档同步。
- 2026-12-06｜新增｜`.agents/features/completed/refactor/2026-11-25_单一canonical导入类型与非法角色拒绝/log.md`｜承接 F-chat1-009／010／020 与两轮评审的命名分叉。

## 关键变化

- 2026-11-25：D4 确定单名契约；两轮评审分别指出取值分叉与请求／响应命名分叉，第四轮又发现维护脚本仍发旧 type，改为 master_type 后以真实生成夹具复测。
- 2026-12-06：拆出本场景，判定 completed 依据是本轮 4 个定向用例通过。

- 2026-12-07：第七阶段复核（主 Agent）复跑本场景引用的用例，合并测试组 220 passed / 1 skipped；场景维持 completed。详见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-assets-import.md`。
