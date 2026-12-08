# 已有库数据库缺失时报告并保留现场

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：已初始化数据根里 `database/assets.db` 被移走时，不建空库，保留素材与配置，报 `RECOVERY_REQUIRED` 并给出缺失路径与恢复线索。
- 进度：`require_initialized_database` 在缺库时抛错；恢复守卫存在时同样拒绝接管。
- 剩余工作：无（缺库与缺默认工作区两变体均有用例）。
- 待决定：无。

## 当前需求
- R1：已有库的数据库缺失时保留素材与配置，不新建空库（已确认，历史 PRD R2 原文要点）。
- R2：报 `RECOVERY_REQUIRED`，错误细节给出缺失文件绝对路径（已确认，同上）。
- R3：可恢复时通过 `database_recovery_available` 等提示告知后端可执行恢复（已确认，恢复入口需求）。
- R4：错误属需用户处理类，重试不会自动建库（已确认，`USER_ERRORS` 含 `RECOVERY_REQUIRED`）。

## 方案与决策
- `require_initialized_database` 用 `stat()` 判存在，缺 `FileNotFoundError` 即抛 `RECOVERY_REQUIRED` 并带 `details.path`；同一函数先检查恢复守卫，守卫存在时拒绝在线发布（`astrophoto/storage/initializer.py:26-45`）。
- 生命周期把 `path`、`missing_config`、`config_invalid`、`database_recovery_available` 等键透传到错误细节（`astrophoto/storage/lifecycle.py:91-99`）；`database_recovery_available` 由 `astrophoto/storage/reset.py:61-69` 判定。
- 以上为历史决定，本轮无新增取舍。

## 验收场景
### S1：数据库缺失时报错并保留素材（关联 R1–R4）
- 前置条件：已开库一次的数据根；把 `database/assets.db` 移到数据根外，并写入一个素材文件 `storage/Local/objects/kept.fit`。
- 操作与输入：`POST /storage/open`，等待生命周期结束；把数据库移回后再开库一次。
- 预期结果：状态 `waiting_user`，错误码 `RECOVERY_REQUIRED`，`details.path` 指向 `database/assets.db`，`step == "preparing_database"`；原数据库位置仍为空；素材字节保留；移回后成功就绪且 `storage_instance_id` 不变。
- 当前验证：通过。本轮 `uv run pytest -q tests/integration/test_storage_init.py::test_open_reports_missing_database_or_default_workspace` → **3 passed**（参数 `("database", False)`、`("database", True)`、`("workspace", False)`），断言路径、`preparing_database`、消息含 "Restore the original database"、`original_photo.read_bytes() == b"retained"` 与恢复后实例身份不变。
- 未覆盖项：`database_recovery_available` 提示字段未被该用例断言（仅在恢复提示单测 `tests/backend/test_storage_reset.py` 中覆盖）；真实宿主下的恢复入口展示（属界面验收场景）。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/bugfix/2026-12-05_已有库数据库缺失时报告并保留现场/log.md｜单一场景归档记录。

## 关键变化
- 2026-12-06：由归档 Feature `2026-12-05-01-data-directory-optimization` 迁出（PRD R2 的缺库分支）。判为已完成：缺库、缺默认工作区与恢复后身份保持三条断言本轮实跑通过。
