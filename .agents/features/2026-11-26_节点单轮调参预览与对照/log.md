# 节点单轮调参预览与对照

## 当前状态

- 状态：活动，未验证。工具与模拟链路已实现，真实 Siril CLI 与用户手验均未执行。
- 目标：Agent 对同一份节点输入逐轮试一组参数，查看最长边 1024 的全图与中心、四角 512×512 原始像素裁片，满意后写回参数。
- 范围：node_inspect、node_preview、node_preview_status、node_compare、node_preview_list、node_preview_discard 与 canvas_apply 的受保护写回。
- 当前进度：本阶段集成测试用 monkeypatch 的拉伸实现跑通 inspect → 对照 → 写回 → 再对照；真实引擎未参与。
- 剩余工作：配置真实 Siril CLI 后复跑一轮；用户按步骤手验全图与五处细节。
- 待决定事项：多节点接入方式（现行只接 Siril 自动拉伸）。

## 当前需求

- R1（已确认 2026-11-26）：图像处理节点支持人工实时改参数并查看结果；Agent 可直接或委派子 Agent 循环调参并观察。来源：历史记录 2026-11-25-07 的 PRD.md 第 71-76 行（FR-chat3-005）。
- R2（已确认）：每轮可查看最长边 1024 的等比全图与中心、四角 512×512 原始像素区域。
- R3（已确认）：每轮基于同一份输入；首版无批量扫参或预建实验组。
- R4（已确认）：候选参数需显式写回节点，工作流另行保存；预览时画布参数不变。
- R5（已确认）：主 Agent 与子 Agent 使用同一套工具，循环只在本轮结果可见后发起。

## 方案与决策

- 实现：node_inspect 返回输入状态、参数与当前结果；node_compare 以共享渲染范围返回全图与裁片；写回经 canvas_apply 的 set_parameters 并重核目标与输入指纹。
- 取舍：预览走节点自带预览服务而不是整图运行，避免触发其他输出节点。
- 历史状态：TASK-chat3-008 实施首个节点，真实 Siril CLI 一直未配置；DEV-chat3-021 记录候选处理使用模拟验证。

## 验收场景

### S1：一轮调参到写回的完整对照（关联 R1~R5）
- 前置条件：画布上有 Siril 自动拉伸节点且输入可解析；工作流已保存。
- 操作与输入：inspect 读参数与输入，取全图与一角对照，提交一组新参数，轮询状态，再对照，写回并保存。
- 预期结果：全图最长边不超过 1024、裁片为 512×512 原始像素；每轮基于同一输入；写回后画布参数为新值且预览期间画布未变。
- 当前验证：未执行（当前版本无真实 Siril 与用户手验）。集成测试以模拟拉伸实现覆盖了 inspect、对照几何、写回与再对照。
- 未覆盖项：真实 Siril CLI、真实 FITS 数据、图像内容传输到客户端的显示效果、其他节点类型。

## 影响文件

- 2026-12-06｜新增｜.agents/features/2026-11-26_节点单轮调参预览与对照/log.md｜单一场景活动登记。
- 未改动：mcp/src/astrophoto_mcp/tools/node_tuning.py、astrophoto/workflow/preview/**、extension/siril/previews.py、tests/integration/test_canvas_api.py。

## 关键变化

- 2026-12-06：从旧 Feature 2026-11-25-07-agent-knowledge-software 的 FR-chat3-005 与 TC-chat3-008 拆出调参场景。判为活动：核心链路的真实引擎与用户手验均未完成，模拟测试不能证明实际图像结果。
