# Workflow 与声明式节点架构重构 · 文件变更明细

## 2026-12-14 · 第一轮自动化回归

在 phase1-test/plan.md 补八步执行顺序，新增同目录 migration.md、test-matrix.md、report.md，更新 log.md。修订双语输出提示及非目录诊断。pytest、Chromium 和 CPU 执行器的文件、失败原因、用例及复测证据见[本轮报告](../phase1-test/report.md)及其关联表。

## 2026-12-14 · Phase1 Test 与两次阶段验收

以下路径相对本 Feature。新增 `phase1-test/plan.md`，登记 1.1–2.3 的定向复测、失败清单、长期用例、全量回归、独立审查、实机验收和提交条件。更新 `log.md`、`plan.md`、`phase1/plan.md`、`phase2/plan.md`、`phase2/step-2.3.md`、`phase2/step-2.4.md`、`closure/test-matrix.md` 与本记录 `evidence/document-changes.md`。首次闭环前移至 2.4 之前，原 2.5 后的闭环复用首轮用例并补验 2.4–2.5。未修改业务代码或测试。

## 2026-12-14 · 产品审查需求与交接

以下路径相对本 Feature。扩充 `phase2/step-2.4.md`，新增 `phase2/step-2.5.md`。修改 `log.md`、`plan.md`、`phase2/plan.md`、`phase3/plan.md`、`closure/test-matrix.md`、`04-frontend/02-node-components.md` 和本记录 `evidence/document-changes.md`。登记十项产品需求、对比输入和大图布局，首次测试闭环排在 2.5 后，软件可用性隔离交给 3.6a。未改业务代码或测试。

## 2026-12-14 · Step 2.3 实施

- `src/astrophoto/nodes/` 新增 `extract_file.py`、`collect_folder.py`，重构 `{_dependencies,aggregate,bundle,collect_result,extract_files,file_source,folder_source,registry}.py`。七个固定接口统一登记。
- 修改 `src/astrophoto/workflow/{__init__,comfy,definition,registry}.py`、同目录 `execution/{context,executor,inputs}.py`、`preview/{compute,routes,service}.py`。动态输入、选集、只读成员、发布、回执和进度。修改 `src/astrophoto/{assets/imports/service,host/node_import,storage/aggregation,storage/operations}.py` 共享文件命名并持有导入读者。
- 修改 `src/frontend/src/node_components/{bindings.ts,fileWidgets.tsx,importSettings.tsx,index.ts,preview/graph.ts,renderer.tsx,selectionWidget.tsx}`、`src/frontend/src/i18n/locales/{en,zh}/sidebar.json`、`js/main.js`、`locales/zh/nodeDefs.json`。更新文件控件、任务与 Inspector。
- 同步 `docs/api/{http/contracts.md,inventory.json}`、`docs/modules/{nodes,workflow}.md`、本 Feature 的 `log.md`、`phase2/{plan,step-2.3}.md` 及本记录。临时新增后删除 `.artifact/demo23.py` 与 `.artifact/graph23.mjs`。

## 2026-12-14 · Step 2.3 七个 Core 节点设计

更新本 Feature 的 `phase2/step-2.3.md`，写入七份节点声明与前端线框、只读成员解析、正式目录发布、任务回执、六个开发环节和验收样本。同步 `phase2/plan.md`、`log.md` 和本记录 `evidence/document-changes.md`。本步 Q1–Q3 均确认 B，尚未实施。

## 2026-12-14 · Step 2.2 输出显示范围与旧接口

修改 `src/astrophoto/workflow/definition.py`、`src/astrophoto/workflow/preview/{cache,compute,display,service,routes}.py`、`src/astrophoto_software/test/nodes/threshold.py`、`docs/modules/workflow.md`、`docs/api/http/contracts.md` 及本 Feature 的 `phase2/{step-2.2,review-2.2}.md`、`log.md` 和本记录。临时新增并移除 `.artifact/ranges22.py`。

## 2026-12-14 · Step 2.2 九项修复

更新 `src/astrophoto/workflow/execution/batch.py`、`src/astrophoto/workflow/preview/{service,compute,routes}.py`、`src/frontend/src/node_components/{selectors.tsx,preview/DeclaredPreview.tsx}`、`src/frontend/src/i18n/locales/{en,zh}/sidebar.json`、`js/main.js`、`docs/api/{http/contracts.md,inventory.json}`、本 Feature 的 `phase2/{step-2.2,review-2.2}.md`、`log.md` 和本记录。临时新增并删除 `.artifact/fix22.py`、`src/frontend/tests/components/Review22Recovery.test.ts`。

2026-12-14 更新本 Feature 的 `phase2/step-2.2.md`、`phase2/review-2.2.md`、`log.md` 及本记录，区分查看区域与业务裁剪、缩放。未修改代码。

## 2026-12-14 · Step 2.2 验收与代码审查

新增 `phase2/review-2.2.md`，更新本 Feature 的 `log.md`、`phase2/plan.md`、`phase2/step-2.2.md` 与本记录。临时创建并移除 `.artifact/review22_check.py`、`.artifact/review22_check2.py`。业务实现不变。

## 2026-12-14 · Step 2.4 开库计划

本 Feature 新增 `phase2/step-2.4.md`，修改 `plan.md`、`phase2/plan.md`、`phase2/step-2.3.md`、`log.md`、`closure/test-matrix.md` 和本记录，补入后端开库、页面状态与无侧栏验收。未修改业务实现或现行规则。

## 2026-12-14 Phase 1 测试适配、审查及修复

