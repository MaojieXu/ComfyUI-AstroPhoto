# 项目删除影响令牌绑定目标

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：删除项目或非空文件夹前必须提交影响预览令牌；令牌绑定目标与子树成员版本，确认期间内容变化时拒绝写入。
- 当前进度：令牌由目标与成员版本计算，写事务内复核；本轮复跑通过。
- 剩余工作与待决定：无。
- 范围外：从项目移除单个素材引用（属引用场景）、批量引用原子回滚（已有归档场景）。

## 当前需求

- R1（已确认，历史 PRD 项目组织规则）：删除非空文件夹或项目先展示受影响文件夹与素材引用数量，经用户确认后删除相应结构及引用，保留素材库记录与实际文件。
- R2（已确认，历史 TECH 项目段）：侧栏与 MCP 对项目和非空目录删除统一提交影响预览令牌，写事务校验当前范围。
- R3（现行，`docs/api/http/contracts.md`）：影响令牌为不透明值原样回传，过期返回 `REVISION_CONFLICT`。

## 方案与决策

- 令牌由项目 ID、目标节点 ID 与修订号、按 `(id, revision, parent_id, kind, resource_id)` 排序的成员列表计算 SHA-256（`astrophoto/assets/projects/service.py:81-86`）。
- 影响回执同时给出文件夹与引用数量（`astrophoto/assets/projects/tree.py:impact`），客户端展示后回传令牌。
- 成员数量不变但子树内容变化时令牌同样失效，避免「数量相同即放行」。
- 来源为 2026-11-24 源 Feature 的 DEV-102/109/111 与 PRD、TECH；属历史决策。

## 验收场景

### S1：影响令牌绑定目标与成员版本（关联 R1、R2、R3）

- 前置条件：临时数据根，一个含嵌套文件夹与素材引用的项目。
- 操作与输入：读取影响令牌；删除一个引用并新增另一个引用使数量不变；用旧令牌提交删除。
- 预期结果：旧令牌被拒并返回 `REVISION_CONFLICT`，项目树保持原状；重新读取令牌后删除成功，素材库记录与文件保留。
- 当前验证：本轮运行 `uv run pytest -q tests/backend/test_projects.py::test_impact_and_pagination_bind_target_identity tests/integration/test_unified_asset_removal.py::test_deletion_impact_tracks_project_changes`，与同批 14 项一并 **passed**。
- 未覆盖项：侧栏与 MCP 各自提交令牌的界面流程；真实宿主下并发确认。

- 2026-12-07 复核（第七阶段 C3）：`tests/backend/test_projects.py::test_impact_and_pagination_bind_target_identity` 在 19 passed 批次中通过，`tests/integration/test_unified_asset_removal.py::test_deletion_impact_tracks_project_changes` 在 20 passed 批次中通过，退出码 0。令牌失效目前只在受影响数量变化时断言，“数量不变而子树变化”无用例。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-11-24_项目删除影响令牌绑定目标/log.md`｜单一场景归档。
- 2026-12-06｜移动｜`evidence/mcp.xml`｜原 `assets/test-runs/DEV-111/mcp.xml`，70 tests / 0 failures 的进程内 MCP 回归（DEV-111 批次，覆盖项目工具）。
- 2026-12-06｜新增｜`evidence/backend-DEV-111-redacted.xml`｜由 `assets/test-runs/DEV-111/backend.xml` 生成脱敏副本，两条跳过消息中的本机账户路径替换为 `<repo>`；原件未复制。

## 关键变化

- 2026-11-24：DEV-102 引入删除影响令牌，DEV-109 验证等量变更后旧令牌失效，DEV-111 用同一令牌规则覆盖侧栏与 MCP。
- 2026-12-06：本场景自旧 Feature `2026-11-24_素材设备与存储整合` 的 S5/S7 中拆出（来源目录 `2026-11-24-03-asset-equipment-storage-integration`）。
- 2026-12-06：本轮复跑通过，判 completed。被脱敏原件 `backend.xml` 的 SHA-256 前 16 位 `3630517dfab5da16`，`mcp.xml` 为 `0419d0406a72a2a6`。
