# 重新设计 AstroPhoto 数据目录搭建方式

## 当前状态
- 状态：已完成主体并按用户要求归档；未完成事项已拆分至独立活动 Feature。
- 目标：重新审视 .astrophoto 数据目录的结构、搭建方式和生命周期。
- 进度：2026-12-07 完成新版布局、公开入口清理、Bundle 阶段装配和节点缓存预算，并重建隔离开发数据目录。见 [report-02.md](report-02.md)。第一批记录见 [report-01.md](report-01.md) 和 [report-review-01.md](report-review-01.md)。
- 剩余工作已转至 [Siril节点缓存身份与数据目录补验](../../../paused/research/2026-12-07_Siril节点缓存身份与数据目录补验/log.md)，包括 Siril 缓存身份、逐关键持久边界中断恢复、真实外部程序与界面错误通道。存储位置菜单、路径提示及容量滑块已获用户预览确认。历史补验详见 [report-03-reacceptance.md](report-03-reacceptance.md)。
- 待决定：无。用户已确认先完成代码和测试，再清空整个项目 .artifact 并通过正常开库重建。

## 当前需求
- R1（已提出）：重新思考数据目录搭建方式，明确各部分的用途、创建时机与责任。
- R2（已实施）：固定数据根内的目录及节点缓存，具体目录与生命周期按现行代码和本日志后续决定维护。
- R3（已确认）：工作流和节点缓存按身份隔离；Siril 独立 runtime 的内部方案留待专门 Feature。
- R4（约束）：遵循项目架构、数据保护和用户确认规则；方案确认前不修改业务行为或清理数据。

## 方案与决策
- 开发交接指南：[guide_prompt.md](guide_prompt.md)；已由 Pi Agent 执行，交付报告 [report-01.md](report-01.md)。
- 声明式开发细化：[declarative-design.md](declarative-design.md)，记录声明字段、接口、生命周期和失败处理；细化待审阅。
- 逐项验收清单：[acceptance-matrix.md](acceptance-matrix.md)，覆盖 A–I；第一批实际结果见 report-01.md 第 4 节。
- 数据目录测试规划：[test-plan.md](test-plan.md)，聚焦异常、边界和故障恢复，仍在讨论。
- 实施方案：[implementation-plan.md](implementation-plan.md)；用户已确认声明式设计，所有验收场景未执行。
- 声明式目录和生命周期组合方案已获用户确认并实施；当前补验状态见 report-03-reacceptance.md。
- 现行数据根固定于用户目录 ~/.astrophoto，面板触发开库；开发和测试通过隔离用户目录验证。ASTROPHOTO_HOME 可指定数据根为历史描述。
- 参考：[存储模块](../../../../../docs/modules/storage.md)、[架构总览](../../../../../docs/architecture.md)、[空数据根首建](../2026-11-22_空数据根首建四个目录与两份配置/log.md)。
- 2026-12-07 用户确认保留 `config/manifest.json` 和 `config/settings.json`，放弃[合并为单一配置的提案](../../../abandoned/refactor/2026-12-04_目标数据根合并为单一config/log.md)。

## 验收场景
### S1：形成可核对的现状和目标方案（关联 R1–R3）
- 前置条件：可读取当前代码、相关文档及 Feature 记录。
- 操作与输入：梳理各类目录和文件的创建者、使用者、生命周期、用途及异常处理，提出目标结构和影响。
- 预期结果：每类内容的用途、时机与责任清楚；说明重复或未使用内容的证据与不确定性；明确区分方案、事实和待决定事项。
- 当前验证：已有方案、用户确认和实现记录；各场景现行证据仍需对照验收清单核验，详见 report-03-reacceptance.md。

### S2：实施并验证已确认方案（关联 R1、R4）
- 前置条件：用户确认方案及实施范围，准备隔离测试数据根。
- 操作与输入：实施后验证首次创建、重复打开、相关文件使用和失败场景。
- 预期结果：目录行为符合已确认方案，自动化测试及适用的真实环境验证均记录实际结果和未覆盖项。
- 当前验证：常规目录、缓存、Bundle 及 HTTP 回归通过，真实 8188 开库、重复开库和异常停止回收通过。浏览器刷新后真实执行及外部程序未知大小写入的严格配额仍待覆盖，逐项见 [report-02.md](report-02.md)。

## 第一批交付与验证（2026-12-07）

