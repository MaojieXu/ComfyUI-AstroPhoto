# 节点树书签按钮与图标

## 当前状态

- 状态：活动 Feature，待用户界面验收（2026-12-06 建档）。
- 目标：节点目录行的书签操作复用设计系统 Button 与宿主 pi-bookmark/pi-bookmark-fill，保留悬停/聚焦显示、按下态、持久化、失败处理与焦点恢复。
- 当前进度：静态核对：`frontend/src/features/nodes/NodeTree.tsx:3-4` 引入 Button 与 Tree，`:81-87` 书签 Button（aria-label、aria-pressed、disabled 与键盘阻断事件），`:88` 图标按已收藏切换 `pi pi-bookmark-fill`/`pi pi-bookmark`。
- 剩余工作：运行 `NodeCatalog.test.ts`；真实宿主复核中文暗色、窄栏与宿主原生节点列表并排对照。
- 待决定事项：无。

## 当前需求

- R1：节点树书签操作复用设计系统 Button 与宿主节点库的空心/实心书签图标；保留悬停/聚焦显示、按下状态、持久化及失败处理（历史 DEV 的 R20）。
- 约束：书签点击不得触发行选择或展开；写书签设置不得写入真实业务库以外的位置。

## 方案与决策

- 决策：用宿主可用的 pi-bookmark 图标族而不是自绘图标，目标宿主 CSS 已确认可用（历史 DEV 的 R20）。
- 组件替换按已安装设计系统版本核对（历史本地基线为 ComfyUI 0.46.0 / Frontend 1.59.6），不新建包装层，业务状态与键盘语义由原页面维护。
- 来源：历史 Feature「前端宿主能力对齐」（2026-11-27 归档）的 R20 需求与 R20 验证台账；以下内容属历史记录，不是现行决定。

## 验收场景

### S1：节点目录分类行悬停/聚焦显示书签按钮（关联 R1）

- 前置条件：侧栏节点目录已展开，存在节点行。
- 操作与输入：悬停与聚焦行、点击收藏、再次点击取消、从详情返回。
- 预期结果：书签为设计系统 Button，图标在空心/实心间切换，aria-pressed 与按下态一致；收藏写入成功或失败有反馈；焦点恢复。
- 当前验证：未执行。本轮未运行 `NodeCatalog.test.ts`；静态依据 `NodeTree.tsx:3-4,81-88`、`docs/architecture/frontend.md:70`。
- 未覆盖项：中文暗色、窄栏、宿主原生节点列表并排对照、真实书签持久化。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/2026-11-27_节点树书签按钮与图标/log.md`｜按 feature-lifespan 六章节建档，承接单一场景的需求与验收。
- 证据：node-bookmark-light.png、node-bookmark-filled.png 共 2 张历史截图已丢失。
- 设计系统不变式文档 `DESIGN_SYSTEM.md` 只在 SC-L9-01 的 Feature 内保存，本场景仅按名引用。
- 相关长期契约：`docs/architecture/frontend.md:70`（节点目录行）。

## 关键变化

- 2026-12-06：从归档 Feature「前端宿主能力对齐」中拆出本单一场景并建档；实现成立但无本轮测试与真实宿主验收。
