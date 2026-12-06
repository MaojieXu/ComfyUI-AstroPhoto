---
name: comfy-frontend
description: 设计、实现或验收 AstroPhoto 的用户可见前端；优先复用目标版本 ComfyUI 宿主能力和设计系统。
---

# ComfyUI 前端开发

仅讨论时不改代码。沿用用户已确认的方案；新界面或实质变化先提交方案并取得确认。主 Agent 负责前端设计、文案与实现；用户自行预览真实宿主界面。遵循 [AGENTS.md](../../../AGENTS.md) 和[前端架构](../../../docs/architecture/frontend.md)。

## 按场景查找

项目宿主为 ComfyUI 0.46.0、Frontend 1.59.6。根据当前需求读取：

- **表单、选择、菜单、树、弹窗、帮助或反馈：**[官方组件路由](references/components.md)。
- **节点 Widget、端口、侧栏、宿主通知、执行或图像预览：**[宿主界面路由](references/host-ui.md)。

先查对应官方组件或宿主接口，再查路由中的项目实例；优先复用宿主原生控件、项目已有适配和已安装设计系统的公开组件。仅在现有能力不满足需求时自定义。

## 实现

- 节点控件参考 [fitsSource.tsx](../../../frontend/src/features/nodes/sources/fitsSource.tsx)、[mountWidget.ts](../../../frontend/src/host/mountWidget.ts) 和 [domWidgetMounts.ts](../../../frontend/src/host/domWidgetMounts.ts)；挂载时同时处理卸载、监听器、请求和资源释放。
- 单选参考 [ComfySingleSelect.tsx](../../../frontend/src/shared/ComfySingleSelect.tsx)；通知参考 [notify.ts](../../../frontend/src/host/notify.ts)。只在相关场景复用，先核对参数和限制。
- 样式限定作用域，沿用宿主主题；检查当前变更涉及的焦点、禁用、弹层与错误状态。

## 构建与验证

前端开发先检查当前工作树是否已有监听构建：有则复用，否则启动 `pnpm -C frontend watch`；确认构建成功。监听产物已更新时不重复 build。启动和重启步骤见[开发与验证](../../../docs/development/setup-and-testing.md)。

```powershell
pnpm -C frontend typecheck
pnpm -C frontend exec vitest run tests/components/SourceSync.test.ts
```

按改动选择必要检查，测试路径替换为实际相关文件。Python 节点或后端改动按仓库规则安全重启目标宿主。Feature 记录实际验证及未覆盖项；说明是否需要刷新或重启，用户负责界面预览，不把源码或模拟测试当作真实界面验收。
