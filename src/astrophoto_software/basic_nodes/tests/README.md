# 基础节点测试

27 个算法节点通过 Node SDK 注册，逐帧节点由 SDK 派生批量类型。

需要行为测试时只核对一个独立节点的最小输入和输出，不做节点间测试。下列为完整软件回归的范围示例，仅在用户明确要求且符合[执行边界](../../../../docs/testing.md#行为测试预算与停止)时使用。

```powershell
..\..\.venv\Scripts\python.exe -m pytest -q --tb=short -W error src/astrophoto_software/basic_nodes/tests
```

- `unit` 使用小型合成数据核实数值和 FITS 读写，`unit/nodes` 按业务目录镜像节点实现。
- `contract` 核对定义、派生类型、分组、端口、参数、组件、预览来源和中英文资源。
- [节点效果验收](../../../../docs/modules/software.md#测试结构)由用户确认。
- 用户单独要求性能基准时，校准及背景基准的入口为 `..\..\.venv\Scripts\python.exe -m pytest -q -s src/astrophoto_software/basic_nodes/tests/performance/benchmark_regions.py src/astrophoto_software/basic_nodes/tests/performance/benchmark_calibration.py`。两项分别检查内存运算。

明确要求对应性能实验后，独立小基准用 `..\..\.venv\Scripts\python.exe -m pytest -q -s src/astrophoto_software/basic_nodes/tests/performance/benchmark_ranges.py`，统计 1024×1024 Float32 单通道 Gamma 直接计算，预热后七次取中位数，另一次用 tracemalloc 记录峰值分配，不含输入构造、文件读取、宿主和显示。

压力测试、正式发行和 `AstroPhotoResult` 数值端口不在本轮范围。
