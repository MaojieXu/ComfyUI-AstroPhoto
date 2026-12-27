# ComfyUI-AstroPhoto

AstroPhoto 是面向天文摄影的本地 ComfyUI 工作台。在侧栏管理素材、单件设备和设备组合，或让本机 AI 客户端通过 MCP 使用同一素材库。

项目处于开发阶段，接口、节点定义和数据结构可能发生破坏性调整。更新后，已有数据库、配置和工作流可能无法继续使用。请独立保留原始拍摄文件。

## 主要功能

- 按名称、型号和状态查找设备，编辑资料或停用档案。
- 组合相机、主镜、附件和滤镜，调整光路顺序，检查设备使用位置和删除影响。
- 通过 [MCP](docs/modules/mcp.md) 按名称查询设备，创建或修改配置。
- 在「素材库」导入、预览、筛选和编辑素材。图像序列支持查看和排除成员。单张图像或选中的一帧可通过「转为 ComfyUI IMAGE」接入原生图像节点。
- 校准素材按帧类型和角色筛选。扩展包含 Basic Nodes、Siril 和 PixInsight。使用外部软件节点时，请在本机安装对应软件，并在「设置 → 软件管理」中确认路径。[PixInsight LRGB 合成](docs/modules/software.md#pixinsight-lrgb-合成)支持直接合成已配准的单色图像。

## 安装

使用已有的 ComfyUI 实例。请确认该实例使用的 Python 满足 [pyproject.toml](pyproject.toml) 中的 `requires-python` 要求。

仓库包含构建好的 `js/`。直接克隆后只需在 ComfyUI 的 Python 环境安装[运行依赖](requirements.txt)。修改前端源码时才需要 Node.js 与 pnpm，见[开发指南](docs/development.md#发行与安装)。

以下 Windows PowerShell 命令适用于已安装 uv、使用 `.venv` 的 ComfyUI。将仓库放在宿主的 `custom_nodes/` 下，进入包含 `requirements.txt` 的扩展根目录执行。

```powershell
uv pip install --python ..\..\.venv\Scripts\python.exe -r requirements.txt
```

如果 ComfyUI 使用其他 Python 环境，将 `--python` 后的路径替换为该环境的 Python 可执行文件路径。

参与开发时，Windows 本地运行和测试共用 ComfyUI 的 uv 环境。按[环境初始化](docs/development.md#环境初始化)补齐开发工具，扩展目录无需创建虚拟环境。

## 快速开始

1. 按平时的方式重启 ComfyUI，刷新页面，打开 **AstroPhoto** 侧栏。沿用宿主原有的计算设备和启动参数。
2. 打开「设备」，用加号建立相机档案，填写名称和产品名。
3. 新建设备组合，选择刚才的相机并保存。在组合详情中查看成员，或从单件详情查看使用位置。

## 数据存储

AstroPhoto 默认将数据库、配置和缓存保存在运行 ComfyUI 的用户主目录下的 `.astrophoto` 中。需要为不同实例隔离数据时，可在启动前为各实例设置不同的 `ASTROPHOTO_DATA_HOME` 绝对路径。

## 文档与开发

- [节点开发指南](docs/modules/software.md)与[当前宿主接入范围](docs/architecture.md#开发宿主边界)
- [MCP 接入指南](docs/modules/mcp.md)
- [开发与验证指南](docs/development.md)涵盖开发环境、前端构建和测试。开发基准用于复现环境，不限定用户必须安装的宿主版本。
- [本地测试入口](docs/testing/execution.md#本地分级入口)支持指定用例或文件、按模块选择及获准的双进程回归。`quick` 和 `targeted` 都需要明确目标，加 `--plan` 可只预览范围。性能、压力和实机测试单独运行。
- [完整文档索引](docs/README.md)

## 许可证

本项目采用 [GNU GPL v3](LICENSE)。