- 新增 `tests/backend/test_workflow_execution.py`、`tests/backend/test_workflow_batch.py`、`tests/nodes/test_declarative_registration.py` 和 `tests/host/declarative_execution.py`。
- 修改 `tests/support/host_doubles.py`、`tests/nodes/test_sources.py`、`tests/backend/test_workflow_results.py`、`tests/integration/test_node_components.py`、`tests/integration/test_status_api.py`、`src/astrophoto_software/siril/tests/integration/test_siril_api.py`、`tests/packaging/test_contents.py` 及 `scripts/release.py`。
- 修改 `src/astrophoto/storage/node_results.py`、`src/astrophoto/workflow/{definition,components,registry,comfy,results}.py`、`src/astrophoto/workflow/execution/{context,executor,batch}.py` 和 `src/astrophoto_software/test/environment.py`，修复审查问题。
- 修正 `docs/development.md` 与 `docs/modules/{workflow,mcp,storage,equipment,assets}.md` 的契约入口。新增本 Feature 的 `closure/phase1-review.md`，更新 `phase1/step-1.3.md`、`closure/test-matrix.md`、`log.md` 和本记录。

## 2026-12-14 旧测试分类审计

本 Feature 新增 `closure/audit-01-test-classification.md`、`closure/audit-01-test-files.md`，更新 `closure/test-matrix.md`、`log.md` 与本记录。静态分类、替代断言和验证缺口供 Closure 使用。

## 2026-12-14 Step 1.3 声明式节点执行系统

- 新增 `src/astrophoto/workflow/execution/context.py`、`src/astrophoto/workflow/execution/executor.py`、`src/astrophoto/workflow/execution/batch.py`。绑定、执行、结果核验与批量交付。
- 修改 `src/astrophoto/workflow/comfy.py`、`src/astrophoto/workflow/definition.py`、`src/astrophoto/workflow/registry.py`、`src/astrophoto/workflow/node_definition.py`、`src/astrophoto/workflow/results.py` 与 `src/astrophoto/storage/node_results.py`。V3 调度、诊断、正式输出和 prompt 读取保护。
- 修改 `src/astrophoto/nodes/file_source.py`、`src/astrophoto/nodes/registry.py`、`src/astrophoto/nodes/bundle.py`、`src/astrophoto/host/extension.py`、`src/astrophoto/host/bootstrap.py` 和 `src/astrophoto/workflow/preview/routes.py`。FileSource 采用新登记，保留文件预览。
- 在 `src/astrophoto_software/test/` 新增 `environment.py`、`nodes/add.py`、`nodes/average.py`、`nodes/result.py`，修改 `bundle.py`、`registry.py`、`nodes/multiply.py`。使用临时 `.artifact/step13-local-demo-49a.py` 演示两条链，随后删除。
- 更新 `docs/modules/workflow.md`，本 Feature 的 `log.md`、`plan.md`、`phase1/plan.md`、`phase1/step-1.1.md`、`phase1/step-1.2.md`、`phase1/step-1.3.md`、`phase1/migration-map.md`、`phase1/verification-map.md`、`closure/plan.md`、`closure/test-matrix.md` 和本记录。

## 2026-12-14 Step 1.2 代码交付

- 新增 `src/astrophoto/workflow/definition.py`、`src/astrophoto/workflow/components.py`、`src/astrophoto/workflow/registry.py`、`src/astrophoto/workflow/comfy.py`，修改 `src/astrophoto/workflow/__init__.py`。公开声明、绑定、按类型派生和延迟 V3 装配。
- 新增 `src/astrophoto_software/test/__init__.py`、`src/astrophoto_software/test/bundle.py`、`src/astrophoto_software/test/registry.py`、`src/astrophoto_software/test/nodes/__init__.py`、`src/astrophoto_software/test/nodes/multiply.py`。提供独立乘法扩展。
- 修改 `src/astrophoto/host/extension.py`、`scripts/node_locales.py`、`.comfyignore`。显式注入纯节点扩展，隔离正式登记与发行。
- 更新 `docs/architecture.md`、`docs/modules/workflow.md`，本 Feature 的 `plan.md`、`log.md`、`phase1/plan.md`、`phase1/step-1.2.md` 与本记录。旧节点、Siril、前端、MCP 和测试未修改。

## 2026-12-14 测试扩展独立登记

更新本目录的 `phase1/plan.md`、`phase1/step-1.2.md`、`phase1/step-1.3.md`、`phase1/verification-map.md`、`closure/plan.md`、`log.md` 和本记录。统一 test 扩展目录、乘法节点声明与生产隔离要求。

## 2026-12-14 Step 1.2 声明与注册细则

- 修改本 Feature 的 `phase1/step-1.2.md`、`log.md` 和 `evidence/document-changes.md`，明确静态装配、V3 与组件数据契约，以及缓存和工作流连线的阶段边界。

## 2026-12-14 Python 执行试点

相对本 Feature，更新 `plan.md`、`log.md`、`phase1/plan.md`、`phase1/step-1.1.md`、`phase1/step-1.2.md`、`phase1/step-1.3.md`、`phase1/migration-map.md`、`phase1/verification-map.md`、`phase2/plan.md`、`closure/plan.md` 和本记录。Phase 1 以 Python 验证，Siril 实际迁移从 Phase 2 开始。

## 2026-12-14 Phase 1 三步交付

相对 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/`，将 `phase1/plan.md` 改为总览。原探查、原声明至注册、原环境至试点分别移入新增的 `phase1/step-1.1.md`、`phase1/step-1.2.md`、`phase1/step-1.3.md`。沿用本日调研新增的 `phase1/migration-map.md` 和 `phase1/verification-map.md`，仅同步前者的步骤号。更新 `plan.md`、`log.md`、`phase2/plan.md` 和本记录。

## 2026-12-13 四阶段与独立 Closure

以下路径相对 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/`。旧路径在本节以下按当时状态保留。

- 重编 `plan-01-delivery-steps.md` → `plan.md`，更新 `log.md` 与 `evidence/history/step-00-11.md` 的导航。
- 合并原 `phase0/plan.md`、`phase1/plan.md`、`phase2/plan.md` → `phase1/plan.md`。
- 合并原 `phase3/plan.md`、`phase4/plan.md`、`phase5/plan.md` → `phase2/plan.md`。
- 合并原 `phase6/plan.md`、`phase7/plan.md` → `phase3/plan.md`。
- 重编 `phase8/plan.md` → `phase4/plan.md`，`phase9/plan.md` → `closure/plan.md` 与 `closure/test-matrix.md`。退出原计划入口，更新本文件。

