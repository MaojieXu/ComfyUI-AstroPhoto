# 交付报告：数据根空间不足的异步开库验收

## 任务范围

按 [guide_prompt.md](guide_prompt.md) 补空间不足的异步开库测试：正常开库入口（`POST /astrophoto/v1/storage/open`）受理后 202、后台生命周期报告 `INSUFFICIENT_DISK_SPACE`/`waiting_retry`/`next_retry_at`、失败期间不发布就绪服务、现场保留、解除故障后自动重试到 `ready`，并核对直返空间不足错误的 507 分类。测试只使用隔离用户目录与隔离数据根，不允许真实满盘卷操作。

## 实际完成内容

1. 复用 `tests/integration/test_storage_init.py` 中已有的初始化写入失败用例（原 `test_denied_initialization_write_...`）：把注入的 `PermissionError(errno.EACCES)` 扩展为按故障类型构造 `EACCES`、`OSError(errno.ENOSPC)`、`OSError(errno.EIO)` + `winerror = 112` 三种，期望错误码分别为 `STORAGE_PATH_UNWRITABLE`、`INSUFFICIENT_DISK_SPACE`、`INSUFFICIENT_DISK_SPACE`。用例改名为 `test_failed_initialization_write_keeps_state_and_recovers_without_another_open`，保持两个真实写入边界（首建 `config/settings.json`、首建定稿 `config/manifest.json`）与既有断言，未复制第二份断言代码。
2. 在 `tests/integration/test_http_dispatch.py` 增加 `test_direct_request_maps_a_full_disk_to_insufficient_space`，参数化 `winerror=None|112`，断言同步路由抛 `OSError` 时 HTTP 507 + `INSUFFICIENT_DISK_SPACE`。
3. 未修改生产实现。检查后确认现有实现在两条路径上都满足已确认行为。

## 关键发现与证据

- 异步开库错误映射：`astrophoto/storage/lifecycle.py:103-104` 把 `errno.ENOSPC` 或 `getattr(exc, "winerror", 0) == 112` 映射为该码；该码不在 `USER_ERRORS`（`lifecycle.py:119`），`_finish_open` 因此置 `waiting_retry` 并 `_schedule_locked`（`lifecycle.py:733-737`），`RETRY_SECONDS = 30`（`lifecycle.py:118`）同时写入 `next_retry_at`（`lifecycle.py:674`）。
- 受理语义：`astrophoto/storage/routes.py:148` 对 `/storage/open` 使用 `status_from_result`，非 `ready` 一律 202；后台错误只经 `GET /storage/lifecycle` 等状态接口暴露（`lifecycle.py` 的 `_status_locked`）。
- 写入边界：`astrophoto/storage/runtime.py:163` 是首建定稿 `config/manifest.json` 的最后一次写；此时目录、未定稿 manifest、settings、数据库与创建通知均已落盘，适合验证现场保留与重试续做。`astrophoto/storage/initializer.py` 的 settings 写入是更早的边界。
- 直返 507：`astrophoto/api/dispatch.py:207-208` 把同步路由的同类 `OSError` 映射为该码，`astrophoto/core/error_catalog.py:40` 归入 `LIMIT` → 507。此前仓库内只有错误目录断言 `tests/backend/test_error_catalog.py:40`，没有任何走 HTTP 的 507 用例，属于真实缺口。
- 已初始化库的正常重开在健康状态下不写配置、不写缓存标记、不发布待定通知，因此在现有契约里满盘只可能在首次初始化（或重置/迁移等其它路径，已另有覆盖）触发开库失败；本轮因此以首建两个写入边界为注入点。

## 验证方式与结果

环境：Windows（`win32`）、项目独立 uv 环境、隔离 `HOME`/`USERPROFILE` 与 `tmp_path` 数据根，故障为受控异常注入而非真实满盘。

| 命令 | 结果 |
| --- | --- |
| `uv run pytest -q tests/integration/test_storage_init.py` | 23 passed（含 6 个新参数：`insufficient_space`/`insufficient_space_winerror` × `settings`/`final_manifest`） |
| `uv run pytest -q tests/integration/test_http_dispatch.py` | 8 passed（含 2 个新参数：`winerror=None|112`） |
| `uv run pytest -q tests/backend/test_storage_lifecycle_async.py tests/backend/test_error_catalog.py` | 13 passed |
| `uv run pytest -q tests/backend -k "storage or lifecycle or error_catalog"` | 276 passed, 3 skipped |
| `uv run pytest -q tests/integration -m "not host" -k "storage or dispatch"` | 113 passed |
| `uv run ruff check tests/integration/test_storage_init.py tests/integration/test_http_dispatch.py` | All checks passed |

新增用例覆盖的可观察行为：`POST /storage/open` 202 且受理状态 `opening`；状态接口 `waiting_retry`、错误码、`diagnostic_id`、`next_retry_at`、`storage_instance_id=null`、`capabilities.write=false`、`notices=[]`、`lifecycle.storage is None` 且 `on_ready` 未触发；保留四个顶层目录、`config/roots.json`（`opened=false`）、`config/manifest.json`（`initialized=false`），`final_manifest` 边界下 settings 可读、已发布数据库身份与 manifest 的 `bootstrap_database` 一致；解除注入后不再次 POST 开库，仅轮询状态即 `ready`，错误与 `next_retry_at` 清空，实例 ID 与失败前一致，`roots.json` 的 `opened=true`，`storage_created` 通知恰一条。

## 未覆盖范围

- 真实满盘卷未构造，也没有提交依赖真实卷的测试；结论只代表受控异常注入下的行为。
- 生产重试间隔 30 秒只有常量与注释证据，用例内压到 0.2 秒；未单独断言计时精度。
- 真实宿主进程与前端界面未验收，本 Feature 未涉及前端改动。

## 风险与后续建议

- 用例改名后，归档 Feature `2026-11-22_数据根不可写时报告并自动重试` 的日志已同步引用新名称 `test_failed_initialization_write_...`，并把该用例记录为共享载体：`denied` 参数归其所有，本 Feature 只主张 `insufficient_space` 与 `insufficient_space_winerror` 参数。两个 Feature 的后续修改都应保留对方参数。
- 若将来需要真实的满盘证据，可在独立测试卷上按需人工验证一次开库路径；不要把它加入常规测试套件。
