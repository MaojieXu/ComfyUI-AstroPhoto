# 真实宿主正常关闭与重开验收报告（第二轮）

2026-12-07，按 [guide_prompt.md](guide_prompt.md) 第二轮任务执行。目标开发宿主、隔离开发数据根、两个工作流作用域与一个显式令牌作用域均经真实 8188 宿主执行产生；正常关闭前后和重新开库前后的结果分别记录，未把强制停止或运行时层模拟计入验收。

## 任务范围

识别 8188 实际进程、命令、工作区与生效数据根；用合成输入在真实宿主生成至少两个可识别节点结果作用域；以真实触发宿主清理钩子的方式正常关闭，关闭后、重启前检查作用域与无关内容；重新启动并经开库入口确认旧结果未恢复、可再生成新结果。不含代码修改、提交和推送。

## 环境与进程

| 项 | 值 |
| --- | --- |
| 宿主工作区 | `C:\Users\Administrator\Desktop\WorkSpace\ComfyUI-0.46.0` |
| 命令 | `main.py --cpu --listen 127.0.0.1 --port 8188` |
| 进程 | 第一轮 PID 48796（实际监听，父进程 68392 为 `.venv\Scripts\python.exe` 转发）；第二轮 81176、70564（父进程 42048、76728） |
| 用户目录 | `.artifact\dev-home`（`USERPROFILE`，取自进程环境） |
| 数据根 | `custom_nodes\ComfyUI_AstroPhoto\.artifact\dev-home\.astrophoto`，`/status` 的 `data_home` 一致 |
| 实例 | `5c127dfa-68d0-4566-a4ba-e265a3416227`，两轮开库后不变 |

## 执行与证据

### 节点结果产生（关闭前）

`.artifact/tmp/acc2/src/{alpha,beta}.fit` 为数据根外的合成源文件。以宿主 `/prompt` 提交两个工作流，`extra_data.extra_pnginfo.workflow.id` 分别为 `acc2-alpha-20261207T1842`、`acc2-beta-20261207T1842`；节点均执行成功（`status_str: success`）：

- `runtime/cache/wf-acc2-alpha-20261207%541842/node-1/outputs/folder_path/alpha.fit`
- `runtime/cache/wf-acc2-beta-20261207%541842/node-7/outputs/folder_path/{alpha,beta}.fit`
- `runtime/cache/explicit/11111111-2222-3333-4444-555555555555/outputs/folder_path/beta.fit`（节点 8 带显式令牌）
- 无关内容标记 `runtime/cache/acc2-unrelated-marker.txt`，缓存身份标记 `.astrophoto-cache.json`
- 执行前 `/queue` 为空，执行后为空

文件内容与源一致（`ACC2-ALPHA-SYNTHETIC-...`、`ACC2-BETA-SYNTHETIC-...`），说明复制真实发生而非空壳目录。

### 正常关闭（第一轮，18:42）

向宿主控制台发送 `CTRL_C_EVENT`（控制台成员仅 48796 与 68392，未含其他进程）。宿主记录：

```text
00:42:05.389Z host.lifecycle host.shutdown started
00:42:05.410Z host.lifecycle host.shutdown finished succeeded
```

进程在 18:42:06 退出，8188 停止监听。**在任何重启之前**读取 `runtime/cache`：三个作用域目录及 `explicit/` 全部消失，只剩 `.astrophoto-cache.json` 与无关标记；数据根外源文件（29/27 字节，18:41 时间戳）仍在。即清理发生在宿主关闭，不是下一次开库。

关闭由 `atexit` 注册的 `close()` 完成，不是 aiohttp `on_cleanup`：ComfyUI `main.py` 只捕获 `KeyboardInterrupt` 后执行 `finally`，从未调用 `runner.cleanup()`；第一轮会话的 MCP 日志仍为 `.active` 且未出现 `mcp.close()` 痕迹，与「`on_cleanup` 未执行、`atexit` 执行」一致。两者调用同一 `runtime.lifecycle.close()`。

