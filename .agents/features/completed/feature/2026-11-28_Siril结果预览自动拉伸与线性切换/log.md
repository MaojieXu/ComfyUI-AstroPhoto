# Siril 结果预览自动拉伸与线性切换

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：**活动 Feature（2026-11-28 需求登记，2026-12-06 重建）**。开关与后端显示参数已实现，真实宿主显示效果未验收。
- 目标：Siril 图像结果的预览可在自动拉伸与线性显示间切换，切换只影响显示，不改正式 FITS、不改下游输出；分析用剔除图默认线性。
- 范围：共用单图预览的显示参数（`display_auto_stretch`）与前端开关；不含快速预览、倍率与跨节点传递。
- 当前进度：后端作业带 `display_auto_stretch` 并传给 PNG 渲染；前端按钮写入节点属性并按属性恢复。
- 剩余工作：真实宿主中的显示差异、剔除图默认线性是否落实的核对。
- 待决定事项：剔除图「默认线性」是否需要按节点类型显式默认值（当前未找到对应实现）。

## 当前需求
- R1（已确认 2026-11-28 @chat1，PRD R34）：图像结果复用 AutoStretch 预览界面，可切换自动拉伸与线性显示；拉伸仅作用于预览，不能更改正式结果或下游输出。
- R2（已确认）：自动拉伸预览默认沿用 AutoStretch 参数；分析用剔除图默认线性显示。

## 方案与决策
- 显示参数随预览请求下发，不作为节点正式参数：`previews.py:68` 的 `display_auto_stretch: bool = True`，`:349` 作为关键字参数，`:392` 写入作业，`:540` 传给 PNG 渲染。
- 前端把开关写入 `node.properties.astrophoto_preview_auto_stretch`，重开工作流后按属性恢复（`CommonNodePreview.tsx:46,51`），按钮通过 `onDisplayAutoStretchChange` 回写（`:245`）。
- 影响：正式结果与 `result.fit` 不受开关影响；PNG 是显示产物，可重建。
- 来源为 2026-11-28 历史记录与本轮静态核对，不含新决定。

## 验收场景

### S1：切换只影响显示（关联 R1）
- 前置条件：节点已有正式结果，预览面板可打开。
- 操作与输入：在结果预览中切换「自动拉伸」与线性，比对正式 FITS。
- 预期结果：画面在自动拉伸与线性间切换；正式 FITS 字节与下游输出不变；开关状态随节点属性保存。
- 当前验证：**未执行**（本轮禁止 pnpm 与真实宿主，未运行 pytest）。静态依据：`frontend/src/features/nodes/preview/NodePreview.tsx:100-103`（开关按钮与 `displayAutoStretch` 状态）、`extension/siril/frontend/CommonNodePreview.tsx:46,245`（属性读写）、`tests/backend/test_preview_stretch.py:82` 的 `test_display_stretch_can_be_disabled_without_changing_fits` 断言关闭自动拉伸只影响 PNG；`frontend/tests/components/CommonNodePreview.test.ts` 断言切换后请求体 `display_auto_stretch` 由 true 变 false 且写回节点属性。
- 未覆盖：真实宿主的显示对比、批量节点与叠加节点多槽的剔除图默认线性（`astrophoto_preview_auto_stretch` 无按节点类型的默认值设置）。

### S2：剔除图默认线性（关联 R2）
- 前置条件：叠加节点已产出剔除图。
- 操作与输入：打开剔除图预览，读取初始显示模式。
- 预期结果：初始为线性显示，用户可切到自动拉伸。
- 当前验证：**未执行且未定位实现**。静态检索 `astrophoto_preview_auto_stretch` 只有 `CommonNodePreview.tsx` 的两处读取（默认 `!== false`，即默认开启自动拉伸），未见按剔除图或分析输出把默认改为线性。属 docs 与实现之间的缺口，未改代码。
- 未覆盖：真实宿主剔除图预览表现。

## 影响文件
- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-11-28_Siril结果预览自动拉伸与线性切换/log.md`｜按六章节重建该场景；无代码、docs、测试变更。
- 未改动：`extension/siril/previews.py`、`extension/siril/schemas.py`、`frontend/src/features/nodes/preview/NodePreview.tsx`、`extension/siril/frontend/CommonNodePreview.tsx`、历史归档目录。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-11-28：用户确认结果预览可切换自动拉伸与线性、且不影响正式结果（PRD R34）。
- 2026-12-06：从 `.agents/features/archive/2026-11-28-02-autostretch-node/`（PRD R34、`TEST.md:34` 的 R34 失败记录）提取本单一场景重建；判定活动：真实宿主显示未验收，剔除图默认线性未定位实现。
- 说明：本节出现的 `archive/2026-…` 路径为历史标识，原目录已按验收场景拆分后退出，不再是可访问路径。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-28_Siril结果预览自动拉伸与线性切换` → `completed/feature/2026-11-28_Siril结果预览自动拉伸与线性切换`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：预览自动拉伸开关与后端显示参数仍是现行预览能力。
- 已完成与证据：本文件记录后端作业带 `display_auto_stretch`、前端按节点属性恢复。
- 未完成与遗留：真实宿主显示效果未验收
- 未执行验证：宿主未验收
- 承接：后续承接待定
