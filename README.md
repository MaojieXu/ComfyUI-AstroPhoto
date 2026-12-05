# ComfyUI-AstroPhoto

AstroPhoto 是为天文摄影打造的 ComfyUI 工作台。你可以在侧栏整理 FITS 素材和拍摄设备，在画布上把天文处理步骤接成可保存、可复用的工作流，再把满意的结果收录回素材库。

例如，你可以导入一张深空 FITS，在画布上连接素材来源和 Siril 自动拉伸节点，比较参数预览，再决定用哪组参数正式处理。处理步骤随 ComfyUI 工作流保存，下次可以用在另一张图上。

## 你可以用它做什么

- **整理拍摄素材**。按项目组织照片和校准主帧，记录对应的设备、光路和拍摄信息。
- **在画布上处理照片**。把 Siril 校准、配准、叠加或拉伸接入 ComfyUI 工作流，在支持的节点上比较预览，并按需收录结果。[节点清单](docs/domains/node-list.md)
- **让 Agent 协助操作**。通过可选的 MCP 连接查询素材、设备和节点，编辑选定的在线画布、提交工作流并查看结果。[MCP 接入指南](docs/integrations/mcp.md)

项目目前处于 `0.0.1` 开发阶段，FITS 单图从导入到成果收录的完整流程仍待端到端验收。

## 快速开始

以下是 Windows 上从源码首次运行的步骤。准备 PowerShell、Git、uv、Node.js `26.13.1` 和 pnpm `11.13.1`。本例使用 ComfyUI `v0.46.0`、Frontend `1.59.6` 和 Python `3.12`，以 CPU 模式启动。

### 安装 ComfyUI 和 AstroPhoto

在 PowerShell 中进入用于存放项目的目录，执行以下命令。AstroPhoto 的运行依赖会装入 ComfyUI 的 `.venv`。

```powershell
git clone --branch v0.46.0 https://github.com/Comfy-Org/ComfyUI.git ComfyUI-0.46.0
cd ComfyUI-0.46.0
uv venv --python 3.12
uv pip install --python .venv -r requirements.txt

cd custom_nodes
git -c core.longpaths=true clone --branch main https://github.com/MaojieXu/ComfyUI-AstroPhoto.git ComfyUI_AstroPhoto
cd ComfyUI_AstroPhoto
uv pip install --python ..\..\.venv -r requirements.txt
pnpm -C frontend install --frozen-lockfile
pnpm -C frontend build
New-Item -ItemType Directory -Force .artifact\.astrophoto | Out-Null
```

### 启动并打开侧栏

回到 ComfyUI 根目录启动宿主。首次运行时，AstroPhoto 在下方指定的 `.artifact\.astrophoto` 目录里初始化数据。

```powershell
cd ..\..
$env:ASTROPHOTO_HOME = "$PWD\custom_nodes\ComfyUI_AstroPhoto\.artifact\.astrophoto"
uv run --no-project --python .venv main.py --cpu --listen 127.0.0.1 --port 8188
```

打开 [http://127.0.0.1:8188](http://127.0.0.1:8188)，在侧栏选择 **AstroPhoto**。如果 `8188` 已被占用，可换一个空闲端口，并使用相同端口打开浏览器。运行 Siril 节点前需要单独安装并配置 Siril。[Siril 接入指南](docs/integrations/siril.md)

## 了解更多

- [产品范围与规划](docs/product/requirements.md)
- [开发与验证指南](docs/development/setup-and-testing.md)
- [完整文档索引](docs/README.md)

## 许可证与致谢

本项目采用 [GNU GPL v3](LICENSE)。Vue 绘图板示例来自 [ComfyUI_frontend_vue_basic](https://github.com/jtydhr88/ComfyUI_frontend_vue_basic)。
