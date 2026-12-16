# 全项目标准化 — 界面方案与实施记录

> 用户已确认本文件第 1–7 节及第 2 节节点错误详情具体方案；前端已按此实施。真实宿主界面仍由用户预览；用户确认前不标记界面已验收。

## 1. 任务面板

位置：保持 AstroPhoto 侧栏底部，可折叠；在 `relocating`/`resetting` 期间仍显示，不再只在 `storage.status === ready` 时挂载。

```text
┌ AstroPhoto ─────────────────────────────┐
│ 任务  2 个进行中                    ▾   │
├─────────────────────────────────────────┤
│ 导入 · 128 / 200 个文件                 │
│ [████████████░░░░]  128 / 200           │
│ 取消    导出诊断                         │
├─────────────────────────────────────────┤
│ 移动数据目录 · 1,234 / 5,000 个文件     │
│ [██████░░░░░░░░░░]  12.3 / 48.0 GiB     │
│ 打开存储设置                             │
├─────────────────────────────────────────┤
│ 迁移 · 部分完成                         │
│ 3 个文件失败                             │
│ 详情    重试剩余项    清除               │
└─────────────────────────────────────────┘
```

规则：
- 状态词：排队中、进行中、等待继续、取消中、已完成、部分完成、失败、结果未确认。
- 进度只来自服务端回执；没有总量时使用不确定进度条和阶段文字，不显示假百分比。
- `cancel_requested=true` 且 phase 未终态时显示“取消中…”，不显示成功；只有终态 `cancelled` 才确认。
- 任务面板清除只移除本次会话显示；持久摘要仍保留。
- 完成项保留到用户清除，不自动消失。
- 搬迁/重置显示为任务项；没有后端取消能力时不显示取消。
- 支持的能力：导入/迁移取消，失败重试，部分导入剩余项重试，失败迁移目标清理，暂停直传继续导入。
- 面板清除、取消任务、清理迁移目标、删除数据必须是不同动作；删除数据不因“清除任务”发生。

已确认：默认收起；完成项保留到用户主动清除；窄侧栏主要操作显示文字，次要操作进“更多”菜单。

## 2. 节点错误与详情

### 当前已实施
- 宿主错误面板保留一次简短原因；AstroPhoto 不再额外发同文 toast。
- 节点错误不会把原始 Siril 输出、stdout/stderr、traceback 或完整路径放进首屏。
- 诊断可从设置 → 存储、任务项或错误详情导出；原始输出默认关闭，需显式确认。

### 节点内错误详情入口（已确认并实施）
用户已确认在 AstroPhoto 节点内提供“错误详情”。实现使用宿主公开的 `executionIdToCurrentId` 和 `lastExecutionError` 做当前工作流关联，不读取宿主内部错误面板。

**位置与时机**

- 每个 AstroPhoto 节点底部增加一个 `astrophoto_error_details` DOM Widget；无错误时由宿主隐藏，不占布局。
- 只有当前工作流中的该节点发生 `execution_error`，且能通过宿主公开的 `executionIdToCurrentId` 关联到该节点时，才显示入口。
- 关联不到当前节点、节点已删除/替换、错误来自后台工作流或无法确认 prompt 归属时不显示，宿主错误面板仍保留短原因；不猜测到同名/同 ID 节点。
- 同一节点连续失败时以最新失败覆盖；新的运行开始、该节点成功执行或整个 prompt 成功后清除入口。刷新页面、切换工作流、复制节点不继承旧错误；节点删除时释放监听器和 DOM。

**布局**

宽节点（约 ≥280 px）：

```text
[!] AstroPhoto 错误  SIRIL_RUN_FAILED              [错误详情]
```

窄节点/空间不足：

```text
[!] [错误详情图标]
```

- 使用原生 Button（或项目已有设计系统 Button），保留文字或图标 + tooltip + 可访问名称；不使用仅颜色表达错误。
- 长错误码、长节点标题和长运行 ID 在入口行省略，详情中换行显示。
- 节点折叠时由宿主隐藏 DOM；展开后如仍有最近错误则恢复入口；不强制展开节点。

**详情对话框**

```text
AstroPhoto 节点错误
AstroPhoto node error

错误码       SIRIL_RUN_FAILED
说明         Siril 未能完成此步骤。
节点         自动拉伸 · AstroPhotoSirilAutoStretch
宿主运行 ID  <prompt_id>（可复制）
发生时间     2026-12-06 01:23:45（本地时区）
下一步       检查节点输入；原因不明时导出诊断。

[导出诊断] [关闭]
```

字段规则：

