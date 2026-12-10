# 比较帮助提示

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。

- 状态：活动 Feature，待用户界面验收（2026-12-06 建档）。
- 目标：比较面板标题与参数帮助改用设计系统 Tooltip，portal 层级限定在面板之上，保留键盘可达与说明文字。
- 当前进度：静态核对：`frontend/src/features/nodes/preview/Inspector.tsx:459-472` 的 `InfoTip` 用 TooltipProvider/Tooltip/Trigger/Content 与 `icon-[lucide--info]`，触发器 `role="img" tabindex={0}` 并带 aria-label；标题在 `:205` 使用，参数旁由 `SirilNodes.tsx` 复用同一组件。
- 剩余工作：在真实宿主复核 portal 层级与键盘聚焦显示；补专用用例或并入比较面板用例。
- 待决定事项：无。

## 当前需求

- R1：比较面板标题及参数帮助从浏览器 title 与文本符号替换为设计系统 Tooltip/Trigger/Content、Reka TooltipProvider 和宿主 Lucide info；portal 层级限定在比较面板之上，键盘聚焦与无障碍名称保留（历史 DEV 的 R26）。
- 约束：说明文字与参数帮助内容不变；Escape 先关闭提示再关闭面板。

## 方案与决策

- 决策：以 Tooltip 取代 title 属性，触发器保持可聚焦以支持键盘（历史 DEV 的 R26）。
- 组件替换按已安装设计系统版本核对（历史本地基线为 ComfyUI 0.46.0 / Frontend 1.59.6），不新建包装层，业务状态与键盘语义由原页面维护。
- 来源：历史 Feature「前端宿主能力对齐」（2026-11-27 归档）的 R26 需求与 R26 验证台账；以下内容属历史记录，不是现行决定。

## 验收场景

### S1：比较面板标题与参数旁的帮助图标（关联 R1）

- 前置条件：比较面板已打开。
- 操作与输入：用键盘把焦点移到帮助图标，再按 Escape。
- 预期结果：聚焦后显示 Tooltip 且层级在面板之上；说明文字与原帮助一致；Escape 先关闭提示，再按一次关闭面板。
- 当前验证：未执行，无专用用例；静态依据 `Inspector.tsx:205,459-472`、`docs/architecture/frontend.md:67`。
- 未覆盖项：真实图像依赖、中文暗色下的层级与对比度。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/paused/feature/2026-11-27_比较帮助提示/log.md`｜按 feature-lifespan 六章节建档，承接单一场景的需求与验收。
- 证据：inspector-tooltip-light.png、inspector-tooltip-dark.png 共 2 张历史截图已丢失。
- 设计系统不变式文档 `DESIGN_SYSTEM.md` 只在 SC-L9-01 的 Feature 内保存，本场景仅按名引用。
- 相关长期契约：`docs/architecture/frontend.md:67`（比较帮助行）。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。

- 2026-12-06：从归档 Feature「前端宿主能力对齐」中拆出本单一场景并建档；实现成立但无本轮测试与真实宿主验收。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/feature/2026-11-27_比较帮助提示` → `completed/feature/2026-11-27_比较帮助提示`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：帮助提示随比较面板迁到 `frontend/src/node_components/preview/Inspector.tsx`。
- 已完成与证据：本文件记录 Tooltip 结构与可访问触发器的静态核对。
- 未完成与遗留：新组件中的帮助提示文案与可访问名称未核对
- 未执行验证：真实宿主未预览
- 承接：同属前端重构承接范围
