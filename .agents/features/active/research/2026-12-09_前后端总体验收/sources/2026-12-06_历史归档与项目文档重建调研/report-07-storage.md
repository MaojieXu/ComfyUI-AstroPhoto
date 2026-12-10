# 第七阶段 C1：存储类 completed 复核

## 1. 范围与结论

按 [phase-07-lane-brief.md](phase-07-lane-brief.md) 复核 `.artifact/lane-storage.txt` 的 29 份 `archive/completed` 日志（存储生命周期、开库、搬迁、重置、通知、日志与并发）。逐份读取日志、需求来源与引用用例；本轮 29 份全部维持 `completed`，1 份修正记录文字（开库生命周期九状态），0 份移回活动。本 lane 的子 Agent 首轮因 `429 rate_limit_error` 失败，未产生任何写入，随后由主 Agent 直接执行。

## 2. 基线与命令

- Git HEAD `d9807ba`；工作树含第五、六、七阶段未提交改动。
- 直接相关测试组：

```sh
.venv/Scripts/python.exe -m pytest -q tests/backend/test_storage_init.py tests/backend/test_storage_lifecycle_async.py tests/backend/test_storage_lifecycle_recovery.py tests/backend/test_storage_notices_recovery.py tests/backend/test_storage_reset.py tests/backend/test_storage.py tests/backend/test_runlog.py tests/backend/test_aggregation.py tests/backend/test_library_notifications.py tests/integration/test_storage_api.py tests/integration/test_storage_init.py tests/integration/test_storage_data_root_relocation.py tests/integration/test_storage_reset.py tests/integration/test_status_api.py tests/integration/test_canvas_api.py tests/integration/test_diagnostics.py -p no:cacheprovider
```

结果：**339 passed / 1 failed / 3 skipped，exit 1**，92.66 s。唯一失败为 `tests/backend/test_storage.py::test_copy_name_race_finishes_without_leaving_staged_bytes`（`test_storage.py:426` 的 `release.wait(15)` 超时），没有任何本 lane 场景引用该用例；它是当前工作树的独立失败，未归入任何 completed 场景，也未在本阶段修复。3 skipped 为平台条件跳过。

同轮更宽的基线：`tests/backend tests/integration tests/nodes` 为 **1057 passed / 1 failed / 59 skipped**（301.41 s），失败项相同。

## 3. 逐日志判定

