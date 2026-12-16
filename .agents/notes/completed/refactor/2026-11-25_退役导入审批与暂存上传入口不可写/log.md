# 退役导入审批与暂存上传入口不可写

## 当前状态

- 状态：已完成（completed／refactor）。开发期审批、暂存上传与会话类入口已退役，写入请求被拒绝。
- 目标：退役路径不能落库，现行引用导入与直传链路保持可用。
- 剩余工作：无。
- 待决定事项：无。

## 当前需求

- R1（已确认，来源 2026-11-25-05-docs-reorganization 的 FR-chat1-003 AC-02、AC-04）：退出开发期审批、暂存上传、拍摄会话 CRUD 及重复素材入口；设备和组合写入只接收有效字段。
- R2（已确认，来源 2026-11-25-06-v1-legacy-remediation 的 FR-chat1-001 AC-04）：删除废弃代码后所有调用方、配置、测试与文档同步，不留下双入口。

## 方案与决策

- 退役对象：`/library/import-requests`、`/library/approvals`、`/library/uploads` 与 `assets/import` 的 uploads 字段、`/library/sessions` 与 `/assets/<id>/sessions`、独立 `GET /assets` 与 `GET /assets/<id>/availability`。
- 保留对象：`/library/catalog-import`、`/library/direct-imports`、`/assets/import` 的引用导入、预检与任务恢复。
- 旧通配分支不得落到其他写操作；这条约束来自评审对路由顺序的检查，测试断言写入被拒而不是返回码形状。

## 验收场景

### S1：退役路由与旧导入字段无法写入

- 前置条件：隔离数据根与已启动的宿主应用。
- 操作与输入：运行 `tests/integration/test_photography_library.py::test_retired_library_routes_and_import_fields_cannot_write`。
- 预期结果：退役路径与被移除的 uploads 字段请求均不能写入，数据库记录不变；现行导入路径仍可成功。
- 当前验证：本轮实际运行该用例与三条 canonical 字段用例合并执行，4 passed。未覆盖项：真实宿主对未知路径的返回码形状（历史记录为 405，测试环境可能为 404），不为制造 404 重新注册旧接口。

## 影响文件

- 2026-11-25｜删除｜`astrophoto/assets/uploads.py`｜旧暂存上传实现。
- 2026-11-25｜修改｜`astrophoto/api/{assets,catalog,library,routes}.py`、`astrophoto/assets/{imports,catalog,projects}.py`、`frontend/src/api/assets.ts`、`mcp/src/astrophoto_mcp/tools/{catalog,projects}.py`｜退役入口与旧字段的调用方同步。
- 2026-12-06｜新增｜`.agents/features/completed/refactor/2026-11-25_退役导入审批与暂存上传入口不可写/log.md`｜承接 FR-chat1-003 AC-02／AC-04 的退役场景。

## 关键变化

- 2026-11-25：用户确认 v1 不为开发期接口与库提供兼容，同日按处置清单退役四类入口。
- 2026-11-25：评审复现「字段被接受但未消费」后改为在执行前拒绝，文件与登记均保留。
- 2026-12-06：拆出本场景，判定 completed 依据是本轮 HTTP 用例通过。

- 2026-12-07：第七阶段复核（主 Agent）复跑本场景引用的用例，合并测试组 220 passed / 1 skipped；场景维持 completed。详见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-assets-import.md`。
