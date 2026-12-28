# 旧需求合并对照

[返回需求总览](../README.md) · 2026-12-27

原来的 39 项说明、总览和三张阶段表已保存在[原三阶段需求快照](feature/2026-12-27_原三阶段需求/README.md)。查阅[现行映射](../README.md#历史需求映射)可从业务目标回查旧编号。以下 23 个更早的目录保留当时证据，其计划顺序、状态和授权不延续到现行安排。

## 旧记录与现行需求

| 旧入口 | 现归属 | 合并取舍 |
|---|---|---|
| [AstroPhoto公共性能基准补全](feature/2026-12-19_AstroPhoto公共性能基准补全/log.md) | [F03](../active/feature/2026-12-27_F03_计算资源与性能管理/feature.md) | 保留测量口径和未覆盖场景，早期数据不代表当前性能 |
| [AstroPhoto图像预览](feature/2026-12-19_AstroPhoto图像预览/log.md) | [F05](../active/feature/2026-12-27_F05_Preview与Inspector/feature.md)、[F03](../active/feature/2026-12-27_F03_计算资源与性能管理/feature.md) | 保留素材悬停和详情需求，节点显示按当前像素接口 |
| [AstroPhotoMCP画布与节点控制](feature/2026-12-20_AstroPhotoMCP画布与节点控制/plan.md) | [F06](../active/feature/2026-12-27_F06_MCP工作流与智能调参/feature.md) | 已交付的控制入口与待补的正式运行分开 |
| [AstroPhoto环境配置](feature/2026-12-20_AstroPhoto环境配置/design.md) | [F03](../active/feature/2026-12-27_F03_计算资源与性能管理/feature.md)、[F01](../active/feature/2026-12-27_F01_存储管理/feature.md) | 保留设置生效规则，临时文件清理归缓存管理 |
| [AstroPhoto节点SDK](feature/2026-12-20_AstroPhoto节点SDK/plan.md) | [F04](../active/feature/2026-12-27_F04_NodeSDK与通用节点/feature.md)、[F05](../active/feature/2026-12-27_F05_Preview与Inspector/feature.md)、[F01](../active/feature/2026-12-27_F01_存储管理/feature.md)、[F06](../active/feature/2026-12-27_F06_MCP工作流与智能调参/feature.md) | 分开节点声明、显示、工作文件和比较。基础节点迁移暂缓 |
| [单张FITS原生IMAGE与Siril自动拉伸Demo](feature/2026-12-22_单张FITS原生IMAGE与Siril自动拉伸Demo/results.md) | [F04](../active/feature/2026-12-27_F04_NodeSDK与通用节点/feature.md)、[F05](../active/feature/2026-12-27_F05_Preview与Inspector/feature.md)、[F07](../active/feature/2026-12-27_F07_Siril完整接入/feature.md) | 保留实验数据，旧 IMAGE、XISF 和 TIFF 试验不作为正式默认值 |
| [PostgreSQL与Zarr-v3优化](feature/2026-12-25_PostgreSQL与Zarr-v3优化/plan.md) | [F01](../active/feature/2026-12-27_F01_存储管理/feature.md)、[F02](../completed/feature/2026-12-27_F02_素材库管理/feature.md)、[F11](../active/feature/2026-12-27_F11_拍摄、设备与视频管理/feature.md)、[F10](../active/feature/2026-12-27_F10_处理历史与Agent记忆/feature.md) | 目录和图像存储已有实现，视频与采集单列，避免重建第二套模型 |
| [前后端命名整改与重复逻辑清理](feature/2026-12-25_前后端命名整改与重复逻辑清理/log.md) | [F12](../active/feature/2026-12-27_F12_工程治理与发行/feature.md) | 保留后端核销和前端剩余范围 |
| [node模板化设计](feature/2026-12-26_node模板化设计/mcp.md) | [F04](../active/feature/2026-12-27_F04_NodeSDK与通用节点/feature.md)、[F05](../active/feature/2026-12-27_F05_Preview与Inspector/feature.md)、[F06](../active/feature/2026-12-27_F06_MCP工作流与智能调参/feature.md) | 节点样板按实际注册校准，沿用已有多页面和保存能力，F06 只补尚缺的控制和比较操作 |
| [前端全量语义重命名与历史基线退役](feature/2026-12-26_前端全量语义重命名与历史基线退役/plan.md) | [F12](../active/feature/2026-12-27_F12_工程治理与发行/feature.md) | 前端存量命名治理单独排期，不沿用旧派工授权 |
| [天文图像单张Pco无损压缩](feature/2026-12-26_天文图像单张Pco无损压缩/plan.md) | [F01](../active/feature/2026-12-27_F01_存储管理/feature.md) | 快速压缩已接入，Pco 长期归档按 F01 计划验证 |
| [素材导入流程优化](feature/2026-12-26_素材导入流程优化/log.md) | [F02](../completed/feature/2026-12-27_F02_素材库管理/feature.md)、[F03](../active/feature/2026-12-27_F03_计算资源与性能管理/feature.md) | 保留序列整组、单图部分成功和原任务回读的差异 |
| [项目初始化代码评审](feature/2026-12-26_项目初始化代码评审/verification.md) | [F01](../active/feature/2026-12-27_F01_存储管理/feature.md)、[F12](../active/feature/2026-12-27_F12_工程治理与发行/feature.md) | 保留首次初始化、重开和关闭证据，已修复项不重复立项 |
| [AstroPhoto整体架构与业务重构](refactor/2026-12-16_AstroPhoto整体架构与业务重构/log.md) | [F01](../active/feature/2026-12-27_F01_存储管理/feature.md)、[F02](../completed/feature/2026-12-27_F02_素材库管理/feature.md)、[F03](../active/feature/2026-12-27_F03_计算资源与性能管理/feature.md)、[F11](../active/feature/2026-12-27_F11_拍摄、设备与视频管理/feature.md)、[F10](../active/feature/2026-12-27_F10_处理历史与Agent记忆/feature.md) | 拆出素材、设备、基础设施和记忆候选。Project 已退役 |
| [ComfyUI原生IMAGE与VIDEO](refactor/2026-12-22_ComfyUI原生IMAGE与VIDEO/plan.md) | [F04](../active/feature/2026-12-27_F04_NodeSDK与通用节点/feature.md)、[F11](../active/feature/2026-12-27_F11_拍摄、设备与视频管理/feature.md) | 保留 VIDEO 与取帧需求，图像沿用路径与显式转换节点 |
| [显示引擎重构](refactor/2026-12-22_显示引擎重构/plan.md) | [F05](../active/feature/2026-12-27_F05_Preview与Inspector/feature.md)、[F03](../active/feature/2026-12-27_F03_计算资源与性能管理/feature.md) | 保留视口、图块、显示曲线和像素检查依据 |
| [节点全分辨率试算](refactor/2026-12-22_节点全分辨率试算/plan.md) | [F05](../active/feature/2026-12-27_F05_Preview与Inspector/feature.md)、[F06](../active/feature/2026-12-27_F06_MCP工作流与智能调参/feature.md) | 保留全分辨率试算，旧交换格式和节点组合验证不沿用 |
| [五模块并行重构](refactor/2026-12-23_五模块并行重构/plan.md) | [F01](../active/feature/2026-12-27_F01_存储管理/feature.md)、[F02](../completed/feature/2026-12-27_F02_素材库管理/feature.md)、[F11](../active/feature/2026-12-27_F11_拍摄、设备与视频管理/feature.md)、[F04](../active/feature/2026-12-27_F04_NodeSDK与通用节点/feature.md) | 保留多位置、迁移与大图需求，旧章节进度不代表现状 |
| [后端架构与测试治理](refactor/2026-12-23_后端架构与测试治理/plan.md) | [F03](../active/feature/2026-12-27_F03_计算资源与性能管理/feature.md)、[F12](../active/feature/2026-12-27_F12_工程治理与发行/feature.md) | 保留架构职责与历史验证，现行命令查开发指南 |
| [第五章节点SDK与Software分层](refactor/2026-12-24_第五章节点SDK与Software分层/plan.md) | [F04](../active/feature/2026-12-27_F04_NodeSDK与通用节点/feature.md) | 保留 SDK、宿主和软件职责分界 |
| [ComfyUI扩展发布到ComfyRegistry](feature/2026-12-15_ComfyUI扩展发布到ComfyRegistry/log.md) | [F12](../active/feature/2026-12-27_F12_工程治理与发行/feature.md) | 保留发布与安装证据，发布暂停 |
| [Siril声明式节点适配](refactor/2026-12-15_Siril声明式节点适配/plan.md) | [F04](../active/feature/2026-12-27_F04_NodeSDK与通用节点/feature.md)、[F07](../active/feature/2026-12-27_F07_Siril完整接入/feature.md) | 保留分组和适配目标，不直接恢复旧注册 |
| [AstroPhoto处理与来源待规划](refactor/2026-12-17_AstroPhoto处理与来源待规划/log.md) | [F10](../active/feature/2026-12-27_F10_处理历史与Agent记忆/feature.md)、[F06](../active/feature/2026-12-27_F06_MCP工作流与智能调参/feature.md)、[F01](../active/feature/2026-12-27_F01_存储管理/feature.md)、[F05](../active/feature/2026-12-27_F05_Preview与Inspector/feature.md) | 正式执行归 F06，F10 仅保留必要的处理依据和用户确认的经验 |

## 需要查证旧决定时

- [用户填写的素材与设备决定](refactor/2026-12-16_AstroPhoto整体架构与业务重构/decisions.md)和[素材复核](refactor/2026-12-16_AstroPhoto整体架构与业务重构/02_Asset/plan.md)保留原编号。设备当前规则见[设备与组合](../../../docs/modules/equipment.md)，后续决定见[Project 退役](refactor/2026-12-16_AstroPhoto整体架构与业务重构/03_AssetOrganization/plan.md#project-全栈退役)。
- [节点缓存](feature/2026-12-20_AstroPhoto节点SDK/cache.md)、[MCP 预览](feature/2026-12-20_AstroPhoto节点SDK/mcp-preview.md)和[模板样例](feature/2026-12-26_node模板化设计/auto_stretch.md)保留不同阶段的证据。使用新版节点前先查[正式软件清单](../../../src/astrophoto_software/registry.py)和对应软件注册表。
- [处理与来源](refactor/2026-12-17_AstroPhoto处理与来源待规划/log.md)中的 D01～D15 保留为历史依据。版本管理沿用 ComfyUI，恢复编辑与重跑暂缓。原项目回写不恢复。已实施的资产来源、缓存和预览按各自现状继续维护。
