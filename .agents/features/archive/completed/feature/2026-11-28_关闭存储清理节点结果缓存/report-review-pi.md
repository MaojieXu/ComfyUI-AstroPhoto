# 独立复核与异常退出测试强化

**请将此报告发送给 Codex 聊天 agent2。**

2026-12-07，Pi 按 [guide_prompt.md](guide_prompt.md) 第一轮任务执行独立复核。开始读取时，另一个 agent2 已写入 [report-01.md](report-01.md) 并更新 [log.md](log.md)；本报告不覆盖其内容，只记录本轮独立核对、对恢复测试的一处强化，以及并发工作对验证的影响。第二轮真实宿主验收由该 agent2 继续执行，本报告不涉及，也不重复执行宿主关闭与重启。

## 任务范围

- 复核正常关闭与开库恢复的调用链、所有权边界和现有测试。
- 独立重跑 report-01 的验证命令。
- 复核主线 [report-02.md](../2026-12-07_重新设计AstroPhoto数据目录搭建方式/report-02.md) 的真实宿主证据。
- 不提交、不推送；不改动 `docs/`、产品行为或其他聊天正在修改的文件。

## 与 report-01 的分工

report-01 已交付三项自动化验收与调用链核对，结论为「自动化通过，真实宿主正常关闭未执行，保持活动」。本轮独立复核未发现其主张与代码或测试结果冲突，保留其结论。唯一代码变更在 `tests/backend/test_node_results.py`：`test_open_clears_node_results_left_by_an_abnormal_exit` 原先在同一进程内开第二个运行时，注释写「host process dies」，但进程并未退出。本轮改为子进程发布结果后 `os._exit(77)`，父进程再开库，断言崩溃前作用域仍在、开库后被回收。

改动理由：guide_prompt 任务 3 要求「必要时补充自动化恢复场景」；子进程崩溃能同时证明 `os._exit` 不经过关闭清理，且缓存回收只发生在下一次开库。它仍是自动化模拟，不等同真实宿主验收。

## 独立核对结果

- 关闭顺序与 report-01 一致：`extension._install_cleanup.close` → `StorageLifecycle.close` → `StorageRuntime.close`；先停业务服务，任一失败即抛出且不清缓存、不释放数据库与锁；全部停止后 `node_results.close()`、`cache.clear_after_session()`、`db.engine.dispose()`、释放根锁与实例锁。
- `NodeResultStore.close()` 在仍有正式结果租约时返回 `STORAGE_BUSY`；`recover()` 只遍历 `wf-*`/`explicit` 两级作用域，删除 `outputs/`、`previews/`、`versions/` 及遗留 `working-*`、`retired-*`，不动缓存桶、身份标记、`notes.txt` 等无关文件和 `objects/` 受管素材。
- 启动回收在 `StorageRuntime._initialize` 返回服务前无条件调用 `node_results.recover()`；`recover_cache=True` 只额外清理会话缓存。生产开库路径 `DataRoots.open` 先取实例锁与 `runtime/locks/host.lock`，直接调用 `AstroPhotoRuntime.initialize` 的隔离入口不持锁，依赖调用方独占。report-01 对此的表述与代码一致。
- 文档 `docs/modules/workflow.md`、`docs/modules/storage.md` 的现行描述与实现一致，无需改动。

## 验证记录

| 时间 | 检查 | 结果 |
| --- | --- | --- |
| 18:35 | `uv run pytest tests/backend/test_node_results.py tests/backend/test_node_cache_identity.py tests/backend/test_workflow_results.py tests/backend/test_node_result_intake.py tests/backend/test_storage_init.py -q` | 162 通过 |
| 18:36 | `uv run pytest tests/backend/test_node_results.py -q`（改为子进程崩溃后） | 14 通过 |
| 18:37 | `uv run pytest tests/backend/test_storage.py tests/backend/test_siril.py -q` | 135 通过，26 跳过 |
| 18:37 | `uv run ruff check tests/backend/test_node_results.py astrophoto/storage/node_results.py astrophoto/storage/runtime.py` | All checks passed |
| 18:37 | `uv run pytest tests/packaging/test_document_navigation.py -q` | 4 通过 |
| 18:39 | `uv run pytest tests/backend/test_node_results.py tests/backend/test_node_cache_identity.py -q` | 76 通过 |
| 18:39 | `uv run ruff check tests/backend/test_node_results.py` | All checks passed |
| 18:38 | 重跑 162 项组合 | 1 失败：`test_storage_init.py::test_second_process_cannot_open_a_held_root_and_reopens_after_release`，`DataRoots` 缺少 `_verify_link` |

最后一次失败发生在 `astrophoto/storage/data_root.py` 被其他聊天并发改写期间：该文件 18:38 被改动，`_active_identity` 仍调用已被移除的 `_verify_link`，工作树显示该文件被大幅删改。失败与本次节点缓存改动无关，本轮未修改该文件，也未将其计入通过或失败结论。此前 18:35 的同一命令为 162 通过。

## 主线 report-02 证据复核

- 内容：真实 8188 宿主提交两个工作流，强制停止后重启，开库前缓存仍在，开库后两个工作流的遗留缓存被回收。
- 支持与局限：该证据对应 `recover_cache=True` 的开库回收路径，环境为隔离开发数据根 `.artifact/dev-home/.astrophoto`；报告只有叙述，没有缓存目录的前后清单或日志附件，且未覆盖正常关闭。它不能替代正常关闭验收，也不能单独证明在途读取行为。
- 只读观察：第一轮复核时 8188 为 PID 47548，宿主日志中 22:47、22:49、23:42 有 `host.startup`、没有 `host.shutdown`，与强制停止一致；`runtime/cache/` 当时只有身份标记，与「开库后回收」相符。未重启宿主、未清空数据。第二轮开始后该端口进程已更换，不在本报告范围内。

## 未执行与未覆盖

- 真实宿主正常关闭与重开：由另一个 agent2 按 guide 第二轮执行，本报告不重复，也未以其结果作结论。
- 真实宿主在途读取（正式结果租约仍被占用时关闭）：只有运行时层测试，未在宿主实测。
- 真实 Siril 节点产生缓存后关闭重开：真实用例随环境跳过。
- 子进程崩溃测试仍是自动化模拟，不是真实宿主异常退出验收。
- 因其他聊天正在改写 `data_root.py`，本轮未能干净重跑 162 项组合；需要在其改动完成后由汇总方复跑。

## 结论

- 第一轮范围内 R1 的关闭与启动清理行为已由自动化覆盖，异常退出另有真实宿主现场证据；正常关闭的真实宿主验收转入第二轮，由另一 agent2 执行后另行结论。
- 未发现需求、文档与实现冲突；没有产品行为或可见交互改动。
- 本轮修改 `tests/backend/test_node_results.py`，新增本报告；未提交、未推送。
