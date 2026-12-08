# 补齐目标被占位时报告路径冲突

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：补齐顶层目录时若目标位置被普通文件（或链接）占用，报路径冲突并保持现场，不半途建出其余缺项。
- 进度：`storage_directory_exists` 对非目录对象抛 `INVALID_STORAGE_PATH`，`_ensure_directories` 先算全部缺项再逐个 `mkdir()`。
- 剩余工作：无（后端路径有当前版本用例）。
- 待决定：无。

## 当前需求
- R1：补齐目标被占位时报 `INVALID_STORAGE_PATH`，`details.path` 指向该路径（已确认，历史 PRD FR-04）。
- R2：占位对象的内容原样保留，不删除、不改写、不重命名（已确认，历史 FR-04 与 D-07「不覆盖」）。
- R3：同次补齐的其余缺项不得被创建，避免留下半成品布局（已确认，同上）。

## 方案与决策
- 冲突检测放在布局检查函数里而不是 `mkdir` 的异常分支：`lstat` 后判 `S_ISDIR`，链接与文件同样拒绝（历史实现决定，`astrophoto/storage/initializer.py:63-74`）。
- 补齐顺序为「先枚举缺项 → 再逐个创建 → 最后整体复检」，因此任一目标报冲突时后续缺项不会被创建（`initializer.py:100-119`）。
- 以上为历史决定，本轮无新增取舍。

## 验收场景
### S1：`runtime` 被普通文件占位（关联 R1–R3）
- 前置条件：已初始化数据根；移除 `database`、`storage`；把 `runtime` 换成内容为 `existing content` 的普通文件。
- 操作与输入：再次开库（`DataRoots.open` → `AstroPhotoRuntime.initialize`）。
- 预期结果：抛 `INVALID_STORAGE_PATH`；`details` 恰为 `{"path": <runtime 路径>}`；文件内容不变；`database`、`storage` 仍不存在。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_storage_init.py::test_host_startup_checks_and_repairs_top_level_directories` → **3 passed**，第三参数组 `(("database","storage"), "runtime")` 逐条断言上述四项（`error.value.details == {"path": str(blocked)}`、`blocked.read_bytes() == b"existing content"`、其余缺项 `not exists`）。
- 未覆盖项：真实宿主下的只读/链接占位变体；历史宿主验收脚本的 `conflict()` 用例未执行。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-11-22_补齐目标被占位时报告路径冲突/log.md｜单一场景归档记录。
- 2026-12-06｜共享证据｜.agents/features/archive/completed/feature/2026-11-22_空数据根首建四个目录与两份配置/evidence/host-acceptance.py｜真实宿主验收脚本含 `conflict()` 用例（未执行），按共享证据由首建场景持有。

## 关键变化
- 2026-12-06：由归档 Feature `2026-11-22-01-mcp-storage-init` 迁出。判为已完成：当前版本同一参数化用例本轮 3 passed，冲突分支的码值、路径、内容保留与其余缺项未创建四条断言齐全。
