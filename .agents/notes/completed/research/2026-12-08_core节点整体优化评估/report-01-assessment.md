# Core 节点整体评估报告 01

评估对象：`AstroPhotoFileSource`、`AstroPhotoFolderSource`、`AstroPhotoAggregate`、`AstroPhotoExtractFiles`、`AstroPhotoCollectResult`。证据采集于 2026-12-08，宿主 8188 运行中，数据根 `.artifact/dev-home`。凡标"未验证"的结论不作为实施依据。

## 1 声明一致性

| 节点 | 模块行数 | backend 行数 | 端口 | `/object_info` | 文档表 | 翻译 |
| --- | --- | --- | --- | --- | --- | --- |
| FileSource | 20 | 3 | `source: ASTRO_FILE_SOURCE` → `file_path: IMAGE_PATH` | 一致 | 有 | 有 |
| FolderSource | 20 | 3 | `source: ASTRO_FOLDER_SOURCE` → `folder_path: FOLDER_PATH` | 一致 | 有 | 有 |
| Aggregate | 61 | 14 | `files`、`folders`（Autogrow）+ `astrophoto_result_scope` → `folder_path: FOLDER_PATH` | 类型显示为 `COMFY_AUTOGROW_V3` | 有 | 有 |
| ExtractFiles | 47 | 17 | `folder_path: FOLDER_PATH`、`selection: ASTRO_FILE_SELECTION` → `file_path`、`folder_path` | 一致 | 有 | 有 |
| CollectResult | 25 | 7 | `formal_result: ASTROPHOTO_FORMAL_RESULT` → `asset_id: String` | 一致 | 有 | 有 |

结论：5 个节点的 ID、端口、顺序、类型与宿主 schema 一致；文档与翻译齐备。

## 2 界面模块现状

`/node-components/widgets` 实际返回（5 条，字段 `mode/origin/port/source_slot/selection/result_key/cached/action`）：

| 节点 | origin | port | cached | action | 驱动的前端行为 |
| --- | --- | --- | --- | --- | --- |
| FileSource | source | file_path | 是 | – | 预览本节点输出（走缓存） |
| FolderSource | source | folder_path | – | – | 预览本节点输出 |
| Aggregate | inputs | – | – | copy | 预览上游输入 + 显示"开始复制"按钮 |
| ExtractFiles | inputs | folder_path | – | copy | 预览所选文件 + "开始复制"按钮 |
| CollectResult | result | – | – | – | 预览执行结果资产 |

注入模块（"浏览文件…"）**不在**这份响应里：它由输入类型经 `fileWidgets.tsx:238` 的 `getCustomWidgets` 表挂载。

## 3 问题清单

| 编号 | 级别 | 现象 | 位置 | 影响 |
| --- | --- | --- | --- | --- |
| F1 | P1 | Autogrow 端口 `type_name` 为 `None`，宿主 schema 是 `COMFY_AUTOGROW_V3`，声明层看不到真实类型 | `extension/core/nodes/aggregate.py:9-29`、`/object_info` | `Preview` 的端口类型校验对这类端口失效；改类型只能读工厂函数 |
| F2 | P1 | `action="copy"` 同时决定"是否显示运行按钮"和"预览取输入还是输出"，一个字段两个职责，且声明里看不出有按钮 | `astrophoto/workflow/preview/definition.py`、`frontend/src/node_components/index.ts:59` | 新增节点无法只声明其中一个；按钮存在与否靠隐式约定 |
| F3 | P1 | 注入模块（picker）不在声明或绑定里，靠类型表挂载 | `frontend/src/node_components/fileWidgets.tsx:238` | 读节点声明不知道有选择器；类型表与节点声明可能漂移 |
| F4 | P2 | `aggregate._files` 与 `_folders` 几乎是复制粘贴（仅类型/前缀/文案不同） | `aggregate.py:9-29` | 改一处忘另一处 |
| F5 | P2 | `astrophoto_result_scope` 出现在 `/object_info` 输入列表（`STRING`）；是否在界面产生空控件**未验证** | 声明 `extra_inputs`、`/object_info` | 若显示则节点多一个无意义控件 |
| F6 | P2 | 路径行无省略策略，只有 `title` 悬停提示 | `fileWidgets.tsx:105` | 320 px 宽度下路径信息不可读 |
| F7 | P1 | 预览框高度固定，竖长图（6652×5008）出现左右黑边 | 截图 `image copy.png`；`NodePreview.tsx` 图区样式 | 有效像素占比低，观感差 |
| F8 | P2 | 展开/折叠状态不持久化，重开工作流回到折叠 | `FileNodePreview.tsx` `expanded` 局部状态 | 每次都要重新点开 |
| F9 | P2 | 素材来源与本地文件来源都只显示路径，素材名不可见 | `fileWidgets.tsx:60-73,105` | 无法从节点确认选的是哪张素材 |
| F10 | P2 | 测试缺口：`/node-components/widgets` 字段矩阵无断言；`action` 按钮无前端用例；预览尺寸/留边无自动化 | `tests/backend`、`frontend/tests` | 回归靠肉眼 |

## 4 实现边界

| 检查 | 结果 |
| --- | --- |
| `_execute` 是否只做解析/编排 | 是，3–17 行；业务在 `astrophoto/workflow/execution/inputs.py`、`results.py` |
| 共享层是否有第二调用方 | `resolve_file`、`collect_files`、`result_scope` 有（预览、存储）；`resolve_folder`、`extract_files`、`collect_formal_result` 仅本节点 + 测试 |
| 调用深度（execute → 最深业务） | ExtractFiles 4 层；Aggregate 5 层（`_execute → collect_files → _publish_collection → aggregate → scope.publish`） |

## 5 性能

- 本轮未测 6652×5008 实际首载耗时（**未验证**）。
- 已有基准（同代码路径，2048² RGB、1/2 倍率）：cache-hit 42 ms、首载 147 ms、PNG 431 KB（`benchmark/performance/preview_half.py`，见已归档的预览 Feature 记录）。

## 6 建议的处理顺序

1. **F7**（留边）与 **F6**（路径截断）：纯观感改动，用户可见，需先确认目标形态。
2. **F3 + F2**：把注入模块与动作按钮纳入声明/绑定，消除两处隐式约定；与声明层改动一起做，避免反复改同一批文件。
3. **F1**：Autogrow 端口的类型表达与校验。
4. **F4/F5/F8/F9**：局部清理与体验改进，可批量处理。
5. **F10**：与前四项同步补用例，不单独成阶段。

## 7 未覆盖

- F5 的界面表现未在真实宿主确认。
- 大图性能未测。
- 只读画布、素材失效、上游中断等异常路径未逐一复现。
