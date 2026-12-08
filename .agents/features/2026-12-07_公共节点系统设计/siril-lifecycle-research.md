# Siril 长驻调用与软件 extension 生命周期调研

## 范围与结论

2026-12-07 按用户要求检索公开资料，对照本仓库 Siril 实现；用户进一步提出由软件 extension 管理生命周期、内部适配软件。研究为静态资料和源码阅读，未安装依赖、运行 Siril、进行性能测试或真实宿主验收。现有方案的空闲超时与项目兼容性未证明。

## 公开方案

| 方案 | 证据与可借鉴内容 | 对 AstroPhoto 的限制和待验证项 |
| --- | --- | --- |
| [Siril 官方 CLI](https://siril.readthedocs.io/en/stable/Headless.html) | 官方支持脚本、标准输入和 `-p` 命令流；命令流报告 ready、状态、日志和进度。 | CLI 协议不替应用规定首次使用启动、空闲超时、多节点隔离或自动恢复；Windows 细节须按目标版本实测。 |
| [pySiril](https://siril.org/tutorials/pysiril/) | Siril 官方教程介绍的独立 Python 客户端，可由应用启动 Siril 并使用命名管道；[官方 Python 脚本文档](https://siril.readthedocs.io/en/stable/scripts/Python-scripts.html)说明它被 Sirilic 等应用使用。 | 另一个包，不是 Siril 内置 `sirilpy`；当前检索到的 [GitLab 发布页](https://gitlab.com/free-astro/pysiril/-/releases)可见 2023 年针对 1.2 的版本，未据此推断项目已停止维护或可兼容 1.4.5；自动空闲关闭、取消、Windows 多实例和兼容性未验证。 |
| [async-siril](https://github.com/KyleLeneau/async-siril) | 项目文档称支持 Python 3.12、Windows、Siril 1.4.0，并支持原始命令字符串。查阅 [siril.py](https://github.com/KyleLeneau/async-siril/blob/main/src/async_siril/siril.py)：使用 `--pipe`、等待 ready、解析命令状态，有显式 start/stop。 | PyPI 页面显示 0.4.0 于 2025-12-03 发布，GitHub 仓库当次查阅最新提交也为 2025-12-03；[event.py](https://github.com/KyleLeneau/async-siril/blob/main/src/async_siril/event.py) 使用 Windows 固定管道名，可能与同机其他实例冲突，需实际验证。未看到空闲超时或明确的任务并发串行化；命令等待、退出异常处理、取消与项目要求需进一步审核。不能凭 README 自报覆盖率断定成熟或可直接接入。 |
| [Siril 内置 sirilpy](https://siril.readthedocs.io/en/stable/scripts/Python-scripts.html) | Siril 启动 Python 脚本并由其与运行中的 Siril 通信；适合 Siril 内部脚本。 | 和由 AstroPhoto 启动/管理 CLI 的 pySiril 是不同调用方向。当前 `memory_preview.py`、`preview_worker.py` 已在特定 Windows 预览路径使用该方式；不是直接替代通用外部软件生命周期管理。 |

未检索到能直接证明任一现成库完整覆盖“按软件首次使用启动、加载指定环境、跨节点共享、空闲关闭、配置变更、取消和退出恢复”的方案。空闲关闭须按 AstroPhoto 需要设计，不能当成上述库现成功能。

## 与当前项目对照

- `extension/siril/resident_preview.py` 按 CLI 路径和指纹按需启动，使用 `-s -` 标准输入、锁串行化、标记识别完成，失败关闭，后续可重新启动；这是已有项目代码，并非官方 `-p` 状态协议。静态阅读未发现空闲自动关闭。
- `extension/siril/previews.py` 在 Windows 上持有该进程；Auto Stretch 预览和正式处理的某些路径可复用，且预览结果本身可能供正式执行复用。另有 `memory_preview.py` / `preview_worker.py` 路径。候选任务 TTL 与 CLI 空闲超时不是同一件事。
- 对其他软件不假设可以常驻、拥有同样命令协议，或共享同一个全局进程。软件可能需要一次性 CLI、特定配置或其他运行方式。

## Extension 层设计方向（用户提出，具体方案未确认）

```text
项目装配：发现并协调已注册 extension
  ├─ Siril extension：管理 Siril 进程、环境、命令通信与释放
  │    └─ 节点 run 写 Siril 脚本，使用其软件环境
  └─ 其他软件 extension：按软件自身协议实现对应生命周期
```

公共层仅定义应用确需使用的生命周期契约和关闭协调；每个 extension 持有自己的软件实例和资源，并适配启动、配置、执行和关闭。对具备复用价值的软件，extension 可以按首次使用启动、在空闲时关闭；不把 Siril 专用行为强加给其他软件。节点文件保留原生命令，公共系统不额外定义每个命令的 API。初始化与关闭必须与存储和宿主生命周期衔接，不能在模块导入时启动外部进程。

目标机制需覆盖：首批并发请求共享一次启动；运行中和等待中的任务不能被空闲关闭；按 CLI 路径、版本、配置等实际身份确定何时重启；脚本状态隔离及其工作目录；超时、取消、进程退出、残留子进程、资源清理和可观察错误。不能无条件重试可能已产生副作用的命令。空闲时间、环境配置范围及预览与正式执行资源关系均未确认。

## 下一步核对

1. 对照各候选包的目标版本源代码、依赖、许可证及维护状态；检查 Windows 多实例、配置注入、重启、取消、等待超时、子进程清理和工作目录隔离。
2. 先对现有 `ResidentPreview` 和正式/预览调用链做覆盖矩阵，再决定复用现有代码还是引入成熟库；满足需求的现有方案优先复用，不凭印象先写新框架。
3. 选择一个有代表性的长任务及 Auto Stretch，设计冷/热启动、重复运行与结果一致性测试；实际性能未测。当前无实施授权。
