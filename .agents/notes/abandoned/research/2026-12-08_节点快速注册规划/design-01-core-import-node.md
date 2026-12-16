# Core 导入文件节点体系化设计

本文把 `导入文件`（`AstroPhotoFileSource`）从"一个能跑的节点"拆成可复述的分层，作为来源类节点的样板。范围限定 Core 的 5 个文件节点，Siril 不在范围。规划背景见 [plan-01](plan-01-quick-registration.md)，数据传递契约见 [workflow 文档](../../../../../docs/modules/workflow.md)。

## 1 分层与契约

| 层 | 位置 | 职责 | 契约 |
| --- | --- | --- | --- |
| L1 声明 | `extension/core/nodes/file_source.py` | 端口、文案、分类、预览绑定 | `Input("source","ASTRO_FILE_SOURCE")` → `Output("file_path","IMAGE_PATH")`；`Preview.files("source", port="file_path", cache_input="source")` |
| L2 来源选择 | `frontend/src/node_components/fileWidgets.tsx` | "浏览文件…"与素材选择，写回端口值 | 写入素材 UUID 或绝对路径；只读画布拒绝写入；值变化触发 `node.graph.change()` |
| L3 引用解析 | `astrophoto/workflow/execution/inputs.py::resolve_file` | 引用 → 可读路径 | UUID 走 `storage.assets.resolve_asset`，路径走 `checked_path` + `source_stat`，再验可读性；失败抛 `SOURCE_NOT_FOUND`、`SOURCE_UNREADABLE`、`INVALID_STORAGE_PATH` |
| L4 绑定下发 | `astrophoto/workflow/preview/routes.py::get_node_widgets` | 声明 → 前端可消费的配置 | `FileNodeWidget{mode,origin,port,source_slot,selection,result_key,cached,action}` |
| L5 取数适配 | `frontend/src/node_components/preview/FileNodePreview.tsx` | 看什么、何时刷新、缓存、状态 | 读 L4 配置 + 图状态 → 图像 URL 与状态文案 |
| L6 布局 | `NodePreview.tsx`、`Inspector.tsx` | 纯渲染 | 只接 props，不取数、不写节点属性 |
| L7 显示设置 | `settings.ts`、`sessionSettings.ts`、`node.properties` | 拉伸档位、通道联动、倍率 | 拉伸与联动写 `node.properties`（随工作流保存）；倍率按会话/设置 |

依赖方向单向：L6 不 import L5，L5 不 import L3，前端不 import 后端；跨语言只通过 HTTP 契约（L4、预览接口）连接。

## 2 一次完整数据流

1. 用户点"浏览文件…"（L2）→ 选素材或本地文件 → 值写入 `source` 端口 → 画布标记变更。
2. 执行：宿主 → `DeclaredNode.execute`（`astrophoto/workflow/node_definition.py`，负责 runlog、错误前缀、输出归一化）→ `_execute(node, source)` → L3 解析 → 返回 `IMAGE_PATH` 字符串。
3. 回执：`node_definition.py` 自动补 `astrophoto_paths`（按输出顺序，未发布填 `null`）。
4. 预览：展开预览或打开详情时才取数（初始不读盘）→ L5 用 `outputFiles()` 取本节点输出 → `POST /node-components/fits-preview`（`cache_input` 存在时带缓存节点作用域，否则读原图）→ 二进制 PNG + `X-Preview-*` 头 → objectURL → L6 渲染。
5. 显示：用户切"不拉伸/拉伸/强拉伸"→ 写 `node.properties.astrophoto_preview_stretch_mode` → 触发重新取数。

## 3 关键规则

- **只传引用**：节点输出是路径字符串，像素在预览与处理节点才打开（见 workflow 文档）。
- **惰性取数**：`expanded || inspector` 为假时不发请求；400 ms 轮询 + `executed`/`executing` 事件触发失效重取。
- **可取消**：每次取数带 `AbortController`；`objectURL` 在替换与卸载时 `revoke`。
- **只读保护**：画布只读时 L2、L5 不写值。
- **错误分两路**：执行期错误码来自 `StorageError`，由 `DeclaredNode.execute` 加 `AstroPhoto/<code>:` 前缀并写 runlog；预览期错误码经 `errorText` 映射 `errors.<CODE>` 文案。

## 4 同族复用矩阵

| 节点 | origin | port | selection | result_key | cached | action |
| --- | --- | --- | --- | --- | --- | --- |
| 导入文件 | source | file_path | – | – | 是 | – |
| 导入文件夹 | source | folder_path | – | – | – | – |
| 汇集文件 | inputs | – | – | – | – | copy |
| 提取文件 | inputs | folder_path | selection | – | – | copy |
| 结果入库 | result | – | – | astrophoto_asset_id | – | – |

5 个节点共用同一份 L5 适配与 L6 布局，差异全部落在 L1 的 `Preview.files(...)` 参数上，前端不需要为任何一个节点写代码。

## 5 新来源类节点接入清单

1. 后端声明端口与 `Preview.files(...)`；
2. `execute` 只调 L3 解析并返回引用，不复制数据；
3. 前端：默认零改动；只有当出现新 `origin` 或新动作时才改 L5；
4. 文档：`docs/modules/nodes.md` 一行、`docs/modules/workflow.md` 表格；
5. 测试：`tests/nodes/test_sources.py` 同类用例 + 前端 `frontend/tests/components/CoreFilePreview.test.ts`。

## 6 已知缺口

1. **布局未成骨架**：卡片渲染内联在 `FileNodePreview.tsx` 尾部（约 15 行），同族第 6 个节点若要不同结构会复制这段。
2. **Core 分类中文名手写**：`nodeCategories` 生成只覆盖 Siril 分组，Core 新分类需手改 `locales/{en,zh}/main.json`。
3. **UUID 识别重复实现**：前端 `fileWidgets.tsx` 用正则判 UUID，后端 `_asset_id` 用 `UUID()` 解析，规则分散。
4. **origin 是闭集**：新增来源形态要同时改后端枚举与前端 `loadFiles` 分支，没有插件式扩展点。

## 7 待决事项

| 编号 | 事项 | 选项 |
| --- | --- | --- |
| D8 | 是否抽 `FileCard` 骨架（观感零变化，L6 多一个只渲染组件） | A 抽；B 保持内联 |
| D9 | 同族是否允许新增 `origin` | A 允许，同步改两侧；B 只允许现有三种 |
| D10 | UUID 识别是否收敛为一处（前端只判"像 UUID"，实际校验在后端） | A 收敛到共享工具；B 保持现状 |
