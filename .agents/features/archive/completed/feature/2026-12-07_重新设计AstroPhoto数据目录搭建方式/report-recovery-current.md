# 数据目录恢复与中断覆盖核查

## 范围

对照验收清单 B、F、G，核查现有初始化、恢复、重建、导入及关闭的测试入口。本报告为源码与既有自动化测试核查，不表示完整故障矩阵已通过。

## 可复现结果

- `.venv\Scripts\python.exe -m pytest tests/backend/test_storage_reset.py -q -k "interrupted_new_workspace or failed_copy or interrupted_copy or interrupted_cutover or interrupted_rebuild"`：5 passed，17 deselected。用例涉及新工作区重建中断、复制失败、切换前备份和重复重建，故障主要通过 monkeypatch 注入，使用临时根和真实文件。
- `.venv\Scripts\python.exe -m pytest tests/backend/test_storage_lifecycle_recovery.py -q`：33 passed。涵盖数据库恢复、WAL、工作区身份、sidecar 竞争及快照发布中断；使用临时数据库，部分故障和竞争通过 monkeypatch 注入。
- reset + 恢复 + HTTP reset 组合，以及 `test_direct_import.py` 的故障筛选，运行期间均长期无新输出，手动中断，未得到 pytest 完成汇总，不能记作通过或失败。未定位停止在哪个用例。

## 已有测试入口和具体缺口

- B03/B04/B05：`tests/backend/test_storage_init.py` 中 `test_initialize_closes_bundle_and_workers_if_recovery_fails`、`test_failed_initialization_and_cleanup_keep_root_locked_until_worker_stops`、`test_catalog_write_and_cleanup_failure_keep_root_locked` 覆盖部分失败与资源关闭；尚未逐个建立所有目录创建、配置发布、数据库打开、组件注册、恢复、就绪切换前后的证据映射。
- F02/F03：`tests/integration/test_direct_import.py` 有 `test_stage_cleanup_failure_preserves_original_error_and_recoverable_marker`、`test_staged_file_identity_rollback_cleans_unregistered_bytes`、`test_publish_commit_error_does_not_delete_published_file`、`test_startup_reconciles_partial_stage_and_interrupted_cancel` 等场景；本轮组合未完成，尚未逐一映射创建、写入、校验、发布、登记及标记清理前后边界，更未证明全部边界有真实进程中断。
- G01/G03：`tests/backend/test_node_results.py` 包含 `test_normal_close_clears_every_node_result_and_next_open_starts_empty`、`test_close_refuses_to_clear_a_node_result_that_is_still_being_read`；本轮未重跑这些用例，不能依此声明当前通过。
- G02/G05：`tests/backend/test_node_results.py::test_open_clears_node_results_left_by_an_abnormal_exit` 使用子进程异常退出后重开，提供代表性进程异常退出测试；尚无证据证明每个关键持久边界及恢复期间再次异常退出均以真实子进程终止覆盖。
- Windows 真实只读卷、权限拒绝、磁盘满、跨卷及所有平台的真实硬中断，不能由 monkeypatch 测试推断已覆盖。

## 待继续

1. 单独定位并重跑被中断的 direct import 和 HTTP reset 筛选，记录卡住的具体用例及原因。
2. 按每个实际持久边界列出已有测试、故障点、执行结果与缺口；补测前检查并行 Agent 的相关工作。
3. 本报告未修改业务源码及测试。真实宿主、真实断电和用户界面未验证。

## 隔离 HTTP 补跑（排除沙箱回环限制）

- 使用允许回环访问的环境重跑直传故障筛选，21 passed，39 deselected。覆盖部分暂存清理、身份提交、数据库提交、发布及启动对账的替身注入；不能等同真实进程硬中断。
- reset + 数据库恢复 + HTTP reset 组合：57 passed、2 skipped、1 failed。稳定复现 `tests/integration/test_storage_reset.py::test_http_reset_refuses_active_work_and_keeps_the_runtime_ready`：用例创建 queued 的 `migration` 操作后请求重置，预期 HTTP 423 而实际 202；随后测试清理时 `runtime.storage` 为 None，出现次生 AttributeError。需要核实 `migration` 与当前已移除搬迁能力及重置契约的关系，不能仅凭失败归因于产品缺陷或旧测试。
- 独立重跑导入恢复：暂存清理/身份回滚/目录意图回滚 3 passed，启动对账 2 passed，非 HTTP 发布提交失败 2 passed，HTTP 发布提交失败 1 passed。这些结果与 21 项筛选有重叠，不能相加为独立总量。
- 先前沙箱内无最终结果的 HTTP 组合已在上述允许回环的环境复跑；较早中断的运行不计入通过数。
- 失败定位：astrophoto/storage/reset.py:52 的活动任务查询仅筛选 kind == "import"，失败用例构造的是 kind == "migration"。需进一步核对其他真实在途操作与当前重置契约后再修正行为或测试。

- 后续处理：旧 migration 任务构造改为当前生产的 import，重跑 reset / lifecycle recovery / HTTP reset 三文件 58 passed、2 skipped；详见 report-03-reacceptance.md。
