# ComfyUI-AstroPhoto

AstroPhoto 是面向天文摄影的 ComfyUI 工作台。你可以在侧栏管理素材和拍摄设备，在画布上预览 FITS 图像、筛选子帧，再把选中的文件收录到素材库。

项目处于开发阶段，接口、节点定义和数据结构可能发生破坏性调整。更新后，已有数据库、配置和工作流可能无法继续使用。请独立保留原始拍摄文件。

## 主要功能

- **素材与设备管理**。按项目组织照片和校准主帧，记录设备、光路和拍摄信息。
- **文件处理工作流**。从拍摄目录提取单图、筛选文件或汇集多个来源。保存工作流后，可以用同一套步骤处理下一批素材。
- **可选的 MCP 接入**。让 Agent 查询素材、设备和节点，编辑选定的在线画布、提交工作流并查看结果。

## 安装

使用已有的 ComfyUI 实例，任选以下一种安装方式。请确认该实例使用的 Python 满足 [pyproject.toml](pyproject.toml) 中的 `requires-python` 要求。

### 通过 ComfyUI Manager 安装

打开「自定义节点管理器」，搜索 `ComfyUI-AstroPhoto`。确认条目指向[本项目仓库](https://github.com/MaojieXu/ComfyUI-AstroPhoto)后，点击「安装」并按提示操作。找不到或无法确认时，可按下方步骤手动安装。

### 手动安装

将仓库克隆到 ComfyUI 的 `custom_nodes` 目录，再用**运行该实例的 Python 环境**安装 [运行依赖](requirements.txt)。仓库已包含构建好的前端文件，直接使用时无需安装 Node.js 或 pnpm。

以下示例适用于 Windows PowerShell，假设已安装 Git 和 uv，且 ComfyUI 使用根目录下的 `.venv`。在包含 `main.py` 的 ComfyUI 根目录执行：

```powershell
git -c core.longpaths=true clone https://github.com/MaojieXu/ComfyUI-AstroPhoto.git custom_nodes/ComfyUI_AstroPhoto
uv pip install --python .venv -r custom_nodes/ComfyUI_AstroPhoto/requirements.txt
```

如果 ComfyUI 使用其他 Python 环境，将 `.venv` 替换为该环境的 Python 可执行文件路径。

## 快速开始

1. 按平时的方式重启 ComfyUI，刷新页面，打开 **AstroPhoto** 侧栏。沿用宿主原有的计算设备和启动参数。
2. 在画布上添加「导入文件」节点，选择一张本地 FITS 图像，查看预览。预览不会将文件收录到素材库。
3. 要筛选一批子帧，依次连接「导入文件夹」→「筛选文件」→「目录入库」。选择拍摄目录，勾选要保留的文件，填写入库设置并运行工作流。
4. 回到侧栏的素材库，查看新收录的子帧集合。「目录入库」只处理输入目录第一层的文件。

## 数据存储

AstroPhoto 默认将数据库、配置和缓存保存在运行 ComfyUI 的用户主目录下的 `.astrophoto` 中。需要为不同实例隔离数据时，可在启动前为各实例设置不同的 `ASTROPHOTO_DATA_HOME` 绝对路径。

## 文档与开发

- [节点开发指南](docs/modules/software.md)与[工作流说明](docs/modules/workflow.md)
- [MCP 接入指南](docs/modules/mcp.md)
- [开发与验证指南](docs/development.md)涵盖开发环境、前端构建和测试。开发基准用于复现环境，不限定用户必须安装的宿主版本。
- [完整文档索引](docs/README.md)

## 许可证

本项目采用 [GNU GPL v3](LICENSE)。
