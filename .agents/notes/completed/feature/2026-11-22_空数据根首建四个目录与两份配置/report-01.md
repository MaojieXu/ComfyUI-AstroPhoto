# 空数据根首建核对与归档交付报告

2026-12-07，按 [guide_prompt.md](guide_prompt.md) 完成本 Feature 的核对、自动化补充、日志更新与归档。执行方为 Pi Agent；未委派子 Agent。

## 任务范围

- 以数据目录主线的最新用户决定和当前实现为准，核对本 Feature 的 [log.md](log.md)。
- 复用现有隔离设施，补充首次开库后 `manifest.json` 的 `initial_workspace_id` 与 `settings.json` 的 `workspace.default_workspace_id` 均为合法 UUID 且值相同的自动化断言。
- 记录自动化与真实宿主的实际结果、未覆盖项，写交付报告，满足完成条件后按 feature-lifespan 归档并修复受影响链接。

## 实际完成内容

- 核对当前实现：数据根固定为 `Path.home()/".astrophoto"`（`astrophoto/core/paths.py`），`on_load` 只注册路由，首建由 `POST /astrophoto/v1/storage/open` 触发；顶层目录由 `astrophoto/storage/layout.py` 的 `DEFAULT_LAYOUT` 声明，`astrophoto/storage/initializer.py` 与 `astrophoto/storage/runtime.py` 负责准备目录、写两份配置并在业务初始化结束后置 `initialized=true`。
- 新增 `tests/integration/test_storage_init.py::test_first_open_creates_declared_directories_and_identity_configs`：从不存在的数据根经 `POST /storage/open` 开库，断言顶层恰为 `config/ database/ storage/ runtime/`，用 `load_manifest`、`load_storage_settings` 读出两份配置，两个工作区 ID 为规范 UUID 且相等，并核对 `format_version=1`、`initialized=true`、`schema_version=1`、`revision=0`、`write_policy=default`、`cache.max_size_gb=20`。
- 更新本 Feature 的 `log.md`：数据根描述改为固定用户目录、测试与开发通过隔离用户目录进行；记录自动化结论、真实宿主复核范围与未覆盖项；归档时修正相对链接。
- 修正数据目录主线 `log.md` 中指向本 Feature 的相对链接。

## 文件变更

| 路径 | 变化 |
| --- | --- |
| tests/integration/test_storage_init.py | 新增 `test_first_open_creates_declared_directories_and_identity_configs` 与两份配置读取器导入 |
| .agents/features/archive/completed/feature/2026-11-22_空数据根首建四个目录与两份配置/log.md | 更新状态、数据根描述、验证结论、影响文件与关键变化 |
| .agents/features/archive/completed/feature/2026-11-22_空数据根首建四个目录与两份配置/report-01.md | 新增本报告 |
| .agents/features/archive/completed/feature/2026-11-22_空数据根首建四个目录与两份配置/guide_prompt.md | 归档后修正指向数据目录主线的相对链接 |
| .agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/log.md | 修正指向本 Feature 归档位置的相对链接 |

## 关键发现与证据

- 两个 ID 相等不是巧合：`astrophoto/storage/locations.py` 的 `ensure_default` 在首建时要求 `settings.workspace.default_workspace_id == manifest.initial_workspace_id`，不一致直接报 `RECOVERY_REQUIRED`。新增断言对该保证做端到端固定。
- 首建的顶层判定由 `astrophoto/storage/initializer.py` 的 `check_data_root` 从 `DEFAULT_LAYOUT` 派生顶层白名单，因此新声明目录不会误判为未知内容；`storage-recovery/` 与 `runtime/cache/` 分别在恢复阶段和组件启用阶段创建，不影响首建四目录验收。
- 已有测试覆盖相邻行为：`tests/integration/test_storage_init.py::test_http_init_repairs_and_rechecks_the_host_root` 断言顶层集合与 `/storage/init` 的 `checks`；`tests/backend/test_storage_init.py::test_host_startup_checks_and_repairs_top_level_directories` 覆盖缺失顶层目录的同次补齐与冲突拒绝；`test_registered_root_never_reenters_creation_after_manifest_regression` 覆盖 `initialized` 回退时拒绝重入。此前缺少的是首建后两份配置内容与两个 ID 相等的断言。
- 真实宿主证据：数据目录主线 [report-02.md](../2026-12-07_重新设计AstroPhoto数据目录搭建方式/report-02.md) 记录 8188 开发宿主在数据根不存在时首建。本轮以只读方式复核该宿主创建的 `.artifact/dev-home/.astrophoto`：顶层恰为 `config/ database/ storage/ runtime/`，两份配置可被现有读取器读出，两个 ID 为合法且相等的 UUID（`dcd0a6ff-466d-422a-9a34-cc0f5a1893c1`），`initialized=true`、`schema_version=1`、`revision=0`、`max_size_gb=20`。
- 本轮未启动、重启或清空任何真实宿主数据根，未修改运行中宿主的状态（`/astrophoto/v1/storage` 当前为 `not_open`，未触发开库）。

## 验证方式与结果

| 检查 | 结果 |
| --- | --- |
| `uv run pytest tests/integration/test_storage_init.py -q` | 16 passed（含新增用例） |
| `uv run pytest tests/integration/test_storage_init.py -q -k first_open` | 1 passed |
| `uv run pytest tests/integration/test_status_api.py -q` | 3 passed |
| `uv run ruff check tests/integration/test_storage_init.py` | All checks passed |
| 真实宿主开发根只读复核 | 四目录、两份配置、ID 合法且相等、`initialized=true` |

自动化均为项目独立 uv 环境中的真实临时目录与真实 SQLite，无替身；宿主 API 未参与该用例。未运行完整回归，改动仅新增一个集成用例与相对链接。

## 未覆盖范围

- 未重新执行真实宿主首建过程：真实宿主结论来自主线 2026-12-07 的首建记录加本轮只读复核，本轮没有观察创建事件本身。
- 界面创建通知（`storage_created`）与用户预览未复核，按项目规则需用户自行预览确认。
- 历史证据 `evidence/RUN-003/test_first_load.py` 断言已删除的 `settings.imports.default_mode`，当前代码不可重放；`evidence/host/d/result.json` 为历史 Fail 且根因未定，均只作为历史附件保留。
- 未提交、未推送（用户未要求）。

## 风险与后续建议

- 若后续把 `default_workspace_id` 改为可在首建时指向其他工作区，`ensure_default` 的相等要求与新增断言需同步复核。
- 真实宿主首建的界面提示可在下一次用户预览时顺带确认，不影响本次结构验收。

## 归档

Feature 移入 `.agents/features/archive/completed/feature/2026-11-22_空数据根首建四个目录与两份配置/`。同目录 `guide_prompt.md` 与本日志内指向数据目录主线的相对链接已按新层级修正。
