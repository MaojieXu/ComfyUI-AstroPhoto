# 节点错误详情字段表与解析规则（迁入证据）

来源：`.agents/features/archive/2026-12-05-01-standardization/UI.md` 第 2 节「节点错误与详情」（用户已确认、已实施）。本文件是该 UI 规格在仓库内的保留副本，供错误码与错误展示对齐使用；原文保留在原归档目录，未删除。

## 入口与关联

- 每个 AstroPhoto 节点底部挂载 `astrophoto_error_details` DOM Widget；无错误时由宿主隐藏，不占布局。
- 仅当前工作流中该节点发生 `execution_error` 且能用宿主公开的 `executionIdToCurrentId` 关联到该节点时显示。
- 关联不到当前节点、节点已删除或被替换、错误来自后台工作流、无法确认 prompt 归属时不显示；宿主错误面板仍显示短原因。
- 同一节点连续失败以最新失败覆盖；新的运行、该节点成功执行或整个 prompt 成功后清除；刷新、切换工作流、复制节点不继承旧错误；删除节点释放监听与 DOM。

## 字段规则

| 字段 | 显示条件 | 中文/English 与规则 |
| --- | --- | --- |
| 错误码 | 从 `AstroPhoto/<CODE>:` 可靠解析；原生 V3 节点若 `exception_message` 恰为单个大写码，也按该码处理 | `错误码` / `Error code`；无法解析显示 `未知` / `Unknown` |
| 说明 | 始终使用 `errors.<CODE>`；未知码使用 `errors.unknown` | 不显示后端原始 `exception_message`，避免路径或自由文本泄露 |
| 节点 | 始终 | `节点` / `Node`；节点标题加 `comfyClass`，过长换行 |
| 宿主运行 ID | `prompt_id` 存在且属于当前工作流 | 明确不是 AstroPhoto run ID；不可得时整行不显示，不写「未知」 |
| 发生时间 | 事件 `timestamp` 可用 | 本地时区显示 |
| 技术类型 | `exception_type` 非空 | 只显示最后一个类名（如 `StorageError`），不显示模块路径与 traceback |
| 阶段/退出码 | 只有服务端可靠提供时 | 当前事件不提供，不显示占位或伪造 |
| 下一步 | 始终 | 通用核对输入与导出诊断，不为未知码编造修复步骤 |

## 诊断导出时间窗

- 打开既有 AstroPhoto 诊断对话框，不打开宿主 Show report。
- 默认范围取该错误发生时间前后各 5 分钟；没有可靠时间用最近 30 分钟。
- 默认脱敏，原始外部输出默认不勾选，勾选后二次确认并沿用 25 MiB 上限；无匹配显示 `DIAGNOSTICS_NOT_FOUND` 文案且不下载半成品。

## 真实宿主样本（2026-12-06）

- 对 `AstroPhotoAggregate` 触发 `STORAGE_UNAVAILABLE` 时，公共 `execution_error` 含 `prompt_id`、`node_id`、`node_type`、`executed`、`exception_message`、`exception_type`、`traceback` 与毫秒 `timestamp`。
- 原生 V3 节点的 `exception_message` 可能是裸码（本次为 `STORAGE_UNAVAILABLE`），包装层节点才加 `AstroPhoto/` 前缀；解析必须同时接受两种形式。
