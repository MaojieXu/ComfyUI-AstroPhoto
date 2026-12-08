# 数据根写入遇到磁盘空间不足

## 当前状态
- 状态：已完成（2026-12-07 归档至 `archive/completed/feature/`）。
- 目标：开库写入遇到 `ENOSPC`/WinError 112 时报告 `INSUFFICIENT_DISK_SPACE`，进入 `waiting_retry` 并按 30 秒重试，不发布半成品服务。
- 进度：错误映射、分类、异步开库错误状态、现场保留、故障解除后自动恢复及直返 507 均有自动化覆盖。
- 剩余工作：无自动化缺口。真实满盘与真实宿主未复现，原因见 S1 的未覆盖项。
- 待决定：无。
- 交付报告：[report-01.md](report-01.md)；交接指南 [guide_prompt.md](guide_prompt.md) 作为历史任务入口保留。

## 当前需求
- R1：磁盘空间不足报 `INSUFFICIENT_DISK_SPACE`，按 30 秒重试（已确认，历史设计稿失败表）。
- R2：异步开库请求受理后返回 202，后台错误通过生命周期状态报告；直接返回空间不足错误的接口沿用现行 507 错误分类（2026-12-07 用户确认）。
- R3：失败期间不发布服务，`ready` 回调不触发（已确认，同上）。

## 方案与决策
- `OSError` 的 `errno.ENOSPC` 或 `winerror == 112` 映射为 `INSUFFICIENT_DISK_SPACE`（`astrophoto/storage/lifecycle.py:103-104`）。
- 该码不在 `USER_ERRORS`，因此落到 `waiting_retry` + `RETRY_SECONDS = 30`（`lifecycle.py:118-119,733-737`）。
- 错误目录把该码归入 `LIMIT`，映射 507（`astrophoto/core/error_catalog.py:40`）。
- 2026-12-07 用户确认按现行异步开库方式补充测试。开库请求受理状态与后台错误码分别验证。
- 复用现有初始化写入失败用例并参数化，而不是复制一份断言：两个真实写入边界（首建 `config/settings.json`、首建定稿 `config/manifest.json`）× {`EACCES`, `ENOSPC`, WinError 112}，期望错误码随故障类型变化。用例由 `test_denied_initialization_write_...` 改名为 `test_failed_initialization_write_...`。
- 直返 507 此前只有错误目录断言（`tests/backend/test_error_catalog.py`），没有走 HTTP 的用例；在 `tests/integration/test_http_dispatch.py` 为 dispatch 的 `OSError` 映射补 `ENOSPC` 与 WinError 112 两条。
- 本轮未修改实现：注入用例证明现有实现已满足 R1–R3。

## 验收场景
### S1：初始化空间不足时报告错误并自动重试（关联 R1–R3）
- 前置条件：打开数据根时创建目录或写配置抛 `OSError(errno.ENOSPC)`（或 WinError 112）。
- 操作与输入：`POST /storage/open`，随后不主动重试。
- 预期结果：请求受理返回 202；后台状态为 `waiting_retry`、错误码 `INSUFFICIENT_DISK_SPACE`，并有 `next_retry_at`；失败期间不发布就绪服务，按现行恢复契约保留现场；解除故障后无需再次请求即可自动进入 `ready`。
- 当前验证：通过（自动化，正常开库入口，受控故障注入）。2026-12-07 `uv run pytest -q tests/integration/test_storage_init.py` → **23 passed**，其中 `test_failed_initialization_write_keeps_state_and_recovers_without_another_open[insufficient_space|insufficient_space_winerror × settings|final_manifest]` 断言：`POST /storage/open` 返回 202 且受理状态为 `opening`；`GET /storage/lifecycle` 为 `waiting_retry` + `INSUFFICIENT_DISK_SPACE` + `diagnostic_id` + `next_retry_at`、`storage_instance_id=null`、`capabilities.write=false`、`notices=[]`、`lifecycle.storage is None`（`on_ready` 未触发）；四个顶层目录、`config/roots.json`（`opened=false`）与未定稿 `config/manifest.json`（`initialized=false`）保留，`settings` 边界断言设置与数据库尚未创建，`final_manifest` 边界断言设置可读且已发布数据库与 manifest 的 `bootstrap_database` 设备/索引记录一致；解除注入后仅轮询状态（不再 POST 开库）即 `ready`，错误与 `next_retry_at` 清空，`instance_id` 与失败前一致、`storage_instance_id` 等于该实例 ID、`default_workspace_id == initial_workspace_id`、`roots.json` 的 `opened=true`、`storage_created` 通知恰一条。`RETRY_SECONDS` 压到 0.2 秒（生产默认 30 秒）。
- 直返 507 验证：`uv run pytest -q tests/integration/test_http_dispatch.py` → **8 passed**，新增 `test_direct_request_maps_a_full_disk_to_insufficient_space[None|112]` 断言同步路由抛 `OSError` 时响应 507 + `INSUFFICIENT_DISK_SPACE`；`tests/backend/test_error_catalog.py` 的 `spec_for("INSUFFICIENT_DISK_SPACE").http_status == 507` 保留。
- 未覆盖项：**真实满盘与真实宿主未复现**。当前环境无法安全构造满盘卷，故只做受控异常注入，未提交依赖真实卷的测试；`RETRY_SECONDS` 的生产值 30 秒只有代码常量与注释证据，测试内按 0.2 秒运行；界面文案与用户预览未验收。

