# 搬迁后重启定位新根并拒绝旧副本

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：搬迁激活后，无论用原入口还是新入口开库都定位到新根；旧副本作为活动根被拒；切换已提交后不允许回滚。
- 进度：搬迁在目标根写 `config/root-link.json` 指回初始配置根，并原子提交 `config/roots.json` 的 `active`/`previous`；`DataRoots` 构造时先读定位记录再解析活动根。
- 剩余工作：无（重定位、旧副本拒绝与回滚窗口均有当前版本用例）。
- 待决定：无。

## 当前需求
- R1：搬家完成后沿用原启动命令，打开面板时后端按有效登记打开新根（已确认，2026-12-05 数据目录需求 R3）。
- R2：旧副本不得再作为活动数据根使用（已确认，同上）。
- R3：切换已提交且新根开始写入后不允许回滚；提交前可回滚（已确认，同上）。

## 方案与决策
- 根定位分两层：目标根的 `config/root-link.json` 存 `anchor` 与 `instance_id`，初始配置根的 `config/roots.json` 存 `active`/`previous`/`aliases`（`astrophoto/storage/data_root.py:33-56`）。
- 定位记录损坏或指向自身时报 `RECOVERY_REQUIRED`，不猜测有效根（`data_root.py:41-52`）。
- 活动根身份核对失败时报 `RECOVERY_REQUIRED`（`This Data Root is a previous snapshot`），开库拒绝继续（`astrophoto/storage/runtime.py:110-111`）。
- 回滚读取新根内的定位记录，把 `active` 指回 `previous`；新根已进入可写初始化后回滚被拒（`data_root.py:160-168`、`docs/domains/storage.md:160`）。
- 以上取自历史设计稿 R3、离线搬迁补充说明与现行实现，本轮未新增决定。

## 验收场景
### S1：搬迁后从原入口或新入口定位到新根（关联 R1）
- 前置条件：搬迁已激活，目标根已写入定位记录，根登记已提交。
- 操作与输入：以原路径重新开库；再直接以新根路径开库。
- 预期结果：两种情况都解析到同一个新根并完成开库；设置与素材登记可用。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_storage.py::test_offline_root_move_restarts_from_new_root_and_protects_old_snapshot tests/backend/test_storage.py::test_offline_root_move_can_roll_back_before_new_root_opens` → **2 passed**；`uv run pytest -q tests/backend/test_storage_lifecycle_recovery.py tests/backend/test_storage_notices_recovery.py` → **55 passed**，其中 `test_moved_library_recovers_and_acknowledges_at_the_active_root` 断言在新根恢复并确认通知。
- 未覆盖项：真实宿主按原启动命令重启的端到端验证。

### S2：旧副本被拒且回滚窗口受限（关联 R2–R3）
- 前置条件：搬迁已激活；分别构造「未开库的新根」与「已写入的新根」两种状态。
- 操作与输入：以旧副本路径开库；对未开库新根执行回滚；对已写入新根执行回滚。
- 预期结果：旧副本开库报 `RECOVERY_REQUIRED`；未开库新根回滚成功且活动根回到旧根；已写入新根回滚被拒。
- 当前验证：通过。同一 **2 passed** 组的两例分别断言旧副本拒绝与回滚窗口；`test_offline_root_move_restarts_from_new_root_and_protects_old_snapshot` 的名称与断言即覆盖拒绝分支。
- 未覆盖项：回滚过程中断电导致登记写入未确认的处置（文档已描述，无用例）。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-12-05_搬迁后重启定位新根并拒绝旧副本/log.md｜单一场景归档记录。

## 关键变化
- 2026-12-06：由归档 Feature `2026-12-05-01-data-directory-optimization`（R3 与离线搬迁补充）迁出。判为已完成：重定位、旧副本拒绝与回滚窗口由本轮用例实跑覆盖。
