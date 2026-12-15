# PixInsight 实时预览与参数更新

2026-12-13 · [查看 Q9.5](../02-flows/02-node-preview.md#单-live-预览)。调研对象为 PixInsight 公开 PCL 模块和插件手册。以下为源码核对，未在 PixInsight 桌面端测量延迟。

## 已核实行为

1. 用户启用 Real-Time Preview 后，当前处理界面成为预览提供者。同一时刻有一个提供者。切换提供者会请求首幅图。更新还取决于目标视图、读锁和当前忙碌状态。[PCL RealTimePreview.h](https://gitlab.com/pixinsight/PCL/-/blob/64fd7fb2693f6e9987f44723cae85dd7287f7437/include/pcl/RealTimePreview.h#L71)
2. PCL 2.16.0 的 ChannelBlending 示例在参数变更时检查预览开关，对已有计算线程请求中止，启动 0.025 秒的单次定时器合并连续更新。该间隔用于调度，实际显示还需等待算法和渲染。[更新入口](https://gitlab.com/pixinsight/PCL/-/blob/64fd7fb2693f6e9987f44723cae85dd7287f7437/src/modules/processes/Sandbox/ChannelBlending/SandboxChannelBlendingInterface.cpp#L361) · [定时器](https://gitlab.com/pixinsight/PCL/-/blob/64fd7fb2693f6e9987f44723cae85dd7287f7437/src/modules/processes/Sandbox/ChannelBlending/SandboxChannelBlendingInterface.cpp#L566)
3. 若旧线程仍活动，定时器回调跳过重复启动。生成循环处理界面事件，发现原计算被中止且预览仍开启时，用最新参数重算。只有正常完成的结果才交给预览。关闭预览时停止计算并退出。[生成循环](https://gitlab.com/pixinsight/PCL/-/blob/64fd7fb2693f6e9987f44723cae85dd7287f7437/src/modules/processes/Sandbox/ChannelBlending/SandboxChannelBlendingInterface.cpp#L236) · [定时器回调](https://gitlab.com/pixinsight/PCL/-/blob/64fd7fb2693f6e9987f44723cae85dd7287f7437/src/modules/processes/Sandbox/ChannelBlending/SandboxChannelBlendingInterface.cpp#L452)
4. 处理模块可以声明是否需要重算。ChannelBlending 在没有有效通道调整时返回原图。SDK 还提供视图、区域、缩放等级等信息。[计算条件](https://gitlab.com/pixinsight/PCL/-/blob/64fd7fb2693f6e9987f44723cae85dd7287f7437/src/modules/processes/Sandbox/ChannelBlending/SandboxChannelBlendingInterface.cpp#L180)
5. PCL 2.15.0 的直方图模块在拖动期间处理鼠标移动，曲线与卷积也采用 25 ms 单次定时器。该版本用于说明具体模块实践。第三方 NoiseXTerminator 2 手册描述调参后经短暂延迟显示效果，实际等待因算法而异。[直方图拖动](https://gitlab.com/pixinsight/PCL/-/blob/7122c29e04ec6acf3825054f415b59ce5c83c9dc/src/modules/processes/IntensityTransformations/HistogramTransformationInterface.cpp#L2175) · [直方图定时器](https://gitlab.com/pixinsight/PCL/-/blob/7122c29e04ec6acf3825054f415b59ce5c83c9dc/src/modules/processes/IntensityTransformations/HistogramTransformationInterface.cpp#L3132) · [曲线](https://gitlab.com/pixinsight/PCL/-/blob/7122c29e04ec6acf3825054f415b59ce5c83c9dc/src/modules/processes/IntensityTransformations/CurvesTransformationInterface.cpp#L2313) · [卷积](https://gitlab.com/pixinsight/PCL/-/blob/7122c29e04ec6acf3825054f415b59ce5c83c9dc/src/modules/processes/Convolution/ConvolutionInterface.cpp#L970) · [RC Astro 手册](https://www.rc-astro.com/noisexterminator-2-ai3-user-manual-pixinsight/)

## AstroPhoto 已确认的方向

```text
修改参数 → 立即更新控件并标记旧结果失效
         ├─ 没有查看需求 → 等待展开或主动请求
         ├─ 实时预览开启 → 合并连续更新 → 计算最新请求
         └─ Agent 请求或手动刷新 → 复用命中或立即请求
计算中又发生变化 → 可取消时请求中止，否则仅保留最新待算请求
计算完成 → 核对目标、帧和计算版本 → 发布仍有效的结果
```

每张画布仅允许一个前端 Live 节点主动跟随参数变化，其他节点保留按需查看。当前活跃节点所依赖的上游可按需计算。昂贵的外部处理先评估取消成本，避免频繁重启。单次更新应合并相同的前端和 Agent 请求。旧结果不得覆盖 current 或改变 best。Agent 和手动请求独立于 Live。定时器间隔与资源并发上限待实测。
