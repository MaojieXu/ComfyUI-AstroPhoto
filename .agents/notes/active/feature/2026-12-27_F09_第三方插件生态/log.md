# F09 实施记录

[需求](feature.md) · [双来源设计](design.md)

## 已接入

- RC Astro CLI 独立 Bundle、软件管理、设备选择、授权与模型操作、受管执行、进度和临时 FITS 交换。PixInsight 使用已有后台实例和原生插件。未改动 Siril 交换逻辑。
- 两种来源各有 BXT、SXT、NXT 单图与批量入口。SDK 要求每个声明输出都有有效结果，SXT 固定生成无星图和星点图，缺项视为失败，暂不试算。
- CodeGraph 用于定位软件注册和执行职责。索引未覆盖的新增文件、动态注册和前端消费由 RG 反查，统一设备映射，复用已有的进程管理和进度反馈。

## 已核实

- 本机 CLI 2.7.0，协议 6。读取总目录及三项产品参数。三项授权状态均为 required。未激活、下载或处理图像。
- 独立后台 PixInsight 参数探查发现 SXT 的 ai_file、stars、unscreen、overlap。BXT、NXT 构造器不可用，声明参考[公开过程实例](https://github.com/jamiesmith/pixinsight-icons/blob/main/SHO-Workflow.xpsm)，尚缺本机验证。探针已清理。
- 定向 Python 命名与说明、Ruff、ESLint、前端类型检查通过。两项输入输出检查通过，覆盖端口角色、灰度与 RGB、拒绝透明通道、尺寸不符、Float32 与行方向。收尾将 CLI 测试限定为直接检查声明，移除注册总数断言。
- 开发宿主重载后状态就绪，MCP 运行中，ComfyUI 节点目录返回十二项，CLI 单图 SXT 有两个 IMAGE_PATH 输出。

## 待验

未操作用户页面，未验证实际授权、模型下载、处理结果、取消与故障恢复。未做节点连线、组合或兼容性测试。