## 2026-12-13 阶段计划独立阅读

- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`，记录各阶段直接保留所需设计内容的要求。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/phase0/plan.md`，补入建立迁移基线所需的调用链、文件归属和旧问题依据。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/phase1/plan.md`，补入节点公共声明与注册所需的完整声明、绑定与注册流程。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/phase2/plan.md`，补入Software 与正式执行所需的软件操作、输入和发布示例。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/phase3/plan.md`，补入Core Preview 与运行时缓存所需的帧请求、版本目录及资源规则。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/phase4/plan.md`，补入声明式前端组件所需的交互线框、选区与状态。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/phase5/plan.md`，补入代表性节点试点所需的真实节点对应的接口与依赖。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/phase6/plan.md`，补入在线 Workflow 编辑与保存所需的原生图、补丁、回执和线框。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/phase7/plan.md`，补入MCP 构图、视觉调参与任务所需的工具参数、图片交付和调参时序。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/phase8/plan.md`，补入Siril 全量迁移与旧入口清理所需的旧消费者和新节点改写示例。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/phase9/plan.md`，补入测试、验收与独立审查所需的逐场景操作、判据和实机证据。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`，登记此次变化。

## 2026-12-13 确认十阶段开发流程

- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`，更新当前状态、待核对事项归属、S2 及阶段顺序。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/plan-01-delivery-steps.md`，改为十阶段总览、局部并行与旧步骤映射。
- 新增 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/phase0/plan.md`，规划建立迁移基线的步骤、贡献、场景与验收。
- 新增 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/phase1/plan.md`，规划节点公共声明与注册的步骤、贡献、场景与验收。
- 新增 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/phase2/plan.md`，规划 Software 与正式执行的步骤、贡献、场景与验收。
- 新增 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/phase3/plan.md`，规划 Core Preview 与运行时缓存的步骤、贡献、场景与验收。
- 新增 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/phase4/plan.md`，规划声明式前端组件的步骤、贡献、场景与验收。
- 新增 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/phase5/plan.md`，规划代表性节点试点的步骤、贡献、场景与验收。
- 新增 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/phase6/plan.md`，规划在线 Workflow 编辑与保存的步骤、贡献、场景与验收。
- 新增 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/phase7/plan.md`，规划 MCP 构图、视觉调参与任务的步骤、贡献、场景与验收。
- 新增 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/phase8/plan.md`，规划 Siril 全量迁移与旧入口清理的步骤、贡献、场景与验收。
- 新增 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/phase9/plan.md`，规划测试、验收与独立审查的步骤、贡献、场景与验收。
- 新增 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/history/step-00-11.md`，保留原规划稿，调整相对链接并标明已取代。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`，记录本次文件变化。

## 2026-12-13 Q10.3 正式结果与实施编排

- 更新 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md` 的决策、S12 和计划入口。新增同目录 `plan-01-delivery-steps.md`，按依赖编排 Step 00–11。同步 `02-flows/02-node-preview.md` 与 `03-engineering/04-preview.md` 的发布流程和路径，更新 `evidence/document-changes.md`。

## 2026-12-13 Q10.2 上下游共享 FITS

- 在 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md` 记录 B 和 S4 双分支验收，更新同目录 `03-engineering/04-preview.md` 的只读路径与回收规则，在 `evidence/document-changes.md` 记录变更。

## 2026-12-13 Q23.4 首期图像路径接口

- 在 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md` 确认 A，更新 S4 和待定清单。同步 `03-engineering/02-node-definition.md` 与 `03-engineering/04-preview.md` 的图像交换和内部缓存边界。核对待定项时将日志、`03-engineering/01-architecture.md` 和 `03-engineering/05-workflow-mcp.md` 中的旧选帧表述与 Q9.2 对齐。更新 `evidence/document-changes.md`。

## 2026-12-13 Q23.3 磁盘临时缓存

- 在 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md` 记录 B 和 S11 验收场景，同步 `03-engineering/04-preview.md` 的磁盘配额、LRU 与清理边界，更新 `evidence/document-changes.md`。

## 2026-12-13 Q23.2 RAM 淘汰顺序

- 在 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md` 记录首期选 A 和 S5 的跨类型 LRU 验收场景，同步 `03-engineering/04-preview.md` 的回收与版本保留规则，更新 `evidence/document-changes.md`。

## 2026-12-13 Q23.1 RAM 缓存预算

- 在 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md` 确认 C、补充 S5 并列出 Q23.2–4。在同目录 `03-engineering/04-preview.md` 说明预算边界、压力回收和待测数值，更新 `evidence/document-changes.md`。

## 2026-12-13 Q20.2 节点内集中翻译

- 在 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md` 确认 C 并更新 S3。同步 `03-engineering/01-architecture.md`、`02-node-definition.md`、`03-node-components.md`、`05-workflow-mcp.md` 的 Metadata、降噪与裁剪声明、Agent 缺译行为，更新 `evidence/document-changes.md`。

## 2026-12-13 Q16.2 批处理共享参数

- 在 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md` 确认 B，更新 S6、S7。同步同目录 `03-engineering/02-node-definition.md`、`03-engineering/03-node-components.md`、`02-flows/02-node-preview.md` 和 `04-frontend/02-node-components.md`，在 `evidence/document-changes.md` 记录变更。

## 2026-12-13 Q16.1 SPCC 背景参考

- 在 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md` 确认 A，更新 S6，保留 Q16.2 待定。同步同目录的 `02-flows/02-node-preview.md`、`03-engineering/03-node-components.md` 和 `04-frontend/02-node-components.md`，在 `evidence/document-changes.md` 记录变更。

## 2026-12-13 Q14.1 软件原生类型适配

- 在 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md` 记录仅选 B，补充 S13。同步同目录 `03-engineering/02-node-definition.md` 和 `02-flows/02-node-preview.md` 的适配职责，更新 `evidence/document-changes.md`。