- 实际模型：父会话 `opencode-go/deepseek-v4.1-flash`（reasoning `low`）；3 个 `worker` Subagent 显式使用同一模型（lane B thinking `high`）；1 个只读 `reviewer` 使用默认模型。实际并发 3 路，复核串行。
- 完成：`astrophoto/storage/layout.py` 声明式目录与组合校验；`data_home()` 固定 `Path.home()/".astrophoto"` 并移除 `ASTROPHOTO_HOME`；节点缓存 `runtime/cache/<wf-…>/<node-…>/`（调用方令牌在 `explicit/<uuid>/`，缺失工作流元数据报 `INVALID_REQUEST`）；MCP 开库前 1024 条 / 1 MiB 有界缓冲与按序交接；同步文档。
- 复核：独立 reviewer 未发现阻塞项，提出 3 项应修复（MCP 关停活锁、调用方令牌可寻址派生命名空间、architecture 文档与搬迁现状矛盾）与若干提示；S1–S3、N1–N4 已在本轮修复并补测试，N5–N8 保留在剩余工作。
- 既有失败（非本 Feature）：`test_storage.py::test_copy_name_race_finishes_without_leaving_staged_bytes`（基线同样失败）、`test_frontend_translation_keys.py`（缺少 `fits.emptyFolder`，`frontend/` 未改动）。
- 未验证：真实 8188 宿主、浏览器刷新/多画布/子图端到端、真实只读卷/长路径/junction、真实 Siril 用例、用户界面预览。

