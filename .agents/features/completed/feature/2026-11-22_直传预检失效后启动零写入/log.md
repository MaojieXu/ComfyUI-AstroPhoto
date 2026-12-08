# 直传预检失效后启动零写入

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：预检完成后若设置修订号变化或预览过期，启动直传必须失败且不产生任何写入副作用。
- 进度：启动阶段重新核对设置修订号与预览有效期，两种失效都直接报错；作业行、资产与暂存均未建立。
- 剩余工作：无。待决定：无。

## 当前需求
- R1：设置修订号与预览记录不一致时报 `REVISION_CONFLICT`（已确认，历史 TC-118、AC-19）。
- R2：预览过期时报 `PREVIEW_EXPIRED`（已确认）。
- R3：两种失效都不得新建素材、不得留下暂存文件、不得留下作业行（已确认，「零写入」是该场景核心断言）。

## 方案与决策
- 预览有效期在写入时固定为 1800 秒：`astrophoto/assets/direct_imports/service.py:189-193`。
- 启动先校验设置修订号与有效期再落作业：`astrophoto/assets/direct_imports/service.py:200-214`。
- 宿主路径导入入口沿用同一校验收敛：`astrophoto/assets/imports/service.py:284-287`。
- 历史取舍：校验放在启动而不只在预检，避免预检与启动之间的设置变更导致落到旧位置。

## 验收场景
### S1：修订号变化启动报冲突且零写入（关联 R1、R3）
- 前置条件：隔离数据根，已完成一次直传预检。
- 操作与输入：把存储设置修订号 +1 后用原预览启动。
- 预期结果：报 `REVISION_CONFLICT`；无素材、无暂存文件、无作业行。
- 当前验证：通过。本轮 `uv run pytest -q tests/integration/test_direct_import.py::test_preview_expiry_and_revision_conflict_leave_no_job` → **1 passed**，同一用例含过期变体与「无作业行」断言。
- 未覆盖项：真实宿主设置页改容量后触发的同路径未验（前端 lane）。

### S2：预览过期启动报错且零写入（关联 R2、R3）
- 前置条件：同 S1，把预览过期时间改到过去。
- 操作与输入：用过期预览启动。
- 预期结果：报 `PREVIEW_EXPIRED`；同样零资产、零暂存、无作业行。
- 当前验证：通过。随 S1 同一用例执行。
- 未覆盖项：有效期边界值本身未单列用例。

## 影响文件
- 2026-12-06｜新增｜.agents/features/completed/feature/2026-11-22_直传预检失效后启动零写入/log.md｜单一场景归档记录。

## 关键变化
- 2026-12-06：由旧 Feature `2026-11-22-02-equipment-image-data-integration`（TC-118、AC-19）迁出（源场景 SC-L2-24）。判为已完成：两种失效路径同一用例覆盖且零写入断言齐全，与本轮实测一致。

- 2026-12-07：第七阶段复核（主 Agent）复跑本场景引用的用例，合并测试组 220 passed / 1 skipped；场景维持 completed。详见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-assets-import.md`。
