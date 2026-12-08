# 数据根协调记录与锁限定在数据根内

## 当前状态
- 状态：已完成（2026-12-07）。
- 目标：实例目录、目录索引与全部锁都放在数据根 `config/`、`runtime/` 内，用户主目录不出现 `.astrophoto-control/` 之类的账号级协调目录。
- 进度：实现、验收测试与检查已完成。新增隔离用户目录下的持锁阶段协调文件用例和独立子进程竞争/释放后重开用例；见 [report-01.md](report-01.md)。`astrophoto/ tests/ extension/ mcp/src` 中 `astrophoto-control` 零命中。
- 剩余工作：无。`root-link` 与离线搬迁实现仍保留但已无产品入口，是否删除需另行授权，见报告风险段。
- 待决定：无。

## 当前需求
- R1：取消账号级 `.astrophoto-control/`，协调记录移入数据根 `config/`（已确认，2026-11-22 用户决定 D-12）。
- R2：不迁移旧的账号级协调记录（已确认，同上）。
- R3：根内协调文件为 `config/roots.json`、`config/root-catalog.lock`、`config/<instance_id>.lock`、`runtime/locks/host.lock`（已确认，历史 TECH 的根内协调段）。

## 方案与决策
- 目录索引固定为 `config/roots.json`，目录级锁 `config/root-catalog.lock`，实例锁 `config/<instance_id>.lock`，宿主运行锁 `runtime/locks/host.lock`（`astrophoto/storage/data_root.py:54-55,227,292`）。
- 单实例由实例锁 `timeout=0` 保证，第二个实例得到 `STORAGE_BUSY`；`filelock` 在释放后删除锁文件（Windows 上为尽力删除），因此验收在持锁阶段取证，不假设释放后锁文件仍存在。
- 该决定取代了账号级 `.astrophoto-control/` 方案；旧记录不迁移是用户明确决定，不是遗漏。
- `config/root-link.json` 与 `DataRoots` 的链接读取、离线 `plan`/`move` 仍在实现中（`data_root.py:33,40-53,415`），但 2026-12-07 主线已决定数据根固定于用户目录且不提供搬迁。HTTP 只保留工作区 relocate（`astrophoto/storage/routes.py:91-92,180`），`StorageLifecycle.relocate` 无调用方；本 Feature 不删除该实现。

## 验收场景
### S1：持锁阶段协调文件全在根内，用户目录零新增（关联 R1–R3）
- 前置条件：隔离 `HOME`/`USERPROFILE`，空数据根位于临时目录。
- 操作与输入：`DataRoots(root, expected_root=root).open` 开库一次；在传入工厂（此时目录锁、实例锁、宿主锁均持有）记录 `config/` 与 `runtime/locks/` 实际内容；关闭后再开库一次。
- 预期结果：持有阶段根内出现 `config/roots.json`、`config/root-catalog.lock`、`config/<instance_id>.lock`、`runtime/locks/host.lock`；`roots.json` 登记 `active` 为数据根且 `opened` 为真；用户目录为空且无 `.astrophoto-control/`；重开复用同一实例 ID 和锁文件名。
- 当前验证：通过。`uv run pytest tests/backend/test_storage_init.py::test_coordination_records_and_locks_live_inside_the_data_root`（Windows，隔离根，进程内）。

### S2：独立进程竞争同一数据根时第二个被拒绝且不破坏现场（关联 R3）
- 前置条件：隔离 `HOME`；子进程 A 开库并保持锁，通过 receipt 报告实例 ID。
- 操作与输入：另一个独立子进程 B 开库；父进程随后再次尝试开库。
- 预期结果：B 得到 `STORAGE_BUSY`；`config/roots.json` 与 `config/manifest.json` 字节不变；A 仍存活并持有锁（父进程开库同样得到 `STORAGE_BUSY`）；用户目录为空。
- 当前验证：通过。`uv run pytest tests/backend/test_storage_init.py::test_second_process_cannot_open_a_held_root_and_reopens_after_release`（独立子进程，隔离根；未使用真实宿主）。

### S3：第一个实例释放后第二个实例可开库并复用实例身份（关联 R3）
- 前置条件：S2 中持锁的 A 收到释放信号，正常关闭并以退出码 0 结束。
- 操作与输入：第三个独立子进程 C 开库。
- 预期结果：C 开库成功，报告的实例 ID 与 A 相同；用户目录仍为空。
- 当前验证：通过。同一用例内断言（独立子进程，隔离根）。

## 影响文件
- 2026-12-06｜新增｜.agents/features/2026-11-22_数据根协调记录与锁限定在数据根内/log.md｜单一场景记录。
- 2026-12-06｜共享证据｜.agents/features/archive/completed/feature/2026-11-22_空数据根首建四个目录与两份配置/evidence/RUN-003/test_first_load.py、evidence/before-install.json｜唯一历史取证，按共享证据由首建场景持有（该脚本当前不可重放）。2026-12-07 修正为归档后的实际路径。
- 2026-12-07｜修改｜tests/backend/test_storage_init.py｜新增持锁阶段协调文件与用户目录零新增用例，以及独立子进程竞争/释放后重开用例。
- 2026-12-07｜新增｜.agents/features/2026-11-22_数据根协调记录与锁限定在数据根内/report-01.md｜验收交付报告。
- 2026-12-07｜修改｜.agents/features/2026-11-22_数据根协调记录与锁限定在数据根内/log.md｜更新状态、方案、验收结果与关键变化。
- 2026-12-07｜修改｜.agents/features/2026-11-22_数据根协调记录与锁限定在数据根内/guide_prompt.md｜归档后修正主线链接。
- 2026-12-07｜移动｜.agents/features/2026-11-22_数据根协调记录与锁限定在数据根内/ → .agents/features/archive/completed/refactor/2026-11-22_数据根协调记录与锁限定在数据根内/｜验收完成归档。

## 关键变化
- 2026-12-07：用户确认核对并补齐锁验收；新增两个用例并全部通过，日志由“未验证”更新为“已完成”。
- 2026-12-07：`root-link.json` 描述按现行实现和主线决定改写（实现保留、无产品入口），不再表述为搬迁后的活动入口。
- 2026-12-07：共享证据路径修正到归档后的首建 Feature；完成后归档到 `archive/completed/refactor/`。
- 2026-12-07：以数据目录主线固定用户目录及单实例决定为准，用户确认核对并补齐锁验收；搬迁重定位描述待按现行实现更新。
- 2026-12-06：由归档 Feature `2026-11-22-01-mcp-storage-init` 迁出。判定未验证：实现与用户决定一致，但只有历史断言与静态阅读，当前版本无用例。