## 影响文件
- 2026-12-07｜修改｜astrophoto/app.py｜分阶段装配 Bundle 与业务恢复。
- 2026-12-07｜修改｜astrophoto/host/bundles.py｜声明 Bundle 的初始化、恢复及关闭回调。
- 2026-12-07｜修改｜astrophoto/storage/cache.py｜缓存统计与配额检查纳入节点文件及处理预留。
- 2026-12-07｜修改｜astrophoto/storage/data_root.py｜固定开库路径，移除整库搬迁 CLI。
- 2026-12-07｜修改｜astrophoto/storage/initializer.py｜重新开库保护离线工作区。
- 2026-12-07｜修改｜astrophoto/storage/layout.py｜校验重复目录，声明恢复工作区父目录。
- 2026-12-07｜修改｜astrophoto/storage/locations.py｜默认工作区直接使用 storage/。
- 2026-12-07｜修改｜astrophoto/storage/lifecycle.py｜协调开库及离线恢复限制为固定数据根。
- 2026-12-07｜修改｜astrophoto/storage/migration.py｜新版工作区目录及已有受管文件迁移检查。
- 2026-12-07｜修改｜astrophoto/storage/node_results.py｜共享缓存预算与长身份编码隔离。
- 2026-12-07｜修改｜astrophoto/storage/reset.py｜为身份不明确的工作区使用独立恢复位置。
- 2026-12-07｜修改｜astrophoto/storage/routes.py｜移除整库搬迁和缓存位置路由。
- 2026-12-07｜修改｜astrophoto/storage/runtime.py｜连接节点缓存及共享预算。
- 2026-12-07｜修改｜astrophoto/storage/schemas.py｜删除自定义缓存目录请求模型。
- 2026-12-07｜修改｜extension/siril/_dependencies.py｜统一处理 Bundle 生命周期声明的导入。
- 2026-12-07｜修改｜extension/siril/bundle.py｜声明初始化、恢复和关闭阶段。
- 2026-12-07｜修改｜extension/siril/processing.py｜新版目录无需预建旧产物目录。
- 2026-12-07｜修改｜extension/siril/session.py｜新版目录无需预建旧产物目录。
- 2026-12-07｜修改｜frontend/src/api/status.ts｜移除搬迁调用。
- 2026-12-07｜修改｜frontend/src/features/sidebar/SettingsPage.tsx｜移除搬迁回调。
- 2026-12-07｜删除｜frontend/src/features/storage/DataRootSection.vue｜移除整库搬迁表单。
- 2026-12-07｜修改｜frontend/src/features/storage/StoragePage.vue｜显示固定路径与可调整的缓存限额。
- 2026-12-07｜修改｜frontend/src/i18n/locales/en/sidebar.json｜限额单位及英文素材空态。
- 2026-12-07｜修改｜frontend/src/i18n/locales/zh/sidebar.json｜限额单位及中文素材空态。
- 2026-12-07｜删除｜frontend/tests/components/DataRootRelocation.test.ts｜移除旧表单测试。
- 2026-12-07｜修改｜frontend/tests/components/StorageSettings.test.ts｜验证固定路径、位置注册及容量设置。
- 2026-12-07｜修改｜js/main.js｜更新 Vite 构建产物。
- 2026-12-07｜修改｜docs/api/http/contracts.md｜同步 HTTP 入口变更。
- 2026-12-07｜修改｜docs/api/inventory.json｜同步注册路由与 Schema 快照。
- 2026-12-07｜修改｜docs/architecture.md｜同步固定数据根与存储职责。
- 2026-12-07｜修改｜docs/development.md｜核对新版开库目录。
- 2026-12-07｜修改｜docs/modules/storage.md｜工作区、恢复与缓存行为。
- 2026-12-07｜修改｜docs/modules/frontend.md｜存储设置行为。
- 2026-12-07｜修改｜tests/backend/test_bundle_contract.py｜验证装配、恢复与关闭顺序。
- 2026-12-07｜修改｜tests/backend/test_data_root_layout.py｜声明冲突与默认新目录验收。
- 2026-12-07｜修改｜tests/backend/test_node_cache_identity.py｜验证长 ID 和字面量不能共享缓存。
- 2026-12-07｜修改｜tests/backend/test_node_results.py｜覆盖暂存超限、旧结果及空间释放。
- 2026-12-07｜修改｜tests/backend/test_siril.py｜独立准备旧正式结果恢复证据。
- 2026-12-07｜修改｜tests/backend/test_storage.py｜新版默认路径与独立物理写入并发测试。
- 2026-12-07｜修改｜tests/backend/test_storage_init.py｜新版目录与 Bundle 失败和锁。
- 2026-12-07｜修改｜tests/backend/test_storage_lifecycle_recovery.py｜新版默认工作区路径。
- 2026-12-07｜修改｜tests/backend/test_storage_notices_recovery.py｜旧搬迁记录不得引导宿主在外部写入。
- 2026-12-07｜修改｜tests/backend/test_storage_reset.py｜验证独立恢复工作区。
- 2026-12-07｜修改｜tests/integration/test_siril_api.py｜新版位置下的节点结果链路。
- 2026-12-07｜修改｜tests/integration/test_storage_api.py｜验证新版目录及存储接口。
- 2026-12-07｜修改｜tests/integration/test_storage_data_root_relocation.py｜验证整库和自定义缓存路径入口关闭。
- 2026-12-07｜修改｜tests/integration/test_storage_init.py｜首次开库和缺失工作区场景。
- 2026-12-07｜修改｜tests/integration/test_storage_reset.py｜通过 HTTP 验证独立恢复目录。
- 2026-12-07｜新增｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/report-02.md｜记录本轮实施、测试和真实宿主重建证据。
- 2026-12-07｜修改｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/log.md｜更新当前状态和验收记录。
- 2026-12-07｜新增｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/guide_prompt.md｜记录 Pi Agent 开发、并行分工、验证及交付要求。
- 2026-12-07｜新增｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/declarative-design.md｜细化组件声明、生命周期和异常恢复。
- 2026-12-07｜修改｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/implementation-plan.md｜增加声明式设计入口。
- 2026-12-07｜新增｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/acceptance-matrix.md｜细化数据目录验收场景。
- 2026-12-07｜修改｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/test-plan.md｜增加逐项验收清单入口。
- 2026-12-07｜修改｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/test-plan.md｜补充执行节奏、关键步骤故障矩阵和测试代码构建规则。
- 2026-12-07｜修改｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/test-plan.md｜记录按业务行为组织测试。
- 2026-12-07｜修改｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/test-plan.md｜补充逐关键步骤中断覆盖标准。
- 2026-12-07｜新增｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/test-plan.md｜规划测试场景和测试代码组织。
- 2026-12-07｜修改｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/implementation-plan.md｜记录初始化与恢复分阶段集中排列。
- 2026-12-07｜修改｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/implementation-plan.md｜记录组件声明及业务代码组织方式。
- 2026-12-07｜修改｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/implementation-plan.md｜记录数据根集中排列组件初始化顺序。
- 2026-12-07｜修改｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/implementation-plan.md｜确认组件声明目录与生命周期入口。
- 2026-12-07｜修改｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/implementation-plan.md｜补充四项必做工作及专项验收。
- 2026-12-07｜新增｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/implementation-plan.md｜记录目标方案、工作顺序及验收场景。
- 2026-12-07｜新增｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/log.md｜记录目标、背景及待确认事项。

