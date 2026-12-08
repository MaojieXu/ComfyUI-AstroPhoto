# 节点错误详情：宿主能力核查与已确认方案

日期：2026-12-06。用户已确认采用节点内详情入口，具体布局、字段和导出交互见 UI.md 第 2 节（字段表副本见 2026-12-06_错误码与契约一致性/evidence/node-error-fields.md），已实施。

## 核查结论

当前宿主（ComfyUI 0.46.0 + Frontend 1.59.6）的公开扩展 API 不能把 AstroPhoto 的自定义详情入口放进宿主错误面板：

- `execution_error` 是公共 WebSocket/事件；扩展可以监听，但宿主自身也会自动展示错误。
- `app.extensionManager.dialog.showExecutionErrorDialog(executionError)` 的公开输入只有 `exception_type`、`exception_message`、`node_id`、`node_type`、`traceback`，没有扩展 action、额外字段或错误码入口。
- `Comfy.RightSidePanel.ShowErrorsTab` 只在 Issues overlay 与经典错误对话框之间切换，不能关闭或替换宿主自动展示。
- 宿主 `ExecutionErrorDialogInput` / `ExecutionErrorWsMessage` 的类型定义见 `frontend/node_modules/@comfyorg/comfyui-frontend-types/index.d.ts`；错误面板的 `ErrorNodeCard` 与 `errorReportUtil.ts` 在 `reference/ComfyUI_frontend` 中确认只展示 `exception_message`/traceback，Show report 另含服务器日志、`system.argv` 和工作流 JSON。
- 未发现公开的“错误面板 action 注册”“错误详情 slot”“自定义错误卡片”接口。`showExtensionDialog` 可以打开独立对话框，但无法在宿主错误面板内增加入口，且同时调用会产生第二次用户可见错误。

## 已做的最小处理

- 删除 `main.ts` 中现有的 AstroPhoto 通用节点错误 toast；节点失败只保留宿主错误面板，避免重复提示。
- Siril 节点异常消息保持简短，不拼接原始日志、stdout/stderr 或完整路径；原始诊断仍在 `runtime/logs/siril/<run_id>.log`，默认不进入异常消息。
- 因此当前节点失败路径是“宿主错误面板（短原因）+ AstroPhoto 设置/任务中的诊断导出”，而不是“宿主面板 + 重复 toast”。

## 替代方案与取舍

### A. 保持宿主面板，仅提供短原因（当前）

- 优点：无重复提示；不依赖宿主内部实现；不增加节点 UI。
- 缺点：宿主面板没有 AstroPhoto 详情按钮；用户需要从设置或任务面板主动导出诊断；错误码/运行 ID 只能由日志或诊断关联。

### B. 在 AstroPhoto 节点自身的 DOM widget 中增加“错误详情”入口（已确认并实施）

- 对每个 AstroPhoto 节点，在 `execution_error` 记录当前节点最近一次错误；节点预览/参数区显示“AstroPhoto 错误详情（CODE）”。
- 详情使用 `showExtensionDialog` 或 AstroPhoto 自有对话框，展示：错误码、阶段、run ID、退出码（可用时）、下一步、导出诊断。
- 宿主错误面板仍保留，不额外发同文 toast；错误详情入口只在对应节点内出现。
- 优点：不依赖宿主内部扩展点；与节点上下文一致；可以准确关联该节点最近一次执行；不产生第二次错误提示。
- 取舍：只覆盖 AstroPhoto 节点；节点很多时每个节点都要挂载一个轻量错误状态；节点被折叠/移出视口时入口不显眼；需要在宿主 `execution_error` 与节点 ID 之间做映射；用户需要先定位节点。
- 影响：任务面板/错误面板不增加重复 toast；仍保留设置中的诊断导出。具体布局/字段/导出时间窗见 UI.md，已实施。

### C. 额外 AstroPhoto toast + 宿主面板

- 不采用：用户明确要求一次失败尽量只显示一次错误；宿主已自动展示，再发 toast 会重复。

### D. 通过宿主上游增加错误面板扩展点

- 当前无法控制；可作为未来上游能力需求，不纳入本期实现。

## 建议

采用 B，作为“宿主错误面板 + 节点内 AstroPhoto 详情入口”的组合。具体方案已确认并实施。

## 2026-12-06 真实宿主事件样本

在 8188 宿主对 `AstroPhotoAggregate` 触发 `STORAGE_UNAVAILABLE` 时，公共 `execution_error` 事件包含 `prompt_id`、`node_id`、`node_type`、`executed`、`exception_message`、`exception_type`、`traceback` 和毫秒 `timestamp`。原生 V3 节点的 `exception_message` 可能是裸码（本次为 `STORAGE_UNAVAILABLE`），不一定带 `AstroPhoto/` 前缀；节点包装层节点才会加前缀。因此节点内详情解析必须同时接受 `AstroPhoto/<CODE>: ...` 与单个大写裸码，不展示 `traceback` 或完整模块路径。
