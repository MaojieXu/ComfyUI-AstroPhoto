# Step 3.3 测试与验收记录

本页只记录 Step 3.3 实施期的证据，Phase 3 Test 的 T00–T14 未整体签收。原计划与完整用例见[测试设计](../phase3/step-3.3-tests.md)，变更明细见[迁移表](migration.md)。

## 运行记录

命令从仓库根运行。Python 前缀为 uv run --frozen --group test-nodes。日志在 .artifact/phase3/step-3.3/，未纳入版本控制。

| 检查 | 结果 |
| --- | --- |
| 基线 | pytest --collect-only -q 收集 1987，Vitest 62 文件 |
| 定向 | 后端与接口组合 325 通过，追加的 HTTP、共享版本、原号回查和视觉循环组合 10 通过。前端八文件 60 通过。用例有重叠，不累加 |
| 首轮 pytest | 1956 通过、59 跳过。随后扩充两例及交叉测试 |
| 最终 pytest | 收集 2017，1958 通过、59 跳过、0 失败、0 错误，279.29 秒，退出码 0。详见 full-final.log、pytest-final.xml |
| 前端全量 | pnpm -C src/frontend test 63 文件 491 通过，vitest-final.log |
| 静态与交付检查 | Ruff、typecheck、lint、check:build、check:proxy、check:design 通过。设计门禁提示设备样式低于基线，未更改其他业务基线 |
| 原生 CPU | tests/host/declarative_execution.py --cpu 验证分支 5X、序列 4X，筛选 17/12/1/100/17 的均值 18/13/64/101/18，读取原生历史中的已发布文件。cpu.log |

59 个跳过项包括 55 个 Siril CLI、3 个跨盘、1 个真实宿主可选检查。未把跳过计成验收通过。定向测试中首次发现旧页面替身缺少 lifecycle、非有限数被当字符串、旧 dispatch 签名、错误码与错误消息断言混淆、测试画布缺 canvas 引用，均改正后复跑。

## 场景与证据边界

- P01–08。test_declared_folder_and_selection_reuse_frames 通过同一页面 socket、HTTP 及 MCP 前后读取同一版本。test_agent_frame_identity_and_independent_output_baselines 读取 100 帧中的首、中、末项，插入新文件后第 32 张改为下标 32，按 frame_id 仍取得同一文件，删除后明确拒绝。原有坏帧、批量、旁路、静音、异步恢复测试继续运行。
- I01–06。test_visual_loop_restores_only_requested_fields 从真实 FastMCP Client 解码 6×4 灰度 PNG，比较顺序与像素约 51/77、77/102、77/89。test_observe_shares_curve_and_rejects_old_choice 覆盖三种模式与两种 linked，使用实际曲线对象检查。另测等尺寸异位置 Crop、取消线程、非法服务回执。HTTP MCP 走临时端口及服务替身验证图片块。
- D01–08。F1 按 2→3→4→3.5→3 恢复。丢失写回回执后只查原号，读取同版再结束，实际写入仍为四次。旧决定和重复字段拒绝。文件配额、旧读者和多端口写失败由既有缓存测试覆盖。
- R01–09。test_run_active_draft_once_and_recover_by_request 记录单票据，test_workflow_execution_api 验证断线查询。test_job_files_are_not_input_aliases_or_latest_pointers 实读 12×8 FITS 均值 0.3，拒绝错误目标与非法定位，下一轮后旧文件 missing。原生队列、取消、页面和运行回执分别使用测试替身，未在真实用户页面执行。
- R06 延期 P1-02。CanvasReview 的预检替身观察到参数 12，等待期间同一画布改成 20，发送仍为 12，回调后 21。切后台时零提交。按用户先前决定只记录原行为。
- C01–03。检验入口、分类、新旧签名、HTTP 独立职责和服务边界。未把 HTTP 传输能解码等同于每个模型客户端都支持图片。
- T13 补充。隔离进程内 MCP 和 WebSocket 页面替身运行 TestGaussianDenoise，400×300 合成星场，sigma 1.5，normal。将两张 ImageContent 原字节分别落为 vision1.png 和 vision2.png 后交当前模型查看。图 2 背景颗粒更少，暗环与小星点仍可辨认。选择 accept_current 从强度 0.30 到 0.55，返回 finished=true、write=skipped，两版均为 efa3034799ea4b31a36e1d8beda0081e。临时探针已清理。未验证外部客户端原生注入、真实天文盲测。
- C04、T14。未代替用户操作页面。画布布局和控件均未改。实际 8188 及用户验收单列，不代表双标签、深浅主题、键盘、真实入库或真实模型流程已通过。

## 实机准备

自动审批以 blocked by policy 两次拒绝重启原 8188，包括用户直接授权后的重试。旧进程 PID 37928，数据根 .artifact/dev-home/.astrophoto，隔离 Preview22，队列空。真实浏览器脚本尚未运行。经用户授权后在隔离页面分别执行 canvas-bridge.mjs 和 canvas-tuning.mjs。后者需要 COMFYUI_TEST_URL、ASTROPHOTO_TEST_CANVAS 和 ASTROPHOTO_TEST_NODE，须先准备 FileSource → TestMultiplyPixels → TestResult，factor=2。


[独立审查](review.md)原六项已处理。以上全量记录为修复前基线。修复后新增目录消失、不可读时保留实例参数，跨端口拒绝、原生作业优先、命令冲突、失联与写入后切页的定向验证。

修复后合并运行 204 项，全部通过（review-combined.log，退出 0）。覆盖声明式预览、画布与工作流集成、MCP 发现与 HTTP 会话、接口清单、文档导航及分层门禁。Ruff、git diff --check 通过。未重跑全量及真实页面。

本轮修改 AGENTS.md、src/astrophoto/mcp/api/canvas.py、src/astrophoto/host/services/canvas.py、src/astrophoto/workflow/execution/service.py、src/astrophoto/workflow/preview/compute.py、docs/api/mcp/contracts.md、docs/api/mcp/examples.md。测试变更在 tests/backend/test_declarative_preview.py、tests/integration/test_canvas_preview_direct.py、tests/integration/test_node_components.py、tests/integration/test_workflow_execution_api.py 和 tests/mcp/domains/canvas/test_node_tuning.py。
