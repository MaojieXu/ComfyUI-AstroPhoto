# 节点预览操作按钮

## 当前状态

- 状态：活动 Feature，待用户界面验收（2026-12-06 建档）。
- 目标：节点预览的展开、比较、刷新、重置与取消改用设计系统 Button，清除覆盖外观的自绘样式，图标与业务状态保留。
- 当前进度：静态核对：`frontend/src/features/nodes/preview/NodePreview.tsx:3` 引入 Button，`:61-111` 为展开、比较、刷新、重置与排队中取消；覆盖按钮外观的自绘样式已清除（同文件无旧覆盖类）。
- 剩余工作：运行 `NodePreviewCancel.test.ts`、`CommonNodePreview.test.ts`；真实宿主复核窄节点与带图像状态。
- 待决定事项：无。

## 当前需求

- R1：节点预览的展开、比较、刷新、重置采用设计系统 Button，清除覆盖按钮外观的自绘样式，图标及业务状态保留（历史 DEV 的 R12）。
- 约束：比较视图本体保留；宿主内部 WidgetImageCompare 不能作为公开扩展组件导入。

## 方案与决策

- 决策：只替换按钮与外观，不替换比较视图——宿主内部比较组件依赖宿主节点状态且不覆盖本项目并排/缩放平移/键盘分割需求（历史 DEV 的 R12）。
- 组件替换按已安装设计系统版本核对（历史本地基线为 ComfyUI 0.46.0 / Frontend 1.59.6），不新建包装层，业务状态与键盘语义由原页面维护。
- 来源：历史 Feature「前端宿主能力对齐」（2026-11-27 归档）的 R12 需求与 R12 验证台账；以下内容属历史记录，不是现行决定。

## 验收场景

### S1：画布含 AstroPhoto 预览节点时的操作按钮（关联 R1）

- 前置条件：真实宿主 Classic 临时画布含 AstroPhoto 预览节点。
- 操作与输入：展开预览、打开比较、刷新、重置，并在预览进行中取消。
- 预期结果：四个动作为设计系统 Button；图标与业务状态（就绪/运行/取消中）保留；自绘外观覆盖不再生效。
- 当前验证：未执行。本轮未运行 `NodePreviewCancel.test.ts`、`CommonNodePreview.test.ts`；静态依据 `NodePreview.tsx:61-111`、`docs/architecture/frontend.md:68`。
- 未覆盖项：带图像状态、中文暗色、窄节点、Nodes 2.0。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/2026-11-27_节点预览操作按钮/log.md`｜按 feature-lifespan 六章节建档，承接单一场景的需求与验收。
- 证据：node-preview-classic.png 共 1 张历史截图已丢失。
- 设计系统不变式文档 `DESIGN_SYSTEM.md` 只在 SC-L9-01 的 Feature 内保存，本场景仅按名引用。
- 相关长期契约：`docs/architecture/frontend.md:68`（节点预览操作行）。

## 关键变化

- 2026-12-06：从归档 Feature「前端宿主能力对齐」中拆出本单一场景并建档；实现成立但无本轮测试与真实宿主验收。
