# 直传中断暂停与暂存恢复

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：浏览器上传中断或宿主重启后任务显示为「已暂停」且只保护尚待恢复的写入；用户重选原文件可续传，重启时按可验证的文件身份恢复或重建暂存。
- 进度：无活动传输时任务进入 `paused`；重新选择原文件后从暂存继续；启动对账处理上次中断的暂存、发布与取消记录。
- 剩余工作：无。待决定：无。

## 当前需求
- R1：任务在没有文件传输时显示为「已暂停」，界面文案与状态一致（已确认，`docs/domains/storage.md:57-59`）。
- R2：已暂停任务中仅尚待恢复的写入保护相关位置，其余位置可被其他操作使用（已确认）。
- R3：用户重新选择原文件可继续上传，不重新预检、不新建素材身份（已确认）。
- R4：开库核对上次中断的暂存、发布与取消记录，按可验证的文件身份恢复；无法核对时重建暂存（已确认，历史 REVIEW-001 F-01/F-03/F-04 的整改结论）。

## 方案与决策
- 任务状态与写入意图分离：`astrophoto/assets/direct_imports/service.py:226-240` 在无在途传输时置 `paused`，只登记待恢复写入。
- 暂存释放与重建：启动对账发现发布检查点缺失时，由浏览器重新提供字节后完成发布。
- 历史审查基线：`REVIEW-001` 的 F-01（暂停语义）、F-03（暂存归属）、F-04（重启对账）是本场景原始判据，随本目录 `evidence/` 保存；`REMEDIATION_INPUTS.json` 是整改批次的文件与摘要清单。

## 验收场景
### S1：中断后任务暂停并释放暂存（关联 R1、R2）
- 前置条件：隔离数据根，已启动一路浏览器直传。
- 操作与输入：中断浏览器文件流，不再上传。
- 预期结果：任务 `phase=paused`，暂存占用被释放，仍待恢复的写入保留位置保护。
- 当前验证：通过。本轮 `uv run pytest -q tests/integration/test_direct_import.py::test_abandoned_browser_stream_pauses_and_releases_staging` → **1 passed**。
- 未覆盖项：任务框「已暂停」文案的真实宿主显示未验（前端 lane）。

### S2：发布检查点缺失时由浏览器重建暂存（关联 R4）
- 前置条件：直传作业存在但数据库发布检查点缺失，文件中残留 `writing` 标记。
- 操作与输入：重新提供原文件字节继续上传。
- 预期结果：以新暂存完成发布，素材可读，任务 `phase=completed`。
- 当前验证：通过。本轮 `uv run pytest -q tests/integration/test_direct_import.py::test_missing_publication_checkpoint_restages_from_the_browser` → **1 passed**。
- 未覆盖项：真实宿主重启后的对账未验（归档 RUN 环境只是历史证据）。

## 影响文件
- 2026-12-06｜新增｜.agents/features/completed/feature/2026-11-22_直传中断暂停与暂存恢复/log.md｜单一场景归档记录。
- 2026-12-06｜搬入｜evidence/REVIEW-001.txt｜审查台账，F-01/F-03/F-04 原始判据（全仓唯一）。
- 2026-12-06｜搬入｜evidence/REVIEW_INPUTS.json｜审查输入快照，工作树不可复现。
- 2026-12-06｜搬入｜evidence/REMEDIATION_INPUTS.json｜整改批次文件与摘要清单。

## 关键变化
- 2026-12-06：由旧 Feature `2026-11-22-02-equipment-image-data-integration`（AC-27、REVIEW-001 F-01/F-03/F-04、TECH 直传暂停段）迁出（源场景 SC-L2-22）。判为已完成：暂停语义与暂存重建本轮各有专用用例通过，界面文案留在未覆盖项。

- 2026-12-07：第七阶段复核（主 Agent）复跑本场景引用的用例，合并测试组 220 passed / 1 skipped；场景维持 completed。详见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-assets-import.md`。