- 2026-12-07｜新增｜astrophoto/storage/layout.py｜声明固定目录、所有者、创建时机与组合冲突校验。。
- 2026-12-07｜修改｜astrophoto/storage/initializer.py｜按声明准备目录；顶层白名单由声明派生。。
- 2026-12-07｜新增｜tests/backend/test_data_root_layout.py｜声明无 I/O、冲突拒绝、分阶段准备与开库布局用例。。
- 2026-12-07｜修改｜astrophoto/core/paths.py｜数据根固定为当前用户目录，删除环境变量覆盖。。
- 2026-12-07｜修改｜astrophoto/core/config.py｜移除 data_home 的 environ 参数。。
- 2026-12-07｜修改｜astrophoto/host/bootstrap.py｜移除 ASTROPHOTO_HOME 来源、回退与 config_error 分支。。
- 2026-12-07｜修改｜scripts/start_astrophoto_dev_host.ps1｜开发宿主以 USERPROFILE 隔离（该文件另有本 Feature 之外的既有改动）。。
- 2026-12-07｜修改｜tests/conftest.py｜extension fixture 暴露隔离用户目录。。
- 2026-12-07｜修改｜tests/backend/test_core.py｜改写为固定数据根与隔离用户目录测试。。
- 2026-12-07｜修改｜tests/integration/test_status_api.py｜改用隔离用户目录下的 .astrophoto。。
- 2026-12-07｜修改｜tests/integration/test_siril_api.py｜删除 ASTROPHOTO_HOME 设置。。
- 2026-12-07｜修改｜tests/integration/test_storage_api.py｜未知根内容用例改用隔离根。。
- 2026-12-07｜修改｜astrophoto/storage/node_results.py｜两级缓存身份、安全编码、explicit 命名空间、恢复与校验。。
- 2026-12-07｜修改｜astrophoto/workflow/execution/inputs.py｜result_scope 改用 node_scope，恢复调用方令牌 UUID 校验，删除 operation 参数。。
- 2026-12-07｜修改｜extension/siril/node.py｜result_scope 委托共享身份推导。。
- 2026-12-07｜修改｜nodes/scientific.py｜result_scope 改为三参调用。。
- 2026-12-07｜新增｜tests/backend/test_node_cache_identity.py｜身份编码、隔离、非法令牌与恢复用例。。
- 2026-12-07｜修改｜tests/backend/test_node_results.py｜补充两级目录与空目录回收断言。。
- 2026-12-07｜修改｜tests/backend/test_siril.py｜缓存路径断言更新为 explicit 命名空间。。
- 2026-12-07｜修改｜tests/nodes/test_background.py｜节点执行补充 workflow 元数据。。
- 2026-12-07｜修改｜tests/nodes/test_registration.py｜节点执行补充 workflow 元数据。。
- 2026-12-07｜修改｜tests/nodes/test_rgb_composition.py｜节点执行补充 workflow 元数据。。
- 2026-12-07｜修改｜tests/nodes/test_sources.py｜缓存路径断言更新为两级身份。。
- 2026-12-07｜修改｜mcp/src/astrophoto_mcp/runtime/runlog.py｜开库前有界缓冲、按序交接、失败重试、关停退出；删除 ASTROPHOTO_HOME 兜底。。
- 2026-12-07｜新增｜mcp/tests/runtime/logging/test_log_handover.py｜缓冲、溢出、重试、重开、真实子进程终止与交接、关停失败用例。。
- 2026-12-07｜修改｜docs/architecture.md｜数据根固定；注明搬迁入口仍待移除。。
- 2026-12-07｜修改｜docs/development.md｜开发与预览隔离改为 HOME/USERPROFILE。。
- 2026-12-07｜修改｜docs/modules/storage.md｜固定根、声明式目录、两级节点缓存。。
- 2026-12-07｜修改｜docs/modules/workflow.md｜节点缓存两级身份与 explicit 令牌说明。。
- 2026-12-07｜修改｜docs/modules/mcp.md｜开库前缓冲与交接契约。。
- 2026-12-07｜修改｜docs/modules/diagnostics.md｜MCP 缓冲说明与 dropped 字段。。
- 2026-12-07｜修改｜README.md｜启动示例改用隔离用户目录。。
- 2026-12-07｜修改｜benchmark/README.md｜隔离方式改用隔离用户目录。。
- 2026-12-07｜新增｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/report-01.md｜本批交付报告与逐项验收映射。。
- 2026-12-07｜新增｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/report-review-01.md｜独立只读复核与处置记录。。
- 2026-12-07｜新增｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/report-lane-b-cache-identity.md｜lane B 交付报告。。
- 2026-12-07｜新增｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/report-lane-c-mcp-logs.md｜lane C 交付报告。。
- 2026-12-07｜新增｜.agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式/report-lane-d-fixed-root.md｜lane D 交付报告。。
- 2026-12-07｜修改｜extension/siril/nodes/arithmetic.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/asinh.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/auto_ghs.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/background.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/background_statistics.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/bad_pixels.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/banding.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/binning.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/calibration.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/ccm.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/center_of_gravity.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/clahe.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/color_split.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/cropping.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/denoise.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/edge_preserving.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/entropy.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/extract_green.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/extract_ha.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/extract_haoiii.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/flat.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/flip.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/fourier.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/gaussian_blur.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/ght.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/green_reduction.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/icc.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/image_export.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/invert.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/light_curve.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/linear_matching.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/linear_stretch.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/median_filter.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/merge_cfa.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/midtones.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/modasinh.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/pcc.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/pixel_limits.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/pixel_thresholds.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/platesolving.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/psf_generation.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/purple_reduction.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/region_fill.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/registration.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/replace_nonpositive.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/resampling.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/rgb_composition.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/rgradient.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/richardson_lucy.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/rotate.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/saturation.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/spcc.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/split_bregman.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/split_cfa.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/stacking.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/star_psf_measurement.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/star_separation.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/synthstar.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/unclip_stars.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/unsharp.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/wavelet_adjust.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/wavelet_extract.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/wcs_edit.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/wiener.py｜删除 result_scope 已无意义的 operation 参数。
- 2026-12-07｜修改｜extension/siril/nodes/xtrans.py｜删除 result_scope 已无意义的 operation 参数。

