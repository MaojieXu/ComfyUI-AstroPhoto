# 交付报告 01：重置进行中拒绝开库请求的集成用例

## 任务范围

按 `guide_prompt.md`（2026-12-07 交接）执行：核对既有覆盖，补一条可重复的集成测试，在重置实际进行期间调用 `POST /storage/open`，验证 HTTP 423、`STORAGE_BUSY`、重置步骤不变、没有新的开库尝试，并在重置完成后核对正常开库。不清理或重建真实数据根，不做真实宿主验收。如现行实现与已确认需求不同则先报告；本轮实现与 R1–R3 一致，未改源码。

## 实际完成内容

`tests/integration/test_storage_reset.py` 新增 `test_http_open_is_busy_while_a_reset_is_running`（隔离数据根，`tmp_path` + `HOME`/`USERPROFILE` 重定向）：

- 用两个 `threading.Event` 在 `astrophoto.storage.reset.reset_storage` 处受控阻塞，确保重置真正停在 `resetting`，不使用计时竞态。
- 用计数包装 `astrophoto.host.bootstrap.open_storage_resources` 观察真实的开库尝试次数；夹具初始化后为 1。
- `POST /storage/reset` 返回 202 后等待重置线程进入阻塞点，再读 `GET /storage/lifecycle`，确认 `status == "resetting"` 并记录 `reset.step`。
- 带浏览器凭据 `POST /storage/open`：断言 423 与 `error.code == "STORAGE_BUSY"`。
- 再次读取生命周期：`status` 仍为 `resetting`，`reset.step` 与拒绝前一致，开库尝试计数仍为 1（未启动新尝试，也未进入 `opening`）。
- 释放阻塞并等待重置完成：`status == "ready"`、`reset.step == "completed"`；随后 `POST /storage/open` 返回 200 且 `status == "ready"`，开库尝试计数为 2（仅重置自身的重开）。
- 清理：`finally` 中释放事件并 `runtime.lifecycle.close()`，不残留计时器、线程或临时数据根。

## 关键发现与证据

- 现行实现已满足 R1–R3：`StorageLifecycle.open()` 在锁内先判断 `closing/closed → STORAGE_UNAVAILABLE`，再判断 `resetting → STORAGE_BUSY`，之后才可能调用 `_start_locked`（`astrophoto/storage/lifecycle.py:237-246`）；`STORAGE_BUSY` 属 `BUSY` 类，映射 423（`astrophoto/core/error_catalog.py:37`）。
- 拒绝时 `_phase` 与 `_reset` 不被修改，`_attempt` 保持不变（`lifecycle.py:241-245`），所以测试用 `reset.step` 与开库尝试计数即可证明 R2，无需读取私有字段。
- 之前 `grep -rn "resetting" tests/` 只命中重置自身的步骤断言与等待循环；本用例是第一条在 `resetting` 期间调用开库接口的测试。

## 验证方式与结果

已执行（受控模拟：隔离数据根 + 受控阻塞，未使用真实宿主）：

```sh
uv run pytest -q tests/integration/test_storage_reset.py -k busy                        # 1 passed
uv run pytest -q tests/integration/test_storage_reset.py tests/backend/test_storage_reset.py  # 25 passed, 2 skipped（跨卷备份用例按 ASTROPHOTO_TEST_BACKUP_VOLUME 跳过）
uv run pytest -q tests/integration/test_storage_reset.py tests/integration/test_http_dispatch.py  # 13 passed
uv run ruff check tests/integration/test_storage_reset.py                               # All checks passed
```

用例连续两次运行均通过，单次耗时约 0.5 秒内，无 sleep 竞态。

## 未覆盖范围

- 真实宿主没有执行：未在运行中的 ComfyUI 上实拖长重置并并发开库；受控阻塞验证的是同一条 `StorageLifecycle.open()` 分支，不等同于宿主网络时序。
- 其他并发读者（`GET /status`、MCP 状态查询、素材请求）在重置中的行为不在本 Feature 的需求内，未新增断言。

## 风险与后续建议

- 无源码变更，回归风险限于测试文件。若以后把 `open()` 的 `resetting` 判断移出锁外或提前启动尝试，本用例会失败，这正是需要重新评审的变更。
- 后续：由用户决定是否需要在真实宿主复核以及是否归档；归档前按 `feature-lifespan` 移动目录并修复引用。