## 2026-12-13 Q14 端口值与软件类型

- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`，记录暂选 C。修改同目录的 `03-engineering/02-node-definition.md`，区分路径注入与软件原生类型适配建议。
- 同步 `02-flows/02-node-preview.md`、`03-engineering/04-preview.md` 的输入说明，更新 `evidence/document-changes.md`。

[返回需求与决策](../log.md#影响文件)

本文件承接原日志的逐次文件记录。路径以仓库根目录为基准，早期路径用于追溯。当前约定见[缓存决策](../log.md#q22-缓存管理已确认)。

## 2026-12-13 Q13 默认 Preview

- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`，确认 Q13 并更新 S6。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/02-node-definition.md`，区分缺省与显式声明。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/03-node-components.md`，补齐三种调用示例和 Agent 可读范围。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`，记录本轮变更。

## 2026-12-13 Q12.4 批处理失败策略

- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`，确认 Q12.4 并更新 S7。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/07-software-operation.md`，记录 stop、skip 交付条件及延期事项。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/02-node-preview.md`，更新批处理发布分支。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`，登记本轮变更。

## 2026-12-13 Q12.3 混合交付

- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`，更新 Q12.3、Q12.4 与 S13。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/07-software-operation.md`，补充混合交付及失败选项。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/01-architecture.md`，更新节点函数职责。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/02-node-definition.md`，统一降噪、CFA 和叠加文件交付。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/02-node-preview.md`，调整结果交付流程。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/06-live-and-planetary.md`，调整行星处理输出。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`，登记本次决策。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/03-node-components.md`，同步裁剪和选区示例。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/04-preview.md`，同步预览文件收集示例。

## 2026-12-13 Q12.2 环境绑定

- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`，更新 R9、S13 和 Q12.3。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/07-software-operation.md`，确认默认与组级绑定并列出返回方案。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/01-architecture.md`，关联环境装配决策。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/02-node-preview.md`，同步调用流程。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`，登记本轮变更。

## 2026-12-13 Q12.1 环境调用边界

- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`，确认 R10 与 Q12.1。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/07-software-operation.md`，记录软件自主执行与 Q12.2 选项。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/01-architecture.md`，明确脚本执行接口为示例。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/02-node-definition.md`，同步节点侧构建规则。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/02-node-preview.md`，调整调用流程。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/06-live-and-planetary.md`，注明设备接口由软件决定。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`，记录本次决策。

## 2026-12-13 Q12 命令登记边界

- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/07-software-operation.md`，补充节点直接构建操作与旧命令表用途。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`，关联 Q3 补充的迁移核对项。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`，记录本次设计讨论。

## 2026-12-13 Q12 软件操作接口

- 新增 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/07-software-operation.md`，记录操作表达方案和绑定、结果建议。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`，确认 Q9.5 流程并索引 Q12。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/01-architecture.md`，关联操作接口草案。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`，记录本轮变更。

## 2026-12-13 Q9.5 单 Live

- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`，确认 R4 及 S5。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/02-node-preview.md`，明确自动跟随和独立取图。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/04-preview.md`，补充共享计算的取消条件。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/04-frontend/02-node-components.md`，补充切换线框。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/pixinsight-real-time-preview.md`，记录选择结果。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`，记录本轮变更。

## 2026-12-13 Q9.5 实时预览调研

- 新增 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/pixinsight-real-time-preview.md`，核对公开 PCL 示例及历史模块的刷新机制。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`，关联 Q9.5。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`，记录调研。

## 2026-12-13 Q9.4 多对一输出比较

- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`，确认 Q9.4 并同步 S11。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/05-workflow-mcp.md`，补充 Stack 与 RGB 对照条件。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/04-preview.md`，明确多对一结果的基准。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/01-workflow.md`，标注重建基准的时机。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`，记录本轮变更。

## 2026-12-13 Q9.3 多帧抽样

- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`，确认 Q9.3 并更新 S11。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/05-workflow-mcp.md`，记录 Agent 自主抽样及联系表扩展。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/04-preview.md`，关联选帧与抽样。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`，记录本轮变更。

## 2026-12-13 Q9.2 选帧

- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`，确认 Q9.2，更新 R7 与 S6。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/05-workflow-mcp.md`，同步两个工具的帧选择字段。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/04-preview.md`，记录下标取图与跨端口复用帧标识。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/01-workflow.md`，更新比较时序。
- 修改 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`，登记本轮变更。

## 2026-12-13 Q9.1 单图和双图

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜确认 Q9.1，更新 R7 与 S11。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/05-workflow-mcp.md`｜确认两种工具的图片数量、顺序和交付格式。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/04-preview.md`｜同步单图取帧示例。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/01-workflow.md`｜更新调参时序。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`｜记录本轮变更。

## 2026-12-13 MCP 图片传递

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜关联 Q9 图片交付调研。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/05-workflow-mcp.md`｜记录客户端能力、双图序号与离线验证范围。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`｜登记此次调研。

## 2026-12-13 参数说明与调参提示

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜确认 Q20.1，更新 R7 与 S10，保留国际化 Q20.2。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/05-workflow-mcp.md`｜记录 description 与 tuning 的用途及读取方式。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/01-architecture.md`｜同步 Metadata 分工。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/02-node-definition.md`｜补齐降噪参数示例。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`｜记录本次变更。

## 2026-12-13 单节点按名称调参

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜确认 Q8，更新 R7、S8、S10。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/05-workflow-mcp.md`｜增加参数影响说明和按名称修改示例。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/01-workflow.md`｜更新参数写回流程。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/01-architecture.md`｜记录单节点更新职责。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`｜记录本次变更。

## 2026-12-13 纯 AstroPhoto 工作流

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜确认 Q7.3 与 S10。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/05-workflow-mcp.md`｜限定工作流探查范围和 listnode 来源。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/01-workflow.md`｜同步登记流程范围。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/01-architecture.md`｜明确混合图延期。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`｜记录本轮变更。