## 关键变化
- 2026-12-07：用户要求移除缓存磁盘空间条与容量文字，同时移除仅用于该展示的磁盘容量字段；缓存限额及自动保存保留。
- 2026-12-07：缓存磁盘空间展示已实现：`GET /storage` 返回缓存所在磁盘总量与剩余量，读取失败返回 null；真实 8188 只读接口已返回容量。缓存相关组件与接口定向测试各 2 passed，前端全量曾 406 passed，真实宿主界面尚待用户预览。扩大回归期间共享工作区迁移功能及测试/清单出现不一致，43 failed / 86 passed / 3 skipped / 1 error；后续配置测试有 2 条旧迁移界面断言失败，相关测试文件 Ruff 有 5 条并行变更引入的未使用导入，需由迁移工作继续处理。
- 2026-12-07：用户确认在缓存设置中展示缓存所在磁盘的空间条和总量/剩余量；容量读取失败时显示不可用，区别缓存自身额度。真实宿主用户预览待确认。
- 2026-12-07：用户要求设置修改后直接保存；缓存限额去掉保存按钮，改为有效输入按 Enter 或失焦保存，非法值和接口失败显示错误；组件测试 32 passed，真实宿主预览待确认。
- 2026-12-07：按用户要求准备 Pi Agent 与 3–10 个 Subagent 的数据目录开发交接；实现与验收未开始。
- 2026-12-07：用户指出声明式开发细节不足；核查现有开库与恢复链路后新增设计提案，未实施。
- 2026-12-07：按用户要求结合独立代码审查补全验收清单；场景为规划，未执行。
- 2026-12-07：用户确认每批相关修改完成时运行完整异常场景；补充按业务行为组织的故障矩阵与测试构建规则。
- 2026-12-07：用户确认测试代码按业务行为组织，跨模块场景按对应行为归入集成测试。
- 2026-12-07：用户确认关键写入流程逐关键步骤覆盖中断及恢复；相关场景尚未执行。
- 2026-12-07：用户明确测试规划只覆盖数据目录 Feature，重点是供编码 Agent 覆盖边界和黑天鹅事件，界面显示不在本次目标内。
- 2026-12-07：用户确认声明式数据目录方案；实施未开始。
- 2026-12-07：按已确认组件、顺序及恢复边界补充声明式组合示意和阶段验证要求。
- 2026-12-07：用户确认初始化与恢复分阶段集中排列，恢复入口在数据根流程中明确显示。
- 2026-12-07：用户确认组件声明靠近组件入口，复杂业务实现按职责组织。
- 2026-12-07：用户确认初始化顺序由数据根组合入口集中显式排列。
- 2026-12-07：用户确认组件同时声明目录与生命周期入口；具体接口和初始化顺序继续设计。
- 2026-12-07：按用户要求将未保存工作流身份、缓存空间统计、恢复记录适配、开发测试隔离列为必做工作，补充专项验收，均未执行。
- 2026-12-07：根据用户确认的目录、缓存、存储和日志规则整理实施方案草案，尚未实施。
- 2026-12-07：只读调查开发数据根和主要创建路径，记录结构、用途、缓存调用及待核查项。
- 2026-12-07：用户要求创建 Feature，重新思考 .astrophoto 数据目录搭建方式；具体设计尚未确认。