| 日志 | 直接证据 | 结论 |
| --- | --- | --- |
| 2026-11-22_首建中断后重启复用身份继续 | `test_storage_init.py::test_bootstrap_lock_timeout_and_restart_reuse_identity`、`test_storage_lifecycle_recovery.py::test_initial_creation_preserves_orphan_sqlite_files` | 维持 |
| 2026-11-25_聚合失败清理不完整结果 | `test_aggregation.py` 失败路径 5 例 | 维持 |
| 2026-11-26_同名工作流并发创建冲突 | `test_canvas_api.py` | 维持 |
| 2026-11-26_通知失败不误报已提交写入 | `test_library_notifications.py` | 维持 |
| 2026-12-05_已有库数据库缺失时报告并保留现场 | `test_storage_init.py::test_open_reports_missing_database_or_default_workspace`（3 参数）、`test_storage_reset.py` | 维持 |
| 2026-12-05_数据根搬迁失败不报告成功 | `test_storage_data_root_relocation.py`、`test_storage_lifecycle_async.py` | 维持 |
| 2026-11-22_已初始化数据根缺失顶层目录的同次补齐 | `test_storage_init.py::test_host_startup_checks_and_repairs_top_level_directories` | 维持 |
| 2026-11-22_已开库后的布局复核与安全补建 | `test_storage_init.py`、`test_storage_api.py` | 维持 |
| 2026-11-22_旧结构数据库拒绝开库且不迁移 | `test_storage.py::test_incompatible_schema_is_preserved` | 维持 |
| 2026-11-22_补齐目标被占位时报告路径冲突 | `test_storage_init.py::test_host_startup_checks_and_repairs_top_level_directories` | 维持 |
| 2026-11-22_配置缺失或损坏时报告缺项并保留现场 | `test_storage_init.py::test_registered_root_never_reenters_creation_after_manifest_regression`、`test_http_open_preserves_missing_or_invalid_settings_then_retries` | 维持 |
| 2026-12-05_关闭期间拒绝新的开库请求 | `test_storage_lifecycle_async.py` | 维持 |
| 2026-12-05_创建与恢复通知持久保留至确认 | `test_storage_lifecycle_recovery.py`、`test_storage_notices_recovery.py` | 维持 |
| 2026-12-05_并发开库请求复用同一次后台尝试 | `test_storage_lifecycle_async.py`、`test_storage_init.py` | 维持 |
| 2026-12-05_开库失败分类与三十秒自动重试 | `test_storage_lifecycle_async.py`、`test_storage_init.py` | 维持 |
| 2026-12-05_开库生命周期九状态与五步骤对外一致 | `test_storage_api.py`、`test_status_api.py`、`test_storage_init.py`、`test_storage_lifecycle_async.py`、`test_storage_data_root_relocation.py`、`test_storage_reset.py` | 维持；修正文字 |
| 2026-12-05_按所选数据库恢复并保留源文件 | `test_storage_lifecycle_recovery.py`、`test_storage_notices_recovery.py` | 维持 |
| 2026-12-05_搬迁后重启定位新根并拒绝旧副本 | `test_storage.py` 两个 `test_offline_root_move_*`、恢复与通知用例 | 维持 |
| 2026-12-05_数据根搬迁成功后重开目标并保留旧副本 | `test_storage_lifecycle_async.py`、`test_storage_data_root_relocation.py` | 维持 |
| 2026-12-05_数据根搬迁期间冻结新请求 | 同上 | 维持 |
| 2026-12-05_数据根搬迁预检与活动任务阻断 | 同上 | 维持 |
| 2026-12-05_数据重置先备份校验再重建 | `tests/backend/test_storage_reset.py`、`tests/integration/test_storage_reset.py` | 维持 |
| 2026-12-05_设置缺失时按证据补建并通知默认项 | `test_storage_init.py::test_missing_settings_are_rebuilt_with_persistent_notice` 等 | 维持 |
| 2026-12-05_重置中断后续跑与改选备份 | `tests/backend/test_storage_reset.py`、`tests/integration/test_storage_reset.py` | 维持 |
| 2026-11-25_数据库Schema单一来源与旧库拒绝 | `test_storage.py`、`tests/integration/test_storage_init.py`、`test_contents.py` | 维持 |
| 2026-12-04_同宿主并发开库共享一次初始化 | `test_storage_init.py::test_http_open_waits_for_browser_and_shares_an_attempt` | 维持 |
| 2026-12-04_已有库缺配置或数据库时报缺项并保留现场 | `test_storage_init.py` 三个缺项/共享用例 | 维持 |
| 2026-12-04_日志按关联编号可查且故障有计数 | `test_runlog.py`、`test_diagnostics.py` | 维持 |
| 2026-12-05_开库由面板请求触发而加载阶段不初始化 | `test_status_api.py` | 维持 |

## 4. 实际修改

1. `.agents/features/archive/completed/feature/2026-12-05_开库生命周期九状态与五步骤对外一致/log.md`
   - 当前状态目标、R2 与 S1 预期统一为：两接口 `lifecycle_status` 同值；`/storage` 的 `status` 可为 `degraded`；`step` 在 `opening` 取五值，`waiting_retry`/`waiting_user` 保留最近失败步骤，其余阶段为 null。
   - 把 `docs/domains/storage.md:21-33` 改为现行 `docs/modules/storage.md` 的「生命周期状态」节。
   - S1 追加 2026-12-07 复跑行；关键变化登记本次更正。
2. `docs/modules/storage.md`：同步同一 `step` 口径与 `lifecycle_status`/`status` 区别（主 Agent 文档工作，见 [report-07.md](report-07.md)）。

## 5. 未覆盖与限制

- 未执行真实宿主 8188 的界面展示、跨卷搬迁、真实磁盘离线/写满和断电中断；这些在日志中仍标未覆盖。
- `test_copy_name_race_finishes_without_leaving_staged_bytes` 在多次运行中均失败，未定位为环境还是实现缺陷；没有 completed 场景引用它。
- 未逐份重读 29 份日志引用的全部历史源文件；需求确认只按日志登记与 `phase-04-decisions.md` 能定位到的范围核对。

## 6. 执行披露

- 模型 `opencode-go/deepseek-v4.1-flash`，会话推理等级 `max`。
- 原 C1 子 Agent 首轮 `429 rate_limit_error` 失败且无产出，未重试；本报告由主 Agent 执行。失败未造成文件改动（复核时 `find -newermt` 只有主 Agent 的文档与日志编辑）。
