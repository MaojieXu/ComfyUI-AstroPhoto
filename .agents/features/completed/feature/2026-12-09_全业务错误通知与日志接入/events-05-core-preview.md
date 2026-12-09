# Core 节点与本地文件预览事件清单

本清单为静态核对和适配建议。事件名和原因标识以登记表最终确认；日志接入或验收不因列于此处而视为完成。覆盖五个 Core 节点、公共包装、文件选择、本地 FITS 显示和预览设置。Siril 专有处理、依赖处理 Bundle 的 MCP 调参预览和画布/工作流文件协议不在本分册。

## 事件归属与回退

- 执行失败由 `astrophoto/workflow/node_definition.py::execute/_record_failure` 写一次 `node.execute` 终态。领域函数提供真实阶段及原因，包装层补 `prompt_id`、`node_id`、节点类型和安全属性。记录 `started`、`succeeded`、`accepted`、`failed`、`cancelled`、`unconfirmed`，避免同一次异常在各层重复作为主故障。
- 预览及选择请求复用 `http.request` 失败终态，领域提供细节。浏览器在没有响应或从未发出请求时才以 `frontend.error` 记录自身可知事实。主动取消、过期结果被替换和普通没有选择并非每次都需记为故障。
- SQLite 可用时写现有 `diagnostics.sqlite3`，注册所需原因与白名单属性。失败结果、已知原因、阶段、观测和可用编号直接经宿主事件、HTTP 错误或本地状态投递，UI 按原因及安全参数翻译并可复制，不先查 SQLite。无法确认根因时指出具体缺失证据。禁止记录路径、名称、原始选择 JSON、原异常文本、文件字节和堆栈。

## 节点执行

当前非 Extract 节点只由包装器给 StorageError 加通用前缀；前端 `register.tsx` 按错误码解析，`NodeErrorDialog.tsx` 对 `SOURCE_NOT_FOUND` 统一使用“导入文件失败”，未解析码可显示“未知”，其他错误描述按通用词条。此问题适用于下表除 Extract 外各行。以下拟细化项应沿原有节点错误条/详情显示及复制，ComfyUI 原生提示保留。

