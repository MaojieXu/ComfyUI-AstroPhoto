# 选中分支的 Atom 事件与离线汇总

[返回流程](../SKILL.md) · [离线汇总器](../scripts/atom_report.py) · [证据核对](evidence.md)

## 操作粒度

仅在[选中分支](tree.md)到达末端时，按这里的格式核对调用与事件。每次循环保留真实区间，只有合计时不要均摊。未展开的业务阶段仍保留在性能树中。离线末端排名不能用作下一轮下钻队列。

- `np.save` 在项目调用处计 SERIALIZATION。遇到项目自有 Writer 回调，另记内部 FILE_WRITE。同一执行流上扣除整个回调区间，留下的是调用自身成本，未拆的外部时间不能命名为某个库内部算法。
- `await run_blocking_work(...)` 可以分别观察提交、工作线程实际执行和调用侧恢复。有提交与开始证据才能标队列等待。工作结束到调用侧恢复可能包含调度、探针和事件循环。没有更细证据就保留边界名称，不把等待归为线程 CPU。
- 浏览器从 fetch 到响应头是客户端 HTTP 往返。后端执行与该区间重叠，观察记录分流展示。自动化点击、界面可操作、首个可见行、动画帧按实际信号区分。时钟误差大于间隔时标明先后不确定。
- 记录失败、取消和截断，确认探针没有改变调用参数、输入精度、执行顺序或成功条件。

## 调用点清单与核销

按当前选中目标核对本层实际调用、回调、上下文管理器与清理。可再拆的自有操作交给下轮选择。只追到项目 `src/` 自有实现，外部调用只计项目边界。未形成独立证据的区间注明缺口。

例如选中 `with database.write()` 后可分辨项目管理的连接获取、事务开始、提交和释放。内部 SQL 执行完成只证明 SQL 区间可测。不得将外层剩余时间归给第一条 SQL 或数据库锁。

原始事件旁保存 `boundaries.json`。执行前从选中范围的源码列清单。执行后用分支结果、请求数、循环边界、任务交接等独立证据填预期次数。不能从已采集条数反推分母。无记录且无法确定是否执行时省略 expected，保留待查。每个调用点由 `name + location` 唯一标识，多个同名调用点用稳定名称区分。位置用项目相对路径及行列。仅在实际路径核销、动态目标和回调均经人工复核后填写 `reviewed: true`。

| kind | 判断依据 | 报告 |
|---|---|---|
| ATOMIC | 单个自有源码末端操作，无内部子项 | 计入排名 |
| EXTERNAL | 单个外部调用边界，回调本项目时另行展开 | 扣除同流回调后参与排名 |
| SCOPE | 只用于组织已完整拆解的同流子项，剩余时间为零 | 保留层级 |
| OBSERVER | 自动化、观察客户端往返或跨流等待窗口 | 单列，不当成项目耗时 |
| COMPOSITE | 自有实现仍含可拆分操作 | 记录缺口 |
| UNATTRIBUTED | 未识别、遗漏或无独立测量证据 | 记录缺口 |

下面只演示回调关系。Writer 若仍有自有实现，标为 COMPOSITE，按选择结果后续展开。

```json
{"reviewed":true,"sites":[
  {"name":"save","location":"matrix.py:56","kind":"EXTERNAL","expected":1,"reason":"一次外部序列化调用，已核对子调用"},
  {"name":"write","location":"staging.py:150","kind":"EXTERNAL","expected":1,"reason":"样例只有一次写入"}
]}
```

- `reason` 记录源码或路径证据、不能拆分的原因或明确的测量缺口。未走分支填 `expected: 0` 并列依据，禁止编造耗时。多个循环按真实次数核对。缺失清单、未登记事件、次数不符、有子项的自有末端或无法解释的父级剩余时间均阻止完整结论。
- `kind` 表示拆分状态，`type` 表示用途，`status` 表示执行结果。禁止用观察窗口替代项目分支。汇总器只能比对清单与记录，不能证明源码清单本身穷尽。必须结合源码与实际动态路径复核。

## 主 Type 字典

每条记录选择一个最贴近操作用途的主类型。所属模块、调用者和技术栈单列。已知用途的外部调用优先使用对应类型。不同原因不能准确区分时用 EXTERNAL 或 UNATTRIBUTED 并说明边界。

| 范围 | 类型及含义 |
|---|---|
| 数据与计算 | COMPUTE 算法，MEMORY_ALLOC 分配，MEMORY_COPY 复制，DATA_CONVERT 像素类型和字节序，DATA_LAYOUT 形状及布局，SERIALIZATION 编解码，VALIDATION 业务校验 |
| 文件 | FILE_READ 读，FILE_WRITE 写，FILE_SYNC 刷新与同步，FILE_METADATA 元数据，FILE_MANAGEMENT 打开、关闭、建目录、发布等 |
| 数据库 | DB_READ 查询，DB_WRITE 修改，DB_TRANSACTION 事务开始、提交、回滚 |
| 通信与调度 | HTTP 请求响应，IPC 进程间交接，SCHEDULING 任务提交与调度，QUEUE_WAIT 队列等待，LOCK_WAIT 锁等待，ASYNC_WAIT 异步完成与恢复，INITIALIZATION 启动及初始化 |
| 前端与其他 | UI_STATE 状态处理，UI_RENDER 绘制，UI_WAIT 界面等待，AUTOMATION 测试工具，EXTERNAL 不透明外部调用，UNATTRIBUTED 未归属区间 |