## 收尾验收与重建（2026-12-07）
- 新开库从空的隔离用户根生成数据库和布局，第二次调用复用同一实例。旧 .artifact 已全量清除，未触碰正式用户根及外部素材。
- 真实宿主验证了相同节点 ID 跨工作流隔离、复合 ID 安全映射、拒绝缺失身份及异常停止后下次开库回收。验证证据和范围见 [report-02.md](report-02.md)。

## 关键变化（第一批实施）
- 2026-12-07：完成声明式固定目录、数据根固定、节点缓存两级身份与 MCP 开库前缓冲；交付报告 report-01.md。
- 2026-12-07：独立复核发现并修复 MCP 关停活锁、调用方令牌可寻址派生命名空间、文档与搬迁现状矛盾；其余提示项记为剩余工作。
- 2026-12-07：存储布局迁移、移除搬迁入口、节点缓存容量预算、声明式生命周期入口、真实宿主与用户预览仍未完成。

## 调查记录（2026-12-07）
- 实际开发根为项目下 .artifact/.astrophoto，顶层含 config、database、runtime、storage；本次只读盘点，未验证当前宿主是否使用该数据根。
- config 包含 manifest.json、settings.json、roots.json、notices.json 和锁文件；database/assets.db 保存业务数据库。config/root-link.json 属于代码支持的搬迁路径，本次盘点未看到。
- storage/Local 是默认工作区：objects 存受管素材，本次可见 9 个子帧；outputs 存正式输出；.staging 存导入和处理暂存；工作区标记用于身份核对。
- runtime/cache 含身份标记和 nodes 子目录；nodes 当前为空。缓存代码被 Siril 预览、处理回执和节点预览调用；若使用宿主临时缓存，部分缓存会写往宿主临时目录，不能仅凭本目录为空认定无使用。
- runtime/locks 为操作协调锁；runtime/logs 含 host、mcp、siril 日志；workspace-*.json 是工作区身份记录。两个 siril-* 目录分别由内存预览及常驻预览创建，内容含配置、日志或 worker 文件；正常退出路径会清理，现存原因和是否仍被使用未核实。
- 路径与流程：astrophoto/core/paths.py 解析默认路径或 ASTROPHOTO_HOME；前端触发开库，storage/lifecycle.py 与 data_root.py 协调，storage/runtime.py 和 initializer.py 创建或打开配置、数据库、工作区及缓存。MCP 日志也可能在开库前创建部分目录。
- 关键代码：astrophoto/storage/initializer.py、runtime.py、locations.py、cache.py、node_results.py；extension/siril/resident_preview.py、memory_preview.py、previews.py、cli.py。
- 限制：静态阅读和一次目录快照，未追踪全部调用或运行测试；不能据此判断遗留目录能否删除、用户数据是否可清理，亦未确认生产环境数据根配置。

## 数据目录讨论：已确认方向（2026-12-07）
- 基础目标结构包含 config/、database/、storage/、runtime/logs/ 和 runtime/cache/<工作流身份>/<节点身份>/；具体实现和完整文件布局仍需设计。
- 首次打开 AstroPhoto 侧栏时统一准备基础目录和默认 storage/；动态的工作流、节点子目录随实际身份产生。已有库按现行安全与恢复职责处理，细节待设计。
- 侧栏尚未打开时，直接运行需要数据目录的 AstroPhoto 节点应提示先打开侧栏，节点不自行初始化数据目录。
- 打开侧栏前 MCP 日志暂存在内存；数据目录准备好后写入，进程异常退出前的内存日志可能丢失。
- 素材可保存在数据目录以外的已登记位置。没有独立 results/ 或 outputs/：节点结果经输出口由节点走常规导入通道写入 storage/，按常规素材管理。
- 节点缓存保留最新结果；再次运行失败时暂时保留上一次成功结果并显示本次失败。刷新页面不清理；ComfyUI 后端正常停止时清理，异常退出遗留缓存下次启动时在确认不属于其他运行实例后清理。
- 未保存工作流是主要使用场景，不要求保存后运行；没有持久工作流 ID 时自动提供适用的身份，具体跨画布与执行身份映射待核查。
- 数据目录采用组件分别声明、统一组合的方向；声明、组件边界及复杂初始化和恢复的实现方案待设计。Siril 独立 runtime 只是想法，具体设计与清理留待专门 Feature。
- Siril 程序使用外部安装；曾讨论首次通过软件管理启用时创建其目录。Siril 具体设计不在当前 Feature 范围内。