| 分支与源码 | 现有证据或缺口 | 拟适配 stage / reason，安全属性 | 验收 |
| --- | --- | --- | --- |
| 任意节点：宿主无存储绑定或未获信任（`astrophoto/host/scientific_node.py::storage`） | `STORAGE_UNAVAILABLE` 或 `UNAUTHORIZED_STORAGE_OPERATION`，普通包装落到 `execute_backend/backend_exception` | `open_storage / storage_not_open` 或 `runtime_binding_rejected`，不用诊断库补原因 | 绑定缺失和未授权分别执行，不透露部署参数 |
| 导入文件：注册素材查找及路径解析（`execution/inputs.py::resolve_file`） | `ASSET_NOT_FOUND`/库记录缺失与其他 StorageError 已有 `asset_not_found/source_unreadable`，其他错误一律解释为不可读可能失实 | `resolve_source`，区分登记不存在、工作区不可用、受管文件失效；`source_kind` | 删除测试登记、离线工作区、仅删除受管文件 |
| 导入文件：本地路径非法、文件不存在、非文件/读取失败（同上 `checked_path/source_stat/open`） | `resolve_source/source_path_invalid`、`source_file_not_found`、`source_unreadable`；打开失败另有 `read_source/source_open_failed`，可能含检查后消失 | 保留现有原因，只有确认时区分对象类型、已消失或权限；`source_kind=local_file` | 相对路径、目录当文件、消失、权限拒绝 |
| 导入文件夹：集合查找、目录不存在或无法成为目录（`resolve_folder`） | 集合查找的描述恒为未登记，即使实际是存储或访问失败；非文件夹和缺失均可能是 `source_folder_missing` | `resolve_source / asset_not_found|source_folder_missing|source_path_not_folder|source_unreadable`，区分 `registered_collection/local_folder` | 未登记、离线、目录删除、普通文件当目录 |
| 汇集文件：结果范围无效、插槽值无效（`result_scope/collect_files`） | `INVALID_REQUEST` 曾用 `resolve_scope/source_path_invalid`，与文件路径混淆；`expand_inputs/source_path_invalid` | `resolve_scope/result_scope_invalid`；`expand_inputs/source_path_invalid`，输入槽类别和数量 | 非法范围、空或非字符串的连接值 |
| 汇集文件：展开后无文件、文件在复制时找不到、不可读、已变化（`storage/aggregation.py::collect_files/aggregate`、`_copy_failure`） | `SOURCE_NOT_FOUND` 都映为 `copy/no_input_files`，同码可来自非空输入消失；其他码有 `source_changed/source_unreadable` | 展开确认为空才记 `expand_inputs/no_input_files`；`copy/copy_entry_missing|source_changed|source_unreadable`；输入/复制计数据实 | 空目录、预检后删除、复制时修改、拒读 |
| 汇集文件：暂存、磁盘空间、复制/校验、发布和清理（`inputs.py::_publish_collection/_publish_output`、`storage/manager.py::stage_copy`） | `_copy_failure` 有空间不足和泛化复制失败；建临时目录、租约退出及部分 I/O 缺明确阶段；发布映为 `publish_outputs/publish_outputs` | `prepare_outputs/copy/publish_outputs/finalize_outputs/read_outputs`，区分容量、不允许写入、输出丢失、校验未通过；附安全计数和异常类别 | 注入目录创建、复制校验、重命名、发布、清理失败；保持可见副作用状态 |
| 提取文件：范围、存储、目录、选择（`extract_files.py::_execute`、`inputs.py::extract_files/_selection_names`） | 已有结构化宿主标记和中英文详情/复制：无效范围、未开库、拒绝访问、路径非法、目录不存在、不是目录、选择不可解析/空/非法项/重复、所选文件缺失、读取失败 | 沿用 `resolve_scope/open_storage/resolve_source/validate_selection/resolve_selection`；`missing_count` 仅取确认数量，勿输出文件名 | 已有路径非法、未选择和缺一文件宿主回执；其余按场景分别验证 |
| 提取文件：暂存、复制、发布、清理和输出（`extract_failures.py::extract_stage`、`_publish_collection`） | 已映射配额、忙、权限、空间、复制消失/不可读/变化/校验、路径拒绝、发布文件缺失和意外异常；阶段测试多数从映射函数注入，未证明生产调用点 | 沿用当前阶段原因；核对外层清理是否遮蔽主故障，报错后结果是否已发布，保留已知状态 | 在真实调用边界注入不可写、空间不足、源变化、发布冲突、发布后清理错误等 |
| 汇集/提取：主动中断、存储关闭、范围退役（`_publish_collection::check_cancelled`、`_record_failure`） | 宿主中断保留原生语义。Extract 能记 `storage_closing`/取消，汇集 StorageError 可能仍记 failed | `cancelled` 携带实际阶段及 `operation_cancelled/storage_closing`，证据明确时另区分范围退役 | 三类分别触发，核对无错误重复通知或误判成功 |
| 结果入库：来路缺失、非法、资产/集合查询回退（`node_import.py::import_source`、`inputs.py::resolve_import_source`） | 汇合为路径不可用、文件不存在或未登记。资产查询任意 StorageError 都会回退集合，可能用“未登记”盖掉源文件/工作区错误 | `validate_source/resolve_source` 区分缺连线、路径非法、源缺失、资产或集合不在库、底层状态；仅合法的语义缺失触发查询替代 | 资产存在而文件不可读时保持底层原因；明确验证集合路径 |
| 结果入库：设置无效、类型和源形态冲突（`node_import.py::import_source`） | `validate_catalog/invalid_import_settings|catalog_kind_unsupported`，外部常只显示 `INVALID_REQUEST`；后端具备字段缺失证据 | 传可本地化的字段枚举、`catalog_kind`，区分字段无效、需要目录或文件；按当前支持的入库类型核对 | 缺名、非法设置、路径类型不符分别显示并复制 |
| 结果入库：提交调用失败、操作号缺失或无效、异步失败（`import_source`、`node_definition.py::_submission_receipt`） | 提交调用阶段不足；回执空/非法已有 `unconfirmed/validate_submission_receipt/operation_receipt_missing_or_invalid` 日志但仍返回输出，不应声称已接受；异步失败单列任务事件 | `submit_import` 记录受理前故障；回执缺失 UI 可复制“未确认是否已提交”；真实 `operation_id` 关联后续任务 | 分别注入提交拒绝、缺号、任务已受理但失败；按编号查回，并防止提示盲目重试 |
| 全部节点：宿主回执无代码/阶段、输出构造错误（`node_definition.py`、`frontend/.../errors/state.ts`） | Extract 有阶段和安全回执，其他节点可退到“未知”；`_record_failure` 已记录可见异常类别 | 输出错误记录 `build_outputs/backend_exception`；回执不提供原因时说明实际接收到的执行失败与缺失的宿主证据 | 含敏感信息的异常不能穿透；验证宿主无结构化回执和 SQLite 不可用 |

