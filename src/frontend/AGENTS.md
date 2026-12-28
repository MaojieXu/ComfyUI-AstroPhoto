# 前端开发入口

继承[全局权限](../../AGENTS.md)。按[任务分级](../../docs/frontend/architecture.md#任务分级)确定影响面，复杂改动遵循[前端实施](../../.agents/skills/implementation/SKILL.md#前端实施)。

## 写代码前

- 对照[现有归属](../../docs/frontend/architecture.md#先找现有实现)。宿主事件与 API 归 host，HTTP 机制归 api，身份、重连、草稿保护归 runtime。模块只访问其他模块公开入口，禁止嵌套 features、空层、转发文件和新增依赖豁免。
- 按[页面复用矩阵](../../docs/frontend/components.md#页面复用矩阵)确定共享原因与业务例外。先对照认可的完整交互，再选公共组件。用户指定官方基准或缺少范例时核对 [ComfyUI 源码与适配](../../docs/frontend/components.md#官方源码复用与适配)，保留来源及可访问性。旧版仅参考。
- 同步治理组件、Props、Emits、Composable、翻译、重复状态与请求。共享媒体传输归 [api/media](src/api/media/)，客户端解析外部响应。复用批量接口和已有取消、迟到响应保护。按[运行时](../../docs/frontend/runtime.md#资源变更与草稿恢复)核对草稿、资源释放及重连。

## 宿主界面

- 保留已确认导航，按能力限制操作。复用[字段说明](../../docs/frontend/components.md#表单字段说明)、[公共滚动区域](../../docs/frontend/design.md#公共滚动区域)、[树行](../../docs/frontend/components.md#资源树行对齐)和[工具栏](../../docs/frontend/components.md#资源工具栏)。分页排序在查询端完成。
- 区分加载、空结果和失败。[操作反馈](../../docs/frontend/design.md#工作台通知与操作反馈)归操作持有者，通知通过 [useHostNotifications](src/host/notifications.ts)，禁止页面自建 Toast 或 API 统一弹窗。单页样式就地维护。
- 按[组件选择速查](../../docs/frontend/components.md#组件选择速查)优先复用宿主和公共组件。简单确认走宿主 `dialog.confirm`，复杂确认和任务详情用 `ResourceDialog`，任务进度用 `ProgressBar`，磁盘与缓存用量用 `CapacityBar`。遵守[弹窗、任务进度与容量规范](../../docs/frontend/design.md#弹窗任务进度与容量)。已有组件能满足时禁止页面另写同类实现，有缺口先核对能否扩展公共组件。

## 测试与收尾

- **默认持续构建。** 获准修改当前前端运行源码、样式或翻译时，先核对本工作树的 Vite 命令、项目路径及输出目录，有监听直接复用，确认没有时按[启动指南](../../docs/dev-host.md#日常开发启动)启动 pnpm watch 并在交付后保持运行，无需重复向用户申请。构建监听不包含测试监听。仅文档、只读、测试专改不主动启动。用户要求暂停或指定其他方式时遵循最新指令。
- 集中核对最终修订的构建结果，已有对应产物不重复 build。监听不可见时先核实进程归属，不并发写同一输出目录。监听失败先查原因，确认无写入者且确需交付时才单次构建，说明持续更新状态。用户自行刷新，不自动操作页面，不重启 ComfyUI。 提交时同步 `js/main.js`、`js/assets/main.css`。

按[前端验证矩阵](../../docs/frontend/architecture.md#前端验证矩阵)合并定向 lint、类型与必要产物核对。只有获准联调才验证实例、端口、数据根和实际加载资源，不替换其他实例的产物。
