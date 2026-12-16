# report-05-equipment-image：L2 设备、设备组合与图像数据接入

## 0. 元信息

- 仓库：`ComfyUI_AstroPhoto`，HEAD `d9807ba`（工作树含未提交改动与未跟踪文件；本轮未执行任何 git 写操作）。
- 实际模型 / 推理等级：`opencode-go/deepseek-v4.1-flash` / `high`（与 lane brief 一致，无偏差）。
- 执行时间：2026-12-06（夜）。
- 分配源（完整通读）：
  1. `.agents/features/archive/2026-11-22-02-equipment-image-data-integration/`（25 文件 = 10 篇 Markdown 1,984 行 + 15 个附件；`assets/test-runs/RUN-003/host-restart.md` 已于第四阶段删除，故 Markdown 由 11 篇降为 10 篇）。
  2. `.agents/features/archive/completed/feature/2026-11-22_设备与图像数据接入/log.md`（161 行，含约 107 处 `源:行号` 引用）。本轮已逐条回查这些引用对应的原文行，并把仍需保留的原文结论写入本报告 §1 / §2.1 / §5，不依赖源文件继续存在。
- 通读比例：源目录 10/10 篇 Markdown 全文；15/15 个附件按类型打开（2 PNG 由第四阶段目视结论 + 引用上下文判定，本轮未重新逐像素核对）；`05_TEST_PLAN.md` 751 行全文（52 个唯一 TC 正文逐条读）；`06_TEST_REPORT.md` 234 行全文；`04_DEV_LOG.md` 489 行全文；4 个 `*_INPUTS.json` 只读顶层结构与用途（未逐项核对 129–936 条文件摘要）。已完成日志 161 行全文。
- 交叉核对：`astrophoto/equipment/**`、`astrophoto/assets/{imports,direct_imports,groups,catalog,library}/**`、`astrophoto/storage/{import_planner,locations,migration}.py`、`astrophoto/api/security.py`、`mcp/src/astrophoto_mcp/{protocol,tools,operations}/**`、`tests/backend/**`、`tests/integration/**`、`mcp/tests/**`、`docs/domains/{equipment,assets,storage}.md`、`docs/api/mcp/contracts.md`。
- 统计口径：本轮登记 **36 个场景**；实际运行 **62 个用例（10 次 pytest 调用），全部通过，0 failed / 0 skipped**（详见 §6）。

## 1. 场景登记表

