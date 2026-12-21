# 基础节点测试

Basic Nodes 已用新版 Node SDK 注册 26 个图像处理节点，产生 46 个具体节点类型（含 20 个批量类型）。`AstroPhotoResult` 的文本和整数输出尚不属于当前 SDK 协议，继续单独评估，不在注册清单内。

在仓库根执行专项回归：

```powershell
uv run --no-sync pytest -q --tb=short -W error src/astrophoto_software/basic_nodes/tests
```

- `unit` 覆盖公共范围函数，`unit/nodes` 按业务目录镜像节点实现。
- `contract` 核对定义、派生类型、分组、端口、参数、组件、预览来源和中英文资源。
- `integration` 使用隔离缓存与合成 FITS，验证真实执行、试算和正式发布、批量顺序、多输入、多输出、坐标映射、辅助输出、NaN 保持及缓存复用。
- 校准及背景基准可在仓库根运行 `uv run --no-sync pytest -q -s src/astrophoto_software/basic_nodes/tests/benchmark_regions.py src/astrophoto_software/basic_nodes/tests/benchmark_calibration.py src/astrophoto_software/basic_nodes/tests/integration/benchmark_calibrated_background.py`。前两者检查内存运算，最后一项含隔离 FITS 读写与结果发布，预热一次后统计五次中位数，不含宿主排队和显示。

独立小基准用 `uv run --no-sync pytest -q -s src/astrophoto_software/basic_nodes/tests/benchmark_ranges.py`，统计 1024×1024 Float32 单通道 Gamma 计算，预热后七次取中位数，另一次用 tracemalloc 记录峰值分配，不含输入构造、文件读取、宿主和显示。

实机专项需单独授权，开发宿主启用 Basic Nodes 后运行 `uv run --no-sync pytest -q src/astrophoto_software/basic_nodes/tests/live_nodes.py`。压力测试、正式发行和 `AstroPhotoResult` 数值端口不在本轮范围。
