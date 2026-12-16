# 直传失败帧重试与发布幂等

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：一组直传中某帧失败后只重试未完成帧；重复提交同一幂等键不重复发布，同一键配不同清单返回 `IDEMPOTENCY_CONFLICT`。
- 进度：重试跳过已成功条目并复用已落盘字节，重启后仍可继续完成；幂等键与清单绑定校验在启动阶段执行。
- 剩余工作：无。待决定：无。

## 当前需求
- R1：重试只传输未完成帧，已发布帧不重复写入（已确认，历史 TC-123、AC-10）。
- R2：同一幂等键重复提交不产生第二份素材，已发布字节直接被复用（已确认）。
- R3：同一幂等键配不同清单返回 `IDEMPOTENCY_CONFLICT`，不静默覆盖（已确认）。
- R4：进程重启后按已发布字节继续完成剩余帧，任务最终 `completed`（已确认，历史 TC-116-R2 的重启对照在此收敛）。

## 方案与决策
- 幂等键绑定：`astrophoto/assets/direct_imports/queries.py:33` 的 `job_for_key` 取出既有作业，`astrophoto/assets/direct_imports/service.py:204-208` 在清单不一致时抛 `IDEMPOTENCY_CONFLICT`。
- 重试时逐条目判断已发布状态，命中则跳过读取与写入，只补未完成条目。
- 历史取舍：以「已落盘字节可验证」为准据而非仅以数据库状态为准，避免半提交导致重传。

## 验收场景
### S1：组内一帧失败只重试该帧（关联 R1）
- 前置条件：隔离数据根，一组两帧直传，其中一帧来源变化导致 `SOURCE_CHANGED`。
- 操作与输入：先完成第二帧，再重试失败帧。
- 预期结果：失败帧补齐，已成功帧不重复写入；每帧只有一条位置登记，两帧字节各自正确。
- 当前验证：通过。本轮 `uv run pytest -q tests/integration/test_direct_import.py::test_retry_only_failed_frame_and_recover_after_publish` → **1 passed**，断言位置登记为 2 条、`relative_key` 唯一、字节集合为两帧内容。
- 未覆盖项：多帧（>2）批量失败的部分成功展示未断言。

### S2：重启后复用已发布字节完成（关联 R2、R4）
- 前置条件：同 S1，失败帧随后在 `finish_import` 注入 `DATABASE_INVALID` 再次失败。
- 操作与输入：关闭运行时、重新开库，再提交同一帧。
- 预期结果：恢复流程不再读取来源字节（`no_read` 不得被调用），任务 `completed`，素材可读。
- 当前验证：通过。随 S1 同一用例执行，重启后 `no_read` 断言成立。
- 未覆盖项：`IDEMPOTENCY_CONFLICT` 分支无专项用例（仅静态阅读 `service.py:204-208`）。

## 影响文件
- 2026-12-06｜新增｜.agents/features/completed/feature/2026-11-22_直传失败帧重试与发布幂等/log.md｜单一场景归档记录。

## 关键变化
- 2026-12-06：由旧 Feature `2026-11-22-02-equipment-image-data-integration`（TC-123、TC-116-R2、AC-10）迁出（源场景 SC-L2-25）。判为已完成：重试跳过、字节复用与重启完成三条本轮实测通过；`IDEMPOTENCY_CONFLICT` 列入未覆盖项。

- 2026-12-07：第七阶段复核（主 Agent）复跑本场景引用的用例，合并测试组 220 passed / 1 skipped；场景维持 completed。详见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-assets-import.md`。
