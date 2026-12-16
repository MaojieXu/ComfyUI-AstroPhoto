# 第七阶段 C2：素材导入类 completed 复核

## 1. 范围与结论

按 [phase-07-lane-brief.md](phase-07-lane-brief.md) 复核 `.artifact/lane-assets-import.txt` 的 21 份 `archive/completed` 日志（复制导入、子帧组、浏览器直传、导入任务、项目关联、导入辅助与退役入口）。逐份读取日志与引用用例；21 份全部维持 `completed`，0 份移回活动，0 拆分。原 C2 子 Agent 两次派发均因 `429 rate_limit_error` 失败且未产生写入，本报告由主 Agent 直接执行。

## 2. 基线与命令

- Git HEAD `d9807ba`；工作树含第五至七阶段未提交改动。
- C2 直接相关测试组：

```sh
.venv/Scripts/python.exe -m pytest -q tests/integration/test_photography_library.py tests/integration/test_direct_import.py tests/integration/test_catalog_pagination.py tests/integration/test_unified_asset_removal.py tests/backend/test_import_planner.py tests/backend/test_aggregation.py tests/backend/test_managed_rename.py tests/nodes/test_sources.py tests/backend/test_calibration_rules.py tests/backend/test_calibration_candidates.py tests/backend/test_catalog_preset_collection.py tests/backend/test_projects.py tests/backend/test_storage_reset.py tests/backend/test_library_notifications.py -p no:cacheprovider
```

结果：**220 passed / 1 skipped，exit 0**，152.39 s。skip 为 `tests/backend/test_storage_reset.py:295`「Set ASTROPHOTO_TEST_BACKUP_VOLUME to a writable directory on another volume」，属跨卷备份环境未配置；本 lane 没有场景引用该用例。

更宽基线：`tests/backend tests/integration tests/nodes` 为 **1057 passed / 1 failed / 59 skipped**，唯一失败 `tests/backend/test_storage.py::test_copy_name_race_finishes_without_leaving_staged_bytes` 与本 lane 无关。

## 3. 逐日志判定

| 日志 | 直接证据 | 结论 |
| --- | --- | --- |
| 2026-11-25_来源素材缺失时报错 | `tests/nodes/test_sources.py` | 维持 |
| 2026-11-22_复制导入保持FITS字节与科学头 | `test_photography_library.py::test_copy_import_preserves_fits_bytes_and_scientific_headers` | 维持 |
| 2026-11-22_子帧组整组同目录与独立成员身份 | `test_direct_import.py::test_subframe_direct_import_uses_one_folder` | 维持 |
| 2026-11-22_直传中断暂停与暂存恢复 | `test_direct_import.py` 的暂停/重建暂存两例 | 维持 |
| 2026-11-22_直传取消在位置移除后收敛 | `test_direct_import.py::test_cancel_finishes_after_its_location_was_removed` | 维持 |
| 2026-11-22_直传失败帧重试与发布幂等 | `test_direct_import.py::test_retry_only_failed_frame_and_recover_after_publish` | 维持 |
| 2026-11-22_直传按物理盘排队写入 | `test_import_planner.py`、`test_photography_library.py` 的同盘排队两例 | 维持 |
| 2026-11-22_直传预检失效后启动零写入 | `test_direct_import.py::test_preview_expiry_and_revision_conflict_leave_no_job` | 维持 |
| 2026-11-24_复制导入按可读路径落盘 | `test_photography_library.py::test_copied_subframe_group_stores_one_folder_and_frame_names`、`test_managed_rename.py` | 维持 |
| 2026-11-24_导入已发布但绑定失败可补绑 | `test_photography_library.py` 的绑定失败两例 | 维持 |
| 2026-11-24_目录万条分页与游标重查 | `test_catalog_pagination.py` | 维持 |
| 2026-11-24_移除子帧与整组注销保留原件 | `test_unified_asset_removal.py` 四例 | 维持 |
| 2026-11-25_混合来源复制聚合 | `test_aggregation.py` | 维持 |
| 2026-12-01_直传发布回执失败仍可查询 | `test_direct_import.py::test_http_publish_commit_error_preserves_queryable_completed_result` | 维持 |
| 2026-12-05_导入时加入项目 | `test_photography_library.py::test_path_import_project_failure_preserves_source_and_managed_files` | 维持 |
| 2026-12-05_导入缺省Binning为1 | `test_calibration_candidates.py`、`test_calibration_rules.py`、`test_catalog_preset_collection.py`、`test_projects.py` | 维持 |
| 2026-12-05_导入辅助仅按文件名 | `test_photography_library.py::test_copy_import_preserves_fits_bytes_and_scientific_headers` | 维持 |
| 2026-12-06_同盘导入排队自动继续并可取消 | `test_import_planner.py`、`test_photography_library.py` | 维持 |
| 2026-12-06_导入任务不受未结束数量上限 | `test_photography_library.py` | 维持 |
| 2026-11-25_单一canonical导入类型与非法角色拒绝 | `test_photography_library.py` 的 canonical 与非法角色两例 | 维持 |
| 2026-11-25_退役导入审批与暂存上传入口不可写 | `test_photography_library.py::test_retired_library_routes_and_import_fields_cannot_write` | 维持 |

## 4. 实际修改

- 21 份日志的 `## 关键变化` 末尾追加一行 2026-12-07 复核记录，指向本报告；原历史正文未改。
- 未修改 `docs/`、`AGENTS.md`、skills、代码、测试、翻译；未移动或删除目录。

## 5. 未覆盖与限制

- 未执行真实宿主上传、浏览器多标签页恢复、真实跨卷与磁盘写满；日志中的界面未覆盖项保持原样。
- 跨卷备份用例因缺 `ASTROPHOTO_TEST_BACKUP_VOLUME` 跳过，未声称通过。
- 未逐份重读历史 PRD 原文；需求确认按日志引用与 `phase-04-decisions.md` 可定位范围核对。

## 6. 执行披露

- 模型 `opencode-go/deepseek-v4.1-flash`，会话推理等级 `max`。
- 原 C2 子 Agent 首轮与重试均为 `429 rate_limit_error`，无产出、无文件改动；本报告由主 Agent 直接执行。C3 的并行重试与本 lane 的测试文件有重叠，属只读并行。
