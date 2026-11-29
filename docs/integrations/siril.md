# Siril 软件集成

本文负责 Siril 的外部软件适配、进程与集成边界；用户处理、预览和结果语义由[Siril 领域](../domains/siril.md)定义，HTTP 行为由[HTTP 契约](../api/http/contracts.md)定义。目标版本、受控命令、软件验证或进程资源生命周期变化时同步本文与相应实现和测试。

`extension/siril/command_table.py` 提供 Siril 1.4.5 命令表及目标版本；`software.py` 发现并验证服务器上的 CLI，`commands.py`、`session.py` 和 `processing.py` 管理受控会话及正式处理，`previews.py` 管理候选作业。Bundle 挂接 V3 节点、路由及界面。命令表驱动节点和目录，实际可执行能力还取决于本机二进制及构建。

后端只调用已验证的可执行路径和已定义的操作，验证参数并使用隔离工作副本；不接受 Agent 提供的任意 shell 命令。可选脚本与工具路径按部署配置受限，详情见[Siril 领域](../domains/siril.md)。候选使用 Cache 租约，正式处理在 Workspace 验证和发布，原始文件不以写模式打开。

`pyscript` 仅接受宿主环境变量 `ASTROPHOTO_SIRIL_PYTHON_SCRIPTS` 中的绝对脚本路径，清单按系统路径分隔符分隔，经 `file_path` 连接。`ASTROPHOTO_SIRIL_STARNET` 指定 StarNet 可执行文件，`ASTROPHOTO_SIRIL_STARNET_WEIGHTS` 指定可选权重，`ASTROPHOTO_SIRIL_ASTROMETRY` 指定 Astrometry.net 安装目录。

调用取消、超时或检查失败时，适配器尝试终止并回收子进程；清理失败保留原错误并记录诊断，没有原错误时清理失败继续传播。进程终止失败不等于进程已退出；跨平台强杀后的进程树清理不能从模拟测试推断。已发布结果的恢复标记清理失败时保留结果及待清理状态，不为清理而重做处理。

官方参考：[Siril 1.4.5 发布与源码](https://siril.org/download/2026-10-28-siril-1-4-5/)。软件由用户独立安装，验证按[测试分层](../development/testing.md)区分替身和真实 CLI。
