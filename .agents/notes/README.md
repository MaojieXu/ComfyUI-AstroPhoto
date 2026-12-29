# AstroPhoto 需求总览

[开发路线图](roadmap.md) · [六个开发方向](#六个开发方向) · [其他记录](#其他记录) · [产品边界](../../docs/product.md#已确认的产品边界) · [历史需求映射](#历史需求映射)

## 功能模块

### 六个开发方向

状态只作摘要。实施前看需求，实施后以各项记录为准。排期由[路线图](roadmap.md#开发顺序)维护。

| 编号 | Feature | 功能描述 | 优先级 | 状态 | 详情 |
|---|---|---|---|---|---|
| F01 | 存储管理 | 管理多盘素材与节点缓存，导入盘满时保留进度，支持迁移、损坏盘解绑和长期归档。手动备份，恢复到新目录并验证后切换。 | P0 | 最小初验通过 · 待用户验收 | [查看需求](active/feature/2026-12-27_F01_存储管理/feature.md) · [设计](active/feature/2026-12-27_F01_存储管理/design.md#专题索引) · [计划](active/feature/2026-12-27_F01_存储管理/plan.md) · [验收标准](active/feature/2026-12-27_F01_存储管理/design.md#存储验收) · [记录](active/feature/2026-12-27_F01_存储管理/log.md) |
| F03 | 计算资源管理 | 前台调参和查看图像时降低后台占用，空闲后恢复。大图分批处理，重计算移出宿主，可按工作流和节点查看资源占用与等待原因。 | P0 | 主流程已接入，部分待补、待验收 | [查看需求](active/feature/2026-12-27_F03_计算资源与性能管理/feature.md) · [设计](active/feature/2026-12-27_F03_计算资源与性能管理/design.md) · [隔离实测](active/feature/2026-12-27_F03_计算资源与性能管理/design.md#隔离实测) · [计划](active/feature/2026-12-27_F03_计算资源与性能管理/plan.md) · [验收进度](active/feature/2026-12-27_F03_计算资源与性能管理/log.md#逐项验收进度) |
| F06 | MCP 工作流控制 | 授权 Agent 在指定画布正式运行工作流、查询和取消作业，编辑区域或序列成员，固定输入比较多组参数，再应用确认的参数值。 | P0 | 已接入，部分初验 | [查看需求](active/feature/2026-12-27_F06_MCP工作流与智能调参/feature.md) |
| F08 | PixInsight 原生节点 | 覆盖天文后期原生处理，精选脚本并提供可编辑模板。按流程查阅 [234 项功能](active/feature/2026-12-27_F08_PixInsight完整接入/design.md)及接入方式。 | P0 | 核心候选已注册 63/148，见[五阶段计划](active/feature/2026-12-27_F08_PixInsight完整接入/plan.md)与[记录](active/feature/2026-12-27_F08_PixInsight完整接入/log.md) | [查看需求](active/feature/2026-12-27_F08_PixInsight完整接入/feature.md) |
| F07 | Siril 原生节点 | 后台 CLI 已接入单图、批量和整组处理，覆盖 64 个基础节点和 55 个批量入口。 | P1 | 五批已注册，实机待验 | [查看需求](active/feature/2026-12-27_F07_Siril完整接入/feature.md) |
| F11 | Agent 记忆与处理经验 | 用户选择哪些设备经验和处理偏好可以长期保留。Agent 提出建议时说明依据和适用条件，用户可查看、更正、删除或停用记忆。 | P1 | 待设计 | [查看需求](active/feature/2026-12-27_F11_处理历史与Agent记忆/feature.md) |

### 其他记录

以下记录各自维护验收结论或继续条件，不参加六个方向的开发排序。

#### 已完成归档

- [F02 素材库管理](completed/feature/2026-12-27_F02_素材库管理/feature.md) 已由用户验收。保留现有功能，不再安排独立优化或复验。后续存储入口由 F01 交付。

#### 待验收

- [F10 GraXpert 独立接入](active/feature/2026-12-28_F10_GraXpert独立接入/feature.md) 三种背景提取和 AI 降噪均有单图及批量入口，模型由用户管理。输入输出约束已核对，实际处理待验。

- [F05 Preview 与 Inspector](active/feature/2026-12-27_F05_Preview与Inspector/feature.md) 已接入局部高清图块、调参状态与参数提示。仅待日常宿主体验确认，发现具体问题再修复。

- [F09 第三方图像处理软件与插件接入](active/feature/2026-12-27_F09_第三方插件生态/feature.md) BXT、SXT、NXT 已分别接入 PixInsight 和 RC Astro CLI。[输入输出约束已检查](active/feature/2026-12-27_F09_第三方插件生态/log.md)，实际处理待验。

#### 调研与储备

- [F12 视频选帧与采集调研](active/feature/2026-12-27_F12_拍摄、设备与视频管理/feature.md) 保留视频预览与选帧场景，采集软件仅调研。已有设备档案和组合继续使用。

#### 公共能力

- [F14 PostgreSQL 数据库服务全面优化](active/feature/2026-12-29_F14_PostgreSQL数据库服务全面优化/feature.md) 优先级待定，已登记，处于[设计讨论](active/feature/2026-12-29_F14_PostgreSQL数据库服务全面优化/design.md)。梳理工作台、MCP 与后台任务的并发写入、权限和恢复边界，尚未实施。

- [F04 Node SDK 与公用节点](active/feature/2026-12-27_F04_NodeSDK与通用节点/feature.md) 作为公共基础设施随具体节点按需扩展。八个公用节点保持启用，基础节点迁移暂缓。

#### 工程维护

- [F13 工程维护与发行](active/feature/2026-12-27_F13_工程治理与发行/feature.md) [知识与命名治理](active/feature/2026-12-27_F13_工程治理与发行/log.md)已接入，前端用例待验。建库与重开可靠性单独跟踪。正式发布和安装验收仍暂缓。

## 历史需求映射

保留 39 个旧编号的原始标题和链接，方便查证。左列指向最新范围。旧标题中的候选、撤销项和原排期均不自动进入开发。更早记录见[旧需求合并对照](abandoned/README.md)。

| 归属记录 | 原编号与名称 |
|---|---|
| [F01 存储管理](active/feature/2026-12-27_F01_存储管理/feature.md) | [S01 多磁盘素材库管理](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_S01_多磁盘素材库管理/S01_多磁盘素材库管理.md)、[S02 素材迁移与磁盘退役](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_S02_素材迁移与磁盘退役/S02_素材迁移与磁盘退役.md)、[S03 数据完整性、备份与恢复](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_S03_数据完整性、备份与恢复/S03_数据完整性、备份与恢复.md)、[S04 Zarr 与长期压缩优化](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_S04_Zarr与长期压缩优化/S04_Zarr与长期压缩优化.md)、[S05 NAS、网络与对象存储](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_S05_NAS、网络与对象存储/S05_NAS、网络与对象存储.md)、[C01 多磁盘缓存管理](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_C01_多磁盘缓存管理/C01_多磁盘缓存管理.md)、[C02 缓存生命周期与清理](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_C02_缓存生命周期与清理/C02_缓存生命周期与清理.md)、[C04 外部软件工作目录与临时文件](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_C04_外部软件工作目录与临时文件/C04_外部软件工作目录与临时文件.md) |
| [F02 素材库管理](completed/feature/2026-12-27_F02_素材库管理/feature.md) | [A01 批量素材导入与组织优化](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_A01_批量素材导入与组织优化/A01_批量素材导入与组织优化.md)、[A02 天文元数据与拍摄资料](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_A02_天文元数据与拍摄资料/A02_天文元数据与拍摄资料.md)、[A03 校准素材与 Master Frame 管理](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_A03_校准素材与MasterFrame管理/A03_校准素材与MasterFrame管理.md)、[A05 素材检索、质量筛选与统计](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_A05_素材检索、质量筛选与统计/A05_素材检索、质量筛选与统计.md) |
| [F03 计算资源管理](active/feature/2026-12-27_F03_计算资源与性能管理/feature.md) | [C03 CPU、内存与计算资源管理](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_C03_CPU、内存与计算资源管理/C03_CPU、内存与计算资源管理.md)、[E01 全局设置与工作台 UI 优化](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_E01_全局设置与工作台UI优化/E01_全局设置与工作台UI优化.md)、[E02 任务管理、诊断与性能基准](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_E02_任务管理、诊断与性能基准/E02_任务管理、诊断与性能基准.md) |
| [F04 Node SDK 与公用节点](active/feature/2026-12-27_F04_NodeSDK与通用节点/feature.md) | [N01 Node SDK 统一设计](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_N01_NodeSDK统一设计/N01_NodeSDK统一设计.md)、[N04 基础节点迁移与整理](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_N04_基础节点迁移与整理/N04_基础节点迁移与整理.md)、[X01 Software Bundle 与 Adapter 开发框架](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_X01_SoftwareBundle与Adapter开发框架/X01_SoftwareBundle与Adapter开发框架.md) |
| [F05 Preview 与 Inspector](active/feature/2026-12-27_F05_Preview与Inspector/feature.md) | [N02 Preview 与 Inspector](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_N02_Preview与Inspector/N02_Preview与Inspector.md)、[N03 节点参数与交互组件](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_N03_节点参数与交互组件/N03_节点参数与交互组件.md) |
| [F06 MCP 工作流控制](active/feature/2026-12-27_F06_MCP工作流与智能调参/feature.md) | [M01 Workflow 安全管理与完整操作](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_M01_Workflow安全管理与完整操作/M01_Workflow安全管理与完整操作.md)、[M02 节点发现与搜索优化](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_M02_节点发现与搜索优化/M02_节点发现与搜索优化.md)、[M03 节点编辑与复杂参数控制](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_M03_节点编辑与复杂参数控制/M03_节点编辑与复杂参数控制.md)、[M04 AI 调参与多组参数比较](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_M04_AI调参与多组参数比较/M04_AI调参与多组参数比较.md)、[M05 正式工作流执行与任务控制](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_M05_正式工作流执行与任务控制/M05_正式工作流执行与任务控制.md) |
| [F07 Siril 原生节点](active/feature/2026-12-27_F07_Siril完整接入/feature.md) | [X02 Siril 通用图像处理节点](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_X02_Siril通用图像处理节点/X02_Siril通用图像处理节点.md)、[X03 Siril 完整天文处理能力](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_X03_Siril完整天文处理能力/X03_Siril完整天文处理能力.md) |
| [F08 PixInsight 原生节点](active/feature/2026-12-27_F08_PixInsight完整接入/feature.md) | [X04 PixInsight 通用适配能力](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_X04_PixInsight通用适配能力/X04_PixInsight通用适配能力.md)、[X05 PixInsight 原生节点体系](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_X05_PixInsight原生节点体系/X05_PixInsight原生节点体系.md) |
| [F09 第三方图像处理软件与插件接入](active/feature/2026-12-27_F09_第三方插件生态/feature.md) | [X06 第三方商业插件接入](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_X06_第三方商业插件接入/X06_第三方商业插件接入.md) |
| [F11 Agent 记忆与处理经验](active/feature/2026-12-27_F11_处理历史与Agent记忆/feature.md) | [R01 正式处理历史与来源追溯](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_R01_正式处理历史与来源追溯/R01_正式处理历史与来源追溯.md)、[R02 处理版本、恢复编辑与重跑](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_R02_处理版本、恢复编辑与重跑/R02_处理版本、恢复编辑与重跑.md)、[R03 MCP Agent 长期记忆](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_R03_MCPAgent长期记忆/R03_MCPAgent长期记忆.md)、[R04 天文知识库与 Agent 检索](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_R04_天文知识库与Agent检索/R04_天文知识库与Agent检索.md) |
| [F12 视频选帧与采集调研](active/feature/2026-12-27_F12_拍摄、设备与视频管理/feature.md) | [O01 拍摄目标、计划与场次管理](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_O01_拍摄目标、计划与场次管理/O01_拍摄目标、计划与场次管理.md)、[O02 设备使用记录与摄影档案](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_O02_设备使用记录与摄影档案/O02_设备使用记录与摄影档案.md)、[O03 ASIAIR、N.I.N.A. 与其他采集软件](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_O03_ASIAIR、NINA与其他采集软件/O03_ASIAIR、NINA与其他采集软件.md)、[A04 视频管理与行星摄影](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_A04_视频管理与行星摄影/A04_视频管理与行星摄影.md) |
| [F13 工程维护与发行](active/feature/2026-12-27_F13_工程治理与发行/feature.md) | [E03 代码治理、安装与发行](abandoned/feature/2026-12-27_原三阶段需求/2026-12-27_E03_代码治理、安装与发行/E03_代码治理、安装与发行.md) |
