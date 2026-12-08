# 节点结果缓存关闭与重开验收报告

2026-12-07，按 [guide_prompt.md](guide_prompt.md) 执行。本报告区分代码核对、自动化验证与真实宿主证据；本轮未重启 8188 宿主，真实宿主正常关闭验收仍未执行。

## 任务范围

核对正常关闭与开库恢复的节点结果缓存调用链，在隔离数据根补齐自动化验收，复核主线 `report-02.md` 的异常退出证据，更新本 Feature 日志并决定归档状态。不提交、不推送。

## 已核对的实现与契约

- 正常关闭：宿主 `on_cleanup` 与 `atexit` 调用 `_install_cleanup.close`（`astrophoto/host/extension.py`），进入 `StorageLifecycle.close`（`astrophoto/storage/lifecycle.py`）后调用 `StorageRuntime.close`（`astrophoto/storage/runtime.py`）。该方法先停业务服务，任一停止失败即抛出首个错误并不清理缓存、不释放数据库与锁；全部停止后依次执行 `node_results.close()`、`cache.clear_after_session()`、数据库 `dispose`、释放根锁与实例锁。
- `NodeResultStore.close()`（`astrophoto/storage/node_results.py`）先置 `_closing`，仍有正式结果租约时抛 `STORAGE_BUSY`；否则调用 `recover()`，逐个 `wf-*`/`explicit` 作用域执行 `clear()`，再删除遗留 `working-*`、`retired-*` 目录并回收空目录。关闭失败后 `_stopped` 保留已停服务，重试关闭不会重复停止，也不重复清理已确认空闲的资源。
- 开库恢复：宿主路径 `DataRoots.open` 先取实例锁与根锁，再经 `AstroPhotoRuntime.initialize` 到 `StorageRuntime._initialize`，在返回服务前执行 `node_results.recover()`；`recover_cache=True` 时另执行 `cache.clear_after_session()`。即启动回收节点缓存不依赖 `recover_cache`，该标志只控制会话缓存清理。
- 所有权边界：节点结果只在 `runtime/cache/wf-<工作流身份>/node-<节点执行身份>/` 与 `runtime/cache/explicit/<令牌>/`；`recover()` 只匹配这些名称，缓存桶、身份标记及其他无关文件不进入节点清理。受管素材位于工作区 `objects/`，只由素材库删除流程处理；数据根外原件与节点缓存无交集。
- 与需求一致的已有行为：发布失败保留上次成功结果（`tests/backend/test_node_results.py::test_failed_preview_publish_preserves_previous_output_set`）；单次运行内的作用域撤销见 `2026-11-28_节点结果作用域与删除撤销`，不在本 Feature 范围。
- 文档现行契约：`docs/modules/workflow.md` 的节点结果章节写明「正常关闭及启动时清理节点缓存」，`docs/modules/storage.md` 写明停止失败时不清理无法确认空闲的缓存、不释放数据库与锁。

## 本轮新增自动化验证

在 `tests/backend/test_node_results.py` 新增三项，均在 `tmp_path` 隔离数据根中运行：

- `test_normal_close_clears_every_node_result_and_next_open_starts_empty`：两个工作流各一个节点作用域加一个显式令牌作用域写入真实结果，各收录为受管素材；正常关闭后三个作用域目录均消失，缓存身份标记、无关文件、数据根外原文件与受管素材保持；`recover_cache=True` 重开后旧结果不恢复，受管素材仍可解析，重跑同一作用域产生新结果。
- `test_close_refuses_to_clear_a_node_result_that_is_still_being_read`：正式结果租约未释放时 `runtime.close()` 返回 `STORAGE_BUSY`，文件仍可读；租约结束后重试关闭成功并清理作用域。这是运行时层对现行契约的验证，模拟在途读取，不是真实宿主并发。
- `test_open_clears_node_results_left_by_an_abnormal_exit`：两个工作流加显式令牌的结果与遗留 `working-*` 暂存目录在不执行关闭的情况下保留，重新开库被回收，无关文件保持，随后可写入新结果。

## 验证结果

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| 节点结果与相邻回归 | `uv run pytest tests/backend/test_node_results.py tests/backend/test_node_cache_identity.py tests/backend/test_workflow_results.py tests/backend/test_node_result_intake.py tests/backend/test_storage_init.py -q` | 162 通过 |
| 存储与 Siril 回归 | `uv run pytest tests/backend/test_storage.py tests/backend/test_siril.py -q` | 135 通过，26 跳过（真实 Siril 用例按环境跳过） |
| Ruff | `uv run ruff check tests/backend/test_node_results.py astrophoto/storage/node_results.py astrophoto/storage/runtime.py` | All checks passed |
| 文档导航 | `uv run pytest tests/packaging/test_document_navigation.py` | 4 通过 |

## 主线 report-02 证据复核

证据文件：[主线 report-02.md](../2026-12-07_重新设计AstroPhoto数据目录搭建方式/report-02.md)。
- 声称：真实 8188 宿主提交两个含复制合成文件提取节点的工作流，强制停止后重启，开库前遗留缓存仍在，开库后两个工作流缓存被回收，SQLite 实例 ID 保持。
- 与当前实现一致：强制停止不执行关闭清理，恢复只发生在下次开库且处于实例锁内；`recover_cache=True` 的开库路径会回收遗留作用域并保留配置与数据库身份。
- 范围与局限：该证据只覆盖异常退出后的启动回收，不覆盖正常关闭清理；环境是隔离开发数据根 `.artifact/dev-home/.astrophoto` 与当时 PID 11680 的宿主，属于一次性现场记录，工作流与复合 ID 由宿主 API 注入，未复跑浏览器画布执行。
- 只读观察（非验收）：当前 8188 宿主为 PID 47548，开发数据根仍为 `.artifact/dev-home/.astrophoto`，`runtime/cache/` 只剩身份标记，与上次开库回收后的状态相符。

## 未执行与未覆盖

- 真实宿主正常关闭后的重开验收未执行：正常关闭只在宿主卸载或进程退出时触发，没有可用的 HTTP 关闭入口；指南禁止为复现实测随意停止用户宿主，本轮未取得重启授权。
- 真实宿主在途读取（正式结果仍被队列占用时关闭）未实测，只有运行时层模拟；宿主日志会记录关闭失败并保留锁，直到进程退出或重试成功。
- 直接 `AstroPhotoRuntime.initialize`（`coordinate=False` 的隔离入口）不持有实例锁，其 `recover()` 依赖调用方保证独占；正常宿主开库路径由 `DataRoots.open` 持锁，单实例约束未被破坏。
- 真实 Siril 节点产生缓存后关闭重开未复跑，真实用例随环境跳过。

## 风险与后续建议

- 正常关闭的真实宿主验收需要一次宿主重启授权；确认后按 S1 提交一个复制文件节点，关闭宿主、检查 `runtime/cache` 无节点作用域，再启动宿主确认不恢复。
- 关闭期间若正式结果仍被占用，关闭失败是现有契约而非缺陷；此时缓存保留到下次开库回收，符合「异常退出遗留」路径。
- 未发现需求、文档与实现冲突，未做产品行为改动。本轮未提交、未推送。