## 2026-12-13 渐进式探查

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜确认 Q7.2 与 S10。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/05-workflow-mcp.md`｜记录概览、详情、取图及按需读取原图。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/01-workflow.md`｜更新探查流程。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/01-architecture.md`｜标注主图概览职责。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`｜记录本次变更。

## 2026-12-13 工作流探查范围

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜移除文件管理需求，修订 Q7.2。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/05-workflow-mcp.md`｜记录只读探查范围及已确认的保存边界。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/01-workflow.md`｜关联 Q7.3。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/01-architecture.md`｜移除导入场景，明确第三方节点议题。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`｜记录此次范围调整。

## 2026-12-13 保存与另存为

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜确认 Q7.1，更新 R6 与 S8。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/05-workflow-mcp.md`｜拆分保存工具与参数。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/01-workflow.md`｜更新保存流程及同名覆盖规则。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`｜记录本轮变更。

## 2026-12-13 子图暂缓

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜移出 Q6.3 待决项，记录子图延期。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/05-workflow-mcp.md`｜明确主图范围及子图延期边界。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`｜记录本轮变更。

## 2026-12-13 直接写入规则

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜确认 Q6.2 与 S9。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/05-workflow-mcp.md`｜记录四种人工编辑场景及直接写入语义。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/01-workflow.md`｜调整前台写入分支。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/01-architecture.md`｜移除编辑入口的修订前置条件。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`｜记录本轮变更。

## 2026-12-13 画布定位

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜确认 Q6.1，更新 R5 和 S9。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/05-workflow-mcp.md`｜明确画布身份与工具示例。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/01-workflow.md`｜按画布 ID 路由和检查目标。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/01-architecture.md`｜统一画布函数示意。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`｜记录本次变更。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/04-preview.md`｜同步选帧请求的画布身份。

## 2026-12-13 节点开发成本

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜确认 Q5，按 Agent 实现路径修订 S1。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/01-architecture.md`｜明确单份声明和按职责拆分原则。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/01-workflow.md`｜更新 Q5 决策链接和派生规则。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`｜记录本轮变更。

## 2026-12-13 批量类型派生

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜确认 Q24，更新 Step 03 与 S7。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/01-workflow.md`｜补充单次登记与固定端口派生规则。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/02-node-definition.md`｜对齐 Batch 声明与 CFA 示例。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/02-node-preview.md`｜补充批量入口与逐帧策略关系。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`｜记录本轮变更。

## 2026-12-13 节点打包与批处理

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜确认打包边界和批量执行原则，更新 S7。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/02-node-preview.md`｜增加原生与逐帧处理分支。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/02-node-definition.md`｜给出可选的批处理接口草案。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/01-architecture.md`｜说明打包与业务登记的职责。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/01-workflow.md`｜更新登记说明。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`｜记录本轮文件变更。

## 2026-12-13 双版本与记录整理

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜更新 R7、D3、D4 与 S11，保留文件摘要和变更索引。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/04-preview.md`｜统一 current 与 best 引用，明确逐轮回收。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/01-workflow.md`｜同步每轮比较后的回收流程。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/05-workflow-mcp.md`｜更新 Agent 循环的胜负分支和收尾规则。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/disk-memory-cache-survey.md`｜更新目录示例与版本推演。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/deferred/feedback.md`｜修正延期文档对预览设计的链接。
- 2026-12-13｜新增｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/document-changes.md`｜承接原日志影响文件章节的全部明细。

## 原日志中的逐次文件记录

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜更新 R7、缓存 D4 与 S11。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/04-preview.md`｜补充收尾后的单版本目录与回收边界。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/01-workflow.md`｜描述循环、采纳和下次启动。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/05-workflow-mcp.md`｜增加 Agent 调参循环与终止规则。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/disk-memory-cache-survey.md`｜补充循环结束后的版本保留规则。

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜确认缓存 D1–D4，调整 S5、S11 与待决项。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/04-preview.md`｜统一版本引用布局与标签生命周期。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/02-node-preview.md`｜更新结果发布与历史回收流程。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/02-node-definition.md`｜同步路径注入示例。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/04-frontend/02-node-components.md`｜标明对照版本的标签生命周期。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/disk-memory-cache-survey.md`｜记录调研方案采纳结果。

- 2026-12-13｜新增｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/disk-memory-cache-survey.md`｜记录八项外部产品与库的参考资料、本地基线、存储提案和验证清单。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/04-preview.md`｜补充内存、磁盘与历史版本的管理建议。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜关联 Q22 调研证据。

- 2026-12-13｜新增｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/deferred/feedback.md`｜保存运行反馈与未来验收草案。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜更新 R13、S14、实施步骤和延期范围。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/04-preview.md`｜将运行反馈移至延期文档。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/01-workflow.md`｜限定登记派生范围。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/02-node-preview.md`｜区分实时草案与预览缓存。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/02-node-definition.md`｜标注预留范围。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/01-architecture.md`｜说明可选声明接口。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/06-live-and-planetary.md`｜标注反馈使用示例为后续设计。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/04-frontend/03-live-and-planetary.md`｜标注反馈线框为后续设计。

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜确认 Q11，更新 R7 与 S11。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/04-preview.md`｜记录两类预览目录及版本保留。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/01-workflow.md`｜同步最佳和候选对照流程。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/05-workflow-mcp.md`｜补充模型双图输入和选择示例。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/02-node-preview.md`｜更新预览发布路径。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/02-node-definition.md`｜同步上游预览路径示例。

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜确认 Q21，登记 Q22。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/04-preview.md`｜补充反馈接口、内存设计与本地计时。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/02-node-preview.md`｜区分计算帧与显示图复用。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/02-node-definition.md`｜更新单图与多输出降噪示例。

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜登记单节点缓存映射 Q21。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/04-preview.md`｜修正当前目录归属，补充声明、输入和产物路径的关系。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/02-node-preview.md`｜补充单节点缓存与发布流程。

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜记录 Q1、Q2、Q17、Q19 的选择，更新 S1，并登记 Q20。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/01-workflow.md`｜补充集中登记与自动派生流程。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/02-node-preview.md`｜对齐对象绑定的参数流。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/01-architecture.md`｜记录目录、八段式单文件结构与注册示例。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/02-node-definition.md`｜统一当前端口、Lambda 与降噪示例。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/03-node-components.md`｜更新 Crop、背景选点及 SPCC 绑定。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/04-preview.md`｜对齐端口对象与展示来源。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/06-live-and-planetary.md`｜补入 Capture 标准示例，统一 NODE 导出。

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜确认 R3 的 B+C 方案，更新 Q10、Step 03 和 S7。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/01-workflow.md`｜更新预览依赖流程。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/02-node-preview.md`｜区分逐帧映射与默认整组调用。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/01-architecture.md`｜更新可选策略与环境职责。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/02-node-definition.md`｜记录默认调用与特殊策略示例。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/03-node-components.md`｜裁剪示例省略默认策略。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/04-preview.md`｜单图示例省略默认策略。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/05-workflow-mcp.md`｜更新按需取图的输入规则。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/06-live-and-planetary.md`｜区分会话示例与默认离线调用。

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/02-node-definition.md`｜比较默认输入和显式逐帧依赖。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜更新 Q10 的范围。

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/01-architecture.md`｜补充单节点模块结构、声明示例和拆包条件。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜登记单节点文件组织提案。

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/06-live-and-planetary.md`｜补齐会话引用、完成帧及三种任务结果交接示例。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜更新 Q18 的设计方向与讨论入口。

- 2026-12-13｜新增｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/comfyui-frame-feed.md`｜记录执行器源码、四组探针与方案取舍。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜确认 Feedback，更新 Q18、S14。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/02-node-preview.md`｜区分启动、会话运行与完成产物读取。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/06-live-and-planetary.md`｜标注实时输出与结果交付的宿主边界。

