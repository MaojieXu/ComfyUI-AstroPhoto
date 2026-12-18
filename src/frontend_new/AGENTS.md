# 新版前端开发入口

本文件覆盖前端实现、测试与配置，继承[仓库规则](../../AGENTS.md)的授权和验证边界。先看[架构与文件归属](../../docs/frontend/architecture.md)，命令见 [README](README.md)。正式工程由 ComfyUI 8188 加载 js_new/。

## 写代码前

1. 从用户操作定位所属页面、调用链、现有测试及当前契约。先查同类实现、宿主公开能力和 shared。能直接修改已有文件时不另建平行实现。
2. 判断归属。宿主事件和 API 在 host/，HTTP 机制在 api/，身份、重连、草稿保护在 runtime/。复用 Sidebar 的状态所有者。业务功能放在 features/<模块>/，不嵌套另一套 features。
3. 功能入口留在模块根。展示用 components/，有生命周期的流程用 composables/，业务请求用 services/，复杂共享解析用 schemas/，纯计算、规格、类型用 model/。目录按需建，不补空层或转发文件。
4. UI 先看 shared/ui 和 shared/components。官方适配按[复用规则](../../docs/frontend/components.md#官方源码复用与适配)留存来源。单个页面的样式留在组件内。
5. 业务模块不读取其他模块的内部状态。页面组合、临时示例的例外见指南。不能通过添加豁免绕过依赖错误。旧版与 reference 仅供阅读。

## 测试与收尾

- 实现旁放同名测试。纯逻辑用 *.test.ts，需 DOM 且未匹配组件规则时用 *.dom.test.ts，真实布局用 *.browser.test.ts。跨模块、宿主、公共辅助分别在 tests/integration、tests/e2e、tests/support。具体 Software 测试遵循仓库规则。
- 移动文件同步处理消费者、相邻测试和文档链接。核对 Vitest 环境、是否丢失收集、是否形成反向依赖或遗留临时实现。按授权运行 pnpm lint、相关类型和测试检查。纯前端更新优先复用 watch，不重启宿主。