## 本地预览与文件选择

| 分支与源码 | 当前错误和界面缺口 | 拟适配阶段与原因，关联 | 验收 |
| --- | --- | --- | --- |
| 后端声明、前端载入与挂载（`preview/routes.py::get_node_widgets`、`node_components/bindings.ts/index.ts`） | 请求失败、节点定义响应缺 `nodes`、挂载异常；后两类主要进 console | `load_widget_bindings/response_contract_invalid` 或 `mount_widget/component_exception`；请求号、节点类型、已知会话/节点编号 | 503、坏结构、挂载抛错各显示可复制原因 |
| 文件/目录浏览与 Extract 选择（`fileWidgets.tsx`、`selectionWidget.tsx`、目录列表 API） | 打开选择器失败、无上游/连线、上游来源不可解析、目录读取失败统一 pickerFailed/extractUnavailable；过期选择 JSON 清空，静默刷新不通知 | `resolve_selection_input`、`list_files`，保留来源为何未解析、请求阶段和请求号；正常空目录单独表达，已有选项被撤销不能假装成功 | 缺上游、目录不可读、网络中断、正常空目录、损坏选择、取消 |
| 本地 FITS 请求（`preview/routes.py::FitsPreviewInput/display_fits_preview`） | body 校验拒绝、显示倍率或拉伸项非法、未知缓存节点/端口 `PREVIEW_NOT_FOUND`、来源解析失败，上层 HTTP 一般码 | `validate_preview_request` 和 `resolve_preview_source`，区分参数、安全缓存绑定及文件来源；关联请求号、`node_type/node_id`（若已取得） | 非法倍率、缓存绑定不匹配、文件不存在 |
| 缓存预览（`file_chain.py::display_cached`、`file_cache.py::input_frame/forget`、`frames.py`） | 存储关闭、节点范围退役、跨 tab 缓存路径、源改变、缓存坏文件重建，失败后可能只有普通错误码；重建成功应区分恢复 | `authorize_cache_source/prepare_preview_cache/render_preview_cache` 区分来源归属、关闭、改变、重建失败；只记录倍率、缓存结果、请求号及会话范围 ID | 跨画布隔离、退役/关闭、损坏后恢复与重建再失败 |
| FITS 解码、拉伸及生成 PNG（`preview/display.py`、`stretch.py`、`assets/fits.py`） | `FITS_INVALID` 汇总多种解析异常；依赖缺失、无有限样本、通道变化、读取时指纹改变已有明确错误条件 | `inspect_fits/decode_fits/stretch_preview/render_png`；保留确证的格式、不支持通道、无有限样本、依赖不可用或源变化，未确认仅报告异常类别和阶段 | 截断 FITS、非有限图像、依赖缺失、并发修改 |
| 浏览器图片读取、候选列表及比对（`FileNodePreview.tsx`、`fitsPreview.ts`、`mountNodeWidgets.tsx`） | 缺预览范围、PNG/响应头不合约、候选列表异常和路径无效可能压为 unreadable；未拉伸比对失败会隐去一侧 | `resolve_preview_scope/decode_preview_response/load_preview_choices/load_comparison`，按可用请求号关联；若半边失败仍展示成功侧，解释缺失侧；已取消请求静默 | PNG/标头畸形、列表 503、仅比对失败、快速切换取消 |
| 预览设置、结果缓存退休及页面缓存同步（`routes.py::_settings_error/retire_node_result`、`settings.py`、`cache_sync.py`） | `INVALID_REQUEST`、`INVALID_PREVIEW_RESOLUTION`、`REVISION_CONFLICT`、存储未开或中断可能由共用 HTTP 记录，缺具体操作 | `validate_preview_settings/save_preview_settings/retire_preview_cache/sync_cache_scope`；保留参数名、实际冲突/状态及请求号 | 无效倍率、并行写冲突、退出/缓存清理失败与重试 |

## 当前验收证据及缺口

- 参考主日志 S6。已有路径拒绝、空选择和缺少已选文件的宿主证据及缺失事件 HTTP/MCP 回查。组件测试模拟导出失败仍显示与复制原因和运行 ID，未等同于真实诊断库不可写。
- 对所有行验收 SQLite 可用时的错误证据及关联性；在隔离宿主使诊断库读写不可用后运行代表性节点与预览失败，确认既有详情能显示并复制同一原因。保留插桩、阶段和操作 ID，检查敏感参数不进入记录及剪贴板。
- 此轮未执行宿主、自动化或浏览器测试。
