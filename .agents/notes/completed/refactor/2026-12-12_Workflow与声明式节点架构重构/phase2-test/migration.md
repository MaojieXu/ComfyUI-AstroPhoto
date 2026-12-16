# 旧断言承接

[计划](plan.md) · [测试矩阵](test-matrix.md)

| 原位置 | 新判断 | 保留的检查 |
| --- | --- | --- |
| test_status_api.py | 等待 V3 主动开库完成后才测试显式 open | 重复装配、路由冲突、权限、通知、日志和关闭 |
| test_storage_api.py | 非空目录自动进入 waiting_user，无须先调开库 | 原目录逐文件不变，状态接口仍可诊断 |
| test_library_unavailable.py | 指引等待自动启动 | 仍返回 INSTANCE_UNAVAILABLE |
| BundleBoundary、SidebarNavigation | setup 首次 GET 生命周期，显式重试才 POST | 首次未就绪不发业务请求，面板卸载后页面继续观察 |
| StorageLifecycle | 模拟 document.hidden 与 persisted pageshow，正确提供倍率设置 | 恢复后立即查询，通知不重复、设置共享 |
| TaskPanel、AssetsLibrary | 在测试装配页面级追踪，销毁侧栏和结束页面分开 | 取消、上传恢复、失败和多语言通知 |
| ImportSettings | 经过图序列化和队列响应建立 prompt_id 关联，executing 传节点编号 | 无、错误和多个回执不沿用旧任务也不重发 |
| NodeComponents | 登记组件归属，允许一个临时重试控件和一个恢复控件 | 重连只恢复一次、节点删除后丢弃回包 |
| SourceSync | 保留缺失名称并提示 | 不静默缩小交付集 |
| InspectorLayout、CommonNodePreview | 有数据时验证分隔条，等待异步对照实际挂载 | 键盘边界、双图及请求数 |
| tests/setup.ts | 每个用例结束释放页面会话和编辑器 | 通过延迟导入避免提前加载被模拟的 workflowCache |

未更改默认跳过策略。原生执行器保留 5X、4X、18、13、64，增加 101 和恢复后的 18。
