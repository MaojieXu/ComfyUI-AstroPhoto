# AstroPhoto 节点清单

本发行版提供 7 个公用节点。登记范围见[宿主注册入口](../../__init__.py)和[注册测试](../../tests/nodes/test_registration.py)，端口语义见[工作流](workflow.md)。

新增、移除、重命名或移动节点分组，或修改节点用途、端口条件、源码位置时，同步更新对应行；节点数和分组数变化时同步首段统计。输入、输出按 Schema 顺序列出。表中列出的端口用于连线，选图、参考帧选择和裁剪区域等控件参数由节点定义说明。

## 公用节点

| 节点名称 | 节点 ID | 用途 | 输入 | 输出 | 源码路径 |
| --- | --- | --- | --- | --- | --- |
| 导入文件 | `AstroPhotoFileSource` | 选择素材或本地文件，将路径交给下游。 | 无连线输入 | 来源文件 `IMAGE_PATH` | [file_source.py](../../src/astrophoto/nodes/file_source.py) |
| 导入文件夹 | `AstroPhotoFolderSource` | 选择本地文件夹或已登记集合，预览其中的图像并将路径交给下游。 | 无连线输入 | 来源文件夹 `FOLDER_PATH` | [folder_source.py](../../src/astrophoto/nodes/folder_source.py) |
| 汇集文件 | `AstroPhotoAggregate` | 将文件和所选目录第一层的文件复制到同一结果目录。 | 文件 `IMAGE_PATH`（可扩展），文件夹 `FOLDER_PATH`（可扩展） | 汇集结果文件夹 `FOLDER_PATH` | [aggregate.py](../../src/astrophoto/nodes/aggregate.py) |
| 提取单图 | `AstroPhotoExtractFile` | 按当前文件名选择一个首层文件，返回已有路径。 | `FOLDER_PATH` | `IMAGE_PATH` | [extract_file.py](../../src/astrophoto/nodes/extract_file.py) |
| 筛选文件 | `AstroPhotoExtractFiles` | 将选中成员复制到新目录，选一张也输出目录。 | `FOLDER_PATH` | `FOLDER_PATH` | [extract_files.py](../../src/astrophoto/nodes/extract_files.py) |
| 结果入库 | `AstroPhotoCollectResult` | 将连接的文件按入库设置导入素材库。 | 文件路径 `IMAGE_PATH`，入库设置控件 | 无 | [collect_result.py](../../src/astrophoto/nodes/collect_result.py) |
| 目录入库 | `AstroPhotoCollectFolder` | 仅将输入目录首层文件导入为一个子帧集合，跳过子目录。 | `FOLDER_PATH`，入库设置控件 | 无 | [collect_folder.py](../../src/astrophoto/nodes/collect_folder.py) |

结果入库首次打开「编辑入库设置」时，先选择主帧或图像结果，再填写对应表单。已保存设置的节点直接打开原表单，可用「返回」重新选择类型。「应用」保存设置，运行节点时提交导入任务。

## 状态与未完成项

| 项 | 状态 | 承接 |
| --- | --- | --- |
| 高斯模糊与图像反相节点保留 | 已确认保留（2026-12-07）；参数面与真实界面未验收，历史「暂缓」为历史评审 | [高斯模糊](../../.agents/features/completed/feature/2026-11-28_高斯模糊/log.md) · [图像反相](../../.agents/features/completed/feature/2026-11-28_图像反相/log.md) |
| 新增、移除或移动节点后的宿主验收 | 每次按变更执行，历史记录不代表当前版本 | 见[开发指南](../development.md#宿主验证) |

## 代码与测试入口

| 范围 | 入口 |
| --- | --- |
| 注册表 | `src/astrophoto/nodes/registry.py` |
| 测试 | `tests/nodes/test_registration.py`、`tests/nodes/` |
