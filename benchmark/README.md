# 链路检查与测评

本目录提供 Pi 环境与 AstroPhoto 导入链路检查，不包含数据集或模型评分。运行 Pi 检查需要本机 Pi CLI 和已配置的模型；测试会调用外部模型。

`pi_hello.py` 检查 Pi 是否返回 Hello。`pi_astrophoto.py` 生成合成 FITS，要求 Pi 使用 MCP 导入，然后通过 AstroPhoto 公开接口检查任务和素材并清理。结果、事件及诊断位于 `.artifact/pi-astrophoto-smoke/<运行编号>/`。

运行导入检查前，启动一个专用 ComfyUI 测试宿主，并在启动前把其 `ASTROPHOTO_HOME` 设为本仓库 `.artifact/pi-test-data/` 下的新空目录。设置工作目录及启动方式见[开发与验证](../docs/development/setup-and-testing.md)。在该宿主打开 AstroPhoto 面板并等待数据目录就绪；默认工作区及缓存也必须位于 `.artifact/pi-test-data/` 内。无需迁移现有数据。就绪后，在该测试数据根创建 `.pi-test-root` 标记文件，然后从仓库根目录运行：

```powershell
New-Item -ItemType File -Path '.artifact/pi-test-data/<测试根>/.pi-test-root'
.\.venv\Scripts\python.exe benchmark\checks\pi_astrophoto.py --data-root (Resolve-Path '.artifact/pi-test-data/<测试根>')
```

脚本连接本机 8188 宿主及 `http://127.0.0.1:8765/mcp`，核对 MCP 绑定、数据根、存储身份和所有工作区及缓存位置。检查需专用宿主；不要指向日常数据根。测试会导入并删除独有命名的素材，原始合成文件在清理确认后删除。

只有 Pi 调用导入、公开接口确认任务完成且素材匹配、并且清理后确认素材不存在时才判定通过。失败时同样尝试清理；如果没有获得任务编号、任务未终结、素材归属不明或清理失败，结果标记 `cleanup: unconfirmed`，保留合成源文件与报告供调查。进程被强制终止时无法保证清理。结果可能包含本地路径和数据名称。

不连接宿主或模型的模拟测试：

```powershell
.\.venv\Scripts\python.exe -m pytest -q benchmark/checks/test_pi_astrophoto.py
```
