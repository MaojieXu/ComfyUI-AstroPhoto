# 交付报告：数据根协调记录与锁验收（report-01）

## 任务与范围

按 [guide_prompt.md](guide_prompt.md) 执行：以数据目录主线最新决定和当前实现为准核对本 Feature，检查现有测试并补齐缺口，运行相关检查，更新 [log.md](log.md) 并交付报告；满足完成条件后归档。

范围限于验收与测试，未修改业务代码。

## 实际完成

- 阅读 AGENTS.md、feature-lifespan skill、本 Feature 日志与指南、数据目录主线日志、`docs/modules/storage.md` 及 `astrophoto/storage/data_root.py`、`lifecycle.py`、`core/paths.py`。
- 映射现有测试：`test_storage_init.py` 已覆盖实例锁/根锁失败转移、bootstrap 锁超时与重开复用身份（`test_bootstrap_lock_timeout_and_restart_reuse_identity`）；`test_storage.py::test_multi_process_bootstrap` 覆盖两个进程并发首次建库收敛，但不断言第二个实例被拒、持锁现场和用户目录零新增。
- 在 `tests/backend/test_storage_init.py` 新增两个用例和共用子进程脚本：
  - `test_coordination_records_and_locks_live_inside_the_data_root`：在 `DataRoots.open` 的工厂内记录实际持锁阶段 `config/`、`runtime/locks/` 内容；断言根内协调记录、实例锁、宿主锁，关闭后用户目录为空，重开复用同一实例身份与锁文件。
  - `test_second_process_cannot_open_a_held_root_and_reopens_after_release`：独立子进程持锁，第二个子进程开库得到 `STORAGE_BUSY`，`roots.json`/`manifest.json` 字节不变，父进程再次开库仍被拒；收到释放信号后第三个子进程开库成功并复用实例 ID。

## 关键发现与证据

- 协调路径全部在数据根内：`config/roots.json`（`astrophoto/storage/data_root.py:54`）、`config/root-catalog.lock`（`:55`）、`config/<instance_id>.lock`（`:227`）、`runtime/locks/host.lock`（`:292`）。`expected_root` 固定为传入根（`astrophoto/storage/lifecycle.py:65`）。
- 单实例由实例锁 `timeout=0` 保证（`data_root.py:237-241`）：`STORAGE_BUSY`。第二进程在取得实例锁前只读协调记录，不写文件；用例通过 `roots.json`、`manifest.json` 字节比对确认现场未被改动。
- 锁文件在 `filelock` 释放时被删除（官方文档：Windows 释放后尽力删除，Unix 在本机依赖版本中也会清理；实测：开库后 `config/` 有 `manifest.json`、`notices.json`、`roots.json`、`settings.json`、`<instance_id>.lock`，`runtime/locks/` 有 `host.lock`；关闭后两类锁文件均消失）。因此断言在持锁阶段完成，不假设释放后锁文件仍存在。
- 隔离 `HOME`/`USERPROFILE` 后，进程内开库与两个独立子进程开库后用户目录均保持为空，不出现 `.astrophoto-control/`（`grep -rn "astrophoto-control" astrophoto/ tests/ extension/ mcp/src` 零命中）。
- `root-link.json`：`ROOT_LINK` 及 `DataRoots` 的链接读取、离线 `plan`/`move` 仍在实现中（`data_root.py:33,40-53,415`），但 2026-12-07 主线已决定数据根固定、不提供搬迁；HTTP 只保留工作区 relocate（`astrophoto/storage/routes.py:91-92,180`），`StorageLifecycle.relocate` 无调用方。未删除该实现，仅按现状更新记录，其去留需另行授权。
- 日志原引用的共享证据已随首建 Feature 归档到 `.agents/features/archive/completed/feature/2026-11-22_空数据根首建四个目录与两份配置/evidence/`，已修正指向。

## 验证与结果

本机 Windows、项目独立 uv 环境：

| 命令 | 结果 |
| --- | --- |
| `uv run pytest tests/backend/test_storage_init.py -k "coordination or second_process" -x -q` | 2 passed |
| `uv run pytest tests/backend/test_storage_init.py tests/backend/test_data_root_layout.py -q` | 94 passed |
| `uv run pytest tests/backend/test_storage.py -q` | 51 passed, 2 skipped（跨卷用例按既有条件跳过） |
| `uv run pytest tests/integration/test_storage_init.py tests/integration/test_storage_data_root_relocation.py tests/integration/test_storage_api.py -q` | 79 passed |
| `uv run ruff check astrophoto tests/backend/test_storage_init.py` | All checks passed |

未覆盖：真实 8188 宿主双实例（需启动两个宿主进程，本轮只覆盖隔离数据根上的独立子进程）；POSIX `fcntl` 平台未在本机执行；未做用户界面预览（本改动无可见界面）。

## 风险与后续建议

- `DataRoots` 的搬迁/`root-link` 实现与 `StorageLifecycle.relocate` 已无产品入口，和“固定数据根、不搬家”决定不一致；删除属行为变更，需用户明确授权后另立工作。
- 新用例依赖 `filelock` 在释放时删除锁文件的行为（依赖声明 `filelock>=3.16,<5`），断言本身只要求持锁阶段存在，不受该行为改变影响。