- 2026-12-13｜新增｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/06-live-and-planetary.md`｜补充八个完整节点的接口示例。
- 2026-12-13｜新增｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/04-frontend/03-live-and-planetary.md`｜补充实时任务与行星摄影线框。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/02-node-preview.md`｜记录运行与结果交付顺序。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/02-node-definition.md`｜补充方案 B 示例导航。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜记录方案偏好及 Q18。

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜新增 R12，修订 Q17 与 S7。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/02-node-definition.md`｜改为三种整体节点接口方案。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/02-node-preview.md`｜明确筛选交付新目录与叠加输入边界。

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/02-node-definition.md`｜结合调研比较三种端口方案及对应场景。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜登记 Q17 的讨论入口。

- 2026-12-13｜新增｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/astronomy-software-survey.md`｜整理深空采集、深空后期和行星摄影的软件功能及节点设计要求。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜登记调研入口。

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜改为分册导航，保留全部需求、验收及历史记录。
- 2026-12-13｜拆分并移除原文件｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows.md` → `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/01-workflow.md`、`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows/02-node-preview.md`、`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/deferred/analysis.md`。
- 2026-12-13｜拆分并移除原文件｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering.md` → `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/01-architecture.md`、`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/02-node-definition.md`、`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/03-node-components.md`、`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/04-preview.md`、`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering/05-workflow-mcp.md`、`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/deferred/analysis.md`。
- 2026-12-13｜拆分并移除原文件｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/04-frontend.md` → `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/04-frontend/01-workflow.md`、`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/04-frontend/02-node-components.md`、`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/deferred/analysis.md`。

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜将背景选点和 SPCC 背景参考纳入 R2 与 S6。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows.md`｜补充点集与参考区域回写、软件不支持时的反馈。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering.md`｜补充通用矩形与多点编辑器、参数绑定和软件能力边界。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/04-frontend.md`｜新增背景选点、SPCC 背景参考两张线框。

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜记录编辑组件与参数绑定的待决项及验收草案。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows.md`｜补充滑块和选区回写流程。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering.md`｜补齐单图降噪、裁剪与坐标换算示例。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/04-frontend.md`｜补充输入选区和结果线框，校准降噪来源选择。

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜确认 Lambda 绑定，记录路径提议与验收场景。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows.md`｜区分正式输入与预览计算帧。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering.md`｜统一绑定示例，说明 RGB 与降噪实参。

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜保留需求、决策、验收和历史，设计内容移入分册，保留原章节入口。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows.md`｜汇总业务场景、软件执行、帧依赖和状态变化。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering.md`｜汇总模块分工、工程路径、注册迁移与接口细节。
- 2026-12-13｜替换｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/04-frontend.html` → `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/04-frontend.md`｜按模块改为 Markdown 文本线框图，保留候选界面的历史设计。

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜确认数据与展示分离，补充帧依赖示例，暂缓 analysis。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows.md`｜更新双端读取与分析流程状态。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering.md`｜收窄当前声明示例，区分 Scope、预览能力和展示。

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜记录组件列表偏好及 Agent 读取设计边界。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows.md`｜区分用户查看与 Agent 按需读取。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering.md`｜区分静态声明、运行数据及展示组件，将旧工具接口标为历史参考。

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜确认通用执行接口，记录 R11、Q13、降噪节点草图与 S6。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows.md`｜补充操作构建、输出切换和按帧取图流程。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering.md`｜核对 Preview 现状，比较三种组件声明与多输出设计。

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜确认 R10，更新 Q3、Q12 和验收边界。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows.md`｜补充节点函数调用软件能力的流程。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering.md`｜区分函数入口、能力约定和具体软件实现。

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜确认 R9 生命周期归属，收窄 Q12，补充 S13。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows.md`｜区分节点执行和软件内部资源管理。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering.md`｜明确公共调用与软件生命周期的边界，保留接口草案。

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜记录软件执行方案 C、R9、待定的 Q12 与 S13。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows.md`｜补充共享环境下的调用与按需重算流程。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering.md`｜区分软件资源、节点输入输出及单次执行状态。

- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜确认 Q4，更新 R1、实施草案与单轨验收条件。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows.md`｜分清两种历史输入和唯一的目标注册路径。
- 2026-12-13｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering.md`｜区分现有公共声明与目标接口，明确全部节点与消费方的迁移范围。

- 2026-12-12｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜改为需求与验收入口，保留关键示例和历史决策。
- 2026-12-12｜新增｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/02-flows.md`｜集中维护业务流程、时序与异常分支。
- 2026-12-12｜新增｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/03-engineering.md`｜集中维护路径、函数与工具定义、数据结构及接口草案。
- 2026-12-12｜新增｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/04-frontend.html`｜各模块离线预览，使用模拟数据。
- 2026-12-12｜修改｜`.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`｜补入拉伸、背景提取与光变统计的输入输出草案及 Q11。

2026-12-12 新增 `.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/log.md`，统一设计、接口、待决事项、验收和变更记录。以下是本次文档合并的完整项目相对路径。历史文档仅用于回溯，文中早期计划和候选接口不代表当前批准内容。

| 原路径 | 迁移后路径 | 内容 |
| --- | --- | --- |
| `.agents/features/active/refactor/2026-12-11_节点接口与扩展注册层重设计/log.md` | [.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/history/registration.md](history/registration.md) | 注册方案与 Q1–Q5 |
| `.agents/features/active/refactor/2026-12-12_Workflow管理架构重构/log.md` | [.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/history/workflow.md](history/workflow.md) | 画布、JSON 与工具 |
| `.agents/features/active/refactor/2026-12-12_Core声明式节点与Preview重构/log.md` | [.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/history/core-preview.md](history/core-preview.md) | 节点声明与预览 |
| `.agents/features/active/refactor/2026-12-12_Workflow管理架构重构/design-01-confirmed.md` | [.agents/features/active/refactor/2026-12-12_Workflow与声明式节点架构重构/evidence/history/design-01-confirmed.md](history/design-01-confirmed.md) | 跨域总览和原始讨论示例 |

同日修正以下文件的设计入口。后端归档保留原阶段分工和验收事实，仅更新引用。

- `.agents/features/active/research/2026-12-11_工作流管理架构探查/log.md`
- `.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/log.md`
- `.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/decision-list.md`
- `.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/plan-01-delivery-steps.md`
- `.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/proposal-02-file-consolidation.md`
- `.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/step-07.md`
- `.agents/features/completed/refactor/2026-12-12_后端架构精简与MCP深度整合/step-08.md`

## 2026-12-14 · Phase 2 三步交付

- 改写 `phase2/plan.md`，新增 `phase2/step-2.1.md`、`phase2/step-2.2.md`、`phase2/step-2.3.md`，分别承接原 2.1–2.4、2.5–2.8、2.9 及 Python 联调。
- 更新 `plan.md`、`log.md`、`phase1/migration-map.md`、`phase1/step-1.3.md`、`phase3/plan.md`，同步交接范围和编号。原 2.10 的软件设计及验收转入 `phase4/plan.md`，保留全部九项。未更改产品实现。

## 2026-12-14 · Step 2.1 预览计算与缓存

- 新增 src/astrophoto/workflow/preview/ 下的 service.py、compute.py、cache.py，提供 Python 请求、依赖计算、版本和资源管理。调整同目录 frames.py、display.py，分离线性像素和显示。
- 修改 src/astrophoto/storage/node_results.py，节点清理时释放预览索引。修改 src/astrophoto_software/test/bundle.py 并新增同目录 nodes/split_planes.py，独立提供四通道样例。
- 更新 phase2/step-2.1.md、phase2/plan.md、log.md，记录实际接口、实现顺序、演示数据和未验收项。

### 2026-12-14 · Step 2.1 审查修复

- 修改 src/astrophoto/storage/cache.py 与 workflow 下 execution/batch.py、preview/cache.py、preview/compute.py、preview/service.py。共享在途预算和失败分类，统一输出引用，按计算身份管理取消，保护最佳记录。
- 更新 phase2/step-2.1.md、03-engineering/04-preview.md、closure/plan.md、log.md，记录六项验证及两项暂缓。

## 2026-12-14 · Step 2.2 大图参数编辑

- 更新本 Feature 的 `log.md`、`phase2/step-2.2.md` 和 `04-frontend/02-node-components.md`，在本记录 `evidence/document-changes.md` 登记。明确每个 Preview 自带 Inspector，按现有分栏布局复用全部参数控件，补入联动、保存与重开验收。仅设计，未改业务代码。

## 2026-12-14 · Step 2.2 首次展开

- 更新本 Feature 的 `log.md`、`02-flows/02-node-preview.md`、`04-frontend/02-node-components.md`、`phase2/step-2.1.md`、`phase2/step-2.2.md` 和本记录 `evidence/document-changes.md`。确认首次展开自动请求一次、Live 默认关闭，区分取图请求与缓存命中后的实际计算次数。仅更新设计和验收场景。

## 2026-12-14 · Step 2.2 最后一个预览视图关闭

- 更新本 Feature 的 `log.md`、`02-flows/02-node-preview.md`、`04-frontend/02-node-components.md`、`phase2/step-2.1.md`、`phase2/step-2.2.md` 和本记录 `evidence/document-changes.md`。记录关闭顺序、自动关闭 Live、保留共享计算及重开后的手动模式。未修改业务代码。

## 2026-12-14 · Step 2.2 工作流标签切换

- 更新本 Feature 的 `log.md`、`02-flows/02-node-preview.md`、`04-frontend/02-node-components.md`、`phase2/step-2.1.md`、`phase2/step-2.2.md` 和本记录 `evidence/document-changes.md`。明确后台暂停 Live、前台自动恢复及双画布验收。仅更新设计。

## 2026-12-14 · Step 2.2 批量输入尺寸

- 更新本 Feature 的 `log.md`、`phase2/step-2.2.md`、`03-engineering/03-node-components.md` 和本记录 `evidence/document-changes.md`。记录单参数方案、尺寸冲突示例及批量验收。
- 同日更新以上四份文档，确认 `require_same_size` 默认 `False`，补充省略与显式关闭的一致性验收，以及待定的预览裁剪边界示例。未修改业务代码。

## 2026-12-14 · Q15.2 预览裁剪边界

- 更新本 Feature 的 `log.md`、`phase2/step-2.2.md`、`03-engineering/03-node-components.md` 和本记录 `evidence/document-changes.md`。记录向外取整、原始选区保留及三组验收数据。仅更新设计。
- 同日更新以上四份文档，从裁剪计划、接口设计和待定事项中移除 CFA 周期对齐。保留普通坐标换算示例。未修改业务代码。

## 2026-12-14 · Step 2.2 通用组件边界

- 更新本 Feature 的 `log.md`、`phase2/step-2.2.md`、`03-engineering/03-node-components.md`、`04-frontend/02-node-components.md` 和本记录 `evidence/document-changes.md`。明确七个组件和 Inspector 的职责，移除测试样例中未声明的模式控件，分别记录交互与算法验收。未修改业务代码。

## 2026-12-14 · Step 2.2 代码交付

新增 `src/astrophoto_software/test/nodes/merge_rgb.py`，修改 `src/astrophoto_software/test/bundle.py` 登记 Merge RGB，同步本 Feature 的 `log.md`、`phase2/step-2.2.md` 与本记录。临时新增并删除 `.artifact/rgb_demo.py`。

修改 `src/frontend/src/node_components/preview/{DeclaredPreview,Inspector}.tsx`、`js/main.js`、本记录及 `log.md`。同源显示对照核对帧和版本。临时新增并移除 `src/frontend/tests/components/PreviewModes22.test.ts`，验证单输出节点三种布局与不匹配版本。原 Inspector 三项布局用例通过。

测试节点分组修正涉及 `src/astrophoto_software/test/nodes/{__init__,add,average,multiply,result,spatial,split_planes,threshold}.py`、`src/frontend/src/features/nodes/NodeCatalogView.tsx` 和 `js/main.js`，更新本记录与 `log.md`。隔离开发宿主通过本地 `.artifact/preview22-host/paths.yaml` 和 `.artifact/preview22-host/nodes/AstroPhotoPreview22/__init__.py` 加载测试扩展，生产入口不变。

补充修改 `src/astrophoto_software/test/nodes/{add,average,result,split_planes}.py`、`src/frontend/src/node_components/preview/DeclaredPreview.tsx` 与 `js/main.js`。区分单图身份与序列选帧。更新本 Feature 的 `phase2/step-2.2.md`、`log.md` 和本记录。临时新增并移除 `.artifact/test_preview_coverage22.py`。

- 修改 `src/astrophoto/host/extension.py` 与 `src/astrophoto/workflow/` 下的 `definition.py`、`execution/batch.py`、`preview/{cache,compute,routes,service}.py`，完成声明交付、尺寸检查、几何换算和预览请求。曾在 `execution/context.py` 加入字符串转换，经宿主验证数组传输后撤回。
- 修改 `src/astrophoto_software/test/bundle.py`、`nodes/split_planes.py`，同一测试扩展新增 `nodes/spatial.py` 和 `nodes/threshold.py`。生产不登记这些类型。
- 在 `src/frontend/src/node_components/` 修改 `bindings.ts`、`index.ts`、`fileWidgets.tsx`，新增 `renderer.tsx`、`controls.tsx`、`selectors.tsx`、`preview/DeclaredPreview.tsx`、`preview/graph.ts` 和 `preview/declared.css`。修改 `src/frontend/src/i18n/locales/{en,zh}/sidebar.json`，重建 `js/main.js` 与 `js/assets/main.css`。
- 更新 `docs/modules/workflow.md`、`docs/api/http/contracts.md`、`docs/api/inventory.json`，本 Feature 下 `log.md`、`phase2/plan.md`、`phase2/step-2.2.md` 和本记录。临时新增并移除 `.artifact/{demo22.py,native22.py,demo22.json,demo22.png}` 与 `src/frontend/{demo22-entry.ts,demo22.mjs}`。

## 2026-12-14 · Step 2.5 与第二次测试闭环

- 修改 src/astrophoto/nodes/extract_file.py、src/astrophoto/workflow/execution/inputs.py 和 src/astrophoto/workflow/preview/{compute,routes,service}.py。单图格式、候选计数与比较。更新 docs/api/inventory.json、docs/modules/workflow.md。
- src/frontend/src 下新增 host/importPreflight.ts，修改 host/{importReceipts,canvasRun}.ts、main.ts、features/assets/{ImportForm.vue,importForm.ts}、features/storage/storageSession.ts。节点层修改 node_components/{importSettings,selectionWidget}.tsx、node_components/preview/{graph.ts,DeclaredPreview.tsx,Inspector.tsx}，更新 i18n/locales/{en,zh}/sidebar.json 与 js/main.js。
- tests 下新增 host/storage_autostart.py，修改 host/declarative_execution.py、nodes/test_sources.py、backend/test_declarative_preview.py、integration/{test_status_api,test_storage_api,test_node_components}.py、mcp/runtime/host_binding/test_library_unavailable.py。
- src/frontend/tests 下新增 host/{EffectiveGraph,ImportPreflight,ImportReceipts,StorageSession}.test.ts、host/effective-graph.mjs、components/{FileSelection,NodeComponentRecovery}.test.ts。修改 setup.ts 和 components/{AssetsLibrary,BundleBoundary,CommonNodePreview,DeclaredPreview,ImportSettings,InspectorLayout,NodeComponents,SidebarNavigation,SourceSync,StorageLifecycle,TaskPanel}.test.ts。100 帧和 Inspector 比较直接复用已有装配。
- 本 Feature 修改 log.md、phase2/{plan,step-2.5}.md 和本记录，新增 phase2-test/{plan,migration,test-matrix,acceptance,report,review}.md。
