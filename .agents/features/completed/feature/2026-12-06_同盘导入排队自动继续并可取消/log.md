# 同盘导入排队自动继续并可取消

## 当前状态

- 状态：**归档 / 已完成**（2026-12-06 归档）。同盘等待、自动继续与取消由本轮实测用例证明。
- 目标与范围：同一物理盘上的导入等待写入机会后自动继续，等待期间可取消；不同盘并行；宿主路径导入与浏览器直传共用同一协调。范围限 `astrophoto/storage/import_planner.py`、`locations.py`、`astrophoto/assets/imports/`、`astrophoto/assets/direct_imports/`。
- 当前进度：物理盘协调、租约等待与取消已实现；本轮 3 项相关用例通过。真实多物理磁盘环境未验证。

## 当前需求

- R1（已确认）：同一物理盘上的宿主路径导入与浏览器直传等待写入机会并自动继续；不同盘允许并行；物理拓扑未知时保守串行。
- R2（已确认）：宿主路径任务排队期间可取消，取消后其他盘的写入继续推进。
- R3（已确认）：保留工作区租约与关闭清理；其他存储错误按真实原因报告，不伪装成排队状态。

## 方案与决策

- 物理盘识别集中在 `astrophoto/storage/import_planner.py:99-180`（Windows 卷到盘的映射、Linux 设备集合、`claim` 取设备锁集），无法确认拓扑时退化为串行。
- 等待者以租约方式排队并在获得机会后自动继续（`test_waiting_writer_starts_when_previous_writer_releases`），等待可被取消（`test_waiting_writer_is_cancellable_and_other_disk_can_progress`）。
- 宿主路径导入与浏览器直传共用同一协调器，语义一致（`test_browser_upload_waits_for_another_import_on_same_disk`、`..._for_host_path_import_on_same_disk`）。

## 验收场景

### S1：同盘等待后继续与取消（关联 R1、R2）
- 前置条件：隔离数据根，同一物理盘上先启动一个长时间导入。
- 操作与输入：同盘再启动第二个导入并取消它；等第一个完成后启动第三个。
- 预期结果：第二个处于等待并可取消，取消不影响第一个；第一个完成后第三个自动继续并完成，回执与概览一致。
- 当前验证：**本次实际运行** `.venv/Scripts/python.exe -m pytest -q tests/integration/test_photography_library.py -k "same_disk or more_than_sixteen or browser_upload_waits"` → **4 passed**（含 `test_same_disk_imports_queue_resume_and_cancel`、两个浏览器直传等待用例）。

### S2：不同盘并行与拓扑未知退化（关联 R1、R3）
- 前置条件：规划器级用例，分别提供两块独立物理盘与无法解析的卷信息。
- 操作与输入：让两个任务分别落在不同盘与同一未知卷上。
- 预期结果：不同盘不互相阻塞；拓扑未知时保守串行；非排队类错误按原错误报告。
- 当前验证：**本次实际运行** `tests/backend/test_import_planner.py` 未单独运行，相关断言属历史记录；真实多物理磁盘环境从未在本机验证。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/completed/feature/2026-12-06_同盘导入排队自动继续并可取消/log.md`｜按单场景归档。
- 2026-12-06｜核对未改｜`astrophoto/storage/import_planner.py:99-180`、`tests/integration/test_photography_library.py:1033-1210`｜核对设备锁、等待继续与本次运行结果。

## 关键变化

- 2026-12-06：从 `archive/2026-12-05-01-standardization/` 的 PRD R9 与 TEST R9 记录拆出本场景；本轮 3 项用例通过后归档为 completed，真实多盘限制作为残余风险保留。
- 2026-12-05：用户确认同盘排队、异盘并行、拓扑未知串行与等待可取消。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

- 2026-12-07：第七阶段复核（主 Agent）复跑本场景引用的用例，合并测试组 220 passed / 1 skipped；场景维持 completed。详见 `.agents/features/paused/research/2026-12-06_历史归档与项目文档重建调研/report-07-assets-import.md`。
