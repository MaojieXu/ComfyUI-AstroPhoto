# 第二次独立审查

[执行报告](report.md) · [测试矩阵](test-matrix.md)

首轮全量通过后请未参与实现的 GPT-6.3 Astra Xhigh 只读审查 Phase 1–2，重点覆盖 cd442604 至工作树的自动开库、交互、提交与测试变化。U07 自动预览优先。静态审查 0 项 P0、2 项 P1、3 项 P2。下列为源码与测试覆盖审查，未测发生频率，未在用户画布复现。

| 编号 | 位置与触发 | 影响和建议 |
| --- | --- | --- |
| P1-01 | src/frontend/src/host/importReceipts.ts reconnecting 调用 finish，且清空 early。主机 server.py 重连只补 executing | 有效操作号迟到时找不到原工作流，可能一直显示旧结果。保留未结束的请求归属，按原编号查询，不重发 |
| P1-02 | src/frontend/src/host/canvasRun.ts 在 graphToPrompt 后异步查设备与校准，guard(false) 不核对修订 | 同图改路径后可能仍提交旧图。将已有的提交前一致性检查延伸至预检结束，测冲突时零提交 |
| P2-01 | node_components/preview/DeclaredPreview.tsx 和 graph.ts 只把根节点成员和连接计入游标变化 | 折叠下游后更换上游目录、保持同名选集，展开仍传旧路径帧 ID，可能空图。加入上游来源和选集，不因倍率变化清空 |
| P2-02 | workflow/preview/compute.py 的缺失输入异常在 service.py browse 捕获之前发生，api/client.ts 不消费 message | 静音后用户看不到实际缺口。传递结构化节点和端口并在界面显示 |
| P2-03 | tests/backend/test_declarative_preview.py、tests/host/declarative_execution.py 和前端 host/effective-graph.mjs 分层断言 | 已验证原生连线及 CPU 101，但缺少同一拓扑对照下的预览 18、101、静音、18。补跨层验证 |

用户同意修复 P1-01 及三项 P2，按单用户场景延期 P1-02。上表编号独立于产品审查及 Step 2.4 首次审查。

## 修复与复核

- P1-01 断线不再结束运行或清除提交中的早到事件。重连按原 prompt_id 读取 ComfyUI jobs，只有得到 operation_id 后才进入原任务追踪，不重新发起提交。首次复核发现同节点两次提交可能倒灌，以及单次回查过早。改为按提交顺序发布，同节点两个返回顺序均以新提交为准。确认终态后最多五次回查。终态事件丢失而宿主仍报告排队或运行时每 1.2 秒只读查询，收到有效事件或再次断线时停止原查询。
- P1-02 本轮不防御用户在 Agent 异步核对期间修改同一画布。仍可能执行先前已生成的请求，后续如改变单用户约定，在 Phase 3 的运行提交链路重新评估。
- P2-01 预览游标依赖包含上游声明的来源和选集。折叠后改变目录、选集均不发送旧帧 ID。切换倍率及返回相同工作流保留有效帧。
- P2-02 在 Planner 确认必需图像或目录缺失处返回 missing_node 与 missing_port。HTTP 集成和 Chromium 分别验证响应内容、旧图移除及实际缺口。
- P2-03 临时 Chromium 图上同时运行生产 graphInputs 和宿主 graphToPrompt，把两套快照通过标准输入送至独立 CPU 进程，仅替换临时样本路径。实测预览 4×4 与正式 8×8 的所有像素均依次为 18、101、缺失、18。静音时检查目标不可执行和实际批处理端口，预览不出图。不向用户队列提交。
- 原审查者只读复核确认三项 P2 以及同节点乱序、终态历史未发布的修复有效。独立复核与主 Agent 自动化证据分开记录。