### 重开（19:02、19:07、19:08）

经 `POST /astrophoto/v1/storage/open`（与前端 `openPanelStorage` 相同的入口，带 `Origin` 与本机回环边界）开库，`lifecycle_status` 到 `ready`：

- 19:02 开库后 `runtime/cache` 仍为空（无旧结果恢复），实例 ID 不变。
- 以相同工作流身份和显式令牌重跑两个工作流，同路径重新生成三份结果，内容正确，证明来自重跑而非恢复。
- 19:07 强制停止后遗留的作用域在 19:07 开库时被 `node_results.recover()` 回收，无关标记保留。
- 19:08 最终开库 `cache.used_bytes = 0`，工作区 `dcd0a6ff-...` 在线，宿主保持运行。

### 受并行工作影响的现场

18:42–19:01 期间开库失败：`DataRoots.open`（`astrophoto/storage/data_root.py:250`）经 `_active_identity`（`:109`）调用已不存在的 `self._verify_link`，抛 `AttributeError`，生命周期报 `STORAGE_INITIALIZATION_FAILED`，`/storage/lifecycle` 返回 `INTERNAL_STORAGE_ERROR`。原因是并行聊天在 `2026-12-05_离线数据根搬迁命令的去留` 中未完成的未提交改动（`data_root.py` 于 18:41:25 修改，删除了 `_verify_link` 定义仍保留调用）。19:01:46 该文件被并行工作修正为 0 处引用后，`import` 正常、`tests/backend/test_storage.py` 49 通过 2 跳过，本轮随即完成上述开库与重跑。本轮未修改该文件，失败现场已保留在当时的 stderr 记录中。

### 关闭方式的可控性

`scripts/start_astrophoto_dev_host.ps1` 通过 `Start-Process` 启动隐藏控制台，新进程组的 CTRL+C 被禁用，`GenerateConsoleCtrlEvent` 无法触发清理；19:02 实例因此只能用 `Stop-Process` 强制停止（该次不计入验收，遗留作用域改由 19:07 开库回收证明）。可控的那一轮改用 `CreateProcessW` + `CREATE_NEW_CONSOLE` 启动（清除继承的忽略标志），CTRL+C 于 19:07:40 生效，宿主记录 `01:07:40.379Z started`/`01:07:40.398Z succeeded`，19:07:41 退出，缓存同样只剩身份标记。这与文档中在前台终端运行 `main.py` 后按 Ctrl+C 的方式等价。

## 结果

| 场景 | 结果 |
| --- | --- |
| S1 关闭清理（真实宿主） | 通过：两轮正常关闭均在重启前清空全部节点作用域与 `explicit/`，无关内容、缓存身份标记与数据根外源文件保留 |
| S1 关闭后不恢复 | 通过：三次开库均未恢复旧结果，实例 ID 不变，重跑可生成同名作用域的新结果 |
| S1 异常退出遗留 | 观察支持：强制停止的遗留作用域在下次开库被回收，与本 Feature 关闭路径不同 |

## 未覆盖

- 真实在途读取时关闭返回 `STORAGE_BUSY` 只在运行时层测试覆盖，本轮未在宿主制造并发读取。
- 真实 Siril 节点缓存未复跑：宿主 `processing` 为 `SIRIL_NOT_CONFIGURED`。
- 未点击浏览器面板，使用与前端相同的开库 HTTP 入口和边界头。
- 多画布、子图与关闭期间并发请求未复现。

## 风险与后续

- 正常关闭依赖宿主收到 Ctrl+C 或进程正常退出；被强制的宿主不触发清理，符合现行契约。
- `scripts/start_astrophoto_dev_host.ps1` 启动的实例无法用控制台事件验证正常关闭，需要前台终端或可发 Ctrl+C 的控制台；这是开发流程限制，不是产品行为。
- 并行聊天的未完成改动可使开库整体不可用；本轮据此暂停并在修正后完成，未改动其文件。