| 场景ID | 场景名 | 前置条件 | 操作/输入 | 可观察预期 | 需求依据 | 实现证据 | 测试证据 | 用户确认 | 建议状态 | 建议工作性质 | 建议目录名 | 证据附件 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SC-L2-01 | 五类设备新增与编辑持久化 | 隔离数据根，设备页可用 | 新增 camera/primary_optics/optical_accessory/filter/other 各一台并编辑名称、产品名，重载与重启后读取 | 五类档案均落库，列表与详情字段一致，名称与产品名保持 | 报(FR-01、AC-01、AC-16、TC-009/TC-114) + 码 | `astrophoto/equipment/devices/service.py:32-44`；`devices/schemas.py`；`docs/domains/equipment.md:11-14` | `tests/integration/test_equipment_api.py::test_equipment_catalog_create_and_combination`（本次 passed） | 有（报 D-01、D-07） | active-需用户界面验收 | feature | 2026-11-22_设备五类档案新增与编辑保存 | `RUN-003/{backend-integration.xml,environment.md}`（历史宿主批次） |
| SC-L2-02 | 设备与组合名称唯一校验 | 已存在同名记录 | 以重名创建或改名（设备/组合各自命名空间，含并发同写变体） | 拒绝写入并返回 `fields.name=duplicate`，原记录与列表不变 | 报(D-02、FR-01/FR-02) + 码 | `astrophoto/equipment/rules.py:9-14`；`devices/service.py:34,41`；`trains/service.py:26,46`；`docs/domains/equipment.md:16` | `tests/backend/test_equipment.py::test_concurrent_duplicate_device_writes_keep_one_record`、`mcp/tests/domains/equipment/test_equipment_names.py`（本次 passed） | 有 | completed | feature | 2026-11-22_设备与组合名称唯一校验 | — |
| SC-L2-03 | 删除被引用设备先核对影响并解除引用 | 设备被组合、素材属性或校准主帧引用 | 查询 `deletion-impact` → 提交 token 删除 | 组合成员置空、素材属性与校准当前关联解除、历史快照保留、设备消失（与归档 PRD「删除失败并告知引用原因」不同） | 码(`docs/domains/equipment.md:43`) vs 报(FR-01、AC-01) | `astrophoto/equipment/devices/service.py:52-60`；`equipment/impact.py:55-60,72-74` | `tests/integration/test_equipment_api.py::test_equipment_crud_without_credentials_or_delete_approval`、`::test_equipment_mcp_crud_and_chat_deletion_against_public_http`（本次 passed） | 无（现行口径无决定记录） | active-待决定候选 | feature | 2026-11-22_删除被引用设备前的影响确认与引用解除 | — |
| SC-L2-04 | 归档设备禁止新增组合引用 | 设备已归档且已是某组合成员 | 保存时重新提交该归档设备；再移除后重新加入 | 保留既有引用或移除均成功；重新加入被拒并标出字段 | 报(AC-02、D-02) + 码 | `astrophoto/equipment/snapshots.py:39-47`；`docs/domains/equipment.md:17` | `tests/backend/test_equipment.py::test_archived_component_can_be_retained_but_not_added`、`tests/integration/test_equipment_api.py::test_named_train_members_use_the_same_role_and_name_checks_as_ids`（本次 passed） | 有 | completed | feature | 2026-11-22_归档设备禁止新增组合引用 | — |
| SC-L2-05 | 归档恢复同 ID 且名称继续占用 | 设备/组合已归档 | 归档→恢复到原 ID；期间以同名新建同类型记录 | 恢复后 ID 不变且可见；归档期间同名创建被拒 | 报(FR-01/FR-02、AC-01/AC-03) + 码(`docs/domains/equipment.md:16,44`) | `astrophoto/equipment/devices/writes.py`、`trains/service.py:58-64`、`equipment/queries.py:39-45`（名称占用不含归档过滤） | 未运行（无用例断言归档占名与恢复同 ID） | 有 | active-未验证 | feature | 2026-11-22_设备与组合归档恢复与名称占用 | — |
| SC-L2-06 | 组合保存不完整配置与已配置状态 | 隔离数据根，成员设备存在 | 仅以名称创建组合；补齐相机+主光学；读取 status | 不完整配置可保存并回读；含相机与主光学时为 `published`，否则 `draft`；配件顺序保留 | 报(FR-02、AC-02、DEV-118 N-03) + 码 | `astrophoto/equipment/trains/service.py:23-31`、`trains/queries.py:44-53` | 部分：`test_equipment_mcp_crud_and_chat_deletion_against_public_http` 覆盖仅名称创建并回读（本次 passed），无 draft/published 断言（未运行） | 有 | active-未验证 | feature | 2026-11-22_设备组合保存不完整配置与已配置状态 | — |
| SC-L2-07 | 组合成员名称解析与角色校验 | 组合写入请求携带名称或 ID | 提交名称/ID 混用、重复、缺成员、错误角色类型 | 名称与 ID 走同一校验；重复/缺成员/类型不符分别返回字段原因；成员损坏报 `RECOVERY_REQUIRED` | 报(FR-01、AC-02) + 码 | `astrophoto/equipment/trains/selections.py:21-35`；`snapshots.py:30-47` | `test_named_train_members_use_the_same_role_and_name_checks_as_ids`、`::test_train_dangling_member_is_recovery_error_not_empty_summary`、`tests/backend/test_equipment.py::test_named_member_resolution_and_validation_share_the_train_write`（本次 passed） | 有 | completed | feature | 2026-11-22_组合成员名称解析与角色校验 | — |
| SC-L2-08 | 组合删除隐藏、释放名称、按原 ID 回读 | 组合存在（含被素材引用变体） | 查询影响→token 删除；再同名新建；按原 ID 读取 | 列表与新关联不再出现；同名新建成功且为新 ID；原 ID 仍返回 `status=deleted` 与历史配置 | 报(AC-03、Q-02 B) + 码 | `astrophoto/equipment/trains/writes.py:28-29`；`trains/queries.py:11-26,49-53,61`；`docs/domains/equipment.md:44` | `test_equipment_crud_without_credentials_or_delete_approval`（本次 passed，含 `status=deleted` 与同名 201）、`::test_equipment_mcp_crud_and_chat_deletion_against_public_http`（删除后列表为空） | 有（报 Q-02 B） | completed | feature | 2026-11-22_组合删除释放名称并保留历史引用 | — |
| SC-L2-09 | 组合删除版本重放与幂等 | 组合已删除 | 以陈旧版本回放删除；以删除成功时的版本回放 | 归档期望：陈旧版本 `REVISION_CONFLICT`、删除时版本幂等成功；现状：删除只接受影响 token，二次删除返回 404 `TRAIN_NOT_FOUND` | 报(TC-114-R1、DEV-118 N-08) vs 码 | `astrophoto/equipment/trains/service.py:49-56`；`trains/routes.py:58`（DELETE 只接收 `token`） | 未运行（无用例；现实现的 token 删除使该预期无法成立） | 无 | active-待决定候选 | feature | 2026-11-22_组合删除版本重放与幂等 | — |
| SC-L2-10 | MCP 设备与组合工具复用公开接口 | 本机回环、可信直连（无业务 token） | 用 MCP 客户端执行设备/组合创建、查询、改名、删除；以及无凭据 HTTP 调用 | 与 HTTP 同一 ID/版本/校验规则；删除需影响预检+确认句柄；无独立业务凭据仍按回环策略授权 | 报(Q-01、AC-06) + 码 + 用(2026-11-25 本机可信直连) | `mcp/src/astrophoto_mcp/tools/equipment*.py`、`operations/equipment/{records,deletion}.py`、`astrophoto/api/security.py:47-82` | `test_equipment_mcp_crud_and_chat_deletion_against_public_http`、`mcp/tests/domains/equipment/test_equipment_names.py`（本次 passed）；真实 stdio 客户端未验（TC-117/R7 Blocked） | 有 | completed | feature | 2026-11-22_MCP设备与组合工具复用公开接口 | — |
| SC-L2-11 | MCP 写入独立授权域与零写入 | 缺少域凭据或审批凭据 | 以缺失/无效/单域凭据调用设备写入与组合删除 | 归档期望：缺授权零写入、审批凭据专用；已由 2026-11-25 决定取消 | 报(FR-04、Q-01、TECH §Q-01) + 用(放弃) | 无（`astrophoto/api/security.py:47-82` 只有回环+请求头策略；全仓无 `APPROVAL_TOKEN` 业务校验） | 未运行（`tests/integration/test_photography_library.py:395` 反向证明无 token 路径） | 有（2026-11-25-04 PRD:45-47） | abandoned | feature | 2026-11-22_MCP设备写入独立授权域 | `REVIEW-001.txt`（D-03 相关） |
| SC-L2-12 | 主帧与图像结果分别入库 | 隔离数据根，一份主帧与一份成品 | 分别以 `asset_type=master_frame` 与 `image_result` 导入同一目录 | 两类分别出现在 `role=master_frame` / `role=processed` 列表，记录身份独立 | 报(AC-04/AC-05、TC-115) + 码 | `astrophoto/assets/imports/schemas.py:41-71`、`catalog/rules.py:129-152`、`library/service.py:123-127` | `tests/integration/test_photography_library.py::test_copied_image_result_categories_are_separate`、`::test_typed_copy_import_uses_one_image_result_record`（本次 passed） | 有 | completed | feature | 2026-11-22_主帧与图像结果分别入库 | — |
| SC-L2-13 | 非法素材角色或类型被拒绝 | 素材已登记 | 对主帧写入 `role=processed`；以未声明角色/非法 `asset_type` 调用图片结果接口 | 返回 `INVALID_REQUEST` / 422，角色、分类与修订号不变 | 报(AC-04、TC-115) + 码 | `astrophoto/assets/library/service.py:143-155,188-192`；`catalog/service.py:101-103` | `::test_image_result_import_uses_one_asset_type_and_rejects_invalid_roles`、`::test_unified_calibration_master_import_binding_and_edit`（本次 passed） | 有 | completed | feature | 2026-11-22_非法素材角色或类型被拒绝 | — |
| SC-L2-14 | 主帧与图像结果类型入库后固定 | 图像结果与主帧均已入库 | 通过 `PATCH /library/assets/{id}` 改 `attributes.role` 互转 | 用户已确认：入库后类型固定、禁止互转、选错重导；现状允许双向转换并成功 | 用(2026-12-06 决定) vs 码 | `astrophoto/assets/library/service.py:137-155`（`merged["role"]` 允许 master_frame↔processed）；`docs/domains/assets.md:61` 自述「是否允许该转换仍待确认」 | `::test_copied_image_result_categories_are_separate`（本次 passed，`test_photography_library.py:1761-1779` 断言互转成功，与决定相反） | 有（决定禁止） | active-未实现 | feature | 2026-11-22_主帧与图像结果类型入库后固定 | — |
| SC-L2-15 | 重复导入同一来源以冲突拒绝 | 同一文件已作为受管副本入库 | 再次导入同一来源 | 不新建重复记录，按 `OBJECT_CONFLICT`/发布冲突回报；不产生第二份受管副本 | 报(AC-05、TC-115「同一来源重复提交」) + 码 | `astrophoto/assets/imports/service.py:35,414,579` | 未运行（全仓 `tests/**` 无 `DUPLICATE_ASSET` 断言） | 有 | active-未验证 | feature | 2026-11-22_重复导入同一来源以冲突拒绝 | — |
| SC-L2-16 | 校准绑定比较与差异提示 | 子帧组与候选校准主帧各有采集参数 | 提交绑定预检 | 按类型比较相机、曝光、增益、binning、滤镜、温度（±1°C）；差异与未知只提示不阻止；不可绑定类型返回 `INVALID_CALIBRATION_MASTER` | 报(AC-04、TC-115、D-03) + 码 | `astrophoto/assets/catalog/rules.py:66-124`（`:120` 为 ±1°C）；`docs/domains/assets.md:35-49` | `tests/backend/test_calibration_rules.py`（本次 passed）、`::test_unified_calibration_master_import_binding_and_edit`、`::test_changing_collection_type_detaches_incompatible_calibration`（本次 passed） | 有 | completed | feature | 2026-11-22_校准绑定比较与差异提示 | `RUN-003/backend-integration.xml`（历史） |
| SC-L2-17 | 同类型新绑定替换旧绑定 | 子帧组已绑定同类型主帧 | 预检新主帧→提交确认令牌 | 预检报告被替换的主帧；提交后旧绑定移除、新绑定生效；令牌不符或版本过期返回冲突 | 报(AC-04、D-03) + 码(`docs/domains/assets.md:37`) | `astrophoto/assets/catalog/service.py:336-349`（`previous_master_id` 存在即 `REVISION_CONFLICT`） | 未运行（无用例覆盖替换与令牌失配） | 有 | active-未验证 | feature | 2026-11-22_同类型校准新绑定替换旧绑定 | — |
| SC-L2-18 | 入库后绑定失败保留结果并可重试 | 文件已复制/直传完成，绑定阶段失败 | 读取任务回执与素材；在素材详情重试绑定 | 任务为部分完成并带 `binding_error`，素材与文件保留；重试只重做绑定，不重新导入 | 报(AC-04、FR-03、TC-115) + 码 | `astrophoto/assets/catalog/service.py:336-349`；`imports/service.py:478`；`direct_imports/service.py:466-472`；`frontend/src/features/assets/RetryCalibrationBinding.vue` | `::test_copy_binding_failure_preserves_published_collection`、`::test_path_import_binding_failure_is_retained_in_task_receipt`（本次 passed） | 有 | completed | feature | 2026-11-22_入库后校准绑定失败保留结果并可重试 | — |
| SC-L2-19 | 子帧组整组同目录与成员身份 | 一个子帧文件夹（多帧） | 浏览器直传或宿主路径导入该文件夹 | 每帧独立素材 ID、组内原序；整组写入同一工作区目录；组列表显示成员计数 | 报(AC-28、TC-113) + 码 | `astrophoto/assets/direct_imports/service.py:155-193`（`:193` 预检保存组与目标）；`astrophoto/assets/groups/queries.py:8-27`；`docs/domains/assets.md:11` | `tests/integration/test_direct_import.py::test_subframe_direct_import_uses_one_folder`（本次 passed）；1000 帧实文件仅历史自检（DEV-113） | 有 | completed | feature | 2026-11-22_子帧组整组同目录与独立成员身份 | `RUN-003/backend-integration.xml`（历史） |
| SC-L2-20 | 子帧组跨盘并行直写 | 两个独立物理盘的两个可写位置 | 以子帧组开启多位置并行直写 | 归档期望：每组在各使用位置建目录、同盘串行、独立盘可重叠；现状：子帧组并行被拒 `INVALID_SOURCES`，docs 收窄为「整组写入同一目录」 | 报(AC-28、TC-113) vs 码 | `astrophoto/assets/direct_imports/service.py:167-168`；`docs/domains/assets.md:11`、`docs/domains/storage.md:39` | 未运行（`tests/backend/test_import_planner.py` 只覆盖调度器；无子帧组跨盘用例） | 无（收窄无决定记录） | active-待决定候选 | feature | 2026-11-22_子帧组跨盘并行直写 | — |
| SC-L2-21 | 直传按物理盘排队写入 | 同盘两个位置或无法判定拓扑 | 并发提交两路导入/直传；拓扑不明时并行请求 | 同盘写入串行且等待可取消；拓扑不明保守串行；结果字节一致 | 报(AC-28、TC-113-R1) + 码 | `astrophoto/storage/import_planner.py:79-137,241-297`；`docs/domains/storage.md:39-41` | `tests/backend/test_import_planner.py`（本次 22 passed 之一）、`test_photography_library.py::test_same_disk_imports_queue_resume_and_cancel`、`::test_browser_upload_waits_for_another_import_on_same_disk`（本次 passed） | 有 | completed | feature | 2026-11-22_直传按物理盘排队写入 | — |
| SC-L2-22 | 直传中断暂停与暂存恢复 | 浏览器上传中断或宿主重启 | 关闭页面/中断流后查询任务；重启后以原票据续传 | 无活动传输时 `phase=paused` 且仅保留待恢复写入；重新选择原文件可续传；启动对账恢复或重建暂存 | 报(AC-27、REVIEW-001 F-01/F-03/F-04) + 码 | `astrophoto/assets/direct_imports/service.py:226-240`；`docs/domains/storage.md:57-59` | `::test_abandoned_browser_stream_pauses_and_releases_staging`、`::test_missing_publication_checkpoint_restages_from_the_browser`（本次 passed） | 有 | completed | feature | 2026-11-22_直传中断暂停与暂存恢复 | `REVIEW-001.txt`（F-01/F-03/F-04 原始判据） |
| SC-L2-23 | 直传取消在位置移除后仍收敛 | 存在写入意图，目标位置已被移除 | 取消该直传任务 | 作业最终 `cancelled`，写入意图清除，逐帧错误仍可读 | 报(TC-112-R1、DEV-118 N-05) + 码 | `astrophoto/assets/direct_imports/service.py`（取消分支按条目清 `writing/publish_stat`）；`docs/domains/storage.md:133-134` | `::test_cancel_finishes_after_its_location_was_removed`（本次 passed） | 有 | completed | feature | 2026-11-22_直传取消在位置移除后收敛 | — |
| SC-L2-24 | 预检失效后启动零写入 | 已完成预检 | 预检后把设置版本 +1 再启动；预检后把过期时间改到过去再启动 | 分别返回 `REVISION_CONFLICT` 与 `PREVIEW_EXPIRED`，零资产、零暂存、无作业行 | 报(TC-118、AC-19) + 码 | `astrophoto/assets/direct_imports/service.py:200-214`；`imports/service.py:284-287` | `::test_preview_expiry_and_revision_conflict_leave_no_job`（本次 passed） | 有 | completed | feature | 2026-11-22_直传预检失效后启动零写入 | — |
| SC-L2-25 | 失败帧重试与发布幂等 | 一组直传中一帧失败 | 只重试未完成帧；重复提交同一键 | 已发布帧不重复；重试只传未完成原文件；同键不同清单返回 `IDEMPOTENCY_CONFLICT` | 报(AC-10、TC-116-R2、TC-123) + 码 | `astrophoto/assets/direct_imports/service.py`（重试跳过已成功条目、`job_for_key` 冲突校验) | `::test_retry_only_failed_frame_and_recover_after_publish`（本次 passed） | 有 | completed | feature | 2026-11-22_直传失败帧重试与发布幂等 | — |
| SC-L2-26 | 目标位置移除后需重新预检 | 直传条目所属位置被移除 | 继续上传或重试该条目 | 该帧返回 `DIRECT_IMPORT_REPLAN_REQUIRED` 并记入逐帧错误，其余帧不受影响 | 报(TC-112、TECH「直传暂停与写入恢复」) + 码 | `astrophoto/assets/direct_imports/service.py:543-544` | 未运行（断言在 `test_direct_import.py:959-979`，本轮未执行该用例） | 有 | active-未验证 | feature | 2026-11-22_直传目标位置移除后需重新预检 | — |
| SC-L2-27 | MCP 待批导入提案有效期与上限 | 100 条未到期待批提案 + 旧版无期限提案 | 提交新提案；读取过期提案；尝试应用 | 归档期望：满队列 `STORAGE_BUSY`、24h 后 `expired` 且不可应用；现状：该提案体系已整体移除 | 报(TC-117-A、REVIEW-001 F-02) + 用(2026-11-23 舍弃) | 无（`grep agent_imports/elicit` 全仓零命中） | 历史：`RUN-002/backend-integration.xml` 无该用例，`test_library_mcp.py` 已不存在 | 有（2026-11-23 用户确认舍弃混合分组与逐组提案） | abandoned | feature | 2026-11-22_MCP待批导入提案有效期与队列上限 | `RUN-001/{backend-integration,mcp}.xml`、`RUN-002/{backend-integration,mcp}.xml`（历史） |
| SC-L2-28 | 分组失败帧重试沿用原批准 | 已批准分组中一帧复制失败 | 在任务框重试剩余帧 | 归档期望：组 `partial→completed`、两帧均绑定原批准、逐帧只计一次；现状：分组导入链路已移除 | 报(TC-117-R1/R4、TC-123、TC-119) + 用(放弃) | 无 | 历史：`RUN-002/backend-integration.xml` 含 `test_failed_frame_retry_keeps_the_group_binding`、`test_source_change_after_approval_keeps_the_frozen_fingerprint` | 有 | abandoned | feature | 2026-11-22_分组导入重试沿用原批准并汇总回执 | `RUN-002/backend-integration.xml` |
| SC-L2-29 | 分组提案差异与缺项摘要 | 显式指定校准主帧且存在差异/缺字段；组合配置不完整 | 生成提案摘要并逐组确认 | 归档期望：`conflicts` 与 `unknown` 分列、组合缺项记 `configuration_gaps` 不算冲突；现状：无分组提案 | 报(TC-117-R2/R3/R6、DEV-118 N-02/N-03) + 用(放弃) | 无 | 历史：`RUN-002/backend-integration.xml` 含 `test_explicit_calibration_differences_are_reported_and_confirmed` 等 | 有 | abandoned | feature | 2026-11-22_分组提案差异与缺项摘要 | `RUN-002/backend-integration.xml` |
| SC-L2-30 | 绑定期目标版本变化提示重新批准 | 组已批准并复制完成，绑定前目标被改名 | 绑定阶段复核版本并重试绑定 | 归档期望：`binding_failed` + `requires_new_approval: true`，重试保留；现状：无该状态字段 | 报(SPEC-001 C、TC-117-C、06_TEST_REPORT §6.1) + 用(放弃) | 无（`grep requires_new_approval` 零命中） | 历史：`RUN-002/backend-integration.xml` 含 `test_binding_version_conflict_flags_new_approval_and_keeps_retry` | 有 | abandoned | feature | 2026-11-22_绑定阶段目标版本变化提示重新批准 | `DEV_118_FIX_INPUTS.json`、`RUN-002/backend-integration.xml` |
| SC-L2-31 | 分组导入跳过已登记同源 | 登记模式，组内一帧已在库且指纹一致 | 批准 → 读组状态 → 读旧素材属性 → 重试绑定 | 归档期望：新帧入项目并绑定，旧帧 `skipped` 且不改项目/属性/绑定，组 `partial` + `skipped_assets`；现状：登记模式已放弃 | 报(Q-04 A、TC-122) + 用(放弃仅登记导入) | 无 | 历史：`RUN-002/backend-integration.xml` 含 `test_approved_intent_recovers_after_restart_and_skips_existing_asset` | 有（两处决定） | abandoned | feature | 2026-11-22_分组导入跳过已登记同源 | `RUN-002/backend-integration.xml` |
| SC-L2-32 | 仅登记与复制两种素材落位 | 素材导入入口 | 分别以 Reference（仅登记原路径）与 Copy（复制为受管副本）导入 | 归档期望：Reference 保留原件并登记外部位置，Copy 写入工作区；现状：仅保留受管副本 | 报(AC-09、TECH 工作区表) + 用(2026-12-06 明确放弃仅登记导入) | `astrophoto/database/models.py:40-48`（仅 `workspace_id`+`relative_key`）；`docs/domains/assets.md:11` | 未运行（无 Reference 模式可测；`git show 6fb8274:astrophoto/database/models.py` 有 `external_reference`，`68db496` 移除） | 有 | abandoned | feature | 2026-11-22_仅登记与复制两种素材落位 | — |
| SC-L2-33 | 新增存储位置拒绝卷根与重叠路径 | 数据根位于桌面父目录下 | 新增位置填卷根 `C:\`；再选包含数据根的父目录；再选互不包含的空目录 | 前两者被拒并保留草稿与原列表（`INVALID_STORAGE_PATH` / `STORAGE_PATH_CONFLICT`），第三者登记成功 | 报(AC-14、TC-111、DEV-111) + 码 | `astrophoto/storage/locations.py`、`storage/paths.py`（DEV-111 现场源码入口） | 未运行（无专项自动化；TC-111 归档即 Blocked） | 有 | active-未验证 | feature | 2026-11-22_新增存储位置拒绝卷根与重叠路径 | `assets/observations/storage-drive-root.png`、`assets/observations/storage-path-conflict.png` |
| SC-L2-34 | 删除存储位置时迁移受管文件 | 三个位置，源含受管副本、正式产物与未登记文件 | 尝试删除最后一个位置；取消；选择第三位置确认；注入冲突与中断 | 受管文件逐字节迁移且素材 ID 不变、不覆盖同名、源目录只剩未登记文件；失败保留可读文件与记录 | 报(D-18、AC-26、TC-110/TC-121) + 码 | `astrophoto/storage/locations.py`、`storage/migration.py`；`docs/domains/storage.md:70` | `tests/integration/test_storage_api.py::{test_delete_migrates_local_library_and_preserves_references,test_delete_collision_keeps_registered_source_and_can_retry,test_removal_migration_is_visible_before_delete_returns,test_http_active_migration_target_cannot_be_removed}`（本次 4 passed）；真实卷与崩溃点未验 | 有 | active-未验证 | feature | 2026-11-22_删除存储位置时迁移受管文件 | `RUN-003/{backend-integration.xml,environment.md}` |
| SC-L2-35 | 复制导入保持 FITS 字节与科学头 | 16-bit/32-bit FITS 样本 | 复制导入后比对 SHA-256 与头字段 | 文件摘要一致，`BITPIX/NAXIS*/BSCALE/BZERO/EXPTIME/GAIN/CCD-TEMP` 逐项相同，无静默重写 | 报(AC-05、TC-115-R1) + 码 | `astrophoto/assets/fits.py:51-88`；`astrophoto/storage/manager.py`（发布前后指纹） | `test_photography_library.py::test_copy_import_preserves_fits_bytes_and_scientific_headers`（本次 passed） | 有 | completed | feature | 2026-11-22_复制导入保持FITS字节与科学头 | `RUN-002/backend-integration.xml`（历史） |
| SC-L2-36 | 不兼容旧库报告重置要求并保留文件 | 数据根内存在不兼容/损坏的 `assets.db` | 启动宿主或开库 | 返回 `DEV_SCHEMA_RESET_REQUIRED`（或 `DATABASE_INVALID`），原文件保留，不半初始化 | 码(`docs/domains/equipment.md:31`) + 报(AC-13) | `astrophoto/database/manager.py`；`astrophoto/storage/initializer.py` | 未运行（断言在 `tests/backend/test_storage_init.py:1152`、`tests/integration/test_storage_init.py:355-367`） | 有 | active-未验证 | feature | 2026-11-22_不兼容旧库报告重置要求并保留文件 | — |

## 2. 逐源文件处置

| 源文件 | 行数 | 通读 | 承载场景 | 处置 | 依据 |
| --- | ---: | --- | --- | --- | --- |
| `00_FEATURE_INDEX.md` | 47 | 全文 | 阶段门禁与「主题 → DEV/TC」对照（SC-01/04/08/10/19/27…） | 合并：门禁状态已由 `completed/.../log.md`「当前状态」承接；12 行主题对照表无等价载体 → 迁入 `2026-11-22_MCP设备与组合工具复用公开接口` 的「当前状态」作为历史索引 | 报(第四阶段 report-04-closeout-equipment-arch §2.1) |
| `01_PRD.md` | 213 | 全文 | SC-01～SC-36 的需求原文（AC-01～AC-28、D-01～D-19、Q-01～Q-04） | 迁移：逐场景写入新 Feature「当前需求」；`AC-17/AC-19` 属已有 `2026-12-06_素材导入与设备表单`；`AC-26/AC-27` 见 §5 跨 lane 注记 | 报 + 码 |
| `02_UXUI.md` | 23 | 全文 | SC-01/06/08/19/22/33（页面与任务框交互） | 拆分：六屏交互行分别迁入对应场景「验收场景」；末节「聊天内分组审批」迁入 SC-L2-28～31 放弃归档作为原始交互记录 | 报 |
| `03_TECH.md` | 132 | 全文 | SC-11/20/27/28/29/30/34（分帧与多盘、提案有效期、直传暂停、Q-01～Q-03 设计） | 拆分：仍有效条款（分帧同目录、同盘排队、直传暂停）迁入现行场景并指向 `docs/domains/{assets,storage}.md`；提案有效期/绑定重试/差异确认三段整体迁入 abandoned 场景，保留 24h / 30min / 100 条三档与「`row_version` 单调递增→重试永不成功」推理原文 | 报 |
| `04_DEV_LOG.md` | 489 | 全文 | 全部场景的过程证据（DEV-001～123） | 合并：结论迁入各场景「关键变化」；DEV-110/111/113/114/115～118/120/122/123 的现场计数（64.03 MiB ABBA、1000 帧 195.106 s、`Get-Disk` 单盘）按场景各留一行；过程流水不逐条搬迁 | 报 |
| `05_TEST_PLAN.md` | 751 | 全文 | 52 个唯一 TC（§2.1 映射） | 拆分：逐 TC 结果与归属见 §2.1；`Implemented`/`Proposed`/`Blocked` 分类、夹具与 §13 十条 Open Decisions 随所属场景迁移；并入/Obsolete 编号（TC-002/004/005/008/015/031/041）只保留追溯说明 | 报 |
| `06_TEST_REPORT.md` | 234 | 全文 | 逐用例结果、§5 指标（54/45/9/7）、§6.1～6.2、§8 十二条偏差、§9 残余风险 | 合并：逐 TC 状态进 §2.1 与各场景「测试证据」；`INCOMPLETE` 结论与「用户按例外接受」分别写入所有相关场景的「当前状态」，不作为任何场景的通过依据 | 报 |
| `07_CLOSE.md` | 36 | 全文 | 关闭决定、K-001 取证约定、单盘现场条件、共享证据脱敏 | 合并：关闭决定进 `已完成` 场景的「用户确认」；K-001 逐字 blockquote 迁入 SC-L2-01 的验收约定（`docs/development/setup-and-testing.md:181` 只写了环境与命令，`Git 基线/工作树标识/脱敏` 表述未承接，见 §5）；单盘条件进 SC-L2-20；脱敏决定进 §3 | 报 + 码 |
| `assets/test-runs/RUN-001/environment.md` | 25 | 全文 | RUN-001 环境与命令 | 保留（可降级）：随 RUN-001 JUnit 迁入 abandoned 分组提案场景 `evidence/`，作为「当时如何取证」的唯一说明 | 报 |
| `assets/test-runs/RUN-003/environment.md` | 34 | 全文 | 隔离 8188 宿主参数、环境变量、两阶段重启 | 迁移：复制到 SC-L2-01 的 `evidence/`（宿主验收取证模板），并保留 §3 的隐私核对结论 | 报 |

### 2.1 52 个唯一 TC 的场景归属与逐用例结果（据 `05_TEST_PLAN.md` 正文 + `06_TEST_REPORT.md` §4，历史口径）

| TC | 结果（归档时） | 归属场景 / 其他 lane | 说明 |
| --- | --- | --- | --- |
| TC-001/003/006/007/012/014/014-R1/021/054/055/080/120 | Pass（多为 Partial 或宿主） | 存储设置 / 前端 lane（非本 lane） | 本 lane 只保留其与设备/直传的交叉断言 |
| TC-002/004/005/008/015/041 | Skipped（并入） | 已被 TC-001/012/014/021/054 吸收 | 编号保留追溯 |
| TC-031 | Skipped（Obsolete） | 由 DEV-053 移除界面 | 无场景 |
| TC-009/010 | Pass Full（宿主四类设备、表单、双语） | SC-L2-01；TC-010 的表单折叠归已有 `2026-12-06_素材导入与设备表单` | 本轮未复跑宿主 |
| TC-114 | 各子断言散见 Pass/Partial | SC-L2-01/02/04/05/08 | 归档用例名 `test_equipment_lifecycle_and_optional_specs` 已不存在；现为 `test_equipment_crud_without_credentials_or_delete_approval` 等 |
| TC-114-R1 | Pass（归档） | SC-L2-09 | 现实现无版本重放分支，归档预期不再成立 |
| TC-114-R2 | Partial/待宿主 | SC-L2-08 | 新关联过滤与同名重建由现行集成用例覆盖 |
| TC-011/019(Batch)/020/030/040/050/051/060/070/090 | Pass Partial | 素材/项目 lane；TC-040 的审批入口归 SC-L2-27～31 | — |
| TC-013/TC-113-R1 | Pass Partial / Pass Full | SC-L2-21 | 调度层有单测；真实拓扑未验 |
| TC-052/100/112 | Blocked / Partial / Blocked | 前端 lane；SC-L2-22 引用其暂停显示 | 真实宿主未验 |
| TC-110/121 | Blocked / Pass Partial | SC-L2-34 | 本轮 4 项迁移集成用例 passed；真实卷与崩溃点未验 |
| TC-111 | Blocked（无专项自动化） | SC-L2-33 | 唯一现场证据为 2 张 PNG |
| TC-112-R1 | Pass Full | SC-L2-23 | 本轮复跑 passed |
| TC-113 | Blocked（单盘/组逻辑部分通过） | SC-L2-19（单盘）+ SC-L2-20（双盘） | 1000 帧实文件未在归档 RUN 中执行 |
| TC-115 | Pass Partial | SC-L2-12/16/18 | 校准关系界面当时待验 |
| TC-115-R1 | Pass Full | SC-L2-35 | 本轮复跑 passed |
| TC-116 | Pass Full（进程内） | SC-L2-36 与 §5 旧库升级冲突 | 0001/0002/0003 由夹具构造，非现场库 |
| TC-116-R1/R3 | Blocked | 存储 lane（异常库 / 离线工作区） | — |
| TC-116-R2 | Pass Partial | SC-L2-25 | 重启对照当时待补 |
| TC-117 | Blocked（进程内通过） | SC-L2-10（进程内部分） | 真实 stdio 客户端未验 |
| TC-117-A | Pass Full | SC-L2-27 | 能力已移除 |
| TC-117-B | Pass Full | SC-L2-28/29 | 能力已移除 |
| TC-117-C | Pass Full（`requires_new_approval`） | SC-L2-30 | 能力已移除 |
| TC-117-R1 | Pass Full | SC-L2-28 | RUN-002 XML 有逐用例记录 |
| TC-117-R2/R3/R6 | Pass Full | SC-L2-29 | 同上 |
| TC-117-R4 | Pass | SC-L2-28（启动失败可重试变体） | 同上 |
| TC-117-R5 | Pass | SC-L2-10（MCP 错误字段透传变体） | 现行 `mcp/tests` 仍有同类断言 |
| TC-117-R7 | Blocked | SC-L2-10 联合验收 | 需宿主+旧根副本 |
| TC-118 | Pass Full | SC-L2-24 | 本轮复跑 passed |
| TC-119 | Pass Full | SC-L2-28（源变更冻结变体） | 结果与「重试可完成」不同，已在场景内单列 |
| TC-122 | Pass Full | SC-L2-31 | 依赖已放弃的登记模式 |
| TC-123 | Pass Full | SC-L2-28（重试被拒三分支变体） | 同上 |

## 3. 逐附件处置

| 附件 | 类型/大小 | 内容摘要 | 所属场景 | 去向 | 依据 |
| --- | --- | --- | --- | --- | --- |
| `assets/observations/storage-drive-root.png` | PNG / 77,967 B | 位置名「桌面」+ 路径 `C:\` + `INVALID_STORAGE_PATH` + 三条相同宿主通知 | SC-L2-33 | 复制到 `2026-11-22_新增存储位置拒绝卷根与重叠路径/evidence/` | 唯一现场证据；图内无账户路径【码】 |
| `assets/observations/storage-path-conflict.png` | PNG / 125,621 B | `STORAGE_PATH_CONFLICT` + 字段可见前缀 `%USERPROFILE%\Desktop` + 三条通知 | SC-L2-33 | 先由用户决定：保留本地 / 脱敏后复制 / 不再保留；未经决定时不复制入仓库 | 图内含本机账户路径，属 `07_CLOSE.md:24` 声明「留本地、未脱敏」原件【用】待决 |
| `assets/reviews/REVIEW-001.txt` | TXT / 37,108 B（223 行） | 基线 `1772bd5`、清单 SHA `7efc23fa…`、F-01～F-06、D-01～D-04、T-01～T-07 | SC-L2-03（D-01/D-04）、SC-L2-22（F-01/F-03/F-04）、SC-L2-27（F-02，已放弃） | 复制到 SC-L2-22 的 `evidence/` 作为主属主；在 SC-L2-03 与 abandoned SC-L2-27 的 `evidence/` 各放引用说明（不重复复制） | 唯一审查台账，含 `文件:行号` 判据【码】 |
| `assets/test-runs/RUN-001/backend-integration.xml` | JUnit / 30,519 B（213 tests/6 skipped/164.0 s） | 首次全绿批次 | SC-L2-27～31（历史） | 迁移到 abandoned 分组提案场景的 `evidence/`；归档保留原路径直至整目录删除 | 逐用例结果只在 XML；批次已被 RUN-002/003 取代【码】 |
| `assets/test-runs/RUN-001/frontend.xml` | JUnit / 39,153 B（109 tests） | 前端组件批次 | 同上（历史） | 同上 | 同上 |
| `assets/test-runs/RUN-001/mcp.xml` | JUnit / 11,249 B（93 tests） | MCP 工具面 | 同上（历史） | 同上 | 与 RUN-002/mcp.xml 字节相同【码】 |
| `assets/test-runs/RUN-001/environment.md` | MD / 1,478 B | 命令、起始时间、并行失败改串行说明 | 同上（历史） | 同上 | 环境表已在报告，精确命令只在源【码】 |
| `assets/test-runs/RUN-002/backend-integration.xml` | JUnit / 30,665 B（214/6/143.0 s） | 含 `test_binding_version_conflict_flags_new_approval_and_keeps_retry`、`test_mixed_group_chat_approval_applies_only_the_approved_group`、`test_failed_frame_retry_keeps_the_group_binding`、`test_approved_intent_recovers_after_restart_and_skips_existing_asset`、`test_retryable_start_failure_keeps_the_approval` | SC-L2-27～31 | `evidence/` 主证据（abandoned 场景） | 本轮实测 `grep` 命中上述用例名【码】 |
| `assets/test-runs/RUN-002/frontend.xml` | JUnit / 39,072 B（109 tests） | 前端组件 | 同上 | 同上或按需删除 | 可降级【码】 |
| `assets/test-runs/RUN-002/mcp.xml` | JUnit / 11,249 B（93 tests） | MCP | 同上 | 同上 | 可降级【码】 |
| `assets/test-runs/RUN-003/backend-integration.xml` | JUnit / 30,804 B（215/6/137.3 s） | 最终批次，含 `test_legacy_0001_database_upgrades_and_preserves_equipment` | SC-L2-01/16/19/34/35（历史宿主与升级证据） | 复制到 `2026-11-22_设备五类档案新增与编辑保存/evidence/`，其余场景引用说明 | 最终有效批次的逐用例唯一记录【码】 |
| `assets/test-runs/RUN-003/environment.md` | MD / 1,731 B | 隔离 8188 参数、环境变量、两阶段重启、`ASTROPHOTO_HOME` 漏设事故 | SC-L2-01（取证模板） | 同目录复制 | 唯一证据【码】 |
| `assets/test-runs/RUN-003/host-pytest.xml` | JUnit / 366 B（1 test/7.7 s） | `tests/integration/test_host_runtime.py` | SC-L2-01 | 同目录复制 | 全仓唯一宿主 pytest XML【码】 |
| `REVIEW_INPUTS.json` | JSON / 24,707 B（635 行） | REVIEW-001 输入快照（含 `scope` 分类） | SC-L2-22（审查输入） | 保留在 abandoned/审查证据集合，随 `REVIEW-001.txt` 一起迁 | 工作树不可复现，唯一输入快照【码】 |
| `DEV_117_REVIEW_INPUTS.json` | JSON / 37,192 B（936 行） | 125 项文件→SHA-256，绑定 `1772bd5` | SC-L2-27～31（被审查实现，已删除） | 随 abandoned 场景 `evidence/` 迁移；若确认仅用于标识已删代码，可由用户决定删除 | 唯一「审查覆盖了哪些字节」证据【码】 |
| `DEV_118_FIX_INPUTS.json` | JSON / 5,237 B（129 行） | 修复后 25 项摘要、`reviewed_manifest_sha256` | SC-L2-30（绑定期版本契约） | 随 SC-L2-30 的 `evidence/` 迁移 | 是「原清单/原报告不再覆盖这些文件」的界定物【码】 |
| `REMEDIATION_INPUTS.json` | JSON / 22,704 B（550 行） | 修复批次文件+摘要清单（F-01/F-03～F-06） | SC-L2-22 | 随 SC-L2-22 的 `evidence/` 迁移 | 逐项对应关系只在此文件【码】 |

## 4. 用户决定核对

| 决定 | 来源 | 代码/现行状态 | 一致 |
| --- | --- | --- | --- |
| 三个管理域联调 + 完整 MCP 工具同批交付（D-01） | `01_PRD.md:132`（报） | 设备/组合/素材 HTTP 与 MCP 工具均在（SC-L2-01/10） | 一致 |
| 重名保护、归档引用保护、组合删除隐藏并保留引用（D-02） | `01_PRD.md:49,133`（报） | `rules.py:9-14`、`trains/queries.py:11-26`、`snapshots.py:39-47`；本轮用例 passed | 一致 |
| 组合删除 = 释放名称 + 保留历史 + 归档承接恢复（Q-02 B） | `01_PRD.md:194`（报） | `trains/writes.py:28-29`；删除后 `status=deleted`、同名重建 201 | 一致 |
| 分组提案、逐组批准、跳过同源、绑定期重新批准提示（Q-03/Q-04/SPEC-001 C） | `01_PRD.md:195,201`、`03_TECH.md:62-64`（报） | 2026-11-23 用户确认舍弃，代码 `be64ef6` 删除，全仓零命中 | 已被后续决定取代 |
| 设备与组合 MCP 独立凭据、审批专用凭据 | `01_PRD.md:14`、`03_TECH.md:8,46`（报） | 2026-11-25 改本机可信直连；`security.py:47-82` 仅回环+请求头 | 已被后续决定取代 |
| 仅登记（Reference）与复制（Copy）两种落位 | `01_PRD.md:97`（报） | 2026-12-06 用户明确放弃仅登记导入；`models.py:40-48` 仅受管副本 | 已放弃，SC-L2-32 记 abandoned |
| 主帧与图像结果入库后类型固定、禁止互转、选错重导 | 本调研 `log.md`「方案与决策」2026-12-06（用） | `library/service.py:137-155` 仍允许互转，`test_photography_library.py:1761-1779` 断言互转成功；`docs/domains/assets.md:61` 自述待确认 | **不一致** → SC-L2-14 active-未实现 |
| 素材导入页隐藏策略摘要（D-09） | `01_PRD.md:141`（报） | 现行无「导入方式/策略」设置项（`storage/config.py` 无该字段） | 已失去对象，归素材 lane |
| 设备表单基础/高级折叠（D-08）与单张/批量两入口（D-10） | `01_PRD.md:147,142`（报） | 现为 basics+specs 两 fieldset；统一「导入素材」入口 | 已被取代且无决定记录，归已有 `2026-12-06_素材导入与设备表单`（见 §5） |
| 存储位置删除迁移、最后一个位置受保护（D-18） | `01_PRD.md:169-171`（报） | `storage/locations.py`、`storage/migration.py`；本轮 4 项迁移用例 passed | 一致（真实卷未验） |

## 5. 冲突与未决

**文档与代码冲突**
1. `docs/domains/assets.md:61` 自述「接口当前允许主帧与图像结果双向转换……是否允许该转换仍待确认」，但用户已于 2026-12-06 确认禁止互转。文档仍写「待确认」，测试仍断言互转成功 → SC-L2-14 active-未实现（不改实现）。
2. `docs/domains/assets.md:11` / `docs/domains/storage.md:39` 已把子帧组写为「整组写入同一目录」，与归档 AC-28「每组在每个使用位置建一个目录 + 多盘并行」矛盾；`direct_imports/service.py:167-168` 直接拒绝子帧组并行。无任何用户决定记录 → SC-L2-20 待决定。
3. 归档 PRD FR-01/AC-01 要求「被引用设备删除失败并告知引用原因」，现行 `devices/service.py:52-60` 改为核对影响后**解除引用并删除**，`docs/domains/equipment.md:43` 已把新行为写成长期规则。变更无决定记录 → SC-L2-03 待决定。

**历史记录与现行需求冲突**
4. 旧库升级验收（AC-12、TC-116、Alembic 0001→0004）前提已失效：`SCHEMA_REVISION = 1` + `create_all`、无 `migrations/`，`docs/domains/equipment.md:31` 声明旧开发库不迁移、不兼容即 `DEV_SCHEMA_RESET_REQUIRED`。归档的「受支持旧库启动时升级」不能作为当前场景，SC-L2-36 只登记现行可观察行为；是否需要恢复升级能力待用户决定。
5. `07_CLOSE.md:30` 的 K-001 取证约定（记录 Git 基线/工作树标识/脱敏）在 `docs/development/setup-and-testing.md:181-192` 只剩环境与命令，逐字表述未承接（`rg "Git 基线\|工作树标识\|移除本机私有路径" docs/` 零命中）。建议在 SC-L2-01 的验收约定与 `docs/development/testing.md` 各补一句，不新建场景。
6. 已完成日志「验收场景」S1～S10 的「归档时实际状态」全部来自 `1772bd5`+ 工作树；本轮复跑的是**当前 HEAD** 的对应用例，归档 RUN 只作历史记录（§6）。不得据此把旧 PASS 当现行通过。

**需用户选择项**
7. SC-L2-14 是否按 2026-12-06 决定收紧接口（同时改测试与 `docs/domains/assets.md:61`），或撤销该决定。
8. SC-L2-03 删除被引用设备：保持「影响预检 + 解除引用」还是回到「拒绝删除并告出引用原因」。
9. SC-L2-09 组合删除是否需要恢复版本重放（陈旧版本 `REVISION_CONFLICT`、删除时版本幂等）；现实现只接受影响 token。
10. SC-L2-20 子帧组是否需要恢复跨盘并行；若维持收窄，应把 AC-28 的并行条款在 docs 与 Feature 中显式标注为已取消。
11. `storage-path-conflict.png` 含本机账户路径：保留本地证据 / 脱敏后入库 / 不再保留（属 `07_CLOSE.md:24` 未脱敏原件）。
12. 跨 lane 重复登记风险：SC-L2-32～34、SC-L2-36 与「数据根与开库生命周期」「存储位置」相关 lane 可能重叠；SC-L2-22 的侧栏任务框部分与前端 lane 重叠。建议主 Agent 建注册表时按「同一前置+操作+结果」合并，并指定唯一属主。

## 6. 本次实际运行的命令与测试

全部在本仓库 `uv` 环境执行，均为定向用例，未跑全量、未跑前端、未启动真实宿主。

| # | 命令 | 结果 | 覆盖断言 |
| --- | --- | --- | --- |
| 1 | `uv run pytest tests/backend/test_equipment.py tests/backend/test_import_planner.py tests/backend/test_calibration_rules.py -q` | 22 passed | 名称并发唯一、归档引用保留/禁止新增、成员解析与角色校验、物理盘排队与保守串行、校准比较与 ±1°C |
| 2 | `uv run pytest tests/integration/test_equipment_api.py::{test_equipment_mcp_crud_and_chat_deletion_against_public_http,test_equipment_crud_without_credentials_or_delete_approval,test_equipment_validation_preserves_field_reasons_and_query_errors} -q` | 3 passed | MCP CRUD 与删除句柄、无业务凭据路径、删除后引用解除与 `status=deleted`、同 Origin 策略（403）、字段原因 |
| 3 | `uv run pytest tests/integration/test_equipment_api.py::{test_equipment_catalog_create_and_combination,test_named_train_members_use_the_same_role_and_name_checks_as_ids,test_train_dangling_member_is_recovery_error_not_empty_summary} -q` | 3 passed | 五类设备入库、组合完整保存、名称/ID 同规则、悬空成员报 `RECOVERY_REQUIRED` |
| 4 | `uv run pytest tests/integration/test_direct_import.py::{test_subframe_direct_import_uses_one_folder,test_preview_expiry_and_revision_conflict_leave_no_job,test_cancel_finishes_after_its_location_was_removed,test_abandoned_browser_stream_pauses_and_releases_staging,test_retry_only_failed_frame_and_recover_after_publish,test_parallel_writes_and_reassignment_keep_order,test_missing_publication_checkpoint_restages_from_the_browser} -q` | 7 passed | 子帧组单目录、预检失效零写入、取消收敛、暂停与暂存释放、失败帧重试、并行写入顺序、重启重建暂存 |
| 5 | `uv run pytest tests/integration/test_photography_library.py::{test_copied_image_result_categories_are_separate,test_image_result_import_uses_one_asset_type_and_rejects_invalid_roles,test_unified_calibration_master_import_binding_and_edit,test_changing_collection_type_detaches_incompatible_calibration,test_removed_optical_devices_preserve_master_history_and_compare} -q` | 5 passed | 两类身份分离、非法角色拒绝、校准绑定与编辑、类型变更解绑、删除设备保留主帧历史快照 |
| 6 | `uv run pytest tests/integration/test_photography_library.py::{test_copy_import_preserves_fits_bytes_and_scientific_headers,test_copy_binding_failure_preserves_published_collection,test_typed_copy_import_uses_one_image_result_record} -q` | 3 passed | FITS 字节/头字段、绑定失败保留发布结果、单一记录型别 |
| 7 | `uv run pytest tests/integration/test_photography_library.py::{test_same_disk_imports_queue_resume_and_cancel,test_browser_upload_waits_for_another_import_on_same_disk,test_path_import_binding_failure_is_retained_in_task_receipt} -q` | 3 passed | 同盘排队/恢复/取消、跨入口共享绑定、绑定失败保留回执 |
| 8 | `uv run pytest tests/integration/test_storage_api.py::{test_delete_migrates_local_library_and_preserves_references,test_delete_collision_keeps_registered_source_and_can_retry,test_removal_migration_is_visible_before_delete_returns,test_http_active_migration_target_cannot_be_removed} -q` | 4 passed | 位置删除迁移、同名冲突保留源与可重试、迁移进行中可见、活动迁移目标受保护 |
| 9 | `uv run pytest -c mcp/pyproject.toml mcp/tests/protocol/connection/test_http_sessions.py -q` | 2 passed | 分页/确认句柄 600 s 过期（`CONTINUATION_EXPIRED`/`CONFIRMATION_EXPIRED`）、句柄绑定目标与对象 |
| 10 | `uv run pytest -c mcp/pyproject.toml mcp/tests/domains/equipment/test_equipment_names.py -q` | 10 passed | 删除确认句柄必须 user-confirm、改对象即 `CONFIRMATION_EXPIRED`、按名称解析与影响 token 传递 |

合计 62 passed / 0 failed / 0 skipped。

未运行及原因：`tests/backend/test_storage_init.py`、`tests/integration/test_storage_init.py`（旧库与异常库场景属跨 lane，且需构造夹具，本轮只登记未验证）；`test_direct_import.py:959` 与 `:1342` 等剩余直传分支（时间预算，SC-L2-26 因此保持未验证）；前端 `pnpm` 组件/浏览器测试与 `tests/integration -m host` 真实宿主（lane 规定不启动宿主）；`mcp` 其余域用例（只跑与本 lane 直接相关的两项）。

## 7. 未覆盖与风险

- **真实宿主与界面**：SC-L2-01、SC-L2-33、SC-L2-34 与所有「界面可见」断言（确认卡、任务框、删除影响对话框）未在 8188 真实宿主验证，归档 RUN-003 只是历史证据（不同代码版本）。
- **真实硬件**：双物理 SSD 吞吐、1000 帧实文件、真实卷迁移、Windows 原生选择器在归档 RUN 中即 Blocked，本轮亦未执行；SC-L2-20 的设备条件（`07_CLOSE.md:22` 只有 Disk 0）仍有保质期。
- **附件未重新逐项核对**：4 个 `*_INPUTS.json` 只读了顶层结构与用途；8 份 JUnit 只读了根元素汇总与关键用例名匹配，未展开 1,000+ 个 `<testcase>`。
- **PNG 隐私**：`storage-path-conflict.png` 含本机账户路径，是否入库需用户决定（§5-11）；本轮未脱敏、未复制。
- **统计口径**：Markdown 行数由 1,985 降为 1,984（`host-restart.md` 已删）；`07_CLOSE.md:35` 称归档时 44 份文件、现存 25 份的差额仍无法定位（无 git 历史），本轮未新增证据。
- **跨 lane 重叠**：SC-L2-32～34、SC-L2-36 与存储/开库 lane，SC-L2-10 的联合验收与 MCP lane，SC-L2-22 的任务框与前端 lane 存在重复登记风险，需主 Agent 去重并指定唯一属主。
- **完成判据风险**：本报告 16 条 `completed` 全部只有「当前 HEAD 自动化用例通过」证据，均未附真实宿主或用户界面确认；若主 Agent 采用更严口径，SC-L2-12/16/18/21/24/25/35 中的界面显示部分应降为 `active-需用户界面验收`。
