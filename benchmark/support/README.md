# 公共基准支撑

本目录只存放被两个以上基准复用的数据生成、测量、统计和报告逻辑，不是性能测量层。统一约定见[基准总览](../README.md)。

当前公共模块：

- `experiment.py` 负责[自动化实验](../README.md#自动化实验)的预算、续跑和工作树核对，`experiment_report.py` 汇总各阶段耗时、计数、热点与不确定性。
- `common.py`：环境信息、单调计时、RSS 采样、分位数汇总和报告写入。
- `runtime.py`：临时生产应用、真实 HTTP 路由和 Streamable HTTP MCP listener 的启动。
- `equipment.py`：设备样本、筛选/排序/分页场景和结果核对。
- `scenario.py`、`reporting.py`：场景契约、统一运行元数据、JSON/Markdown 汇总、报告比较和路径脱敏。
- `media.py`、`async_bridge.py`：隔离媒体运行时、同步/异步基准驱动。
- `profiler.py`：保留 600 行以内的 Profiler 核心与稳定 API；按职责拆分到：
  - `profiling_sql.py`：SQLAlchemy 事件、参数脱敏、按表/动作/事务汇总和结果消费；
  - `profiling_futures.py`：线程池提交、启动、完成、等待和 future 关联；
  - `profiling_files.py`、`profiling_astrophoto.py`：OS 文件原语、生产文件边界、HTTP/MCP/Service 节点；
  - `profiling_views.py`、`profiling_trace.py`：自身时间/调用链聚合与 Event JSON 序列化；
  - `trace_compare.py`：多份代表性 Trace 的差异摘要；
- `self_test.py`：嵌套/并行时间、Future 等待、SQL 按表、`StopIteration`、文件阶段、热点排行、输出冲突和可比性自测。

`benchmark/coverage/` 是 M06 独立分母与报告，不放入 `support/`，因为它读取正式注册、装配和页面清单而不是通用测量工具。

## 可以放入

- 可重建的合成数据生成器和样本参数
- 媒体样本构造器、随机种子和尺寸/帧数校验
- 单调时钟、RSS 采样和阶段计时工具
- 多轮结果的中位数、分位数和波动统计
- 环境信息采集与 JSON/Markdown 报告输出

## 不应放入

- 只为单个实验使用的辅助函数
- 生产算法的第二份实现
- 具体 Software 的样本、节点或夹具
- 报告、数据集、截图等临时产物

实验脚本必须调用实际业务入口；`support/` 只减少重复的测量和构造代码。公共辅助工具不得保存隐藏的全局数据库、路径或宿主状态，每个实验都应使用独立临时目录。
