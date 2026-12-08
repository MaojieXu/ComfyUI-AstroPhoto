# 来源节点异步素材控件

## 当前状态

- 状态：活动 Feature，待用户界面验收（2026-12-06 建档）。
- 目标：文件/文件夹来源节点的异步素材下拉与路径输入使用项目单选适配加设计系统 Input/Button，保留异步查询、缺失占位与双入口。
- 当前进度：静态核对：`frontend/src/features/nodes/sources/fitsSource.tsx:18-21` 引入 Button/Input/ComfySingleSelect；`:98` 素材单选；`:111-114` 路径输入与浏览按钮；`:38,65,83` 缺失占位与提示；`:181,207` 以 `addDOMWidget` 挂载自定义控件。
- 剩余工作：运行 `SourceSync.test.ts`、`SourceLabels.test.ts`；在真实宿主复核缺失素材、Nodes 2.0 与极窄节点。
- 待决定事项：无。

## 当前需求

- R1：保留异步素材查询、缺失项、路径选择和重试，组合使用项目单选适配及设计系统 Input、Button；原生 Widget 无法表达异步素材与路径双入口（历史 DEV 的 R8）。
- 约束：长名截断且下拉箭头可见；节点控件尺寸与释放由扩展管理。

## 方案与决策

- 决策：保留自定义 DOM Widget 而不强改原生 Widget，因异步素材与路径双入口无法用原生控件表达（历史 DEV 的 R8）。
- 组件替换按已安装设计系统版本核对（历史本地基线为 ComfyUI 0.46.0 / Frontend 1.59.6），不新建包装层，业务状态与键盘语义由原页面维护。
- 来源：历史 Feature「前端宿主能力对齐」（2026-11-27 归档）的 R8 需求与 R8 两条验证台账；以下内容属历史记录，不是现行决定。

## 验收场景

### S1：文件或文件夹来源节点的素材与路径控件（关联 R1）

- 前置条件：画布含文件来源或文件夹来源节点，素材库有已登记素材。
- 操作与输入：打开素材下拉并选择、手动输入路径并确认、模拟素材缺失后重试。
- 预期结果：下拉为项目单选适配、路径为设计系统 Input 加 Button；异步查询与缺失占位保留；长名截断且箭头可见。
- 当前验证：未执行。本轮未启动宿主、未运行 `SourceSync.test.ts`；静态依据 `fitsSource.tsx:98,111-114`、`docs/architecture/frontend.md:64`。
- 未覆盖项：文件夹来源、缺失素材、Nodes 2.0、极窄节点、中文暗色。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/2026-11-27_来源节点异步素材控件/log.md`｜按 feature-lifespan 六章节建档，承接单一场景的需求与验收。
- 证据：source-light-en.png、source-dark-zh.png、source-folder-nodes2.png、source-missing.png 共 4 张历史截图已丢失。
- 设计系统不变式文档 `DESIGN_SYSTEM.md` 只在 SC-L9-01 的 Feature 内保存，本场景仅按名引用。
- 相关长期契约：`docs/architecture/frontend.md:64`（节点控件行）。

## 关键变化

- 2026-12-06：从归档 Feature「前端宿主能力对齐」中拆出本单一场景并建档；实现成立但本轮无测试运行与真实宿主验收。
