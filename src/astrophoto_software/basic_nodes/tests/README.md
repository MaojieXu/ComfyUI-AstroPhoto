# 基础节点测试

当前独立运行开发宿主首批五个算法和批量版本。在仓库根执行以下专项。

```powershell
uv run --no-sync pytest -q --tb=short src/astrophoto_software/basic_nodes/tests/test_sdk.py src/astrophoto_software/basic_nodes/tests/unit/nodes/test_log_stretch.py src/astrophoto_software/basic_nodes/tests/unit/nodes/test_asinh_stretch.py src/astrophoto_software/basic_nodes/tests/unit/nodes/test_linear_stretch.py src/astrophoto_software/basic_nodes/tests/unit/nodes/test_gamma_stretch.py src/astrophoto_software/basic_nodes/tests/integration/test_environment.py src/astrophoto_software/basic_nodes/tests/integration/test_registration.py
```

- test_sdk.py 使用本地合成 FITS和隔离目录，覆盖十种真实 FITS 发布、批量帧顺序和正式结果复用。
- integration/test_registration.py 核对已安装包、顺序、动态端口、参数和生成的翻译。test_environment.py 检查物理像素、浮点输出、元数据、分块和方向。
- unit/nodes 下四个拉伸专项覆盖传递曲线、截断和参数关系。
- 实机专项需单独授权，开发宿主启用 Basic Nodes 后运行 `uv run --no-sync pytest -q src/astrophoto_software/basic_nodes/tests/live_nodes.py`。使用临时画布和合成 FITS，覆盖文件及文件夹来源、像素乘法、反双曲正弦拉伸、预览和缓存复用。

其他旧操作和脚本仍依赖尚未迁移的节点与工作流接口。当前不使用全目录收集作为首批验收。软件专属 CI、压力测试和发行暂缓。
