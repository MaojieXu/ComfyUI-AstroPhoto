# 重置进行中拒绝开库请求

## 当前状态
- 状态：已完成并归档；受控集成已验证（2026-12-07）。
- 目标：生命周期处于 `resetting` 时，`POST /storage/open` 返回 423 `STORAGE_BUSY`，不启动新的初始化尝试。
- 进度：`open()` 已有 `resetting` 分支并抛 `STORAGE_BUSY`；2026-12-07 补入「重置中并发开库 → 423 且不启动尝试」的集成用例（见 [report-01.md](report-01.md)）。
- 剩余工作：无；真实宿主网络时序未验证，见验收场景。
- 待决定：无。
- 执行指南：[guide_prompt.md](guide_prompt.md)。

## 当前需求
- R1：重置期间不受理开库请求，返回 423 `STORAGE_BUSY`（已确认，历史设计稿未覆盖、由现行实现与 `docs/modules/storage.md:32` 的状态表确立）。
- R2：被拒的请求不得启动后台尝试，也不得改变 `reset.step`（已确认，同上）。
- R3：重置结束后仍可正常开库（已确认，同上）。

## 方案与决策
- `open()` 在锁内按 `closing/closed → STORAGE_UNAVAILABLE`、`resetting → STORAGE_BUSY` 的顺序判断，之后才可能 `_start_locked`（`astrophoto/storage/lifecycle.py:237-246`）。
- `STORAGE_BUSY` 归入 `BUSY` 类，映射 423（`astrophoto/core/error_catalog.py:37,88,117`）。
- 该行为是现行实现的补充约定，历史设计稿的 7 状态表没有 `resetting`（后由搬迁/重置需求扩展）。文档已在现状表中写入，属既成约定而非本轮新决定。

## 验收场景
### S1：resetting 时开库被拒（关联 R1–R3）
- 前置条件：`GET /storage` 返回 `status == "resetting"`，且重置仍在进行。
- 操作与输入：带浏览器凭据 `POST /storage/open`。
- 预期结果：HTTP 423，错误码 `STORAGE_BUSY`；`reset.step` 不变；无新尝试启动；重置完成后可正常开库。
- 当前验证：通过（受控集成，隔离数据根）。`uv run pytest -q tests/integration/test_storage_reset.py -k busy` → **1 passed**（用例 `test_http_open_is_busy_while_a_reset_is_running`，第 192 行起）；同时在 `tests/backend/test_storage_reset.py` 组内运行得 **25 passed / 2 skipped**（跳过的 2 例为跨卷备份用例，需 `ASTROPHOTO_TEST_BACKUP_VOLUME`）。用例在 `reset_storage` 处受控阻塞，断言 423 `STORAGE_BUSY`、`status` 仍为 `resetting`、`reset.step` 不变、`open_storage_resources` 调用次数不变（无新尝试）；释放后 `ready` + `reset.step == "completed"`，再次 `POST /storage/open` 返回 200。
- 未覆盖项：真实宿主网络时序下的同一行为未执行；用例依赖内部函数名（`astrophoto.storage.reset.reset_storage`、`astrophoto.host.bootstrap.open_storage_resources`）作为受控阻塞与计数点，重命名时需同步修改。

## 影响文件
- 2026-12-06｜新增｜.agents/features/2026-12-05_重置进行中拒绝开库请求/log.md｜单一场景记录。
- 2026-12-07｜新增｜.agents/features/2026-12-05_重置进行中拒绝开库请求/report-01.md｜本轮交付报告。
- 2026-12-07｜修改｜tests/integration/test_storage_reset.py｜新增 `test_http_open_is_busy_while_a_reset_is_running`，并补入 `threading.Event`、`bootstrap`/`reset` 模块导入。
- 2026-12-07｜移动｜.agents/features/2026-12-05_重置进行中拒绝开库请求/ → .agents/features/archive/completed/feature/2026-12-05_重置进行中拒绝开库请求/｜用户确认归档；以上活动路径为历史记录。

## 关键变化
- 2026-12-07：复核受控集成测试与报告，用户确认归档；真实宿主网络时序仍未验证。
- 2026-12-07：补入重置中并发开库的集成用例并通过；S1 由「未执行」变为「受控集成已验证」，真实宿主未执行。未改源码。
- 2026-12-06：由归档 Feature `2026-12-05-01-data-directory-optimization` 迁出。判定未验证：实现存在，但重置期间调用开库接口的路径无任何用例。
