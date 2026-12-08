# 旧结构数据库拒绝开库且不迁移

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：`database/assets.db` 的 `PRAGMA user_version` 与当前 `SCHEMA_REVISION` 不符或缺表时报 `DEV_SCHEMA_RESET_REQUIRED`，保留数据库字节，不做迁移。
- 进度：版本校验在打开连接后、建表前执行；无任何迁移或重建分支。
- 剩余工作：无（当前版本用例覆盖保字节）。
- 待决定：无。

## 当前需求
- R1：旧结构数据库报 `DEV_SCHEMA_RESET_REQUIRED`，属需用户处理类（`waiting_user`）（已确认，V1 收敛决定与历史 PRD 的错误分类）。
- R2：报错时数据库文件字节不变，不建表、不写 `user_version`、不产生新文件（已确认，同上）。
- R3：不提供自动迁移路径，用户需恢复受支持的数据库或使用新的数据根（已确认，同上）。

## 方案与决策
- `SCHEMA_REVISION = 1` 是唯一支持版本；`_require_v1` 在版本不符时抛错并带 `schema`/`expected_schema` 细节（`astrophoto/database/manager.py:27,117-123`）。
- 建表只发生在 `fresh`（空库且 `creating=True`）分支，因此旧库永远不会被就地升级（`manager.py:168-177`）。
- `DEV_SCHEMA_RESET_REQUIRED` 在 `USER_ERRORS` 内，生命周期进入 `waiting_user` 并保留错误直到用户处理（`astrophoto/storage/lifecycle.py:119-120,348-350`）。
- 以上为历史决定，本轮无新增取舍。

## 验收场景
### S1：旧结构数据库被拒且保字节（关联 R1–R3）
- 前置条件：已就绪数据根；把 `assets.db` 的 `PRAGMA user_version` 改为 2 并插入一行既有素材。
- 操作与输入：重新开库（`AstroPhotoRuntime.initialize`）。
- 预期结果：抛 `DEV_SCHEMA_RESET_REQUIRED`；数据库文件字节与改动后完全一致；无迁移产物。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_storage.py::test_incompatible_schema_is_preserved` → **1 passed**，断言码值与 `file.read_bytes() == original`。
- 未覆盖项：HTTP 回执中的 503/`waiting_user` 组合断言；缺表（非版本不符）变体的用例。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-11-22_旧结构数据库拒绝开库且不迁移/log.md｜单一场景归档记录。

## 关键变化
- 2026-12-06：由归档 Feature `2026-11-22-01-mcp-storage-init` 迁出。判为已完成：当前版本用例本轮 1 passed，码值与字节不变两条断言齐全。
