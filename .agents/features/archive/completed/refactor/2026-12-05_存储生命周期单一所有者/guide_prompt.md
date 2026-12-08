# 前端存储生命周期单一所有者验收指南

用户确认核对并补齐组件测试。先阅读 `AGENTS.md`、feature-lifespan skill、相关前端开发规则、[本 Feature 日志](log.md)、[数据目录主线](../../feature/2026-12-07_重新设计AstroPhoto数据目录搭建方式/log.md)和[开库顺序 Feature](../2026-12-05_开库顺序与业务加载/log.md)。

## 工作与验收

1. 核对 `Sidebar.tsx`、`SettingsPage.tsx`、`StorageLifecyclePanel.vue`、`useStorageLifecycle.ts` 和现有 `StorageLifecycle.test.ts`、`StorageLifecyclePanel.test.ts`、`SidebarNavigation.test.ts`，确认生命周期控制器的创建、传递、轮询和销毁。
2. 复用现有组件测试设施，补齐用户操作路径：挂载侧栏，进入设置 → 存储，验证侧栏与设置页面板共享生命周期状态及状态变化；进入设置页不产生第二套生命周期轮询。按现有轮询周期计数，区分正常周期请求、显式刷新和其他业务或任务请求。
3. 核对恢复、重建由同一生命周期控制器协调，并在现有覆盖不足时补充有意义的断言。开库请求顺序由关联 Feature 承接。
4. 数据根固定于用户目录，更新本 Feature 中过时的整库搬迁描述。检查其他动作和状态的现行契约，发现需要产品决定的冲突时记录证据并交用户决定。
5. 运行受影响的组件测试及项目要求的前端检查。组件测试、真实宿主和用户界面预览分开记录。前端可见交互若需修改，按项目 `AGENTS.md` 和 comfy-frontend skill 的确认与实施规则处理。

## 交付

更新 `log.md` 的验收结果、影响文件与关键变化，在本目录写独立交付报告，列出执行命令、结果和未覆盖项。满足完成条件时按 skill 移入 `archive/completed/refactor/`，检查并更新受影响链接；存在验收缺口时保留活动状态并说明原因。真实界面需用户预览确认。
