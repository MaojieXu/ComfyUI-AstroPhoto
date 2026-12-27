# X04 · PixInsight 通用适配能力

[返回需求总览](../../../README.md#x-软件与原生算法) · P0 · 部分实现 · 优化 · [第 1 轮 · WT03](../../../roadmap.md#第一轮-基础优化)

**前置**　[X01](../../../active/feature/2026-12-27_X01_SoftwareBundle与Adapter开发框架/plan.md)

**当前**　[PixInsight Worker](../../../../../src/astrophoto_software/pixinsight/adapter/scripts/request_worker.js)目前只接受 LRGBCombination。会话已支持 NPY 交换、默认 offscreen 后台启动、可配置超时及默认空闲 60 秒退出。

## 使用方式

为已确认可调用的原生 Process 增加受控分派。分别明确单视图、原地变换、多输入、全局执行、多输出和序列操作需要的视图与结果归属。节点指定原生操作与参数，Adapter 管理通信、像素交换和释放。

保留后台复用与软件设置。只关闭工作台创建的视图和进程，不向 MCP 开放任意脚本执行。

## 验收要点

正常执行不弹窗、不抢焦点。取消、超时或异常退出后不复用污染的输入。未知进程请求明确拒绝，无法识别的输出不得发布。
