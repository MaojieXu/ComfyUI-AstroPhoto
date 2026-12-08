# 跨卷重置备份与素材位置迁移验收交付报告

## 1. 任务范围

按 [log.md](log.md) 与 [guide_prompt.md](guide_prompt.md) 执行跨卷验收：整库数据根搬迁已取消，本轮只验收仍保留的重置备份和素材工作区位置迁移。要求使用真实的第二个本地卷、隔离临时目录，核对字节、素材身份与项目关联；环境不允许时记录阻碍并保持活动，不得把跳过算作通过。未修改业务实现，未触碰真实数据根或已有用户文件，未提交或推送。

## 2. 卷与隔离目录核实

| 用途 | 解析后的绝对路径 | 卷身份 | st_dev | 当时可用空间 |
| --- | --- | --- | --- | --- |
| 项目内隔离目录（C:） | `C:\Users\Administrator\Desktop\WorkSpace\ComfyUI-0.46.0\custom_nodes\ComfyUI_AstroPhoto\.artifact\cross-volume-2026-12-07` | `\\?\volume{c754ba2a-b2d3-4789-84d5-60738e73d681}` | 5537251246710494556 | 270,356,123,648 B |
| 第二卷专用目录（D:） | `D:\astrophoto-cross-volume-2026-12-07` | `\\?\volume{3855ce52-e117-4596-a462-e5982fd2c200}` | 7376015727190278955 | 36,304,207,872 B |

两个卷均为本机 NTFS 固定卷，卷身份和 `st_dev` 均不同。项目内目录位于 `.artifact/`（Git 忽略），仅作为 pytest `--basetemp`；第二卷目录只用于本次测试新建的临时子目录。测试通过 `ASTROPHOTO_TEST_SECOND_VOLUME` 与 `ASTROPHOTO_TEST_BACKUP_VOLUME` 指向该第二卷目录。测试结束后第二卷目录已删除，项目内临时目录同样清理；未读取或写入真实 `~/.astrophoto` 数据根。

## 3. 现有测试核对与补充

现有跨卷用例：

- `tests/backend/test_storage.py::test_migration_actual_cross_volume`：工作区整体迁移到另一卷，断言迁移完成、`verification == "sha256"` 和目标文件字节一致。
- `tests/backend/test_storage_reset.py::test_reset_copies_bytes_to_a_second_volume`：重置备份写入另一卷的独立子目录，断言每个备份文件字节一致、进度事件顺序和复制量合计。
- `tests/backend/test_storage.py::test_copy_from_distinct_windows_volumes`：从两个不同的卷导入来源文件。它证明的是「跨卷来源导入」，不能作为素材位置迁移的证明。

原有缺口：迁移用例未校验素材身份和项目关联；重置用例只有成功路径，没有跨卷失败保留源文件的证据；没有跨卷空间不足的拒绝用例。

本轮新增或扩展：

- 扩展 `test_migration_actual_cross_volume`：导入时创建子帧集合，记录素材 ID 和逻辑路径，创建项目并引用该集合；迁移后断言素材 ID 不变、文件落在目标卷下且字节不变、项目节点仍引用同一集合、集合仍归属同一工作区 ID。
- 新增 `test_migration_cross_volume_rejects_insufficient_space`：目标位于第二卷时，用受控注入把该卷可用空间报告为 0，断言预检返回 `INSUFFICIENT_DISK_SPACE` 且源文件保留。用例 docstring 标明空间为注入值。
- 新增 `test_reset_cross_volume_failure_keeps_originals`：备份在第二卷时，注入备份副本校验失败，断言源配置与数据库文件及其字节保持不变、恢复记录停在 `copying`、未生成可用备份。

## 4. 执行结果

全部在项目独立 uv 环境中执行，设置两个卷授权变量。

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 5 条跨卷用例 | `uv run pytest -q --basetemp=.artifact/cross-volume-2026-12-07/tmp tests/backend/test_storage.py::test_migration_actual_cross_volume tests/backend/test_storage.py::test_migration_cross_volume_rejects_insufficient_space tests/backend/test_storage.py::test_copy_from_distinct_windows_volumes tests/backend/test_storage_reset.py::test_reset_copies_bytes_to_a_second_volume tests/backend/test_storage_reset.py::test_reset_cross_volume_failure_keeps_originals` | 5 passed，2.09 s |
| 受影响后端与重置集成全量（含跨卷） | `uv run pytest -q --basetemp=.artifact/cross-volume-2026-12-07/tmp2 tests/backend/test_storage.py tests/backend/test_storage_reset.py tests/integration/test_storage_reset.py` | 79 passed，30.11 s |
| 同范围未授权时 | 同上，不设置卷变量 | 74 passed，5 skipped，23.29 s；跳过项即 5 条跨卷用例 |
| 文档清单与旧登记保护 | `uv run pytest -q tests/packaging/test_api_inventory.py tests/packaging/test_document_navigation.py tests/backend/test_storage_notices_recovery.py tests/integration/test_storage_data_root_relocation.py` | 33 passed，7.20 s |
| Ruff | `uv run ruff check tests/backend/test_storage.py tests/backend/test_storage_reset.py` | All checks passed |

跨卷用例实际经过真实 C:→D: 文件复制：迁移目标、备份目标均在 D:，数据根在 C:，用例内断言两端 `st_dev` 不同。

## 5. 未覆盖

- 真实宿主 8188 上的跨卷位置迁移、重置与界面预览未执行，不能标记为宿主验收通过。
- 跨卷大目录的实际耗时、进度和空间报告未测；空间不足使用受控注入，未构造真实满盘。
- 非 Windows 平台的卷身份与跨卷行为未验证。

## 6. 风险与后续建议

- 5 条跨卷用例依赖环境变量授权；未设置的机器只显示跳过，不能当作通过。
- 迁移只校验了当前工作区的素材身份与项目关联；大量文件、并发任务和中断恢复的跨卷组合仍建议在真实宿主补一次。
- 保持活动状态：自动化跨卷验收已通过，但真实宿主验证和用户归档授权尚未完成。
- 工作树存在其他聊天的并行修改；本报告只记录本轮实际改动的测试文件和 Feature 记录，未提交、未暂存。
