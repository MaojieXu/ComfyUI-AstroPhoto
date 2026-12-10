# 单选适配保留单项禁用

## 当前状态

- 归档状态：暂缓（2026-12-08，按用户要求批量整理）。下列状态与进度为暂缓时的记录。
- 状态：活动 / 未验证。
- 目标：下拉单选使用项目内 vendor 适配版，支持逐项禁用与空值语义保留；异步加载后触发器文字属 `2026-11-27_异步选项到达后触发器文字`。
- 进度：`frontend/src/shared/ComfySingleSelect.tsx` 包装 `frontend/src/vendor/comfyui/single-select/SingleSelect.vue`；适配版来自 ComfyUI Frontend v1.59.1，`vendor/comfyui/README.md` 记录来源与保留理由。
- 剩余工作：确认设备/素材表单中「历史值已不可用」项的禁用显示与空值提交语义在当前版本成立。
- 待决定：适配版随宿主设计系统能力演进何时退回官方组件，需要后续评估，不在本场景内。

## 当前需求
- R1：设备与素材表单的单选项支持 per-option `disabled`，不可用项可见但不可选（已确认，前端对齐期决定）。
- R2：历史引用的值在选项中缺失时显示可识别的缺失文案，不静默丢弃（已确认）。
- R3：空值与「未选择」语义保持不变，提交时不被替换为第一个选项（已确认）。

## 方案与决策
- 保留 `vendor/comfyui` 而非直接依赖设计系统版：设计系统 1.2.0 缺少 per-option `disabled`、`contentClass` 与触发器文本修复（历史决策，2026-12-05 复核仍成立）。
- `ComfySingleSelect.tsx` 只做 props 归一化（`value`/`options`/`onChange`）与 `compact`/`invalid` 展示，不复制上游行为（历史决策）。
- 搜索分支的处置属另一场景：见 `2026-12-05_删除单选适配未用搜索分支`。

## 验收场景

### S1：不可用项与历史缺失值（关联 R1、R2）
- 前置条件：设备或素材表单曾引用相机/预设，该引用目标已删除或不可用。
- 操作与输入：打开单选下拉，查看该项；尝试选中；清空选择后再次打开。
- 预期结果：不可用项以禁用样式出现且不可选；缺失值显示缺失文案；清空后显示空态而不自动回填第一项。
- 当前验证：未执行。原因：本轮只读调查；静态阅读 `ComfySingleSelect.tsx:1-20` 与 `vendor/comfyui/single-select/types.ts` 确认 `disabled` 与空值类型存在。
- 未覆盖项：真实宿主键盘展开、主题下的禁用对比度、屏幕阅读器朗读。

## 影响文件
- 2026-12-06｜新增｜.agents/features/paused/bugfix/2026-11-27_单选适配保留单项禁用/log.md｜拆出的单一场景记录。
- 2026-12-06｜无代码变更｜frontend/src/shared/ComfySingleSelect.tsx、frontend/src/vendor/comfyui/single-select/*｜仅记录现状。
- 2026-12-07｜拆分｜.agents/features/paused/bugfix/2026-11-27_异步选项到达后触发器文字/log.md｜原 S2（异步选项到达后触发器文字）迁出为独立场景。

## 关键变化

- 2026-12-08：按用户要求批量暂缓。保留上列进度、未完成事项及验证证据，后续按相关 Feature 的承接决定恢复。
- 2026-12-06：由归档 Feature `2026-11-27-02-frontend-host-alignment` 与 `2026-12-05-06-frontend-architecture` 的「不可替换判据」拆出。判定未验证：无当前版本执行证据。
- 2026-12-07：第七阶段场景粒度复查，S2（异步选项到达后触发器文字）迁出为 `2026-11-27_异步选项到达后触发器文字`；本条只保留不可用项、缺失文案与空值语义，验证状态保持未执行。

## 归档记录（2026-12-10）
- 归档日期与去向：2026-12-10，`paused/bugfix/2026-11-27_单选适配保留单项禁用` → `completed/bugfix/2026-11-27_单选适配保留单项禁用`。归档前状态：暂缓（2026-12-08 批量整理后未继续）。
- 与原目标的关系：vendor 单选适配仍是现役实现：`frontend/src/shared/ComfySingleSelect.tsx` 包装 `frontend/src/vendor/comfyui/single-select/SingleSelect.vue`。
- 已完成与证据：本文件记录适配来源（ComfyUI Frontend v1.59.1）与 vendor README 的保留理由。
- 未完成与遗留：设备/素材表单中「历史值已不可用」项的禁用显示与空值提交语义未复核
- 未执行验证：组件用例与真实宿主未运行；本次归档只读核对文件存在
- 承接：后续承接待定
