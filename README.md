# ComfyUI-AstroPhoto

AstroPhoto 是面向天文摄影的本地 ComfyUI 工作台。在侧栏管理素材、单件设备和设备组合，或让本机 AI 客户端通过 MCP 使用同一素材库。

项目处于开发阶段，接口、节点定义和数据结构可能发生破坏性调整。更新后，已有数据库、配置和工作流可能无法继续使用。请独立保留原始拍摄文件。

## 主要功能

- 按名称、型号和状态查找设备，编辑资料或停用档案。
- 组合相机、主镜、附件和滤镜，调整光路顺序，检查设备使用位置和删除影响。
- 通过 [MCP](docs/modules/mcp.md) 按名称查询设备，创建或修改配置。
- 在「素材库」导入、筛选、编辑和导出素材。图像序列支持查看成员、排除和另存。预览区域目前仅作提示，不解码或播放。
- 项目目录引用整份素材，校准素材按帧类型和角色筛选。未挂载的处理节点不可执行。

## 安装

使用已有的 ComfyUI 实例。请确认该实例使用的 Python 满足 [pyproject.toml](pyproject.toml) 中的 `requires-python` 要求。

当前开发入口需要构建 `js_new/`。使用已有 ComfyUI 宿主，在其 Python 环境安装 [运行依赖](requirements.txt)，首次构建还需 Node.js 和 pnpm。开发工作树与发行构件的区别见[发行说明](docs/development.md#发行与安装)。

以下 Windows PowerShell 命令适用于已安装 uv、使用 `.venv` 的 ComfyUI。先将包含 `src/astrophoto_new/` 和 `src/frontend_new/` 的项目工作树放入 `custom_nodes/ComfyUI_AstroPhoto/`，再在包含 `main.py` 的宿主目录执行。

```powershell
uv pip install --python .venv -r custom_nodes/ComfyUI_AstroPhoto/requirements.txt
pnpm -C custom_nodes/ComfyUI_AstroPhoto/src/frontend_new install --frozen-lockfile
pnpm -C custom_nodes/ComfyUI_AstroPhoto/src/frontend_new build
```

如果 ComfyUI 使用其他 Python 环境，将 `.venv` 替换为该环境的 Python 可执行文件路径。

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
- [完整文档索引](docs/README.md)

## 许可证

本项目采用 [GNU GPL v3](LICENSE)。
