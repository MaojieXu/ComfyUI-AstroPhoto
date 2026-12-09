# 补充审查：漏列入口、遗漏证据与事件语义

依据用户提供的第二轮静态审查及当前源码复核补录。P0–P3 为审查建议的优先级，尚未实施。编号为增补项，可与原详表交叉，不能直接相加为独立事件数。以下接入均适用 R1–R5：诊断可用时写入现有 SQLite，前端独立显示和复制已知事实与可用编号。未运行宿主或故障注入。

## P0：启动与状态分类

| 项 | 入口与证据 | 需要适配与验收 |
| --- | --- | --- |
| U01 MCP 在监听前失败 | `astrophoto/host/mcp_runtime.py:97-144` 的 `HOST_NOT_LOCAL/PORT_IN_USE/START_FAILED/DEPENDENCY_MISSING/CODE_MISSING` 只更新宿主状态或普通日志。ASGI lifespan 由 `mcp/src/astrophoto_mcp/runtime/runlog.py:86-93` 记录，监听前失败不能依赖它。修正 events-08 MCP-02 的覆盖表述。 | 由宿主启动责任层通过已有写入入口记录 `mcp.server`。按启动检查、依赖装载、监听阶段记录已知原因和运行标识。分别注入端口占用、代码缺失、依赖缺失及其他启动异常。状态面板即使无事件号也要说明原因。 |
| U02 MCP 意外停止与正常停止 | `astrophoto/host/mcp_runtime.py:154-157` 意外返回置 `SERVER_STOPPED`，ASGI lifespan 退出记 `succeeded`。后者仅证明 lifespan 正常退出，不能代表监听器运行结果。 | 用宿主监听器记录可区分的主动关闭、意外退出或关闭失败，避免把子生命周期成功作为整个服务的成功。对照状态页、SQLite 主事件和查询结果。 |
| U03 动态工作区码与共享兜底 | `astrophoto/storage/locations.py:151,313-371` 动态生成码。`WORKSPACE_PARTIAL`、`WORKSPACE_ERROR` 未登记，`astrophoto/core/error_catalog.py:132` 缺码默认归 422 input。**可达性修正**：`require()` 和 `require_default_workspace()` 均使用 `inspect_contents=False`，这两个动态抛码路径不会因内容缺失而产生 `partial`。完整检查返回的状态及其消费者另行核对。“53 个入口都触发两码”未获源码支持。 | 显式映射生产状态，区分文件缺失、路径或 I/O 故障和真实用户输入错误。补安全证据和双语词条，校验错误类别、HTTP、日志终态和 UI 一致。共享未知码保留实际观察并暴露契约缺口，不能自动推断输入有误。 |

## P1：用户可见的根因丢失

| 项 | 入口与证据 | 需要适配与验收 |
| --- | --- | --- |
| U04 检查与比对降级 | `astrophoto/workflow/preview/inspection.py:82-84` 吞掉 `StorageError/OSError`，只回 unavailable 和错误码。 | 知情层保留素材未找到、无效 FITS、路径错误、源文件缺失或变化等实际观察，适配现有预览事件并保留节点/请求关联。复验 HTTP 成功但输入不可用的回执也能诊断。 |
| U05 集合成员缺定位 | `astrophoto/assets/library/service.py:88-92` 以 ID 索引查询结果，`library/queries.py:143-147` 内连接可漏位置行，当前会抛 `KeyError`。 | 在集合查询处区分成员记录缺失与位置记录缺失，附受控 ID 或缺失计数。验收坏成员和健康成员共存时的明确结果，修正 events-02 L01。 |
| U06 MCP 私有镜像提前拒绝 | `astrophoto/api/routes.py:133-145` 独立于共享分发，固定错误码、全局 60 秒门限且写入未传生成的请求号。 | 补录提前拒绝，核对路由授权语义、准确原因与回执关联。验证连续拒绝仍有可解释的诊断证据，重复事件可按批准的有界策略汇总。 |
| U07 扩展能力探测降级 | `frontend/src/features/sidebar/Sidebar.tsx:26,36`、`SettingsPage.tsx:29,41-52` 的状态失败和解码失败缺统一反馈。 | 区分宿主未响应、返回失败、响应不合契约和正常不可用。保留已知能力与可得请求号，验证重试和复制。 |
| U08 节点拖放或创建失败 | `frontend/src/features/nodes/NodesPage.tsx:39-44,160-166`、`frontend/src/host/dragDrop.ts:16,77-80` 中的拖放、注册或画布拒绝回落未知错误。 | 前端保留编辑阶段与已知画布原因，立即显示并复制，按实际观察上报。覆盖拖放和节点页创建。 |
| U09 MCP 本机地址判定 | `astrophoto/host/mcp_runtime.py:101-103`、`host/extension.py:74-77` 合并宿主条件不符和无法取得地址。 | 将两个条件分别映射到 U01 的安全原因和修复提示，验证缺地址时不误导用户调整 TLS。 |

## P2–P3：补充适配候选与验证边界