| 字段 | 显示条件 | 中文/English |
| --- | --- | --- |
| 错误码 | 从 `AstroPhoto/<CODE>:` 可靠解析；原生 V3 节点若 `exception_message` 恰为单个大写码，也按该码处理 | `错误码` / `Error code`；无法解析显示 `未知` / `Unknown` |
| 说明 | 始终使用 `errors.<CODE>`；未知码使用 `errors.unknown` | 不显示后端原始 `exception_message`，避免路径/自由文本泄露 |
| 节点 | 始终 | `节点` / `Node`；节点标题 + `comfyClass`，过长换行 |
| 宿主运行 ID | `prompt_id` 存在且属于当前工作流 | `宿主运行 ID` / `Host run ID`，明确不是 AstroPhoto run ID；不可得时整行不显示，不写“未知” |
| 发生时间 | 事件 `timestamp` 可用 | `发生时间` / `Time` |
| 技术类型 | `exception_type` 非空 | 只显示最后一个类名（如 `StorageError`），不显示完整模块路径；不显示 traceback |
| 阶段/退出码 | 只有服务端可靠提供时 | 当前事件不提供；不显示占位或伪造 |
| 下一步 | 始终 | 通用核对输入和诊断；不针对未知码编造具体修复步骤 |

**导出诊断**

- 详情按钮打开现有 AstroPhoto 诊断对话框（不打开宿主 Show report），默认范围使用该错误发生时间前后各 5 分钟（至少覆盖当前错误）；若没有可靠时间则使用“最近 30 分钟”。
- 默认脱敏；原始外部输出默认不勾选；勾选后二次确认和 25 MiB 上限沿用现有对话框。
- 没有匹配诊断时显示 `DIAGNOSTICS_NOT_FOUND` 的用户文案；不下载半成品。
- 不在详情首屏显示原始日志、完整路径或 traceback。

**错误关联边界**

- 使用宿主公开的 `executionIdToCurrentId`、`execution_start`、`execution_error`、`executed`/`execution_success` 事件；不读取宿主内部错误面板实现。
- 只有 prompt 能关联到当前活动工作流且节点映射成功时，才挂载入口；无法确认时不显示节点详情入口，宿主面板照常显示短原因。
- 多个节点同时失败时各自只显示自己的最新错误；连续失败覆盖该节点旧记录。
- 节点删除、替换、复制、切换工作流、刷新页面都不保留过期关联。

真实宿主样本已验证 `execution_error` 提供 `prompt_id`、`node_id`、`node_type`、`exception_type`、`timestamp` 和 `exception_message`；原生节点可能只返回裸码而不带 `AstroPhoto/` 前缀，因此解析规则必须同时覆盖两种形式。

已确认并实施：不增加重复 toast；优先宿主错误面板；节点内入口、布局、字段、诊断时间窗和技术类型折叠区均按本节实现。
## 3. 诊断导出

入口：
- 错误 toast/节点详情：“导出诊断”
- 任务项：“导出诊断”
- 设置 → 存储 → 诊断：“导出诊断”

对话框：
```text
导出诊断
范围  (•) 当前错误  ( ) 当前任务  ( ) 最近 30 分钟
将包含 host 128 条、MCP 42 条、错误 3 条
[ ] 包含原始 Siril 输出（可能含路径和文件名）

默认不包含完整路径、请求正文、素材内容、工作流或业务数据库。
[取消] [导出 .zip]
```
- 勾选原始输出后，主按钮改为“导出并包含原始输出”，并再显示一次确认；未确认时后端拒绝。
- 无匹配：`没有找到该操作的诊断。`
- 过大：`诊断超过 25 MiB，请缩小范围。`
- 生成失败：`无法生成诊断（CODE）。`，不下载半成品。

已确认：设置 → 存储、任务项、错误详情三个入口；默认脱敏；原始输出单独勾选并二次确认；25 MiB 上限。

## 4. 版本提示

### 侧栏状态
在现有状态入口旁增加一个小状态点/图标：
- `supported`：不显示额外提示。
- `unverified`：`?`，提示“无法读取版本，部分功能可能未经验证。”
- `unsupported`：`!`，提示“当前版本尚未验证；可以继续使用，但部分面板功能可能不工作。”
- `unavailable`：仅 Siril 未安装时显示，不阻断其他功能。

点击打开设置 → 存储 → 诊断/关于，显示：
```text
ComfyUI 0.46.0  已支持 (>=0.46.0,<0.47.0)
Frontend 1.59.6 已支持 (>=1.59.1,<1.60.0)
Siril 1.4.5     已支持
```
无法读取时显示“未验证”，不显示“不兼容”。

已确认：侧栏异常/未验证提示点 + 设置详情；三态文案；支持范围只写实际验证过的版本。

## 5. Siril 预览取消

在节点预览工具栏，仅 `queued/running` 显示：
- 宽布局：`取消预览` 文本按钮。
- 窄布局：停止图标 + tooltip；保留可访问名称。
- 点击后：`正在取消…`，按钮禁用。
- 服务端返回 `cancelled`：静默/短提示“预览已取消”。
- 请求失败或未确认：warning toast `取消请求未确认`，描述“预览可能仍在运行。”；详情保留 job ID、错误码、时间。
- 改参数/关闭预览触发内部替换：不显示“取消失败”提示。