## 可复用的离线输入

每个 Flow 的每个 Epoch 使用[独立目录](workflow.md#状态与产物)。适配现有探针并保留原始证据，输入中不要带令牌、SQL 实参或用户隐私。下例仅示意格式。

`epoch.json` 的 `wall_ns` 为端到端时长。`conditions` 只放比较所需的不变量，如输入规模和类型、版本环境、缓存、探针版本、起止、精度、并发和输出口径。变化中的源码版本、时间、日志路径单列。校验通过时设 `verified`，采集无截断且覆盖所声明边界时设 `complete`。缺项不能默认通过。

```json
{"epoch":"001","flow":"import","wall_ns":1200000,"conditions":{"input":"fixture-A","mode":"atom-v1","warmup":0,"end":"row_visible"},"verified":true,"complete":true}
```

`events.jsonl` 每行一个实际区间。时钟以本 Flow 起点为零，单位整数纳秒，按左闭右开记录。末端不得超过 wall_ns，跨界事件另存原始值并标注切片。首次接入先将不同计时器映射到同一参考时钟，保存标定信息。无法可靠对齐的保留各自时序，不能强作因果排序。

```jsonl
{"id":"1","stage":"store","module":"matrix","name":"save","type":"SERIALIZATION","location":"matrix.py:56","pid":10,"tid":3,"lane":"worker","start_ns":0,"end_ns":1200000,"status":"ok","critical":"yes"}
{"id":"2","stage":"store","module":"staging","name":"write","type":"FILE_WRITE","location":"staging.py:150","pid":10,"tid":3,"lane":"worker","start_ns":200000,"end_ns":900000,"status":"ok","bytes":4096,"link_id":"asset-1"}
```

- `id` 在 Flow 内唯一。操作定义按 Type、Stage、模块、稳定操作名区分。位置写调用点，行号变化不影响聚合。多个不同调用点要分别决策时使用不同操作名。循环序号放在事件 ID 中。
- `pid + tid + lane` 标识独立执行流。协程交错时按任务区分。浏览器不暴露系统 ID 时使用明确标注的逻辑标识。跨流通过 `link_id` 关联，不跨流扣时。区间重合但不包含时先核实任务归属。同起止的父子按父在前提供。可选 `parent_id` 仅指定同流直接父级，缺省由区间推断。
- `bytes` 只记录实际可量的逻辑字节，缺测留空。父子别重复申报相同传输。`status` 成功用 ok，其他为非成功。`critical` 用 yes、no、unknown，默认 unknown。人工核对因果链，汇总器不从事件耗时猜测阻塞关系。
- `uncovered_ms` 是所有轨道都无事件的区间。即使为零，也不能证明内部全部有归属。另列未归属事件、自动化和嵌套观察成本。跨流累计自身时间可以超过用户等待。

## 离线生成

从仓库根运行，目录名替换为已采集样本。可选 `--previous` 只读上一有效轮。不要把两轮输出指向同一目录。重复调用只更新当前目录下的报告，不执行业务。

```powershell
$report = '.agents/skills/performance-analysis/scripts/atom_report.py'
..\..\.venv\Scripts\python.exe $report .artifact/performance/epoch-001/import
..\..\.venv\Scripts\python.exe $report .artifact/performance/epoch-002/import --previous .artifact/performance/epoch-001/import
```

1. `timeline.csv` 保留全部事件，按起点升序，同起点外层在先。total_ms 含子调用，self_ms 扣除同流直接子区间并集。
2. `type_summary.csv` 及以下排名只取核对通过的 ATOMIC 和 EXTERNAL。按类型累计 self_ms 降序。bytes 是已知字节合计，total_ms 包含嵌套，不能当作用户等待。
3. `type_details.csv` 按类型排名分组，组内按操作累计自身时间降序。max_self_ms 和 avg_self_ms 分别是本轮单次最大和平均自身耗时。
4. `hotspots.csv` 跨类型按同一口径排序。按模块和关键路径判断可控性。结合 `summary.json` 的 wall_ms 和错误数阅读。
5. `diff.csv` 首轮 no_baseline。条件不符标 incompatible，错误、缺测或未验证标 unverified。可比时先列 wall，再列操作匹配、增减、耗时和调用量差值，本轮减上轮。操作消失与漏采要回查原始记录。

另附 `coverage.csv` 逐项列出预期次数、实际次数、归属和问题。`summary.json` 的 `verified` 对应业务结果，`complete` 对应声明的采集范围，`uncovered_ms` 表示时间空白，`atom_complete` 对应源码核销。原始记录不足时只给局部排名，缺清单时排名留空。不补跑。

只有汇总、排队无法定位或时钟缺失时列出缺口。外部实现内部不属于核销范围。
