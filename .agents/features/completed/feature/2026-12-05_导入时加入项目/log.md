# 导入时加入项目

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：导入请求可同时指定项目与父路径，素材入库后在同一写事务里建引用；关联失败不撤销导入。
- 当前进度：引用建立在保存点内执行，失败降级为回执字段；三类导入入口共用同一发布路径。
- 剩余工作与待决定：无。范围外：项目引用的唯一性规则见 `2026-12-05_素材跨文件夹项目引用`。

## 当前需求

- R1（已确认，`docs/domains/assets.md:70`）：素材可按 `image_result` 资源引用加入项目，主帧共用素材身份。
- R2（已确认，历史 PRD R1）：导入与管理同一个素材对象，导入时可顺带完成项目归位。
- R3（已确认，`docs/domains/assets.md:68`）：项目服务持有写事务，任一项引用失败整批回滚，但该回滚不应波及已发布素材。

## 方案与决策

- 选择器为 `ProjectTarget`（`astrophoto/assets/imports/schemas.py:115-124`）：`project_id` 与 `project_name` 二选一，另有 `parent_path` 默认 `/`。
- 发布成功后调用 `associate_project`（`astrophoto/assets/imports/intake.py:45-64`），在 `session.begin_nested()` 保存点内按名或按 ID 定位项目并调用 `add_references_in_session`。
- 业务失败被捕获并写成 `{"project_error": {"code": ...}}`，成功写成 `{"project_reference": id}`（同文件 `:62-64`），两者都是回执字段（`schemas.py:204-205`）。
- 发布路径只在回执尚无项目字段时补齐（`astrophoto/assets/imports/service.py:619-620`），避免覆盖直传返回的既有结果。

## 验收场景

### S1：导入同时加入项目（关联 R1、R2）

- 前置条件：已存在一个项目，库中尚无目标素材。
- 操作与输入：提交带项目选择器的导入并读取回执与项目树。
- 预期结果：素材入库并出现在项目指定父路径下；回执含 `project_reference`。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_photography_library.py::test_path_import_project_failure_preserves_source_and_managed_files` → **passed**（定向 7 条用例同批全绿），该用例在失败分支上同时核对来源与受管文件保留。

### S2：项目关联失败不影响导入（关联 R3）

- 前置条件：导入请求指定的项目不存在，或父路径在项目内不存在。
- 操作与输入：提交导入并读取回执、素材列表与文件系统。
- 预期结果：素材与受管文件已落库；回执带 `project_error` 及错误码，不带 `project_reference`；来源原文件未被移动或删除。
- 当前验证：本轮运行同一条集成用例（`test_path_import_project_failure_preserves_source_and_managed_files`）通过，断言来源文件与受管文件均保留，回执分别标注项目失败。
- 未覆盖项：直传导入与图像结果导入的项目关联分支没有独立断言；前端导入面板的失败提示未预览。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-12-05_导入时加入项目/log.md`｜本场景建档。
- 2026-12-06｜无附件搬迁｜—｜无单属附件。

## 关键变化

- 2026-12-05（历史）：导入请求新增项目选择器，把「先导入再拖进项目」合并成一次操作。
- 2026-12-06（本轮）：拆出单一场景，复跑项目失败保留用例通过后按已完成归档。

- 2026-12-07：第七阶段复核（主 Agent）复跑本场景引用的用例，合并测试组 220 passed / 1 skipped；场景维持 completed。详见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-assets-import.md`。
