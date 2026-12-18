# AstroPhoto 素材管理重构 · 进度与交接

[整体设计与 UI 基准](overview.md) · [用户决策](decisions.md) · [Phase 1 开工入口](01_Equipment/plan.md) · [总体验收](overview.md#验收场景)

## 当前状态

活动中。已授权整理 Feature Markdown，未授权业务实施、测试或归档。产品复核 Q10～Q15 均已选择 B。已完成阶段划分和设备设计，未完成新版端到端交付。[跨端 Phase 0](../../../completed/refactor/2026-12-18_AstroPhoto应用运行时与公共基础设施建设/log.md)已验收归档。后续由用户直接安排。设备业务仍未派发。

## 跨端协作

[协作规则](../../../completed/refactor/2026-12-18_AstroPhoto应用运行时与公共基础设施建设/coordination.md) · [阶段记录](../../../completed/refactor/2026-12-18_AstroPhoto应用运行时与公共基础设施建设/progress.md)。两端直接向用户报告各自实施及验收结果。设备、素材、会话、校准和项目按用户指令逐项接入 8188，MCP 使用 8765。开发接入与隔离测试分别记录。

## 下一阶段

Phase 0 已验收归档。下一阶段为 [Phase 1 单件设备与设备组合](01_Equipment/plan.md)，按用户指令开始。沿用 8188 工作台和 8765 MCP，公共能力以当前开发文档和源码为准。设备用于素材建档和检索，允许无设备导入。

## 用户目标与操作

用户在「设备」搜索或点加号建档，用相机和可选成员建组合。设备退役可停用、恢复和补录，保留历史引用。已使用组合换核心成员须另存。先让用户与 Agent 能独立管理器材，再在素材页按需选择，允许无设备导入。

素材是唯一核心。Image、Sequence、Video 独立拥有文件，重复导入互不影响。会话分组，校准按设备与用途列出，项目按位置引用整份素材，可设别名。正式结果只在明确选择时加入项目。归档只读，全局删除经确认可解除列明的归档引用。保持已确认的侧栏布局。

## 负责人和进度


本会话维护领域、产品交互和跨端契约。[后端会话](codex://threads/01a27d0a-0ecd-7303-abdd-e56605131e7f) 负责新后端与 tests_new，[前端会话](codex://threads/01a28162-4f02-7173-a2e6-da23a88207ab) 负责 frontend_new。各自保留已有修改，正式联调先核实实例、数据根和产物。旧版只核对行为，不做双写、兼容分支或旧数据迁移。此轮未向其他会话发出实施指令。


| 阶段 | 入口 | 进度与通过条件 |
|---|---|---|
| 00 | [跨端 Phase 0](../../../completed/refactor/2026-12-18_AstroPhoto应用运行时与公共基础设施建设/log.md) | 独立前置 Feature 已完成并归档，限制见验收记录 |
| 01 | [设备](01_Equipment/plan.md) | 八份设计就绪。按[验收矩阵](01_Equipment/acceptance.md)分别记录两端、MCP 和用户验收 |
| 02 | [素材](02_Asset/asset.md) | 保留设计。验证自有文件、导入恢复和设备历史保护 |
| 03 | [会话](03_CaptureSession/capture_session.md) | 保留设计。验证跨夜与去重统计 |
| 04 | [校准](04_Calibration/calibration.md) | 保留设计。验证候选和绑定 |
| 05 | [项目](05_Project/project.md) | 保留设计。验证别名、结果、归档例外 |
| 06 | [跨领域](06_CrossDomain/overview.md) | 保留设计。验证并发、故障与完整用户流程 |

## 关键变化与文件迁移

设备优先取代原 FITS 首批计划。设备需要先独立可用，导入不得依赖预先建档。下表路径相对本 Feature，暂缓资料保留原设计，不参与当前交付。

| 原路径 | 当前入口 |
|---|---|
| 00_log.md | [overview.md](overview.md) |
| 11_equipment.md | [equipment.md](01_Equipment/equipment.md) |
| 12_equipment_setup.md | [equipment_setup.md](01_Equipment/equipment_setup.md) |
| 13_capture_session.md | [capture_session.md](03_CaptureSession/capture_session.md) |
| 23_consumer_equipment.md | [equipment.md](01_Equipment/equipment.md) |
| Asset/14_asset.md | [asset.md](02_Asset/asset.md) |
| Asset/15_sequence.md | [sequence.md](02_Asset/sequence.md) |
| Asset/16_import.md | [import.md](02_Asset/import.md) |
| Asset/17_storage.md | [storage.md](02_Asset/storage.md) |
| Asset/18_contracts.md | [contracts.md](02_Asset/contracts.md) |
| Asset/24_media_conversion.md | [media_conversion.md](02_Asset/media_conversion.md) |
| Asset/29_access.md | [access.md](02_Asset/access.md) |
| Calibration/19_calibration.md | [calibration.md](04_Calibration/calibration.md) |
| Calibration/20_selection.md | [selection.md](04_Calibration/selection.md) |
| Calibration/21_binding.md | [binding.md](04_Calibration/binding.md) |
| Calibration/22_contracts.md | [contracts.md](04_Calibration/contracts.md) |
| CrossDomain/35_overview.md | [overview.md](06_CrossDomain/overview.md) |
| CrossDomain/36_lifecycle.md | [lifecycle.md](06_CrossDomain/lifecycle.md) |
| CrossDomain/37_consistency.md | [consistency.md](06_CrossDomain/consistency.md) |
| CrossDomain/38_recovery.md | [recovery.md](06_CrossDomain/recovery.md) |
| CrossDomain/39_contracts.md | [contracts.md](06_CrossDomain/contracts.md) |
| CrossDomain/40_acceptance.md | [acceptance.md](06_CrossDomain/acceptance.md) |
| Decisions/01_产品复核.md | [decisions.md](decisions.md) |
| Deferred/Processing/29_processing.md | [log.md](../../../paused/refactor/2026-12-17_AstroPhoto处理与来源待规划/log.md) |
| Deferred/Processing/30_execution.md | [execution.md](../../../paused/refactor/2026-12-17_AstroPhoto处理与来源待规划/execution.md) |
| Deferred/Processing/31_preview.md | [preview.md](../../../paused/refactor/2026-12-17_AstroPhoto处理与来源待规划/preview.md) |
| Deferred/Processing/32_provenance.md | [provenance.md](../../../paused/refactor/2026-12-17_AstroPhoto处理与来源待规划/provenance.md) |
| Deferred/Processing/33_rerun.md | [rerun.md](../../../paused/refactor/2026-12-17_AstroPhoto处理与来源待规划/rerun.md) |
| Deferred/Processing/34_contracts.md | [contracts.md](../../../paused/refactor/2026-12-17_AstroPhoto处理与来源待规划/contracts.md) |
| Project/25_project.md | [project.md](05_Project/project.md) |
| Project/26_references.md | [references.md](05_Project/references.md) |
| Project/27_workflow.md | [workflow.md](05_Project/workflow.md) |
| Project/28_contracts.md | [contracts.md](05_Project/contracts.md) |

设备两个领域文件中的界面、数据库、HTTP、MCP 和验收拆入 [01_Equipment](01_Equipment/plan.md) 所列专题。技术字段为实施设计，不代表已有接口。验收记录须写输入、环境、结果、证据及未覆盖项。