## 影响文件
- 2026-12-06｜新增｜.agents/features/2026-11-22_数据根写入遇到磁盘空间不足/log.md｜单一场景记录。
- 2026-12-07｜修改｜.agents/features/2026-11-22_数据根写入遇到磁盘空间不足/log.md｜记录异步开库验收决定并修正 507 口径。
- 2026-12-07｜新增｜.agents/features/2026-11-22_数据根写入遇到磁盘空间不足/guide_prompt.md｜交接测试、报告与归档。
- 2026-12-07｜修改｜tests/integration/test_storage_init.py｜把初始化写入失败用例参数化为 `EACCES`/`ENOSPC`/WinError 112 并按故障类型断言错误码，用例改名为 `test_failed_initialization_write_...`。
- 2026-12-07｜修改｜tests/integration/test_http_dispatch.py｜新增同步路由 `OSError`（`ENOSPC` 与 WinError 112）映射 507 `INSUFFICIENT_DISK_SPACE` 的用例与 `errno`/`pytest` 导入。
- 2026-12-07｜新增｜.agents/features/2026-11-22_数据根写入遇到磁盘空间不足/report-01.md｜本轮测试、验证与未覆盖项的交付报告。
- 2026-12-07｜修改｜.agents/features/2026-11-22_数据根写入遇到磁盘空间不足/log.md｜更新验收结果、未覆盖项、影响文件与归档决定。
- 2026-12-07｜移动｜.agents/features/2026-11-22_数据根写入遇到磁盘空间不足/ → .agents/features/archive/completed/feature/2026-11-22_数据根写入遇到磁盘空间不足/｜判定完成后按 feature-lifespan 归档。
- 2026-12-07｜修改｜.agents/features/archive/completed/feature/2026-11-22_数据根写入遇到磁盘空间不足/guide_prompt.md｜归档后修正指向数据目录主线与验收清单的相对链接。

## 关键变化
- 2026-12-06：由归档 Feature `2026-11-22-01-mcp-storage-init` 迁出。判定未验证：实现存在但开库路径无任何用例，满盘属只能注入验证的属性。
- 2026-12-07：用户确认按异步开库补充测试。开库请求受理返回 202，后续由生命周期状态报告错误；直接返回空间不足错误的接口沿用 507 分类。
- 2026-12-07：以 `ENOSPC` 与 WinError 112 注入覆盖两个初始化写入边界的 202/`waiting_retry`/现场保留/自动重试，并补齐同步路由 507 断言，全部通过。归档 Feature `2026-11-22_数据根不可写时报告并自动重试` 的日志同步记录该用例为共享载体：`denied` 参数归其所有，本 Feature 只主张 `insufficient_space` 与 `insufficient_space_winerror` 参数。判定完成并归档。