| 项 | 来源 | 待适配事实与定向验收 |
| --- | --- | --- |
| U10 节点结果存储 | `astrophoto/storage/node_results.py:285,318,491` 及版本发布、清理、关闭和标签同步 | 区分发布冲突、目录替换、结果仍在使用、标签冲突和清理失败；验证主操作结果和剩余清理状态分别可查。 |
| U11 删除恢复和任务压缩 | `storage/recovery.py:170-192`、`storage/history.py:108-138`、`app.py:83-85` | 坏删除标记、后台压缩失败和重试资格判断异常应留可解释证据；仅保留安全计数和阶段，注入坏标记与压缩异常。 |
| U12 开库和缓存路径 | `storage/lifecycle.py:81-108`、`storage/runtime.py:97,174-190`、`storage/cache.py:38-42` | 区分开库步骤、宿主临时目录与数据根重叠、启动失败后清理及退出清理失败，保留主因。 |
| U13 能力与设置一致性 | `system/status.py:23-45,59-77`、`host/integration.py:63-77`、`app.py:57-71`、`storage/routes.py:18-25` | 区分探测失败和真实降级，以及设置已保存但运行态未更新；单个卷故障不能使其他健康位置失去可解释状态。 |
| U14 素材改名与批量补偿 | `assets/library/managed_rename.py:126-133`、`assets/library/batch.py:138-160` | 核对补偿错误覆盖主因、批量异常后已提交项丢失。记录已完成、失败和待补偿的安全计数。 |
| U15 导入调度与直传恢复 | `assets/imports/service.py:315-358`、`assets/direct_imports/service.py:142-148,574-586` | 区分创建回执后调度失败、恢复 I/O 报错和取消后仍有清理待办；验证半途失败能按 operation ID 查证。 |
| U16 导入计划与组可用性 | `storage/import_planner.py:255-274`、`assets/library/service.py:77-86`、`assets/groups/queries.py:9-36`、`assets/library/result_intake.py:66-78` | 保留位置被排除的已知原因、成员数量与实际位置行差异、导致启动对账失败的安全标识。 |
| U17 预览引用和画布回执 | `workflow/preview/inspection.py:37-39,109-121`、`workflow/preview/routes.py:187-192`、`workflow/canvas/routes.py:40,145-177`、`workflow/results.py:44-46,78-80`、`host/canvas_bridge.py:24-28` | 复核 `INPUT_REFERENCE_EXPIRED`、`SOURCE_CHANGED`、`RESULT_UNCONFIRMED`、`CANVAS_COMMAND_UNKNOWN`、`PREVIEW_UNAVAILABLE` 和 `FORMAL_RESULT_UNAVAILABLE`。区分过期、替换、结果未确认、预览能力未提供及运行上下文异常。核对按原因返回状态及局部坏回执的影响。 |
| U18 运行产物编号 | `workflow/execution/artifacts.py:20-53` | 复现未知媒体项被跳过后产物编号是否可能漂移。若成立，区分过滤原因、产物关联失效和结果变更，避免引用指向另一文件。 |
| U19 诊断面板自身反馈 | `frontend/src/features/diagnostics/DiagnosticsDialog.vue:63-86`、`frontend/src/api/diagnostics.ts:105-112` | 诊断故障保留可得的请求号与选择范围，导出区分归档生成和浏览器发起下载，只有可验证时才宣称已保存。原故障仍可显示与复制。 |
| U20 浏览器静默降级 | `ImagePreview.tsx:11`、`host/nodeResultScope.ts:29-31`、`i18n/nodeDefinitions.ts:25-33`、`main.ts:22`、`StoragePage.vue:59`、`useStorageLifecycle.ts:214`、`NodeErrorDialog.tsx:48-56`、`api/client.ts:102` | 复核图像加载、结果作用域同步、语言与倍率默认值、剪贴板、二进制响应分别如何提示。只声明观察到的事实，验证故障时能保留原原因。 |
| U21 FITS 和导入扫描 | `assets/fits.py:133-137`、`assets/imports/service.py:144-163` | 复核非有限像素替代和错误项计入扫描预算后，是否掩盖输入质量或权限问题。记录安全计数，区分可继续预览与失败。 |
| U22 缓存清理与候选片段 | `storage/cache.py:90-107,289-308`、`node_components/preview/FileNodePreview.tsx:70-77` | 区分数据已写但身份记录失败、清理部分完成、候选部分未加载，避免回执误报完整。 |
| U23 任务重试、存储偏好与兼容状态 | `storage/operations.py:228-235`、`host/mcp_runtime.py:167-174`、`frontend/src/shared/useStoredChoice.ts:5-14`、`features/assets/directTransfer.ts:8-18`、`host/compatibility.py:62-65` | 核对无效重试、停止后遗留错误、浏览器偏好不可持久化和状态探测失败的可见后果。兼容性只纳入共享的非 Siril 影响。 |

死码候选单独核实可达性，不据静态无抛出点直接删除或扩大事件数。审查列出的 ICC 专属错误继续按 R1 排除。原详表已覆盖的宿主队列、原生文件选择器、历史数据库检查等复用原分组，仅追加补充证据。124 个已登记码的词条统计不代表动态码、原生回执和浏览器自有码都已齐全。
