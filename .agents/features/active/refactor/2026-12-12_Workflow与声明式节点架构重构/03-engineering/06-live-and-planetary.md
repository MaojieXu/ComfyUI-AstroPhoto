# 03.6 方案 B 示例 · 实时拍摄、导星与行星摄影

[需求与决策](../log.md) · [端口对象](02-node-definition.md#端口方案比较) · [运行流程](../02-flows/02-node-preview.md#实时会话与完成产物) · [节点线框](../04-frontend/03-live-and-planetary.md) · [调研依据](../evidence/astronomy-software-survey.md)

按 Q17、Q19，八个模块分别导出 NODE，声明对象只保存定义，实例值从 ctx 取得。节点构建操作，Software 管理执行与资源。**本期 Feedback 仅预留可选声明**，反馈写入、订阅、显示和读取均为[未来示例](../deferred/feedback.md)。具体接口、设备接入和宿主可行性待验证。

## 公共约定

R3 的特殊策略在此以 `execution` 演示。会话由 Software 持有，策略声明描述启动和消费方式。下列 `Accumulate` 示例由后台会话接收一次来源引用，在内部持续累计。具体类名和设备接入仍为候选。

| 声明 | 谁使用 | 示例 |
| --- | --- | --- |
| Input / Output | 下游可连接的业务数据 | 目录、视频、质量排名文件、叠加图 |
| Parameter | 用户或 Agent 可编辑并随草稿保存的设置 | 曝光秒数、滤镜、采集 ROI、保留比例 |
| Component | 控件和展示，通过对象绑定 | Slider、RectSelector、Preview、Progress、TimePlot |
| Feedback（本期仅预留声明） | 运行中可观察的值，可供界面或 Agent 读取 | 已保存帧数、最新画面、导星误差、实际帧率 |
| RunControls（候选） | 对当前节点实例发出明确的启动和停止请求 | 拍摄、持续叠加、导星、录制 |

**运行约定草案。** 长任务在显式启动时调用一次 backend。示例中的 env.execute 可替换为软件自定的接口。适配器提供本次运行的标识、反馈、停止入口和最终结果。声明中的反馈 ID 对应本次运行发布的数据。控件重绘、读取状态、展开预览和普通工作流重算均不会启动设备。运行期间编辑的设置默认用于下一次启动，当前生效值单独回读。设备选择来自节点注册时所属 Software 给出的可用设备。

**实时连线候选。** [宿主源码与探针](../evidence/comfyui-frame-feed.md)表明普通端口只能在节点完成后交付。建议 FRAME_FEED 只传一次来源描述，由 Software 会话持续交付完成帧，每条携带运行编号、帧号、时间与已写完的路径。界面可限频查看最新画面，叠加订阅仍需逐帧处理或报告拒绝原因。

**以下示例的宿主映射。** 实时示例中的最终文件输出表达业务产物。若采用后台会话，启动图只返回运行编号或配置引用，完成后的 folder、result 和 video 由独立的结果读取节点在后续执行时交付。原生输出槽无法在启动图结束后追加结果。Guide 的 Feedback 可独立持续刷新。

## 会话引用与完成结果交接

Q18 当前倾向。启动图的 Capture 只返回一次 `frames = Output("frames", "FRAME_FEED")`。LiveStack 读取该引用并登记订阅。显式启动动作先准备消费者，再启动拍摄。运行中由 Software 在同一会话内按次序交付已写完的文件。字段与名称为示意。

```python
@dataclass(frozen=True)
class FrameFeed:
    session_id: str
    source_id: str

@dataclass(frozen=True)
class FrameReady:
    sequence: int
    path: str
    timestamp: float
```

结果交接有三种选择。A 让启动工作流等待任务结束，期间占用执行器。B 建议由独立读取节点按运行编号获取完成产物。C 在任务结束时自动提交后续工作流，需要额外调度。交接方式待确认。

```text
启动图    Capture ── FRAME_FEED ──→ LiveStack
后期图    CaptureResult(run_id) ── FOLDER_PATH ──→ Filter ──→ Stack
          LiveStackResult(run_id) ── IMAGE_PATH ──→ Denoise
```

## 1 深空拍摄 · capture.py

一次运行拍摄同一滤镜的一组曝光。多目标调度、自动聚焦、导星与叠加分别组织。曝光单位为秒。扩展示例可另绑定滤镜参数，独立换镜由相应节点执行。温度作为可读取的反馈，按需加入显示组件。

```python
"""Capture an exposure sequence."""

from astrophoto.workflow import (
    Feedback, NodeDefinition, NumberField, Output, Parameter, Preview,
    Progress, RunControls, Select, Session,
)

def capture(env, camera, exposure, gain, count):
    operation = build_capture(camera, exposure, gain, count)
    return env.execute(operation)

frames = Output("frames", "FRAME_FEED")
camera = Parameter("camera", "Camera")
exposure = Parameter("exposure", "Float", default=60.0)
gain = Parameter("gain", "Int", default=100)
count = Parameter("count", "Int", default=30, min=1)
latest = Feedback("latest", "IMAGE_PATH")
saved = Feedback("saved", "Int")
temperature = Feedback("temperature", "Float")
viewer = Preview(latest)

NODE = NodeDefinition(
    node_id="AstroPhotoCapture",
    outputs=(frames,),
    parameters=(camera, exposure, gain, count),
    feedback=(latest, saved, temperature),
    components=(
        Select(bind=camera), NumberField(bind=exposure), NumberField(bind=gain),
        NumberField(bind=count), RunControls(), Progress(value=saved, total=count), viewer,
    ),
    execution=Session(),
    backend=lambda ctx: capture(ctx.env, ctx[camera], ctx[exposure], ctx[gain], ctx[count]),
)
```

进度条的目标张数取自本轮启动快照。曝光第 13 张、已保存 12 张时，进度仍为 12/30。文件写完才发布完成帧。按 Q18 方案 B，结束后由 CaptureResult 读取已保存的图像目录。提前停止时显示实际数量和终止状态，部分产物经确认后再用于正式下游处理。

## 2 实时叠加 · live_stack.py

```python
def live_stack(env, feed, method):
    return env.execute(build_live_stack(feed, method))

source = Input("source", "FRAME_FEED")
method = Parameter("method", "Combo", options=("mean", "sum"), default="mean")
result = Output("result", "IMAGE_PATH", preview=True)
current = Feedback("current", "IMAGE_PATH")
accepted = Feedback("accepted", "Int")
rejected = Feedback("rejected", "Int")

NODE = NodeDefinition(
    execution=Accumulate(source),
    node_id="AstroPhotoLiveStack",
    inputs=(source,), outputs=(result,), parameters=(method,),
    feedback=(current, accepted, rejected),
    components=(
        Select(bind=method), RunControls(), Counter(accepted), Counter(rejected),
        Preview(current, result, default=current),
    ),
    backend=lambda ctx: live_stack(ctx.env, ctx[source], ctx[method]),
)
```

显式启动时先建立订阅，再接收帧。示例从第一帧开始。已接收 12 张，接受 10 张，拒绝 2 张，当前累计图对应第 10 次有效更新。相同运行的同一帧只计一次。尺寸或 binning 改变时暂停纳入并提示开始新的累计。停止叠加只结束订阅，拍摄可以继续。最终图写完后 result 可连到降噪。没有有效帧时显示原因。

## 3 导星 · guide.py

以已连接并完成配置的导星软件为前提。星图上可选择锁定星，空值表示自动选星。导星强度只在当前算法和适配器支持时开放。下例省略由软件管理的校准步骤。

```python
def guide(env, profile, position, ra_gain, dec_gain):
    return env.execute(build_guiding(profile, position, ra_gain, dec_gain))

profile = Parameter("profile", "GuideProfile")
field = Feedback("field", "IMAGE")
star = Parameter("star", "Point", relative_to=field, default=None)
ra = Parameter("ra_aggression_pct", "Float", default=70.0)
dec = Parameter("dec_aggression_pct", "Float", default=80.0)
errors = Feedback("errors", "TimeSeries")
rms = Feedback("rms", "RmsSummary")
state = Feedback("state", "Status")
viewer = Preview(field)

NODE = NodeDefinition(
    execution=Session(),
    node_id="AstroPhotoGuide",
    inputs=(), outputs=(), parameters=(profile, star, ra, dec),
    feedback=(field, errors, rms, state),
    components=(
        Select(bind=profile), Slider(bind=ra), Slider(bind=dec),
        viewer, PointSelector(view=viewer, bind=star),
        RunControls(), Status(state), TimePlot(errors, series=("ra", "dec")),
        Metrics(rms, fields=("ra", "dec", "total")),
    ),
    backend=lambda ctx: guide(ctx.env, ctx[profile], ctx[star], ctx[ra], ctx[dec]),
)
```

启动前需要可选星的全视场导星图。只有星点小窗时，可显示星点跟踪，禁用全视场手选。锁定目标坐标与实时测得的质心分别保存。两条轴误差共享时间轴，RA、DEC、总 RMS 使用同一时间窗口和单位。像素尺度未知时标注 px。失星、稳定中、导星中和连接中断各有状态。此例只有反馈，宿主需提供可显式运行的终端节点入口。若拍摄流程需要等待导星稳定，另议如何连接稳定事件。

## 4 行星录制 · record_ser.py

```python
def record(env, camera, exposure_ms, gain, roi, duration_s):
    return env.execute(build_record_ser(camera, exposure_ms, gain, roi, duration_s))

camera = Parameter("camera", "Camera")
exposure = Parameter("exposure_ms", "Float", default=5.0)
gain = Parameter("gain", "Int", default=250)
sensor = Feedback("sensor", "IMAGE")
roi = Parameter("roi", "Rect", relative_to=sensor, default=None)
duration = Parameter("duration_s", "Float", default=90.0)
video = Output("video", "VIDEO_PATH", preview=True)
rate = Feedback("fps", "Float")
captured = Feedback("captured", "Int")
written = Feedback("written", "Int")
viewer = Preview(sensor)

NODE = NodeDefinition(
    execution=Session(),
    node_id="AstroPhotoRecordSER",
    inputs=(), outputs=(video,), parameters=(camera, exposure, gain, roi, duration),
    feedback=(sensor, rate, captured, written),
    components=(
        Select(bind=camera), NumberField(bind=exposure), NumberField(bind=gain),
        NumberField(bind=duration), viewer, RectSelector(view=viewer, bind=roi),
        RunControls(), Metrics(rate, captured, written),
    ),
    backend=lambda ctx: record(
        ctx.env, ctx[camera], ctx[exposure], ctx[gain], ctx[roi], ctx[duration],
    ),
)
```

相机 ROI 使用传感器坐标。显式应用 ROI 时复核硬件回读的实际区域、binning 和偏移。当前视图若已裁切，需要映射回传感器。录制帧率独立于 UI 刷新率。采集数减已写数可能包含缓冲中的帧，丢帧以测得的计数为准。文件关闭并确认可读后再交付 video。

## 5 行星质量评估 · rank_frames.py

```python
def rank_frames(env, video, destination):
    env.execute(build_frame_ranking(video, destination))

video = Input("video", "VIDEO_PATH", preview=True)
ranking = Output("ranking", "RANKING_PATH")

NODE = NodeDefinition(
    node_id="AstroPhotoRankFrames",
    inputs=(video,), outputs=(ranking,), parameters=(),
    components=(Preview(video), QualityPlot(source=ranking, video=video)),
    backend=lambda ctx: rank_frames(ctx.env, ctx[video], ctx.output_path(ranking)),
)
```

RANKING_PATH 为候选的排名文件路径。内容包含源视频修订、原始帧号、质量分和可用时的时间戳。点击排名第 1 的点可定位原始第 837 帧。它是下游筛帧的业务输入，质量曲线由组件从该文件绘制。无需引入 analysis 字段。

## 6 行星筛帧 · select_frames.py

```python
def select_frames(env, video, ranking, keep_pct, destination):
    env.execute(build_frame_export(video, ranking, keep_pct, destination))

video = Input("video", "VIDEO_PATH", preview=True)
ranking = Input("ranking", "RANKING_PATH")
keep = Parameter("keep_pct", "Float", default=20.0)
folder = Output("folder", "FOLDER_PATH", preview=True)

NODE = NodeDefinition(
    node_id="AstroPhotoSelectFrames",
    inputs=(video, ranking), outputs=(folder,), parameters=(keep,),
    components=(Slider(bind=keep), QualityPlot(source=ranking, video=video),
                Preview(folder)),
    backend=lambda ctx: select_frames(ctx.env, ctx[video], ctx[ranking], ctx[keep], ctx.output_path(folder)),
)
```

先核对视频与排名属于同一份录制。示例按用户的文件交付原则，将 10,000 帧中排名前 20% 的 2,000 帧导出到新目录。保留原始帧号与时间对应关系。改为 10% 时复用排名，再生成新的 1,000 帧目录。需要评估实际视频解码和磁盘开销。

## 7 行星局部配准 · planet_align.py

```python
def align(env, folder, reference, points, size, destination):
    env.execute(build_planet_alignment(folder, reference, points, size, destination))

folder = Input("folder", "FOLDER_PATH", preview=True)
reference = Input("reference", "IMAGE_PATH", preview=True)
points = Parameter("points", "Points", relative_to=reference, default=None)
size = Parameter("ap_size_px", "Int", default=48)
aligned = Output("aligned", "FOLDER_PATH", preview=True)
viewer = Preview(reference, aligned, default=reference)

NODE = NodeDefinition(
    node_id="AstroPhotoPlanetAlign",
    inputs=(folder, reference), outputs=(aligned,), parameters=(points, size),
    components=(
        viewer, PointsSelector(view=viewer, bind=points),
        NumberField(bind=size),
    ),
    backend=lambda ctx: align(
        ctx.env, ctx[folder], ctx[reference], ctx[points], ctx[size], ctx.output_path(aligned),
    ),
)
```

参考图由上游提供，可从已筛出的目录用单图选择节点取得。手动点位绑定明确的参考帧和图像坐标，翻页不重置参考帧。点位表示局部对齐窗口中心，窗口大小用原始像素。此例假设可独立导出配准后的帧，交付新目录。

## 8 整组叠加 · stack.py

```python
def stack(env, folder, destination):
    env.execute(build_stack(folder, destination))

folder = Input("folder", "FOLDER_PATH", preview=True)
result = Output("result", "IMAGE_PATH", preview=True)

NODE = NodeDefinition(
    node_id="AstroPhotoStack",
    inputs=(folder,), outputs=(result,), parameters=(),
    components=(Preview(folder, result, default=result),),
    backend=lambda ctx: stack(ctx.env, ctx[folder], ctx.output_path(result)),
)
```

Stack 处理输入目录中交付的全部图像。后续小波锐化单独消费 result。若软件在每个局部窗口内分别挑帧和合成，可能无法交付一份等价的整帧配准目录。此时须显式说明该软件的原生组合操作与本示例之间的区别，不能宣称已支持上述独立步骤。

## 运行数据样例

以下字段是概念示例，用于核对触发次数与来源，具体名称待定。

```json
{"run":"capture-01","frame":12,"filter":"L","exposure_s":60,"path":"D:/shoot/capture-01/L_0012.fit"}
```

```json
{"run":"guide-02","step":83,"unit":"arcsec","ra":0.32,"dec":-0.18,"rms":{"ra":0.44,"dec":0.33,"total":0.55},"window":50}
```

```json
{"video":"Jupiter_01.ser","revision":"v1","rank":1,"source_frame":837,"quality":0.98}
```

## 适配与验收边界

- [调研记录](../evidence/astronomy-software-survey.md)中的 ASIAIR、N.I.N.A. 和 PHD2 提供操作与反馈参考。PHD2 有可公开查询的事件和图像，完整导星控制能力需按设备及接口核对。
- FireCapture、SharpCap、AutoStakkert! 和 AstroSurface 提供行星流程参考。各程序能否单独导出排名、按点位运行和写出筛选帧，需按相应版本验证。以上为 AstroPhoto 的候选能力。
- 以上示例仅定义接口。硬件指令、实际软件接入、宿主运行方式、文件写入和实时订阅均待验证。
