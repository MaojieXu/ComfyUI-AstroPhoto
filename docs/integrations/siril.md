# Siril 软件集成

本文负责 Siril 的外部软件适配、进程与集成边界；用户处理、预览和结果语义由[Siril 领域](../domains/siril.md)定义，HTTP 行为由[HTTP 契约](../api/http/contracts.md)定义。目标版本、受控命令、软件验证或进程资源生命周期变化时同步本文与相应实现和测试。

`extension/siril/command_table.py` 提供 Siril 1.4.5 命令表及目标版本。`software.py` 管理 CLI 的发现、配置和验证状态，`cli.py` 负责验证可执行文件身份和运行受控进程。`commands.py`、`session.py` 和 `processing.py` 管理受控会话及正式处理，`previews.py` 管理候选作业。Bundle 挂接 `nodes/` 中的 V3 节点、HTTP 路由及界面。实际可执行能力取决于本机二进制及构建。

后端只调用已验证的可执行路径和已定义的操作，验证参数并使用隔离工作副本；不接受 Agent 提供的任意 shell 命令。可选脚本与工具路径按部署配置受限，详情见[Siril 领域](../domains/siril.md)。候选使用 Cache 租约，正式处理在 Workspace 验证和发布，原始文件不以写模式打开。

Windows 上的 AutoStretch 首个预览通过原生 Siril CLI 生成。预览服务通过标准输入串行执行受控命令，每次生成 FITS 后关闭进程中的当前图像。若 Siril 的 Python 环境已准备好，后台工作进程可在首个原生候选计算期间启动。后续符合条件的预览用 Sirilpy 读取整图的像素条带，通过本地共享内存生成显示图。Siril 继续保存完整 FITS，队列和下游等结果保存并校验后才获得文件路径。其他命令及系统沿用各自的处理入口。 [Siril 无界面模式](https://siril.readthedocs.io/en/stable/Headless.html)

AutoStretch 手动预览在 Siril 拉伸前准备 float32 输入。1/2 和 1/4 使用面积重采样。相同源文件版本及倍率可复用一份受缓存预算约束的准备文件。显示图遵循 FITS 行序，缺省时按底行在前处理。共享显示缓冲受大小限制，更大的预览可由原生路径生成同尺寸 PNG。 [FITS 图像缩放约定](https://docs.astropy.org/en/stable/io/fits/usage/image.html#scaled-data)

Siril 版本或文件身份变化后，服务按新配置准备工作进程。用户取消时回收工作进程，下一次请求可用原生 CLI 并重新准备内存路径。新参数替代旧请求时，已开始的命令可完成当前回执，过期预览不发布。服务关闭时回收进程和隔离配置目录。Windows 宿主突然退出时，对应作业句柄关闭，内存工作进程及其子进程随之结束。Sirilpy 环境未就绪时使用原生 CLI。 [Windows 作业对象](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects)

如果宿主环境未配置 D-Bus 会话地址，Windows 常驻预览进程使用自己临时目录里的独立地址，避免启动时等待桌面会话总线。已配置的地址由预览进程继承。 [D-Bus 会话地址与自动启动](https://dbus.freedesktop.org/doc/dbus-specification.html#message-bus-types-login)

`pyscript` 仅接受宿主环境变量 `ASTROPHOTO_SIRIL_PYTHON_SCRIPTS` 中的绝对脚本路径，清单按系统路径分隔符分隔，经 `file_path` 连接。`ASTROPHOTO_SIRIL_STARNET` 指定 StarNet 可执行文件，`ASTROPHOTO_SIRIL_STARNET_WEIGHTS` 指定可选权重，`ASTROPHOTO_SIRIL_ASTROMETRY` 指定 Astrometry.net 安装目录。

调用取消、超时或检查失败时，适配器尝试终止并回收子进程；清理失败保留原错误并记录诊断，没有原错误时清理失败继续传播。进程终止失败不等于进程已退出；跨平台强杀后的进程树清理不能从模拟测试推断。已发布结果的恢复标记清理失败时保留结果及待清理状态，不为清理而重做处理。

官方参考：[Siril 1.4.5 发布与源码](https://siril.org/download/2026-10-28-siril-1-4-5/)。软件由用户独立安装，验证按[测试分层](../development/testing.md)区分替身和真实 CLI。
