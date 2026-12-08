# 第六阶段：已确认决定与未决冲突

## 1. 任务与范围

核对 `docs/` 与用户已确认决定的差异，按主指南「工作四」逐项区分「已同步」「需改写」「待决定」。完整阅读：`phase-04-decisions.md`、`report-05.md` §8/§9、`report-05-build-misc.md`、`report-06-siril.md` §3、相关源码与测试；`docs/` 在整理后按现行页面复核。

## 2. 结果

### 2.1 主帧与图像结果类型固定（已确认，与原文档冲突）

- **用户决定**：素材入库后主帧与图像结果类型固定，不允许互相转换；类型选错需重新导入（`log.md` 方案与决策，2026-12-06）。承接 Feature：[主帧与图像结果类型入库后固定](../../feature/2026-11-22_主帧与图像结果类型入库后固定/log.md)。
- **当前实现**：`attributes.role` 仍允许主帧与图像结果双向转换，界面只提供主帧用途下拉、不提供角色控件；已有校准主帧记录时须先改用途才能改角色（`astrophoto/assets/catalog/service.py` 的角色更新路径）。
- **处置**：`docs/modules/assets.md` 已把原句拆为「已确认目标」与「当前实现」，并链接 Feature；接口改为拒绝互转属独立实施，不在本阶段改业务代码。**已同步（文档层面）**。

### 2.2 离线或浏览器不可用时经 MCP 提交工作流（待决定）

- **旧 L1 需求**：允许在浏览器离线时经 MCP 直接提交已保存工作流或 API 格式快照。
- **当前实现**：`workflow_run` 只接受在线主图目标，不接收文件路径或内联快照；浏览器离线不影响已提交任务的宿主执行（`mcp/src/astrophoto_mcp/tools/workflow.py:65`、`frontend/src/host/canvasBridge.ts:121`）。
- **证据与决定**：`phase-04-decisions.md` 未包含该方向；第五阶段也未关闭。**待决定**：是否保留独立于在线画布的提交入口。`docs/modules/workflow.md` 与 `docs/README.md#跨模块待核对项` 均标为待核对，不写成已实现或已放弃。

### 2.3 预览 S11/S12 的刷新语义（原记录自相矛盾）

- **原文**：S11 写「失败时保留上次结果并显示失败状态、可用现有刷新按钮重试」；S12 写「界面没有手动刷新按钮」。
- **实现**：Siril 共用单图预览（`extension/siril/frontend/SingleImagePreview.tsx:96,196-201`）自动刷新，失败态提供重试入口，工具栏没有手动刷新按钮；声明式文件/文件夹来源预览（`frontend/src/features/nodes/preview/declaredPreview.tsx:99`）另有手动刷新。
- **处置**：改写 S11 为「失败态重试入口，不是工具栏手动刷新按钮」，并在关键变化记录更正；S12 保持。**已同步（记录层面）**，未新增交互决定。

### 2.4 其他差异复核

| 项 | 现状 | 结论 |
| --- | --- | --- |
| 1/16 档位与统一预览倍率 | 现行档位上限 1/8；AutoStretch、反双曲正弦拉伸与声明式预览未持久化倍率 | 文档标「已确认未实现」并链接 [预览倍率与快速预览](../../../completed/feature/2026-12-06_预览倍率与快速预览/log.md)；**已同步** |
| 单节点内触发正式处理 | 前端无单节点提交，只有文件类节点运行入口 | 同上，标已确认未实现；**已同步** |
| 拍摄组合与设备预设 | 预设已实现；拍摄组合未实现 | `docs/modules/equipment.md` 状态表链接 [拍摄组合与设备预设](../../feature/2026-12-06_拍摄组合与设备预设/log.md)；**已同步** |
| MCP 单包、状态分离、更新卸载后重启生效 | 实现与文档一致 | `docs/modules/mcp.md` 保留；**已同步** |
| 版本窗口半开区间、`0.46.1` 判 `unsupported` | `astrophoto/host/compatibility.py` 与文档一致 | `docs/modules/diagnostics.md#版本与支持范围` 保留；**已同步** |
| HTTP 数量口径 149 / 134 / 77 / 73 / 4 | 从 `inventory.json` 实测：http 149（siril 15）、MCP 分类 73 | `docs/api/README.md` 保留；**已同步** |
| 节点接口双轨（2 个公共声明 / 64 个 `NodeDefinition`） | 与 `docs/development.md#节点接口` 一致 | 目标「全部迁移、不保留长期双轨」链接 [节点接口单轨迁移](../../refactor/2026-12-06_节点接口单轨迁移/log.md)；**已同步** |
| `fits.emptyFolder` 词条缺失 | `tests/packaging/test_frontend_translation_keys.py` 仍失败，HEAD 既有 | 未修；见 `report-06.md` 未完成事项 |
| 真实宿主、真实 Siril、MCP 客户端、Manager 装/卸 | 均未执行 | 各模块「状态与未完成项」标未验收；**已同步（未验收口径）** |

## 3. 需要用户决定的问题

1. 是否把素材属性接口改为拒绝主帧与图像结果互转（已确认目标的落地实施）。
2. 是否保留浏览器离线时的 MCP 工作流提交入口。
3. 18 个「暂缓」Siril 规格是否解除暂缓（同时影响 49 个节点的需求状态标签，见 `report-06-siril.md` §4.3 D2）。
4. `fits.emptyFolder` 缺口是否在本阶段外单独修复并补中英文词条。

## 4. 未覆盖范围

- 未逐条重跑 `report-05*.md` 的全部差异条目，只复核了上述 4 组与文档整理直接相关的项。
- 未修改业务代码；类型固定、离线提交与暂缓解除都只到文档/记录层面。
- 未验证真实宿主中的任何行为。

## 5. 执行披露

本报告由主 Agent 执行；原分配的 V6 子 Agent 因 `429 rate_limit_error` 失败且无产出。模型 `opencode-go/deepseek-v4.1-flash`，会话推理等级 `max`。