已确认：排队/运行时显示取消；宽布局文字、窄布局图标；取消中；未确认 warning；内部替换不提示。

## 6. 通知矩阵

| 场景 | 成功 | 失败/部分 | 局部反馈 |
| --- | --- | --- | --- |
| 直传/宿主路径导入 | 4 s success | Infinity error / warning partial | 逐文件列表、任务面板 |
| 迁移/移除工作区 | 4 s success | Infinity error | 任务面板 |
| 数据根搬迁 | 4 s success + 打开设置 | Infinity error | 设置页进度、任务面板 |
| 数据根重置 | 4 s success + 详情 | Infinity error | 重置对话框、任务面板 |
| 素材删除 | 4 s success | Infinity error | 确认对话框 |
| 普通表单保存 | 不发 toast，原地状态 | inline | 表单 |
| 节点执行失败 | — | Infinity + 宿主错误 | 节点/画布 |
| 预览取消未确认 | — | warning 8 s + 详情 | 预览状态 |
| 任务轮询失败 | — | 一次 error | “状态可能过期” |
| Agent 导入完成 | 仅任务面板已打开并观察到变化时 4 s | Infinity error | 任务面板 |

去重：同一任务/页面 + 同一错误码只保留一条；成功清除同任务旧错误；首次加载/重开不补发旧成功通知。

已确认：成功 4 秒、警告 8 秒、需处理错误持续；同一任务/状态去重；Agent 仅任务面板已打开并观察到变化时成功通知。

## 7. 错误文案

建议建立唯一 `errors.<CODE>` 中英文命名空间，替代 `storage.errors`/`assetLibrary.errors`/`equipment.errors`/`siril.states` 中的错误码条目；`siril.states` 只保留 UI 状态。示例：

| 码 | 中文 | English |
| --- | --- | --- |
| `SIRIL_RUN_FAILED` | Siril 未能完成此步骤。 | Siril could not finish this step. |
| `SIRIL_RUN_TIMEOUT` | Siril 处理超时，已停止。 | Siril took too long and was stopped. |
| `SOURCE_CHANGED` | 源文件在处理过程中发生了变化。 | The source file changed during processing. |
| `INSUFFICIENT_DISK_SPACE` | 可用空间不足。 | There is not enough free space. |
| `STORAGE_BUSY` | AstroPhoto 正在处理其他任务，请稍后重试。 | AstroPhoto is busy with another task. Try again when it finishes. |
| `RECOVERY_REQUIRED` | 需要先恢复 AstroPhoto 状态才能继续。 | AstroPhoto needs recovery before this can continue. |
| `SIRIL_RESULT_UNCONFIRMED` | 结果可能已保存，但无法确认；请先检查再重试。 | The result may have been saved, but AstroPhoto cannot confirm it. Check before retrying. |
| `DIAGNOSTICS_NOT_FOUND` | 没有找到该操作的诊断。 | No matching diagnostics were found. |
| `DIAGNOSTICS_TOO_LARGE` | 诊断超过大小上限，请缩小范围。 | The diagnostics exceed the size limit. Narrow the range. |
| `errors.unknown` | 发生错误，请查看详情。 | Something went wrong. Check the details. |

已确认：统一 `errors.<CODE>`；中英文按同一键维护；缺失码使用通用文案。为保持公共前端不依赖 Siril Bundle，Siril 专属错误词条由 Siril Bundle 合并到同一 `errors` 命名空间。

## 8. 需用户预览确认的清单

- 任务面板：折叠高度、窄侧栏、按钮是否溢出、完成/部分/失败/取消中（用户自行在真实宿主预览）。
- 节点错误：宿主错误面板的短原因、无重复 AstroPhoto toast；节点内入口已实现，预览详情字段、长错误码、节点折叠和窄布局。
- 诊断导出：设置入口、范围选择、原始输出确认、失败提示。
- 版本提示：侧栏图标、设置详情、中英文长度。
- 预览取消：工具栏位置、窄节点、未确认提示。
- 单位：B/KiB/MiB/GiB 边界、任务进度、容量输入。
- 通知：多任务并发、成功/失败/部分/Agent 任务。

## 9. 节点错误详情的宿主核查结果（已确认并实施）

公开宿主 API 不能向宿主错误面板注入 AstroPhoto 详情入口。详细证据见 NODE-ERRORS.md（副本见 2026-12-06_节点失败单次提示与节点内错误详情/evidence/）。用户已确认采用“节点内错误详情入口”；第 2 节方案已实现：`frontend/src/features/nodes/errors/` 挂载底部 DOM Widget，使用当前工作流错误状态过滤事件，详情对话框和诊断时间窗由同一记录驱动。宿主面板仍保留短原因，扩展不发送重复 toast。真实宿主界面仍待用户预览。