## 数据根与缓存补充决定（2026-12-07）
- 数据根必须位于用户目录，不允许搬迁；此前“用户可另行指定数据根”及“搬迁时如何处理缓存”的讨论不再作为目标。开发和测试如何隔离待核对，不能据此假定产品数据根可配置。
- 可登记数据根以外的素材存储位置；禁止搬迁的是数据根，外部素材位置并未取消。
- 基础目录和默认 storage/ 在首次打开 AstroPhoto 侧栏时一起准备；不要求工作流保存，动态节点缓存子目录随节点使用创建。
- 节点缓存固定在数据根内；当前默认上限为 200 GiB，可在设置中调整。此前 20 GiB 为历史决定；空间不足时停止发布并提示，不自动清除已有节点结果。
- 默认 storage/ 内使用 objects/ 和 .staging/；不设 Local/、outputs/ 或独立 results/。外部存储的具体身份与恢复实现待设计。

## 单实例、缓存和日志补充决定（2026-12-07）
- 同一时间只允许一个 ComfyUI 实例打开用户数据根；其他实例提示占用，不操作其数据和缓存。
- 日志同时受保存期限和空间限制，沿用现有默认：7 天、总量 100 MiB、单文件 5 MiB；删除旧日志时保护仍在使用的文件。
- 首次打开侧栏前，MCP 日志先保存在内存，数据根就绪后写入；异常退出可能丢失尚未落盘日志。
- 节点输出经常规导入通道导入素材；storage/ 默认布局采用 objects/ 和 .staging/，无独立 results/ 和 outputs/。
- 数据根固定在用户目录，用户可登记数据根以外的素材位置。已取消数据根搬迁，之前关于搬迁节点缓存的讨论不适用。



## ComfyUI 身份核查（2026-12-07）
- 范围：本地 ComfyUI 0.46.0 后端及其 requirements 指定的 comfyui-frontend-package 1.59.6，结合对应版本前端源码和本地打包代码静态核对；未执行真实浏览器刷新、多画布或 API 注入实验。
- 临时工作流：前端 workflowStore 的 createNewWorkflow 调用 ensureWorkflowId，已有有效 ID 则保留，否则复用有效候选或生成新 ID；图根初始化采用 UUIDv4，序列化时包含 id。未保存不意味着缺少工作流 ID。
- 前端 graphToPrompt 序列化工作流；queuePrompt 将其作为 extra_data.extra_pnginfo.workflow 发送到 /prompt。直接 API 调用不保证提供该字段。
- 宿主 execution.py 向声明 V3 隐藏输入的节点注入 unique_id 和 extra_pnginfo；节点执行 ID 不保证是 UUID，子图执行身份可能是复合字符串。安全映射后可组成缓存路径。
- 当前 AstroPhoto result_scope 已使用 extra_pnginfo.workflow.id 和节点 unique_id 派生 UUID5；workflow 缺失时值为 None，若节点 ID 和操作相同可能碰撞。当前仍为 runtime/cache/nodes/<scope> 而非目标两层结构。
- 初步建议复用宿主工作流 ID 和节点执行 ID；对缺失/非法身份明确处理，真实宿主验证未保存、刷新、多画布、复制、子图与 API 调用，不假设刷新一定保留原 ID。
- 代码依据：../../execution.py 的 get_input_data；astrophoto/workflow/execution/inputs.py 的 result_scope；extension/siril/node.py 的 result_scope；前端 v1.59.6 workflowStore.ts、executionUtil.ts、api.ts 和 LGraph.ts。

