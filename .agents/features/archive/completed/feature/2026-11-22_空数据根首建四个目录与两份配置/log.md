# 空数据根首建四个目录与两份配置

## 当前状态
- 状态：已完成。
- 目标：空数据根首次开库时生成 `config/ database/ storage/ runtime/` 四个顶层目录，并写入 `config/manifest.json`、`config/settings.json` 两份配置。
- 进度：2026-12-07 按数据目录主线的最新决定核对实现，补充首建自动化断言并只读复核真实宿主创建的开发根。交付报告：[report-01.md](report-01.md)。
- 剩余工作：无自动化缺口；本轮未重新执行真实宿主首建过程，界面创建通知与用户预览未复核。
- 待决定：无。

## 当前需求
- R1：空根首建只建四个顶层目录，不清空、不覆盖已有内容（已确认，历史 PRD D-07 原文要点）。
- R2：首建写 `manifest.json`（`format_version=1`、`instance_id`、`initial_workspace_id`、`initialized=true`）与 `settings.json`（`schema_version=1`、`revision=0`、`workspace.default_workspace_id`、`workspace.write_policy`、`cache.max_size_gb=20`）（已确认，D-10/D-11）。
- R3：两个 ID 必须是合法 UUID，且 `default_workspace_id == initial_workspace_id`（已确认，历史 AC-01）。
- R4：验收只收窄到首建结构与两份 JSON，其余 FR 不因此视为完成（已确认，D-14）。

## 方案与决策
- 数据根固定在当前用户目录下的 `.astrophoto`（`astrophoto/core/paths.py` 的 `data_home`），`ASTROPHOTO_HOME` 已移除；测试与开发通过隔离 `HOME`/`USERPROFILE` 指定数据根（`tests/conftest.py`）。路径解析不建目录（历史决定 D-02）。
- 首建由数据根流程协调：`check_data_root` 拒绝未知顶层内容，`ensure_data_root` 按声明准备 open 阶段目录，`load_or_create_manifest`、`load_or_create_settings` 各写一次 JSON；协调记录与锁都在根内（`astrophoto/storage/data_root.py`、`astrophoto/storage/initializer.py`）。业务初始化完成后同一流程把 `initialized` 置为 true（`astrophoto/storage/runtime.py`）。
- 目录声明在 `astrophoto/storage/layout.py` 的 `DEFAULT_LAYOUT`：open 阶段声明 `config/`、`database/`、`storage/`、`runtime/`、`runtime/locks/`、`runtime/logs/`；`storage-recovery/` 属于存储恢复阶段，`runtime/cache/` 由缓存所有者在组件启用阶段创建。首建验收要求四个顶层目录与两份配置，允许其他已声明目录按其阶段出现。
- `ensure_default` 在首建时要求 `settings.workspace.default_workspace_id == manifest.initial_workspace_id`，否则报 `RECOVERY_REQUIRED`；这是两个 ID 相等的实现保证。
- 以上除数据根固定与声明式布局外是历史 Feature 的既有决定，非本轮新决定。历史回执中的 `settings.imports.default_mode` 已从设置模型删除，只按旧快照看待。

