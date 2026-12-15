# Phase1 Test · 需求与用例映射

[计划](plan.md) · [旧断言](migration.md)。运行数据与待验项统一见同目录 report.md。以下位置从仓库根起算，Python 参数化项按 JUnit 单独统计。

## Phase 1

| Step / 场景 | 用例与实际判据 |
| --- | --- |
| 1.1 S2 | migration.md 记录现行六步受影响用例。tests/packaging/test_contents.py 的 test_registry_archive 验证包中没有隔离扩展。71 项迁移底稿的外部软件部分仍属 Phase 4 |
| 1.2 S1、S3、S10 | tests/nodes/test_registration.py 全文件检查七个 Core、类型、分类、公开描述、翻译。test_declarative_registration.py 的 test_registration_with_host_double_without_processing_bundle 验证隔离组及重复注册冲突 |
| 1.2 S1、S6、S14 | 同文件 test_registration_is_inert_and_default_changes_reach_both_consumers、test_bindings_and_per_field_translation、test_reject_duplicate_ids_and_wrong_field_identity、test_extra_inputs_and_group_provider。登记无调用、默认参数传递、局部回退、组件三态、错误绑定、额外输入及反馈声明 |
| 1.3 S4、S12、S13 | tests/backend/test_workflow_execution.py 的 test_invalid_mixed_outputs_preserve_current、test_mixed_output_order_conditional_slot_and_existing_path、test_prompt_and_independent_readers_hold_previous_version、test_cancel_during_windows_pointer_retry、test_late_environment_cannot_replace_newer_execution 等。tests/backend/test_node_results.py 补最后读者与预算 |
| 1.3 S7 | tests/backend/test_workflow_batch.py 的 test_native_runs_once_and_empty_input_never_starts、test_native_policy_and_no_fallback、test_native_partial_receipt_requires_exact_frame_set、test_skip_cannot_hide_task_failure。批量一次、拒绝空目录、失败不重发、匿名失败不发布 |
| 1.3、2.3 S3、S4、S7 | tests/host/declarative_execution.py 的 exercise。真实 ComfyUI PromptExecutor 校验 5X、4X 和连续三轮筛选后目录成员及每个像素，分别为 18、13、64。独立运行，不计入 pytest |

## Step 2.1 与跨步算法验证

下列函数均在 tests/backend/test_declarative_preview.py。真实临时存储和隔离数学节点，无外部处理软件。

| 场景 | 函数 | 观测 |
| --- | --- | --- |
| S4、S5 | test_demand_and_only_changed_branch_recomputes | 50 → 70 → 50，8 到 4，三档显示和 RAM 清空后再次请求不重跑 |
| S6 | test_frame_32_all_planes_one_version、test_multiport_pointer_failure_keeps_all_old_ports | 按索引与帧身份切换四通道，缺帧失败，模拟引用写入中断 |
| S5、S11 | test_winner_restore_and_input_cannot_promote | 胜者与当前图顺序、恢复前禁止结束、淘汰旧版本、输入禁止晋升 |
| S5、S12 | test_shared_request_waits_for_last_worker、test_stale_worker_cannot_publish_or_remove_new_best、test_cross_stretch_readers_share_compute_after_first_cancel | 事件控制取消一名或全部读者，跨显示模式共享一次计算，迟到计算不破坏新参数及胜者 |
| S7 | test_uniform_dimensions_follow_producer_before_or_after_selection | 预热后改变未选帧宽度，按裁剪实际收到的整组判定，单帧仍可看 |
| S5、S13 | test_cross_tab_eviction_respects_recent_reads_and_best、test_rgb_orientation_and_no_disk_space | RAM 访问顺序、磁盘压力、胜者保护、跨标签清理、3 通道方向和预留量 |
| S6 | test_preview_rounds_outward_and_execution_keeps_original_rect、test_gradient_selection_and_threshold | 半像素、整数、右下角、完整 6000 × 4000 样本。坐标渐变、区域均值、点集、二值 PNG 黑白 |
| S7 | test_batch_crop_checks_all_dimensions_even_with_skip、test_partial_average_bad_frame_never_substituted、test_batch_100_files_three_failures_and_stop_preserves_previous | 混合宽高、全坏和单坏，正式 97/100 与独立失败清单 |
| S7 | test_selection_changes_preview_and_execution_together、test_aggregate_mixed_branches_are_order_independent | 100 → 17 → 12 → 1，半尺寸 FITS 对全尺寸，单图单独提取，混合来源两种连线均值 5.5 |

## Step 2.2 与 2.3

| 步骤 / 场景 | 位置与判据 |
| --- | --- |
| 2.2 S5、S6 | src/frontend/tests/components/DeclaredPreview.test.ts 的 declared preview、broken frames、Live is exclusive、only the final view、Inspector renders、delayed aborted response、invalid read-only。默认关闭、手动刷新、大图双向绑定、三档与三种布局、坏帧翻页、后台恢复、两种关闭顺序、迟到和只读 |
| 2.3 S6 | 同文件 declared selection。新版单选及多选请求 members_only、保留并提示失效名称 |
| 2.2 S6 | 同目录 DeclaredSelectors.test.ts 的 selecting a sample 和 the same rectangle。模拟指针，真实 SVG 坐标变换，点选、拖动一次写入、Esc、取消及字段复用 |
| 2.3 S4、S6 | DeclaredPreview.test.ts 的 folder source 用 graphInputs 验证来源、目录输出边及 2 在 10 前。tests/integration/test_node_components.py 的 test_declared_folder_and_selection_reuse_frames 另测同形状请求及 PNG 解码 |
| 2.3 S3、S7 | tests/nodes/test_sources.py 两项、test_extract_failures.py 全文件、SourceSync.test.ts。UUID、本地路径、丢失、离线、去重、同名不同源、目录首层、固定端口及非法选集 |
| 2.3 S10、S12 | tests/integration/test_core_node_imports.py 的 test_preview_never_imports_and_execution_copies_only_top_level、test_pending_import_pins_old_published_result_through_retry。两类终点十次预览、零任务、一次提交，1 和 17 份受管文件；模拟工作区离线后重试同一号 |
| 2.3 S12 | src/frontend/tests/components/ImportSettings.test.ts 的 receipt 参数化测试。模拟既有回执、上一任务晚到、新回执缺失、畸形及多号，不沿用旧号且零重发 |

上述前端使用 Chromium 和宿主替身，后端分别使用临时 HTTP 服务或直接执行。两者未代替真实浏览器保存重开和用户确认。S8、S9、S10 实际工具发现、S11 模型收图及真实软件命令不在本轮。