## 工作流身份验证（2026-12-07）
- 用户确认工作流与节点使用 ID 即可，不强制节点 ID 为 UUID。
- 真实宿主只读访问 /system_stats：ComfyUI 0.46.0，8188 有监听；/history?max_items=10 未返回可用执行记录，未提交新任务、未修改当前画布。
- 自动化：项目独立环境运行 tests/nodes/test_sources.py，2 passed；该测试使用替身注入 workflow 和 node 标识，不能证明真实画布传递。
- 直接执行现有 result_scope：相同节点、不同工作流 ID 的 scope 不同；相同输入得到相同 scope；缺失 workflow 元数据且操作和节点 ID 相同时 scope 相同，确认潜在碰撞。
- 真实浏览器未保存画布的 ID 生成、队列数据、刷新后身份、多画布和子图未进行端到端验证；浏览器控制接口未发现可用标签，不能将静态源码或替身测试标记为通过。

## 真实宿主工作流身份实测（2026-12-07）
- 环境：本地 ComfyUI 0.46.0 / 前端包 1.59.6，隔离无头浏览器新会话，连接既有 8188 宿主；未操作用户原有画布，未提交执行队列。
- 未保存默认画布：初始图和 graphToPrompt 的工作流 ID 相同；页面刷新后图 ID、graphToPrompt 工作流 ID 和节点 ID 集合保持不变。该结果覆盖本次隔离浏览器默认草稿设置，不保证其他持久化配置。
- 同浏览器新增空白画布：第一画布包含节点 9，第二画布也加入节点 9；两画布工作流 ID 不同，两个身份组合可隔离。本次仅观察前端序列化，未向宿主队列提交或运行节点。
- 同一画布将节点 67 转成子图并复制子图：两个子图内部均为节点 67，graphToPrompt 输出的节点执行 ID 分别是 72:67 和 74:67，包含子图实例层级。另一个子图示例为 73:71；这些复合 ID 不能直接用作 Windows 文件名中的目录。
- 结论：常规画布执行可优先复用工作流 ID + 完整节点执行 ID 两层隔离；路径需对节点执行 ID 作无碰撞安全编码/映射。未覆盖实际 POST /prompt 的节点 hidden 注入、API 缺失工作流元数据、不同草稿设置、关闭重开、嵌套子图、并发及缓存真实写入；上述仍须验证。
- 测试脚本写于 .artifact 并在验证后删除；未持久化用户文件或改变项目实现。浏览器独立上下文可产生普通的临时浏览器状态及宿主读取请求。














## 本轮补验（2026-12-07）
- 详见 [report-03-reacceptance.md](report-03-reacceptance.md)，关联清单静态核查、缓存默认值、存储组件和恢复测试报告。真实画布刷新后执行及逐关键边界覆盖尚未完成；保持活动。
- 用户确认外部程序未知输出允许写入期间短暂超限，发布前报告错误并保留上一成功结果。


- 2026-12-07｜修改｜tests/integration/test_storage_reset.py｜将已移除迁移任务的旧重建阻断用例改为当前在途导入。


- 2026-12-07：用户确认存储位置菜单、路径提示及容量滑块预览符合预期。隔离真实宿主刷新前后工作流 ID 和节点 ID 稳定且执行成功，但队列注入的随机 owner 变化使节点结果落入不同 explicit 目录；C02 未通过，修复及回归待完成，见 report-03-reacceptance.md。


- 2026-12-07：修复通用汇集/提取节点注入随机 owner 的问题，真实隔离宿主刷新前后均执行成功且落入同一 workflow/node 缓存目录；Siril 预览与队列共享 owner，仍待完整处理，见 report-03-reacceptance.md。
- 2026-12-07｜修改｜frontend/src/features/nodes/sources/fitsSource.tsx｜通用文件节点由后端工作流与节点身份派生缓存目录。
- 2026-12-07｜修改｜frontend/tests/components/SourceLabels.test.ts｜验证通用文件节点不注入随机缓存作用域。


## 归档与后续承接（2026-12-07）
- 用户决定将主体归档，Siril 缓存身份、关键持久边界与真实外部程序错误通道等未完成项转至 [Siril节点缓存身份与数据目录补验](../../../paused/research/2026-12-07_Siril节点缓存身份与数据目录补验/log.md)。主体完成归档不代表这些场景已通过；原补验报告保留当时结论。
- 原活动路径 .agents/features/2026-12-07_重新设计AstroPhoto数据目录搭建方式 为历史路径；归档后实际位置为 .agents/features/archive/completed/feature/2026-12-07_重新设计AstroPhoto数据目录搭建方式。
