# 已初始化数据根缺失顶层目录的同次补齐

## 当前状态
- 状态：归档 / 已完成（2026-12-06 归档）。
- 目标：已初始化的数据根缺 `database`/`storage`/`runtime` 之一或多项时，单次开库补齐全部缺项，且不改动两份 JSON。
- 进度：补齐入口 `ensure_top_level_directories` 对三个目录逐个判断后 `mkdir()`，随后整体复检。
- 剩余工作：无（后端路径有当前版本参数化用例）。
- 待决定：无。

## 当前需求
- R1：已初始化实例可一次补齐 `database/storage/runtime`，只建顶层、不覆盖已存在内容（已确认，历史 PRD D-07 原文要点）。
- R2：补齐后两份 `config/*.json` 字节不变，且不创建占位数据库（已确认，历史 FR-02/FR-03）。

## 方案与决策
- 补齐与冲突检测共用 `storage_directory_exists`：非目录对象一律按不安全处理（历史实现决定，`astrophoto/storage/initializer.py:64-119`）。
- `DataRoots.open` 在 `identity["initialized"]` 分支调用 `ensure_top_level_directories`，再复读 `load_manifest` 确认身份未被改写（`astrophoto/storage/data_root.py:281-292`）。
- 以上为历史决定，本轮无新增取舍。

## 验收场景
### S1：缺单目录或多目录时同次补齐（关联 R1、R2）
- 前置条件：已初始化数据根，移除 `runtime`，或同时移除 `database`/`storage`/`runtime`。
- 操作与输入：再次开库（`DataRoots.open` → `AstroPhotoRuntime.initialize`）。
- 预期结果：四目录一次齐备；两份 JSON 字节不变；不生成占位数据库。
- 当前验证：通过。本轮 `uv run pytest -q tests/backend/test_storage_init.py::test_host_startup_checks_and_repairs_top_level_directories` → **3 passed**，其中 `("runtime",)` 与 `("database","storage","runtime")` 两组断言四目录齐备、两份 JSON 字节不变。
- 未覆盖项：真实宿主 8188 同场景；`evidence/pytest.xml` 为旧 5 例 JUnit 快照（`missing0..2` 与另外两例），只作台账，当前用例为 3 参数。

## 影响文件
- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-11-22_已初始化数据根缺失顶层目录的同次补齐/log.md｜单一场景归档记录。
- 2026-12-06｜移动｜archive/2026-11-22-01-mcp-storage-init/assets/test-runs/RUN-001/pytest.xml → evidence/pytest.xml｜历史 JUnit 快照（普通 mv）。

## 关键变化
- 2026-12-06：由归档 Feature `2026-11-22-01-mcp-storage-init` 迁出。判为已完成：需求只有补齐与不变两条，当前版本参数化用例本轮实跑 3 passed 且断言与本需求逐条对应。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
