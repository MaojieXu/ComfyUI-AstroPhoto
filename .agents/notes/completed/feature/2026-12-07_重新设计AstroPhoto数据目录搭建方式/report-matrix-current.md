# 数据目录验收清单现状核查

## 范围与方法

只读对照验收清单、当前源码和现有测试名称，更新清单中过时决定。本次没有运行测试，以下测试是待复核的候选证据，不表示测试通过或完整覆盖对应编号；历史执行结果见 [report-02.md](report-02.md)。后续逐项记录测试节点、环境、执行结果与缺口。

## 已确认口径

- E01 默认值改为 200 GiB。当前 `astrophoto/storage/initializer.py` 的 `DEFAULT_CACHE_LIMIT_GIB` 为 200，首建、配置恢复和重建分别引用它。报告中的 20 GiB 是当时的真实记录，保留为历史。待通过首建、恢复、重建和既有自定义配置测试确认。
- E03 未知大小外部程序写入允许在发布前短暂超限，发布前通过既有错误通道报告，并保留上一成功结果。现有 `tests/backend/test_node_results.py::test_node_cache_budget_preserves_previous_result_and_releases_failed_staging` 使用 monkeypatch 模拟小预算，可作为候选证据；实际错误通道、外部程序与各节点覆盖仍需核实。
- I05 执行节奏改为业务实现先做最小连通测试，Feature 提交前扩充适用的完整业务、异常和边界测试，依据项目 AGENTS.md 与 Feature Lifespan 当前规则。

## 按场景组核对

| 编号 | 已定位的候选证据 | 仍需核实 |
| --- | --- | --- |
| A01–A12 | `tests/backend/test_data_root_layout.py`、`tests/backend/test_storage_init.py`、`tests/integration/test_storage_init.py`、`mcp/tests/runtime/logging/test_log_handover.py` | 逐编号对应入口、跨进程锁、环境变量、路径安全与失败场景；特别区分真实权限、只读卷和故障注入。 |
| B01–B07 | `tests/backend/test_data_root_layout.py` 的声明、冲突及分阶段用例；`tests/backend/test_storage_init.py` 的 Bundle 关闭、初始化/恢复失败及资源锁用例 | 每个组件及持久边界的失败、恢复顺序和异常清理是否完整。 |
| C01–C08 | `tests/backend/test_node_cache_identity.py`；[report-02.md](report-02.md) 的真实宿主 API 注入 | 前端真实画布刷新后执行、嵌套子图及缺失元数据；真实浏览器执行不能由 API 注入替代。 |
| D01–D08 | `tests/backend/test_node_results.py` 的发布失败保留、读取租约、异常退出回收和预算用例 | 文件替换、并发、失败边界与不同输出类型逐项覆盖情况。 |
| E01–E07 | `astrophoto/storage/initializer.py` 默认常量；`tests/backend/test_node_results.py` 预算用例；`tests/backend/test_storage.py` 位置额度与预留用例 | 首建/恢复/重建的 200 GiB、新旧结果与超限错误、真实磁盘不足、配额降低后的现行契约。 |
| F01–F09 | `tests/integration/test_storage_init.py::test_unscheduled_import_receipt_survives_abrupt_process_exit`；导入与恢复相关测试需继续定位 | 各个暂存、文件发布、数据库事务和恢复边界的前后中断及来源租约；不要以一个测试证明全部场景。 |
| G01–G05 | `tests/backend/test_node_results.py::test_normal_close_clears_every_node_result_and_next_open_starts_empty`、`test_open_clears_node_results_left_by_an_abnormal_exit`、`test_close_refuses_to_clear_a_node_result_that_is_still_being_read` | 用户界面刷新后的实际执行、各关键点重复终止、不同平台锁与清理故障。 |
| H01–H06 | `mcp/tests/runtime/logging/test_log_handover.py` 覆盖缓冲、交接、失败重试、上限和子进程终止等候选场景 | 日志 7 天、100 MiB、5 MiB 实际边界及并发保护，失败对开库的影响。 |
| I01–I07 | 当前 AGENTS.md 和 Feature Lifespan 测试阶段规则；[report-02.md](report-02.md) 为历史结果 | 按各编号逐条填写命令、节点、当前结果和环境；旧结果不可替代本次复验。 |

## 待处理

- `log.md` 当前状态和较早方案段含“尚未实施”、旧环境变量及 20 GiB 等历史说法，主负责人需按时间标明历史与现行决定。
- 本报告没有覆盖真实 8188 宿主、用户预览、真实 Siril、真实只读卷、跨卷或硬中断矩阵；这些均未在本次核查执行。
- `acceptance-matrix.md` 保持场景设计清单，除 E01、E03、I05 的已确认口径外未擅自改变需求；逐条验收状态待执行者根据实际证据填写。
