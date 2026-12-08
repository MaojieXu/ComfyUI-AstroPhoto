# 节点失败单次提示与节点内错误详情

## 当前状态

- 状态：**活动 / 需用户界面验收**（feature，2026-12-06 建档）。实现已完成，真实宿主视觉未获用户预览，不判完成。
- 目标与范围：一次节点失败只提示一次；出错节点内可查看错误码、说明、宿主运行 ID 并导出诊断。范围限 `frontend/src/features/nodes/errors/` 与节点异常消息前缀截断（`astrophoto/workflow/node_definition.py:166-171`）；不含错误码登记表。
- 剩余与待决定：剩余为用户真实宿主预览入口位置、窄布局、折叠展开与中英文详情；待决定为后台工作流启动的 prompt 无法映射当前图时，入口保留到本页下次运行是否可接受。

## 当前需求

- R1（已确认，2026-12-06）：节点失败只显示一次错误；宿主错误面板保留简短原因，AstroPhoto 不再发同文 toast。
- R2（已确认）：节点底部「错误详情」入口显示错误码、本地化说明、节点、宿主运行 ID、发生时间；技术类型折叠；不显示 traceback、原始消息与完整路径。
- R3（已确认）：解析同时接受 `AstroPhoto/<CODE>: ...` 与单个大写裸码，无法解析显示「未知」；导出诊断默认错误时间 ±5 分钟、无可靠时间用最近 30 分钟、默认不含原始输出。

## 方案与决策

- 宿主公开 API 不能向错误面板注入自定义入口：`showExecutionErrorDialog` 只接收 exception 字段，`ShowErrorsTab` 只能切换；用户确认改用节点内入口，不采用额外 toast 与等待上游扩展点。逐 API 证据见本 Feature `evidence/NODE-ERRORS.md`。
- 关联只用宿主公开的 `lastExecutionError`、`executionIdToCurrentId` 与 execution 事件；后台工作流、子图不可见、归属不明时不显示，避免把后台错误挂到活动工作流。原生 V3 节点实测可能只返回裸码，故裸码是必须支持的形式。

## 验收场景

### S1：失败只提示一次且入口在出错节点上（关联 R1、R2）
- 前置条件：真实宿主加载扩展，工作流含 `AstroPhotoAggregate`，存储未开。
- 操作与输入：执行该节点使其抛 `STORAGE_UNAVAILABLE`。
- 预期结果：宿主面板显示简短原因且无第二条 AstroPhoto toast；该节点底部出现入口，显示错误码与本地化说明。
- 当前验证：**未执行**；历史记录称 2026-12-06 在 8188 核对过字段与入口，本轮未复跑，`frontend/tests/components/NodeErrorDetails.test.ts` 的 10 个场景未运行。

### S2：裸码与自由文本的解析边界（关联 R3）
- 前置条件：同一节点先后收到裸码与任意自由文本 `exception_message`。
- 操作与输入：读取入口文案与详情字段。
- 预期结果：裸码按码本地化；自由文本显示「未知」，不渲染原始文本与 traceback。
- 当前验证：**未执行**；静态依据 `frontend/src/features/nodes/errors/state.ts:9-15`，外部客户端旧错误保留边界另行记录。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/2026-12-06_节点失败单次提示与节点内错误详情/log.md`｜建立单场景记录。
- 2026-12-06｜新增｜`.agents/features/2026-12-06_节点失败单次提示与节点内错误详情/evidence/NODE-ERRORS.md`｜迁入唯一技术依据：宿主 API 核查、方案 A–D、真实 `execution_error` 字段集。

## 关键变化

- 2026-12-06：从 `archive/2026-12-05-01-standardization/` 的 UI.md 第 2 节、NODE-ERRORS.md、DEV.md 拆出本场景。判为活动：实现完成，真实宿主界面未获用户预览。
- 2026-12-05：用户确认「宿主错误面板 + 节点内详情」方案，并确认不采用重复 toast、不等待上游扩展点。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。
