# Siril 命令用法折叠

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动 Feature，待决定（登记表建议 active-需用户界面验收）。现行 Siril 节点没有命令用法折叠区，需确认目标是否仍成立。
- 目标：历史目标：Siril 节点内的命令用法用统一线条箭头折叠控件展开，保留命令文本与前置条件。
- 当前进度：静态核对：共享折叠控件存在（`frontend/src/shared/DetailAccordion.tsx:7-15`，使用 Reka Collapsible 与线条箭头），但 `extension/siril/frontend` 内无 DetailAccordion 引用；词条 `siril.catalogue.usage`、`siril.catalogue.requirements` 无调用方；比较面板只剩 `description` 信息提示（`Inspector.tsx:205`）。Siril 设置页的安装说明仍用该控件（`SirilSettings.tsx:254`）。
- 剩余工作：先确认命令用法折叠区是否仍属目标，再决定恢复或同步文档。
- 待决定：命令用法 + 前置条件折叠区是否仍需保留，或已被比较面板 description 信息提示取代。

## 当前需求

- R1：Siril 节点内的命令用法沿用项目统一的线条箭头折叠控件，命令文本及前置条件由 Siril Bundle 提供（历史 DEV 的 R15；历史 PRD 无独立条目）。
- 约束：折叠控件的视觉与键盘语义统一，不自绘箭头。

## 方案与决策

- 决策（历史）：以已确认的 DetailAccordion 替换旧原生 summary，并限制 Siril 样式不覆盖设计系统按钮的背景与状态（历史 DEV 的 R15）。
- 来源：历史 Feature「前端宿主能力对齐」（2026-11-27 归档）的 R15 需求与 R15 两条验证台账；以下内容属历史记录，不是现行决定。

## 验收场景

### S1：Siril 节点上屏后展开命令用法（关联 R1）

- 前置条件：画布含 Siril 节点（现行节点已无命令用法折叠区）。
- 操作与输入：按 Enter 展开命令用法并移开焦点。
- 预期结果：统一线条箭头折叠控件展开命令文本与前置条件；折叠后焦点位置合理；不覆盖设计系统按钮样式。
- 当前验证：未执行且载体缺失：现行节点无法展开该折叠区；`ScientificNodes.test.ts` 本轮未运行（历史台账称曾通过）。
- 未覆盖项：前端实际渲染；`docs/architecture/frontend.md:71` 仍声称节点内命令用法使用折叠控件，与现状不一致。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-11-27_Siril命令用法折叠/log.md`｜按 feature-lifespan 六章节建档，承接单一场景的需求与验收。
- 证据：node-preview-classic.png、node-preview-dark-zh.png 共 2 张历史截图已丢失。
- 设计系统不变式文档 `DESIGN_SYSTEM.md` 只在 SC-L9-01 的 Feature 内保存，本场景仅按名引用。
- 相关长期契约：`docs/architecture/frontend.md:71`（Siril 命令用法行，需按现状更新）。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：从归档 Feature「前端宿主能力对齐」中拆出本单一场景并建档；控件替换的载体在现行节点已不存在，无法验收；按待决定保留为活动项。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-27_Siril命令用法折叠` → `completed/feature/2026-11-27_Siril命令用法折叠`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：共享 `frontend/src/shared/DetailAccordion.tsx` 仍在用，但 `extension/siril/frontend` 内无该控件引用，命令用法折叠区不存在。
- 已完成与证据：本文件记录静态核对结论。
- 未完成与遗留：目标是否仍成立待确认；现行节点无折叠区
- 未执行验证：前端用例与真实宿主未执行
- 承接：后续承接待定（目标待确认）
