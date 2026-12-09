# 节点界面模块化实现策略

目标：节点的界面由声明唯一决定——声明了什么模块就出现什么，没声明就没有。范围限 Core 的 5 个文件节点，Siril 不在范围。声明形态见 [design-01](design-01-core-import-node.md)。

## 1 不变量

实施全程必须保持：

- 节点 ID、端口 id、端口类型、端口顺序不变；
- 工作流序列化不变（widget 值仍是素材 UUID 或绝对路径字符串）；
- 5 个节点的界面观感不变（用现有截图逐项对照）；
- 节点执行行为不变（`resolve_file` 等解析路径不动）；
- Siril 的任何文件不改动。

## 2 声明层

### 2.1 新增 `Module` 与 `SourcePicker`

```python
# astrophoto/workflow/node_definition.py

SOURCE_KINDS = {"file": "ASTRO_FILE_SOURCE", "folder": "ASTRO_FOLDER_SOURCE",
                "selection": "ASTRO_FILE_SELECTION", "reference": "ASTRO_REFERENCE_FILE"}


@dataclass(frozen=True)
class Module:
    """A node UI module and the port it owns, if any."""
    port: Port | None = None


def SourcePicker(id, kind, *, display_name=None, tooltip=None, autogrow=False, **options):
    """Declare a source port together with the picker the host renders for it."""
    if kind not in SOURCE_KINDS:
        raise ValueError(f"Unknown source kind: {kind}")
    return Module(Port(id, _picker_factory(kind, autogrow, options), display_name, tooltip, SOURCE_KINDS[kind]))


def RunAction(kind="run"):
    """Declare a button module that runs the node without owning a port."""
    return Module()
```

### 2.2 `NodeDefinition` 变化

- 新增字段 `modules: tuple[Module, ...] = ()`。
- `inputs` 保留，语义收窄为"没有界面模块的输入"。
- 派生属性：`schema_inputs = tuple(module.port for module in modules if module.port) + inputs`。
- `define_schema`、`locale`、`node_output`、`Preview` 校验全部改用 `schema_inputs`。
- `__post_init__` 新增校验：模块端口 id 与 `inputs`/`extra_inputs` 不得重复；`kind` 必须在 `SOURCE_KINDS` 内；`Preview.files(selection=...)` 指向的端口必须是模块或输入声明过的（现有校验沿用）。
- `Preview.files(...)` 去掉 `action` 参数（改由 `RunAction` 承担）。

### 2.3 五个节点的目标声明

| 节点 | `modules` | `preview` |
| --- | --- | --- |
| 导入文件 | `SourcePicker("source", "file")` | `files("source", port="file_path", cache_input="source", inspector=True)` |
| 导入文件夹 | `SourcePicker("source", "folder")` | `files("source", port="folder_path", inspector=True)` |
| 汇集文件 | `SourcePicker("files", "file", autogrow=True)`、`SourcePicker("folders", "folder", autogrow=True)`、`RunAction()` | `files("inputs", inspector=True)` |
| 提取文件 | `SourcePicker("folder_path", "folder")`、`SourcePicker("selection", "selection")`、`RunAction()` | `files("inputs", port="folder_path", selection="selection", inspector=True)` |
| 结果入库 | 无 | `files("result", result_key="astrophoto_asset_id", inspector=True)` |

## 3 后端接口

`GET /node-components/widgets` 的 `FileNodeWidget` 增加两个字段、去掉一个：

```python
class SourceWidget(BaseModel):
    port: str
    kind: Literal["file", "folder", "selection", "reference"]


class FileNodeWidget(BaseModel):
    ...                       # 现有 origin/port/source_slot/selection/result_key/cached 不变
    widgets: list[SourceWidget] = []
    inspector: bool = True
    # action 字段删除
```

`get_node_widgets` 从 `declaration.modules` 生成 `widgets`，从 `declaration.preview.inspector` 生成 `inspector`。前端与后端同包发布，不需要版本协商；旧工作流不含 widget 数据，因此不受影响。

## 4 前端挂载

### 4.1 入口改造

- `fileWidgets.tsx`：删除 `getCustomWidgets()` 里按类型注册的四项，改为导出 `mountSourcePicker(host, node, kind, port)`；保留 `SourcePicker` 组件本身与其数据逻辑。
- `index.ts`：bindings 到达后，按 `config.widgets` 顺序挂载 picker，再挂 preview（现有 `mountFileNodePreview`）；`config.action === 'copy'` 的隐式分支删除，改由 `RunAction` 模块驱动。
- `nodeActions.tsx`：`mountCopyAction` 改名 `mountRunAction`，由模块列表触发。

### 4.2 `mountSourcePicker` 内部步骤

