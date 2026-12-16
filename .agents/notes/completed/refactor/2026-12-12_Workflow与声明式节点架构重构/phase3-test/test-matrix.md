# Phase 3 Test · 测试矩阵

[实施顺序](plan.md) · [真实验收](acceptance.md) · [报告](report.md) · [历史迁移](migration.md)

**阶段未签收。** 下列状态按 2a62dbff 的测试源码和已有证据评估。部分覆盖表示有可复用用例，仍缺特定条件。已有定向证据表示主路径曾运行，仍要复核本轮结果。所有 T 项在实施后补实际测试路径、函数、输入、预期、结果与证据，不能按文件存在或数量推断通过。

## 场景分工与缺口

W01–W24 是 [Step 3.2](../phase3/step-3.2.md) 的原有 01–24。P、I、D、R、C 对应 [Step 3.3 的 35 个场景](../phase3/step-3.3-tests.md)。每个编号有一处主验收，可跨行复用证据。Step 3.0.1、3.0.2 分入节点、参数及实机各层。

| 编号 | 原 Step / 执行入口 | 关联用例 | 计划前已有证据 | 补测和签收条件 |
| --- | --- | --- | --- | --- |
| T00 | 3.0–3.0.2 / [PT3.1](test-01-nodes.md) | 28 个类型 | 临时数值探针、部分 Schema | 15+13 均被收集。验证倍率、单色与 RGB、异尺寸、星点误差、掩膜、剔除率、背景、四种拉伸、调色和细节。CI 启用 test-nodes |
| T01 | 3.1 / [PT3.2](test-02-workflow.md) | W03、W04、W17 | 缓存重试、离线和旧页 | 同名草稿独立、切回 ID 保持、关闭重开换 ID。加载或断线期间无离线写入，后台不误写 |
| T02 | 3.1 / [PT3.2](test-02-workflow.md) | W05、W18 | 临时图验证 | 原生往返保留分组、布局和扩展字段，拒绝错槽、断链。读回错误与恢复失败都能诊断 |
| T03 | 3.1 / [PT3.2](test-02-workflow.md) | W18 | 副本上断线与改控件 | 六种操作、转义和数组边界，test 可选，末项失败整批不落地 |
| T04 | 3.1 / [PT3.2](test-02-workflow.md) | W18、W19、W23 | 预览失效和队列替身 | 局部零重载，正常结构加载一次，记录视角、选择、撤销及两次读取下游过期状态 |
| T05 | 3.0.1、3.0.2、3.2 / [PT3.1](test-01-nodes.md) 与 [PT3.2](test-02-workflow.md) | W07、W12–W17、W19 | 参数组件、空状态、多选和选区 | 换序后按名称写标量、矩形、点集。越界或混合非法值零写，两个画布模式下 Widget 和 Inspector 一致 |
| T06 | 3.2 / [PT3.2](test-02-workflow.md) | W01、W02、W06、W08–W11 | 分类与分页、软件启停 | 故障只影响对应软件，搜索、详情、语言、点击、拖放和 MCP 可添加集合一致 |
| T07 | 3.3 / [PT3.3](test-03-preview.md) | P01–P08 | 100 帧、错误保参、共享版本 | 首次 index 后按 frame_id。坏帧、缺图、隐藏控件、旁路、选集及 UI/MCP 交错均不串帧 |
| T08 | 3.3 / [PT3.3](test-03-preview.md) | I01–I06 | 已解码 F01 及验证共享曲线 | 同次解码一或两张有序 PNG，条件、曲线、实参与版本一致。错误回执不给假图 |
| T09 | 3.3 / [PT3.3](test-03-preview.md) | D01–D08 | 乘法恢复、取消、丢回执、错前缀 | 采纳、保留、平局、取消、过期判断、恢复失联和读者清理。真实双输出及 RGB 换角色不串组 |
| T10 | 3.1 / [PT3.4](test-04-execution.md) | W20–W22 | partial、覆盖及异常替身 | 首次另存、原位保存、重名覆盖、同步失败、重开与磁盘一致，原号回查不重发 |
| T11 | [3.3](../phase3/step-3.3.md#正式任务与回查) / [PT3.4](test-04-execution.md) | W22–W23、R01–R09 | CPU 执行与任务替身 | 真实队列计数、原号回查、指定取消终态、入库终点、正式范围、多端口产物实读及缺件。预检中编辑按延期决定记录 |
| T12 | [3.3](../phase3/step-3.3.md#旧架构清理与接口统一) / [PT3.4](test-04-execution.md) | W24、C01–C03 | 旧名拒绝、清单及独立 HTTP | 旧五命令、旧输入观察与比较签名退出。工具清单、指南、发行包和在线发现一致。HTTP、文件和 Inspector 对照保留 |
| T13 | 3.2–3.3 / [PT3.5](acceptance.md) | W24、C03 | 合成图片落盘后读取及传输替身 | 客户端原生交付真实图片，模型据图独立判断，写回后能核对胜者 |
| T14 | 3.1–3.3 / [PT3.5](acceptance.md) | C04 | 用户待确认 | 不开侧栏、A/B 切换、实时参数与双图反馈、恢复胜者、保存重开、正式运行和取消逐项确认 |

## 测试场景与验收

### 在线 Workflow 编辑与保存

| 场景 | 操作 | 验收预期 |
| --- | --- | --- |
| S8、S10 结构 | 在含未保存布局的草稿上增删节点、连线和断线，再提交前半有效后半无效的补丁 | 有效变化在画布与原生读回一致，未涉及字段保留。无效请求不留下前半部分 |
| S8、S10 局部 | 调整控件顺序并加入展示组件，按名称改值，再移动、改名、结构改线 | 局部更新不重载，相邻字段不变。只有算法输入变化使相关预览失效。记录重载次数、视角、选择与撤销历史 |
| S9 前台与身份 | 定位 A 后切到 B，对 A 分别整图替换、Patch、更新参数。再关闭 A 并重开同名文件 | 拒绝后台写入，A、B 都不变。不会自动切换或使用新同名画布。无浏览器连接时无离线替代 |
| S9 人工插入 | 用户改其他参数、移动节点、同参数改成 0.40、删节点，分别请求写 0.45 | 前两种保留人工改动，第三种写入 0.45，第四种准确返回节点不存在 |
| S8 保存 | 未关联时保存，另存新文件，重名另存，显式覆盖后原位保存，再模拟列表刷新失败 | 显式保存前磁盘不变，保存后重开可复现。文件落盘与列表同步分开报告，不触发正式任务 |

### MCP 构图、视觉调参与任务

| 场景 | 操作 | 验收预期 |
| --- | --- | --- |
| S3、S10 产品审查 P1-05 | 分别在未登记、已禁用、状态查询 404 或超时、恢复可用时，核对前端和 MCP 的搜索、详情与添加 | 未登记的软件状态请求为零。FileSource 和其他健康扩展始终可发现并添加，故障软件的节点不可误加，恢复后重新可见。记录各软件请求与实际结果 |
| S3、S8–S10 发现到构图 | 真实 MCP 分类查询、获取目标、构图、读详情、连续两次按名改参，读取完整草稿 | 用户可见每次修改，指定目标与数值一致。软件禁用和未登记类型不出现在可新增列表。旧命令不再可用 |
| S5、S6 按需取图 | 组件折叠或隐藏时请求另一端口，抽查不同帧，并请求无 Preview 的节点 | 模型取得对应帧，用户当前选择不变。只执行必要依赖，不入库或保存。正式参与帧不因抽查改变 |
| S11 图像到模型 | 用不同内容的两张图核对图片块、客户端转换和视觉模型实际输入 | 同一请求有两张有序可解码 PNG，能区分两版。文件路径、文本标签、离线替身分别记录，不能代替真实视觉验收 |
| S11 错配与恢复 | 按[当前合法步长回放](acceptance.md#一次可复现的调参场景)执行，插入迟到判断、上游变化、Stack 成员变化、RGB 通道变化、收尾断连 | 旧判断不覆盖新组，输入变化重建基准。成功时草稿与两个引用一致，其他组不受影响 |
| S12 正式运行 | 独立保存和执行，断开提交回执，取消排队及运行中的指定任务，读取成功及缺失产物 | 队列只收到一次提交。能区分取消请求与终态。完成后实读对应任务产物，缺失时报告实际文件和阶段 |

## 运行后如何回填

同一个测试可覆盖多项，同一编号也可分成多条证据。每行只代表一种验证环境。下面是空白格式，在 report.md 对应轮次填实际记录。

| T 项与子项 | 执行层 | 文件及测试函数或人工步骤 | 关键输入与预期 | 实际值或错误 | 状态 | 证据路径、轮次 |
| --- | --- | --- | --- | --- | --- | --- |
| T00 | V3 替身、真实 FITS | test_registration.test_native_and_preview、test_batch.test_batch_parity 与[算法清单](migration.md#文件及收集差异) | Bin1/2、原型与批量 | 28 ID、39 个批量组合，142 项 | 通过 | pt31、pytest |
| T01 W03/W04/W17 | Chromium、WS | WorkflowCacheRecovery 同名 tracker、workflowRendering 异步切换、test_draft_routing_skips_old_pages_and_blocks_cross_page_overwrite | 重绑、重开、后台修改 | 新 ID，后台不写 | 部分验证，待实机 | pt32 |
| T02 W05/W18 | Chromium、WS | workflowDocument 两种边、workflowRendering 加载错误、test_draft_read_replace_patch_named_write_and_replay | 替换、读取、失败恢复 | 核对旧图或报告不确定，未用真实撤销栈 | 部分验证 | pt32 |
| T03 W18 | Chromium | workflowDocument 的 six operations、failing second operation | 6 操作、转义、错误路径 | 下标错误不泄漏第一项写入 | 通过 | pt32 |
| T04 W18/W19/W23 | Chromium | workflowRendering 局部和整图、DeclaredPreview 上游失效、CanvasReview | 修改同值、坐标、标题及重载 | 0/1 次加载，用户视角及真实自动队列待验 | 部分验证 | test-final |
| T05 W07/W12–W17/W19 | Chromium、V3 | test_native_number_display_and_fits_range、onlineCanvas 参数边界、DeclaredSelectors、DeclaredPreview 双节点 | 失焦、错误值、控件共享 | 组件通过，原生滑条、撤销、选区保存重开待验 | 部分验证 | pt31、test-final |
| T06 W01/W02/W06/W08–W11 | Chromium、MCP | test_category_catalog_and_direct_calls、test_bindings_and_per_field_translation、NodeSearch、NodeCatalogVisibility | 分页、错游标、禁用、超时、抛错和恢复 | 0/10/11 分页、状态隔离，404 为模拟故障。真实拖放与迟到状态待核 | 部分验证 | search、pt32、test-final |
| T07 P01–P08 | HTTP、WS、FITS | test_declared_folder_and_selection_reuse_frames、test_inspect_keeps_parameters_when_folder_scan_fails、test_sequence_identity_and_rggb、test_skip_summary_does_not_hide_failure_count、EffectiveGraph | 插入、删除、坏帧、HTTP/MCP 共享 | 下标 31→32、12 失败仅列 10，未代签折叠画布 | 部分验证 | pt33 |
| T08 I01–I06 | MCP、Pillow、后端 | test_visual_loop_restores_only_requested_fields、test_observe_shares_curve_and_rejects_old_choice、test_invalid_pair_never_reaches_client、test_comparison_cancellation_waits_for_render_and_releases_readers | 双图、曲线、释放 | 51/77、77/102、77/89，帧与顺序匹配 | 通过自动组 | pt33 |
| T09 D01–D08 | WS、真实 FITS | test_gaussian_restore_only_strength、test_real_sigma_versions_are_not_transferable、test_rgb_role_changes_invalidate_dependent_best、test_visual_loop_restores_only_requested_fields、test_stale_worker_cannot_publish_or_remove_new_best | 恢复、错端口、切页、旧任务 | 只写 strength=0.45，错组拒绝，丢回执不重发。D05 沿用已接受限制 | 部分验证 | pt33 |
| T10 W20–W22 | Chromium、代理 | workflowActions 同名保存和三种失败、test_saved_file_survives_lost_tab_revision、test_only_confirmed_changed_tickets_notify_once_even_without_a_waiter | 保存、同步失败、回查 | 同步与写入区分，磁盘重开待验 | 部分验证 | pt34 |
| T11 W22/W23/R01–R09 | CPU、模拟任务、临时库 | CanvasReview、test_run_active_draft_once_and_recover_by_request、test_preview_never_imports_and_execution_copies_only_top_level、test_one_job_returns_two_distinct_scientific_files、declarative_execution.exercise | 原号、双产物、缓存命中、10 次预览 | 两次独立请求均为 0.3，路径相等断言被反证。独立结果 1 与 0.2，真实 jobs 和运行中取消待验 | 部分验证 | cpu3、pt34 |
| T12 W24/C01–C03 | 清单、MCP、HTTP、发行 | test_scoped_node_commands_require_current_browser_capability、test_http_connections_track_canvas_changes_and_remove_confirmed_disconnect、test_mcp_tool_names_and_input_schemas_match_inventory | 旧五命令拒绝、新签名及分类 | 静态 131/69，在线进程旧 | 部分验证 | pt34、final-8 |
| T13 W24/C03 | 真实客户端 | acceptance 第 4 节 | 模型据图比较并读回 | 没有新服务实证 | 未执行 | 待 8188 更新 |
| T14 C04 | 人工 | acceptance 第 5 节 1–13 | 逐步观察画布 | 未签收 | 未执行 | 待用户确认 |

状态使用未执行、部分验证、通过、失败、用户明确延期、已接受限制。失败保留首次证据及修复后重跑结果。只有全部必要子项有结论时才汇总上层。收集和执行数按唯一测试 ID 统计，禁止把跨行复用重复相加。

- D05 的用户主动换源窗口、R09 的人为混入其他任务历史参考 [Step 3.3 复核](review.md#修复与复核)。R06 的同图预检编辑参考 [Phase 2 复核](../phase2-test/review.md)。三个问题分别记录，不把旧编号混作同一项。
- 仅凭截图不能核实磁盘、任务与读者释放。仅凭自动化不能签收 T14。旧报告中的绿色结果只有通过本轮复验才计入当前 SHA。
