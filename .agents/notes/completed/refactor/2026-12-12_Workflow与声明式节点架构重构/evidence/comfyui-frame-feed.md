# ComfyUI 0.46.0 持续输出调研

2026-12-13 · 宿主 `ComfyUI-0.46.0`，Git `a277b5bf213e8a44fa34817b7770b54f86ef4cea`。以下文件行号相对该宿主根目录。核实范围为本机源码和隔离 CPU 探针。

[需求与决策](../log.md) · [实时节点设计](../03-engineering/06-live-and-planetary.md) · [运行流程](../02-flows/02-node-preview.md#实时会话与完成产物)

**结论。** 一次普通节点调用在返回结果后交付各个输出。运行中可以多次更新界面。若希望每收到一个相机文件就更新叠加，既可以显式迭代，也可以交给持久运行的 Software 会话。仅注册一个 FRAME_FEED 类型不会改变调度器。

## 源码证据

| 宿主入口 | 核对结果 |
| --- | --- |
| `comfy_execution/graph.py:145–181,204–211,292–325,372–377` | 强依赖增加下游阻塞计数。调度器只选择计数为零的节点。上游完成后被移出待执行集合，才释放依赖 |
| `execution.py:164–194,632–634,814–830` | 下游按上游节点和插槽读取缓存。成功路径写入 CacheEntry 后才 complete。PENDING 只撤回本次调度 |
| `execution.py:252–358,476–489,577–585` | 列表按已知数量映射和合并。异步任务未完成时放入等待集合，完成后再取 result。独立分支可继续，依赖分支仍等待 |
| `comfy_api/latest/_io.py:133,1857–1871,1897–1904,2510–2538` | io.Custom 能声明自定义类型。NodeOutput 提供结果、UI、扩图和阻断信息。has_intermediate_output 用于缓存及重发 UI。输出节点决定哪些分支会被执行 |
| `execution.py:352–419,596–634` | 返回值解析处理完整结果和子图。没有逐次消费 Python 生成器并重新调度下游的分支。自定义对象可以作为单个值传给理解它的消费者 |
| `comfy_extras/nodes_loop.py:10–104,195–233,339–389` | StartLoop 先构造确定的迭代序列，复制循环体并串接依赖。EndLoop 在结束时交付末项或累计值。可将单次曝光与一次累计置于循环体内 |
| `main.py:337–389,630`、`execution.py:747–750` | 默认启动一个 prompt_worker，当前 prompt 的 execute 返回后才继续处理队列。execute 通过 asyncio.run 执行，跨 prompt 的任务不能只依附该临时事件循环 |
| `comfy_api/latest/__init__.py:35–82`、`comfy_execution/progress.py:161–231` | 当前节点可多次 set_progress，并向声明相应能力的客户端发送预览图。此路径不会调用下游节点 |
| `server.py:1400,1502–1528` | send_sync 将事件线程安全地放入发送队列。publish_loop 负责发送。适合低频 UI 通知 |
| `execution.py:466–474,780–805` | 可复用的节点结果会被缓存。设备启动应有明确的新请求，普通重算不应重启设备，已结束会话也不能因缓存命中而冒充正在运行 |

项目已有自定义事件参照为 `src/astrophoto/host/events.py:6` 与 `src/frontend/src/host/libraryChanges.ts:20`。扩展装配与清理可参考 `src/astrophoto/host/extension.py:45,123–157`。当前装配只支持一个处理扩展，跨软件接入要结合 R1、R9 另行验证。

## 实测记录

使用宿主自己的 Python 和 `--cpu`，单独进程注册临时 V3 节点。经 `validate_prompt` 校验后调用同一个 `PromptExecutor`，缓存为 CLASSIC。使用内存事件接收器替代真实客户端，预览能力置为开启。帧由三个整数模拟，预览用 3 × 3 测试图片。以下为实际顺序，省略初始化的零进度。

### 1 异步上游返回列表

上游每次调用 set_progress 并等待 10 ms，最终返回含 1、2、3 的列表，插槽设置 is_output_list。下游是普通单值消费者。

```text
shot1 progress1 preview
shot2 progress2 preview
shot3 progress3 preview
return
consume1 consume2 consume3
```

运行中收到 3 次预览通知。消费者首次执行在上游返回之后。

### 2 自定义端口传一次队列对象

Source 返回一次 asyncio.Queue。Subscribe 节点进入后启动模拟生产任务，在同一个节点函数内循环等待并累加。常规下游收到最终和 6。

```text
return_handle subscribe
shot1 stack1 shot2 stack2 shot3 stack3
end consume6
```

证明一次传引用可以让一个已启动的消费者持续工作。此例的生产和消费共享一次 prompt 的生命周期。缓存、取消、多订阅和长期任务仍需单独处理。

### 3 原生 StartLoop 与 EndLoop

使用宿主原生节点，simple 模式 3 次，关闭迭代缓存，开启结果累计。循环体是 Shot → Stack，循环外再接 Consume。

```text
shot0 stack0 shot1 stack1 shot2 stack2
consume0 consume1 consume2
```

循环体内部能够拍一张、处理一张。循环外等待全部完成。探针只验证调用顺序，未做真实图像累计。实际累计还需传递上轮状态或引用同一台累加器。

### 4 会话独立于 prompt

Configure 通过自定义类型传一次会话描述，Start 终端节点先启动消费者再启动生产者，返回后会话由独立线程持有。第一帧累计后用同步信号暂停生产，执行器运行另一张普通图。随后允许第二、三帧继续。

```text
descriptor started start_prompt_done
emit1 add1 other_prompt_done
emit2 add2 emit3 add3 final
```

第二个 prompt 在同一执行器中成功消费值 9。证明会话状态可跨 prompt 存活，真实宿主队列、浏览器 WebSocket、设备控制、重连、真实 FITS 和多小时稳定性尚待实测。

## 方案取舍

| 方案 | 使用场景 | 主要成本 |
| --- | --- | --- |
| StartLoop → 单帧拍摄 → 累计一步 → EndLoop | 固定张数且允许串行 | 当前 prompt 持续占用 worker。前一张处理慢会影响下一张曝光节奏 |
| 自定义端口传会话引用，消费者在 execute 内等待 | 短时、有明确结束条件的采集 | 消费完成前仍占用当前 prompt。流结束、取消与缓存需要自己处理 |
| 短启动图 + Software 后台会话 + 完成结果读取（建议） | 长曝光、多小时导星、拍摄与叠加独立停止 | 要提供状态回读、有效订阅、停止清理和正式结果的再次读取 |

### 建议的最小实现

1. 保留方案 B 的连接形态。Capture 输出的 FRAME_FEED 在启动图里只交付一次来源描述。LiveStack 读取描述并配置消费者。两者都只声明工作。显式启动端点负责提交一次启动请求，单独拍摄也可只提交来源。普通排队与重绘不能隐式发出设备指令。
2. 使用 Software 的长期运行环境持有会话。先准备接收者，再开始曝光。一个来源和一个消费者即可先验证，无须先引入通用消息中间件。每次文件关闭并可读后，发送运行编号、帧号和路径。若处理落后，保留待处理文件引用或显式报告拒绝。界面可跳过中间刷新。
3. 运行进度通过 Feedback 对外提供。短任务用 set_progress；跨 prompt 的会话用命名事件通知节点刷新，按运行编号读取最新状态及所需图片。标明当前节点与运行，避免把后台消息归到恰好正在执行的其他 prompt。Agent 和前端共用同份状态。断线后先回读。
4. 停止叠加只释放该订阅。拍摄结束后消费完剩余已交付帧，再完成累加。会话状态区别于启动图是否完成。结束后的目录和结果图由独立结果读取节点按运行编号与结果版本返回，再交给普通工作流。需要自动继续时另行设计一次明确的后续提交。
5. 先用两个合成 FITS 来源模拟同一帧重复、慢消费者和正常停止，再核对重连、清理、读回版本与宿主队列可用性。尚未确认 FRAME_FEED 作为公开类型或任何新增控制接口。