1. 找到该端口对应的原生 widget（`node.widgets.find(item => item.name === port)`），从 `node.widgets` 移除（必要时同时清理 `node.inputs[i].widget`）；
2. `node.addDOMWidget(port, 'astrophoto-source', element, { getValue, setValue, serialize, getMinHeight, getHeight })`，值语义与今天完全一致；
3. `trackDomWidget` + `ResizeObserver` 调整节点高度（沿用现有实现）；
4. 只读画布时拒绝写入（沿用现有判断）。

### 4.3 降级

bindings 请求失败或字段缺失时不挂任何模块，节点退回普通输入框——与今天"预览挂不上就不显示预览"的行为一致，不新增错误提示。

## 5 实施顺序

每个里程碑独立提交、独立可回退。

| 里程碑 | 内容 | 验收 |
| --- | --- | --- |
| M1 声明层 | `Module`/`SourcePicker`/`RunAction`、`NodeDefinition.modules`、`Preview.files` 去掉 `action`、5 个节点改声明（前端未改） | `tests/nodes` 通过；`/node-components/widgets` 返回 `widgets` 字段；界面暂时仍由旧 `getCustomWidgets` 挂载，观感不变 |
| M2 接口 + 注入模块迁移 | `FileNodeWidget` 新字段、`mountSourcePicker`、`index.ts` 按模块挂载 | 导入文件/导入文件夹的路径行与浏览按钮行为与今天一致；移除声明后该行消失 |
| M3 动作模块 | `RunAction` 挂载、`aggregate`/`extract_files` 迁移、`action` 字段删除 | 汇集/提取的"开始复制"按钮行为与文案不变 |
| M4 测试 | 声明矩阵、无声明即无模块、kind 与前端注册一致性 | 见第 6 节 |
| M5 文档 | `docs/development.md#节点接口` 增加模块声明规则；`docs/modules/nodes.md` 更新；`design-01` 归属表定稿 | 文档导航检查通过 |

## 6 测试策略

### 后端

- `tests/backend/test_node_modules.py`（新）：对 5 个节点断言 `(modules 端口 id 列表, preview.origin, preview.inspector)` 与第 2.3 节矩阵一致。
- `tests/nodes/test_sources.py`：断言 schema 端口顺序 = 模块端口 + 显式 inputs。
- `/node-components/widgets` 响应结构测试：`widgets`、`inspector` 字段存在且类型正确；不使用 `modes` 的节点返回空 `widgets`。

### 前端

- `frontend/tests/components/CoreFilePreview.test.ts` 扩展：断言挂载了哪些 DOM widget、原生 widget 是否被移除。
- 新增：删掉 `modules` 的构造数据后不挂载 picker；`widgets` 顺序与 DOM 顺序一致。
- 跨端一致性：解析 `astrophoto/workflow/node_definition.py` 的 `SOURCE_KINDS` 与前端 `kind → 组件` 表，断言两集合相等（沿用 `tests/packaging/test_frontend_translation_keys.py` 的解析手法）。

### 回归

```
uv run pytest tests/nodes tests/backend tests/integration/test_node_components.py
uv run ruff check astrophoto extension scripts tests
pnpm -C frontend typecheck && pnpm -C frontend lint && pnpm -C frontend exec vitest run
uv run pytest tests/packaging
```

真实宿主：重启后对照两张截图（素材来源、本地文件来源）逐项核对，包含素材被删时的"素材已不可用"提示。

## 7 风险与对策

| 风险 | 影响 | 对策 |
| --- | --- | --- |
| 移除原生 widget 在目标宿主版本不可用 | 界面上出现"路径行 + 空文本框"两行 | M2 第一步先在宿主验证 `node.removeWidget`/`widgets.splice` 行为；不可用则改为把原生 widget 高度置零并禁用，行为一致但保留一个隐藏 widget |
| bindings 异步到达导致闪烁 | 节点先显示文本框再替换 | 挂载前先把端口原生 widget 隐藏，挂载成功后再决定是否显示；失败时恢复 |
| 自动增长端口族（`files.0…n`）与原生 widget 冲突 | 汇集/提取节点显示异常 | M3 单独处理，先验证 autogrow 端口在 `node.inputs` 里的命名与 widget 归属，再决定 `SourcePicker(autogrow=True)` 的展开时机 |
| `widgets` 顺序与画布重建顺序不一致 | 重开工作流后行序变化 | 挂载严格按 `widgets` 数组顺序，并加测试锁定 |

## 8 待确认

| 编号 | 事项 | 选项 |
| --- | --- | --- |
| D14 | 自动增长端口归模块还是端口 | A 模块（`SourcePicker(autogrow=True)`）；B 端口 |
| D15 | 模块端口与显式 `inputs` 的顺序 | A 模块在前；B 按声明交错 |
| D16 | `kind` 集合是否包含 `reference` | A 四种都留；B 先只留三种，有真实节点再加 |
