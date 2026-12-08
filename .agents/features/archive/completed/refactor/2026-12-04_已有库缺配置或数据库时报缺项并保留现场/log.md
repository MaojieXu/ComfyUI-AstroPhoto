# 已有库缺配置或数据库时报缺项并保留现场

## 当前状态

- 状态：已完成并归档（2026-12-06 判定）。
- 目标：打开已有数据目录时，若设置不可读、数据库缺失或默认位置不可确认，开库失败并报出缺项与位置，保留既有配置与素材，用户处理后可用同一入口重试。
- 判定依据：本轮实跑开库集成用例 3 组（参数化 6 项）通过，覆盖缺设置与缺数据库两类失败及其重试。
- 剩余工作：无（本场景范围内）。
- 未覆盖：真实用户的恢复流程（找回原数据库或从备份还原）只在隔离数据根模拟。

## 当前需求

- R1（已确认方向，2026-12-04 架构重设计 R2）：已有库缺主配置、数据库或无法确认素材位置时报告缺项并等待处理，处理完成后由前端重试。
- R2（已确认，2026-12-04 PRD）：`assets.db` 缺失时提示恢复原数据库，恢复前保持开库失败。

## 方案与决策

- 开库区分首建、旧库、未完成初始化与证据缺失四类，只有证据完整时才继续；缺失时进入 `waiting_user` 阶段并携带错误码与缺项（`astrophoto/storage/lifecycle.py:29,350`）。
- 缺失数据库的错误文案固定提示恢复原数据库后重试（`astrophoto/storage/lifecycle.py:34`）。
- 失败不删除磁盘内容，只保留原错误、阶段与诊断编号；重试复用同一开库入口。
- 上述为 2026-12-04 历史设计，本轮按现行用例复核。

## 验收场景

### S1：缺设置或缺数据库时失败并保留现场，处理后重试成功（关联 R1、R2）

- 前置条件：已初始化过的隔离数据根；分别移除设置文件与 `assets.db`。
- 操作与输入：请求开库；读取失败阶段与错误码；补回缺失文件后再次请求开库。
- 预期结果：失败阶段为 `waiting_user`，错误码指向缺失的设置或数据库；已有配置与素材未被改动；补回后同一入口开库成功并可查原登记。
- 当前验证：通过。本轮 `uv run pytest -q tests/integration/test_storage_init.py::test_http_open_preserves_missing_or_invalid_settings_then_retries tests/integration/test_storage_init.py::test_open_reports_missing_database_or_default_workspace tests/integration/test_storage_init.py::test_http_open_waits_for_browser_and_shares_an_attempt` → **6 passed**（前两项按缺项参数化）。
- 未覆盖项：真实前端面板上的缺项提示文案与恢复引导；跨宿主同时持有旧库的场景。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/refactor/2026-12-04_已有库缺配置或数据库时报缺项并保留现场/log.md`｜单场景归档记录。
- 2026-12-04（历史）｜新增｜`astrophoto/storage/lifecycle.py`、`astrophoto/storage/initializer.py`｜开库阶段、缺项判定与恢复保护。

## 关键变化

- 2026-12-04：确认缺配置或数据库时报告缺项并等待用户处理（历史决定）。
- 2026-12-06：拆出本单场景，本轮实跑缺项与重试用例通过，判为已完成。
