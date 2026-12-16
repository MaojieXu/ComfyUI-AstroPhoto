# 画布目标失效时拒绝写入

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动、待验收（2026-12-07 第七阶段复核后从 completed 移回）。
- 目标：画布写入前核对页面会话、图目标与修订；目标被切换或图在等待期间变化时拒绝写入并返回冲突，不把命令应用到错误的图。
- 范围：画布桥的目标与修订校验、命令回执状态。
- 当前进度：服务端回执绑定、重放与不重发已实现并有通过用例；目标变更与修订冲突的拒绝在当前自动化测试中没有断言，只在需要真实宿主与 MCP 的脚本里出现。
- 剩余工作：补「目标变更／修订冲突时拒绝」的当前证据；真实浏览器切换标签或子图的时序与宿主重启恢复需在真实宿主验收。
- 待决定事项：无。

## 当前需求

- R1（已确认 2026-11-26）：写入画布前核对目标和当前版本，发现已变动时报告冲突。来源：历史记录 2026-11-25-07 的 PRD.md 第 66-68 行。
- R2（已确认）：读操作只有在唯一可用目标时才可自动定位；多页面或目标丢失要求重新读取。
- R3（已确认）：为对会打开、保存、提交或生成结果的操作，request_id 用于关联回执；回执仍在缓存中时相同 ID 的不同请求返回冲突。
- R4（已确认）：回执不明确时先查询，不盲目重放。

## 方案与决策

- 实现：canvasBridge 在目标切换时抛 CANVAS_TARGET_CHANGED（第 97、105、131 行），修订不一致时返回 GRAPH_CONFLICT（第 172-173 行）；服务层按 command_id 保存并重放回执（astrophoto/workflow/canvas/service.py 第 30-76 行）。
- 取舍：拒绝而不是自动重试，让 Agent 重新读取后决策；回执淘汰后按原生任务或图身份恢复。

## 验收场景

### S1：目标或修订变化时命令被拒（关联 R1、R2、R3、R4）
- 前置条件：一条已发出但尚未应用画布命令。
- 操作与输入：在等待期间切换页面/子图或修改图，再送达原命令；随后以相同 command_id 重放一次。
- 预期结果：原命令被拒绝并返回目标变更或图冲突；重放返回既有回执而不是重复应用；回执不确认时不重发。
- 当前验证（2026-12-06 记录，原文保留）：已执行。`pytest tests/integration/test_canvas_api.py -q -p no:cacheprovider` 得 22 passed，含 test_canvas_reply_is_bound_to_the_target_and_edit_id_is_replayable 与 test_canvas_transport_oserror_keeps_unconfirmed_receipt_without_resending。
- 2026-12-07 复核：`.venv/Scripts/python.exe -m pytest -q tests/integration/test_canvas_api.py -p no:cacheprovider` 退出码 0，22 passed。逐条读断言后确认这两个用例只覆盖「另一会话的回执不被采纳」「相同 command_id 重放返回既有回执」「同 command_id 换 payload 返回 409」与「传输失败后不重发」；预期结果中的「原命令被拒绝并返回目标变更或图冲突」没有对应断言。`CANVAS_TARGET_CHANGED` 由 `frontend/src/host/canvasBridge.ts:97,105,131` 和 `frontend/src/host/canvasActions.ts:193` 抛出，只在 `frontend/tests/host/canvas-bridge.mjs:210,222` 断言，该脚本需要 `COMFYUI_TEST_URL` 与 MCP 服务，本轮未运行；`GRAPH_CONFLICT` 的相关断言在 `frontend/tests/components/CanvasReview.test.ts:134-139,205`，属执行提交路径，不是画布写入路径。
- 未覆盖项：目标变更拒绝的当前证据；真实浏览器中切换标签或子图的实际时序；宿主重启后的恢复。

## 影响文件

- 2026-12-06｜新增｜.agents/features/completed/feature/2026-11-26_画布目标失效时拒绝写入/log.md｜单一场景完成归档。
- 未改动：frontend/src/host/canvasBridge.ts、frontend/src/host/canvasActions.ts、astrophoto/workflow/canvas/service.py、tests/integration/test_canvas_api.py。
- 2026-12-07｜移动｜`.agents/features/archive/completed/feature/2026-11-26_画布目标失效时拒绝写入/` → `.agents/features/paused/bugfix/2026-11-26_画布目标失效时拒绝写入/`｜状态由 completed 改为活动、待验收，目录随之移出归档。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：从旧 Feature 2026-11-25-07-agent-knowledge-software 的 FR-chat3-004（AC-02）拆出异常场景。判为完成：需求已确认，当前版本有对应该场景的实测通过的集成测试；真实浏览器时序列为未覆盖项。
- 2026-12-07：第七阶段复核把本场景移回活动。原因：两个被引用的集成用例都不断言「目标变更或修订冲突时拒绝写入」，该行为只有需要真实宿主与 MCP 的 `frontend/tests/host/canvas-bridge.mjs` 覆盖，本轮未运行；原日志自述的真实浏览器时序也未验收。22 passed 只覆盖回执绑定与重放，不能推广到未覆盖的拒绝路径。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/bugfix/2026-11-26_画布目标失效时拒绝写入` → `completed/bugfix/2026-11-26_画布目标失效时拒绝写入`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：画布写入的目标与修订校验仍是画布桥的现行约束。
- 已完成与证据：本文件记录服务端回执绑定、重放与不重发的既有通过用例。
- 未完成与遗留：「目标变更／修订冲突时拒绝」缺当前自动化断言
- 未执行验证：真实浏览器切换标签、子图时序与宿主重启恢复未验收
- 承接：后续承接待定
