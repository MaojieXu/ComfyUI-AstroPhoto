# 基础节点测试

Basic Nodes 已用新版 Node SDK 注册 24 个图像处理节点，产生 42 个具体节点类型（含 18 个批量类型）。`AstroPhotoResult` 的文本和整数输出尚不属于当前 SDK 协议，继续单独评估，不在注册清单内。

在仓库根执行专项回归：

```powershell
uv run --no-sync pytest -q --tb=short src/astrophoto_software/basic_nodes/tests/unit/nodes src/astrophoto_software/basic_nodes/tests/contract src/astrophoto_software/basic_nodes/tests/integration
```

- `unit/nodes` 按业务目录镜像节点实现：像素运算、拉伸、色彩、几何、背景、降噪、锐化、配准和叠加。
- `contract` 核对 24 个定义、42 个单图或批量类型、9 个分组、端口、参数、组件、预览来源和中英文资源。
- `integration` 使用隔离缓存与合成 FITS，验证真实执行、试算和正式发布、批量顺序、多输入、多输出、坐标映射、辅助输出、NaN 保持及缓存复用。
- 专项回归包含全部 12 个非既有批量变体的真实执行。旧的集中 `node_id` 分支、旧工作流夹具和性能脚本已随迁移删除。

实机专项需单独授权，开发宿主启用 Basic Nodes 后运行 `uv run --no-sync pytest -q src/astrophoto_software/basic_nodes/tests/live_nodes.py`。压力测试、正式发行和 `AstroPhotoResult` 数值端口不在本轮范围。