## 验收场景
### S1：空根首建四目录与两份配置（关联 R1–R3）
- 前置条件：隔离空数据根（测试隔离 `HOME`/`USERPROFILE` 并显式传入数据根），扩展已加载但未开库，目录不存在。
- 操作与输入：面板触发的 `POST /astrophoto/v1/storage/open`（等价 `DataRoots.open` → `AstroPhotoRuntime.initialize`）。
- 预期结果：四个顶层目录齐备；两份 JSON 被现有读取器读出；两个 ID 为合法 UUID 且相等；`initialized=true`。
- 当前验证：通过（自动化）。2026-12-07 `uv run pytest tests/integration/test_storage_init.py -q` 16 passed，含新增 `test_first_open_creates_declared_directories_and_identity_configs`；`uv run pytest tests/integration/test_status_api.py -q` 3 passed；`uv run ruff check tests/integration/test_storage_init.py` 通过。
- 真实宿主：8188 开发宿主在 2026-12-07 由不存在的数据根首建（[report-02.md](../2026-12-07_重新设计AstroPhoto数据目录搭建方式/report-02.md)）；本轮只读复核该宿主创建的根，顶层恰为 `config/ database/ storage/ runtime/`，两份配置经 `load_manifest`、`load_storage_settings` 读出，两个 ID 为合法且相等的 UUID，`initialized=true`、`schema_version=1`、`revision=0`、`max_size_gb=20`。本轮未重新执行首建过程。
- 未覆盖项：真实宿主上的界面创建通知与用户预览；历史证据 `evidence/RUN-003/test_first_load.py` 断言已删除字段，当前代码不可重放。

## 影响文件

- 2026-12-07｜修改｜tests/integration/test_storage_init.py｜新增首次开库生成四目录、两份配置与两个相等工作区 ID 的断言。
- 2026-12-07｜修改｜.agents/features/archive/completed/feature/2026-11-22_空数据根首建四个目录与两份配置/log.md｜更新需求状态、验证结论、未覆盖项与归档记录。
- 2026-12-07｜新增｜.agents/features/archive/completed/feature/2026-11-22_空数据根首建四个目录与两份配置/report-01.md｜本轮核对、测试与真实宿主复核的交付报告。
- 2026-12-07｜修改｜.agents/features/archive/completed/feature/2026-11-22_空数据根首建四个目录与两份配置/guide_prompt.md｜归档后修正指向数据目录主线的相对链接。
- 2026-12-07｜修改｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/log.md｜修正指向本 Feature 归档位置的相对链接。
- 2026-12-07｜移动｜.agents/features/2026-11-22_空数据根首建四个目录与两份配置/ → .agents/features/archive/completed/feature/2026-11-22_空数据根首建四个目录与两份配置/｜判定完成后按 feature-lifespan 归档，活动目录退出。
- 2026-12-06｜移动｜`archive/2026-11-22-01-mcp-storage-init/assets/reviews/`（4 份 REVIEW 报告与 diff）、`assets/test-runs/RUN-001/`（2 份环境与候选基线）→ `evidence/reviews/`、`evidence/RUN-001/`｜第五阶段按场景归属搬迁的共享评审证据（主 Agent 执行）。
- 2026-12-06｜新增｜.agents/features/2026-11-22_空数据根首建四个目录与两份配置/log.md｜由历史 Feature 迁出的单一场景记录。
- 2026-12-06｜移动｜archive/2026-11-22-01-mcp-storage-init/assets/test-runs/RUN-001/ → evidence/｜head.txt、before-install.json、host-child.py、host-acceptance.py（普通 mv）。
- 2026-12-06｜移动｜RUN-001/host/o/ → evidence/host/o/｜01-first-command.json、after-install-before-start.json、result.json、after-first.json、first-readers.json。
- 2026-12-06｜移动｜RUN-001/host/d/ → evidence/host/d/｜01-first-command.json、after-install-before-start.json、result.json、traceback.txt。
- 2026-12-06｜移动｜RUN-003/ → evidence/RUN-003/｜test_first_load.py、execution.txt、pytest.xml、baseline.json（69 份文件 SHA-256 基线）。

## 关键变化
- 2026-12-07：按数据目录主线的最新决定核对：数据根固定、移除 `ASTROPHOTO_HOME` 描述，首建改按声明式布局核对；新增首建集成断言并通过；只读复核真实宿主创建的开发根；判定完成并归档到 `archive/completed/feature/`。
- 2026-12-06：从归档 Feature `2026-11-22-01-mcp-storage-init` 拆出「空根首建」单一场景。判定未验证：当前版本只有部分断言用例通过，四目录与 ID 相等、真实宿主首建均未经本轮复核。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
