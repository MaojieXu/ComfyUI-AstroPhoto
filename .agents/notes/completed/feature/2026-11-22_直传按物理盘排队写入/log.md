# 直传按物理盘排队写入

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：同一物理盘上的多个存储位置共用一条写入队列，写入串行且等待可取消；无法确认物理拓扑时保守串行。
- 进度：调度层按物理卷标识分配设备锁，等待中的写者可取消，其他盘不被阻塞；直传与宿主路径导入共用同一协调。
- 剩余工作：无。待决定：无。

## 当前需求
- R1：同盘位置的写入按物理设备串行，异盘可并行（已确认，`docs/domains/storage.md`「同一物理盘上的位置共用写入队列；无法确认物理拓扑时采用串行」）。
- R2：等待写入的请求可取消，取消后其他盘的写入继续推进（已确认，历史 TC-113-R1）。
- R3：磁盘或工作区自身的错误按实际错误报告，不能伪装成排队状态（已确认）。
- R4：浏览器文件流与宿主路径导入共用同一物理盘协调（已确认）。

## 方案与决策
- 物理盘身份用卷标识而非盘符计算：`astrophoto/storage/paths.py:60-78`。
- 调度器按共享卷预算与物理设备锁分配目标，无法判定拓扑的路径归入同一锁：`astrophoto/storage/import_planner.py:79-137`。
- 等待写者可取消，释放后由下一个写者接续：`astrophoto/storage/import_planner.py:241-297`。
- 历史取舍：不以「盘符不同」判定并行，避免同一物理盘两个分区并行写；该决定沿用至今。

## 验收场景
### S1：同盘两路写入串行、可取消、异盘推进（关联 R1、R2）
- 前置条件：同一物理盘上的两个位置或无法确认拓扑的配置；两路并发导入。
- 操作与输入：先提交一路占住设备锁，再提交第二路；对等待中的第二路执行取消。
- 预期结果：第二路等待而非并行写入；取消后立即返回且第一路继续；异盘请求不被阻塞。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_import_planner.py` → **15 passed**，其中共享卷预算、共享设备锁、等待可取消与释放后接续四个用例直接覆盖。
- 未覆盖项：真实双物理盘的吞吐对比未执行（归档中即为 Blocked）。

### S2：浏览器上传与宿主路径导入共享协调（关联 R4）
- 前置条件：隔离数据根，同盘已有在途导入。
- 操作与输入：同盘再发起浏览器直传，随后取消在途导入。
- 预期结果：直传等待同盘写入释放后继续完成，字节一致；导入任务的恢复与取消可见。
- 当前验证：通过。本轮 `uv run pytest -q tests/integration/test_photography_library.py::test_same_disk_imports_queue_resume_and_cancel tests/integration/test_photography_library.py::test_browser_upload_waits_for_another_import_on_same_disk` → **2 passed**。
- 未覆盖项：真实宿主界面里的排队提示与取消按钮未验（属前端 lane）。

## 影响文件
- 2026-12-06｜新增｜.agents/features/completed/feature/2026-11-22_直传按物理盘排队写入/log.md｜单一场景归档记录。

## 关键变化
- 2026-12-06：由旧 Feature `2026-11-22-02-equipment-image-data-integration`（TC-113-R1、TECH 多盘段、DEV 排队实测）迁出（源场景 SC-L2-21）。判为已完成：调度单测与两级集成用例本轮全部通过，排队、取消、接续三条断言齐全。

- 2026-12-07：第七阶段复核（主 Agent）复跑本场景引用的用例，合并测试组 220 passed / 1 skipped；场景维持 completed。详见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-assets-import.md`。
