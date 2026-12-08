# 素材筛选浮层按钮

## 当前状态

- 状态：活动 Feature，待用户界面验收（2026-12-06 建档）。
- 目标：素材筛选浮层内的筛选项与清除操作改用设计系统 Button，保留分组、计数、aria-pressed、持续选择与防穿透。
- 当前进度：静态核对：`frontend/src/features/assets/AssetFilterPopover.vue:19` 触发按钮，`:28` 每个选项为 Button（选中 primary、未选 secondary 并带 aria-pressed 与计数），`:32` 清除筛选，`:21` 防穿透遮罩，`:27` 分组用统一折叠控件。
- 剩余工作：运行素材库用例（`Library.test.ts`）；真实宿主复核极窄侧栏与上游同场景并排。
- 待决定事项：无。

## 当前需求

- R1：素材筛选浮层内的筛选项及清除操作使用设计系统 Button；分组、计数、复选式 aria-pressed、持续选择及外部点击防穿透保留；选中用 primary、未选用 secondary（历史 DEV 的 R14）。
- 约束：选择后浮层不关闭，支持连续筛选；Escape 关闭后焦点回到触发器。

## 方案与决策

- 决策：移除覆盖设计系统选项颜色和尺寸的旧规则，改用 Button 变体表达选中态（历史 DEV 的 R14）。
- 组件替换按已安装设计系统版本核对（历史本地基线为 ComfyUI 0.46.0 / Frontend 1.59.6），不新建包装层，业务状态与键盘语义由原页面维护。
- 来源：历史 Feature「前端宿主能力对齐」（2026-11-27 归档）的 R14 需求与 R14 验证台账；以下内容属历史记录，不是现行决定。

## 验收场景

### S1：素材页打开筛选浮层并连续选择（关联 R1）

- 前置条件：素材页有可用筛选分组与计数。
- 操作与输入：连续选择多个选项、取消一个、点清除筛选、按 Escape 关闭。
- 预期结果：选项为 Button 且 aria-pressed 与选中色正确；分组与计数保留；浮层不因选择关闭；Escape 后焦点回到触发器；外部点击不穿透。
- 当前验证：未执行。本轮未运行素材用例；静态依据 `AssetFilterPopover.vue:19-32`、`docs/architecture/frontend.md:35`。
- 未覆盖项：极窄侧栏、与上游同场景并排对照。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/2026-11-27_素材筛选浮层按钮/log.md`｜按 feature-lifespan 六章节建档，承接单一场景的需求与验收。
- 证据：filter-light.png、filter-dark-zh.png 共 2 张历史截图已丢失。
- 设计系统不变式文档 `DESIGN_SYSTEM.md` 只在 SC-L9-01 的 Feature 内保存，本场景仅按名引用。
- 相关长期契约：`docs/architecture/frontend.md:35`（素材筛选行）。

## 关键变化

- 2026-12-06：从归档 Feature「前端宿主能力对齐」中拆出本单一场景并建档；实现成立但无本轮测试与真实宿主验收。
