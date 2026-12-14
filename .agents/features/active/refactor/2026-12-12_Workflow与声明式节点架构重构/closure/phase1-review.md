# Phase 1 · 独立代码审查与回归记录

2026-12-14。基线为 main 的 9320b5ca01b25fe8679c3a490c9604dc7cb56bc9。审查覆盖本地 Phase 1 实现及未跟踪文件。按用户要求，Phase 1 提前修复已失配用例并补测。原[测试分类](audit-01-test-classification.md)保留修复前事实，后续迁移清单仍有效。

## 独立审查

GPT-6.3 Astra，推理强度 xhigh，只读审查并复核。未发现 P0。下列 7 个 P1 的原复现路径均已处理。主 Agent 负责实现和运行测试，独立审查者核对代码与断言。

| P1 触发条件 | 处置 | 回归入口 |
| --- | --- | --- |
| 旧调用在环境准备时阻塞，新调用已完成 | 先取得同作用域的写入代次，再绑定输入和环境。提交前核对代次 | test_late_environment_cannot_replace_newer_execution |
| 生成目录含损坏图像或空子目录 | 核验每个 FITS 及链接归属，已有引用检查可读性 | test_invalid_mixed_outputs_preserve_current |
| 原生批处理看不到本轮失败策略 | 将 on_error 送入上下文，原生需明确支持逐帧归因才能选择 skip，Schema 与描述同步 | test_native_policy_and_no_fallback、test_native_partial_receipt_requires_exact_frame_set |
| 将临时路径当作已有引用返回 | 发布前拒绝工作目录引用，保留旧 current | test_invalid_mixed_outputs_preserve_current 的 temporary 分支 |
| skip 将共享环境崩溃误判为坏帧 | 仅明确归因的帧失败可跳过。解码错误在文件读取边界转换，未知异常和取消停止整轮 | test_skip_cannot_hide_task_failure |
| 指针写入遭遇 Windows 文件占用后取消 | 每次重试替换前重新检查中断 | test_cancel_during_windows_pointer_retry |
| 新一轮同时生成产物并转交上一轮路径 | 切换前固定直接引用直到 prompt 结束，无法持有时提前拒绝。独立目录校验用例另用外部文件以免短路 | test_forwarded_result_is_pinned_before_same_scope_replacement |

附带修正了批量 UI 回执键不一致、附加输入描述和坐标参考缺失、标量连线未强制为输入槽、非有限浮点值破坏终点 JSON 的问题。覆盖位置见 `tests/nodes/test_declarative_registration.py`、`tests/backend/test_workflow_execution.py` 和 `tests/backend/test_workflow_batch.py`。

## 旧测试与发行边界

- 三处 FileSource 失配已适配。V3 使用关键字入参，HTTP 组件走真实 Registration。保留原路径、素材 ID、源文件重写、断连与读者清理。旧的恒真比较换为实际像素比较，目录淘汰验证两个最早条目均已退出。
- 将宿主中断检查、附加元数据、缓存提供者登记和卸载补入共享替身。重复装配时读取实际 Widget 路由并核对 file_path、槽 0 和缓存启用状态。
- 成品检查拒绝混入单数 test 扩展，并逐个验证公共模块缺失时拒收。将失效的 http-develop 和 mcp-develop 文档引用指向仍在维护的接口契约。
- 未删除仍有调用方的旧声明与软件专项测试。未将浏览器、外部 CLI、远程 CI 或后续 Phase 视为已验收。

## 实际检查

- 宿主独立 Python 执行 `tests/host/declarative_execution.py --cpu --disable-auto-launch`，双分支 5X、目录均值 4X、原件内容、路径与尺寸通过。使用临时目录和本地 ComfyUI 执行器，未启动浏览器。
- 三个新增测试文件共 30 项通过。补强宿主装配断言时曾发现共享缓存提供者引用上一个夹具，以及请求未带同源头，修正后状态集成测试 3 项通过。
- 前端 typecheck、lint 通过。Vitest 51 个文件、424 项通过。
- 最终 `uv run --frozen pytest -q -rs --tb=short` 收集 1,899 项，1,840 通过、59 跳过、0 失败，265.79 秒。JUnit 位于本地 `.artifact/phase1-verified.xml`。另对受影响范围复测 66 项通过。Ruff、节点翻译、文档导航、发行清单及归档反例通过。
