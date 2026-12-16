# ComfyUI-AstroPhoto

AstroPhoto 是为天文摄影打造的 ComfyUI 工作台。你可以在侧栏整理 FITS 素材和拍摄设备，在画布上把文件筛选和入库步骤接成可保存、可复用的工作流，再把满意的结果收录回素材库。

例如，你可以在画布上导入一个拍摄目录，预览 FITS 图像，筛选要保留的文件，再将结果作为子帧集合收录到素材库。

## 你可以用它做什么

- **整理拍摄素材**。按项目组织照片和校准主帧，记录对应的设备、光路和拍摄信息。
- **在画布上整理文件**。从目录提取单图、筛选文件或汇集多个来源，保存工作流后可重复使用。[节点清单](docs/modules/nodes.md)
- **让 Agent 协助操作**。通过可选的 MCP 连接查询素材、设备和节点，编辑选定的在线画布、提交工作流并查看结果。[MCP 接入指南](docs/modules/mcp.md)

项目目前处于 `0.0.2` 开发阶段，FITS 单图从导入到成果收录的完整流程仍待端到端验收。

## 快速开始

### 通过 ComfyUI Manager 安装

1. 在 ComfyUI 中打开「自定义节点管理器」，搜索 `ComfyUI-AstroPhoto`，核对发布者 ID 为 `maojiexu`。
2. 选择可用的正式版本，点击「安装」。如果只显示 `nightly`，该选项会从 Git 仓库安装，内容可能与正式版不同。
3. 按提示重启 ComfyUI，等待启动完成后刷新页面，打开 **AstroPhoto** 侧栏。Manager 根据扩展根目录的 `requirements.txt` 将运行依赖装入当前 ComfyUI 环境，无需另建环境或修改 Manager 配置。

Windows 上，Manager 可能在重启时才执行安装。若扩展在重启前进入禁用状态，安装任务可能被取消。遇到安全或兼容性警告时请先展开详情检查原因。安装后可用「导入文件」节点预览一张 FITS，并在侧栏检查 MCP 状态。

## 从源码开发

`0.0.2` 支持 Python 3.12、3.13 和 3.14。`0.0.1` 声明仅支持 3.12。使用 Manager 安装时，请核对所选版本的 Python 要求。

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
pnpm -C src/frontend install --frozen-lockfile
pnpm -C src/frontend build
New-Item -ItemType Directory -Force .artifact\dev-home | Out-Null
```

### 启动并打开侧栏

回到 ComfyUI 根目录启动宿主。数据根固定为当前用户目录的 `.astrophoto`，开发时把宿主用户目录重定向到 `.artifact\dev-home`，首次开库即在 `.artifact\dev-home\.astrophoto` 初始化数据。

```powershell
cd ..\..
$env:USERPROFILE = "$PWD\custom_nodes\ComfyUI_AstroPhoto\.artifact\dev-home"
$env:HOME = $env:USERPROFILE
uv run --no-project --python .venv main.py --cpu --listen 127.0.0.1 --port 8188
```

打开 [http://127.0.0.1:8188](http://127.0.0.1:8188)，在侧栏选择 **AstroPhoto**。如果 `8188` 已被占用，可换一个空闲端口，并使用相同端口打开浏览器。

## 了解更多

- [产品范围与规划](docs/README.md)
- [开发与验证指南](docs/development.md)
- [完整文档索引](docs/README.md)

## 许可证与致谢

本项目采用 [GNU GPL v3](LICENSE)。
