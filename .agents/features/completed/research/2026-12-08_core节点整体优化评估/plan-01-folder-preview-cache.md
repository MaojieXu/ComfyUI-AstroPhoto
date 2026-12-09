# 导入文件夹：多图预览与按图缓存实现策略

以 `导入文件` 的缓存路径为基准，给 `导入文件夹` 补上两件事：预览模块内的多图列表，以及"只缓存当前查看的那一张"的缓存语义。范围限 Core；Siril 不涉及。

## 1 目标与不变量

- 目标：`导入文件夹` 与 `导入文件` 共用同一套声明、取数、渲染路径；差异只在"预览对象是一个文件列表"和"缓存按文件分条"。
- 不变量：节点 ID、输入端口、输出端口类型不变；旧工作流（含子帧组 UUID）仍可执行；`导入文件` 的缓存行为不变。
- 不做：整目录预缓存、目录递归展开、缓存持久化到下次启动。

## 2 与导入文件的差异

| 项 | 导入文件（现状） | 导入文件夹（目标） |
| --- | --- | --- |
| 预览对象 | 单文件 | 目录第一层的图像列表，选择器切换 |
| 声明 | `Preview.files("source", port="file_path", cache_input="source")` | `Preview.files("source", port="folder_path", cache_input="source")` |
| 缓存条目 | 每个端口 1 条 | 每个被查看过的文件 1 条，按需新增 |
| 缓存目录 | `preview/input/source/image.fit` | `preview/input/source/<文件摘要>/image.fit` |
| 已经存在的能力 | 单文件取数与渲染 | `inputFiles.ts::outputFiles` 已能把 `FOLDER_PATH` 展开成文件列表 |

## 3 后端

### 3.1 声明

`extension/core/nodes/folder_source.py`：

```python
preview=Preview.files("source", port="folder_path", cache_input="source"),
```

`get_node_widgets` 会自动把 `cached` 置为 `true`（`preview.cache_input is not None`），无需改接口。

### 3.2 预览缓存目录布局与对应关系

`preview/` 目录挂在**节点执行身份**之下，与正式结果 `outputs/` 平级：

```text
runtime/cache/
└── tab-<tab_id>/                     # 前端工作流标签页的临时身份，断线重连后重建
    └── <节点执行身份>/                # 例如 72:67，子图用 : 分隔
        ├── preview/
        │   └── input/                # 预览输入（上游或自身来源）
        │       └── source/           # = cache_input 的端口名，一个端口一个目录
        │           ├── 3f2a1b9c7d10/ # 该文件的条目，名字是源路径的短摘要
        │           │   ├── image.fit # 缩小后的线性 FITS（倍率 1 时即原文件副本）
        │           │   └── meta.json # {"source": 绝对路径, "factor": 2, "bytes": 1234}
        │           └── a18c55e0f912/
        └── outputs/                  # 正式结果，与预览完全分离
```

**条目名**：`sha1(str(source.resolve()))[:12]`。只用十六进制摘要，因此可直接交给 `safe_join_workspace` 校验，不担心路径注入与 Windows 非法字符。人类可读信息放 `meta.json`，不靠目录名。

**对应规则**（一次请求 → 一个条目）：

| 请求要素 | 决定什么 |
| --- | --- |
| `cache_node.tab_id` + `cache_node.node_id` | 节点目录 `runtime/cache/tab-<tab_id>/<node_id>/`（`tab_node_scope`） |
| `node_type` → 声明的 `Preview.cache_input` | 端口目录 `preview/input/<port>/` |
| `image_path`（前端选中的那个文件） | 条目目录 `preview/input/<port>/<key>/` |
| `display_factor` | **不进条目名**，属于条目内容：换倍率重写同一个 `image.fit` |

倍率不进键是有意为之：否则 8 条上限会被同一文件的多个倍率吃掉；切换倍率重写一次缓存（与今天 `导入文件` 的行为一致），来回切换仍是 0 次写盘、只重渲染 PNG。

**创建顺序**（全程在 `node.store.lock` 内，沿用现有原子发布）：

1. `node.prepare()` 在节点目录内建立 `working-*` 临时目录；
2. 写入 `working-*/image.fit`（复制或 `write_linear_fits`），`inspect_fits` 取真实尺寸；
3. 加锁：`check_active(scope)` → `target.parent.mkdir(parents=True, exist_ok=True)` → `staging.replace(target)`；
4. 写 `meta.json`：先写 `working-*/meta.json` 再 `replace`，保证读者看到的要么是旧元数据要么是新元数据；
5. 用 `source_stat(target)` 的指纹回填 `info.revision`（沿用现有 NTFS 改名备注）；
6. 更新索引并执行淘汰。

**索引与磁盘的关系**：`NodeResultStore.preview_entries[(scope, "input/<port>/<key>")] = (source_key, PreviewFrame)` 是命中判断的唯一依据；磁盘只负责持有数据。索引丢失（进程重启）时整棵缓存目录也会被清理，因此**不做**"从磁盘收养条目"的回退路径，索引未命中即重建。

**生命周期**：`retire(scope)` 会删除该节点目录并清掉 `preview_entries` 中 `key[0] == scope` 的全部条目（现有实现按 scope 过滤，新增的嵌套条目名同样匹配）；`use(scope)` 引用计数存在期间不删。

### 3.3 逐端口容量控制

- `PREVIEW_FILES_PER_PORT = 8`，按 `(scope, input/<port>/…)` 前缀统计。
- 淘汰顺序用 **LRU**：命中时把索引项 `pop` 后重新插入以移到末尾；写入新条目后若超过 8 条，从头部依次删除 `frame.path.parent` 目录与索引项。
- 删除用 `shutil.rmtree(..., ignore_errors=True)`，失败不影响本次请求。
- 全局容量仍由 `node.store.budget(...)` 控制；逐端口上限只是防止单个节点占满全局预算。

### 3.4 `astrophoto/workflow/preview/file_chain.py`

`display_cached` 逻辑不变（`resolve_file` → `input_frame` → `render_cached`），只把 `forget(node, port)` 改为 `forget(node, port, path)`。

### 3.5 错误与失效

| 情况 | 行为 |
| --- | --- |
| 切到未缓存的文件 | 新建一条缓存（`write_linear_fits` 或倍率 1 时 `stage_copy`） |
| 切回已缓存的文件 | 命中索引，跳过写盘，只重渲染 PNG |
| 文件被外部修改 | `current_file()` 指纹不符 → 重建 |
| 缓存文件损坏 | `render_cached` 抛 `FITS_INVALID` → `forget` 该文件 → 重建一次 |
| 超过逐端口上限 | 删除最旧的条目与目录 |
| 目录整体不可读 | `browseDirectory` 或 `resolve_file` 返回既有错误码，前端显示状态文案 |

## 4 前端

### 4.1 多图选择器进入预览模块

现状：`FileNodePreview.tsx` 在展开且 `choices.length > 1` 时自己渲染一个 `ComfySingleSelect`，属于卡片里的临时拼装。

改为 `NodePreview` 的正式能力：

```ts
type Files = { value: string; label: string };
// 新增可选 props
files?: Files[];
fileValue?: string;
onFileChange?: (value: string) => void;
```

- 渲染位置：展开区域内、拉伸按钮行下方，与现在的位置一致；
- `files.length <= 1` 时不渲染（保持现状）；
- 选中项写回 `FileNodePreview` 的 `selected`，触发既有 `watch` 重新取数；
- `FileNodePreview` 删除自己的 `ComfySingleSelect` 块，改为传 `files/fileValue/onFileChange`。

### 4.2 取数与缓存

`FileNodePreview` 现有逻辑不用改：`origin="source"` 时 `outputFiles()` 对 `FOLDER_PATH` 会调用 `browseDirectory(source, true)` 得到文件列表；`renderFitsPreview(item.source, ...)` 已经把**选中文件的路径**作为 `image_path` 发送，后端据此建立该文件的缓存条目。

唯一新增：切图时必须走 `invalidate()`/`watch` 现有路径，确保旧请求被 abort、旧 objectURL 被 revoke（现有 `watch` 已处理，补测试锁定即可）。

### 4.3 子帧组下拉框移除

按既定决定删除 folder 模式的 `ComfySingleSelect`（`fits.groupAsset`）与配套的 `allDocuments('import-groups')` 取数、`fits.noGroups`/`fits.loadingAssets` 文案；旧工作流的集合 UUID 用 `GET /storage/collection-folder/{id}` 只读显示路径（不缓存，无法枚举）。

## 5 文案与文档

- `folder_source.py` 的 `description` 改为"选择宿主文件夹，预览并向下游提供文件夹路径。"，中英同步；随后运行 `uv run python -m scripts.node_locales` 重新生成 `locales/zh/nodeDefs.json`。
- 删除 `fits.groupAsset`、`fits.noGroups`、`fits.loadingAssets` 三个 key（中英各一份）。
- `docs/modules/nodes.md`、`docs/modules/workflow.md` 的"导入文件夹"行改为"选择宿主文件夹，预览列表中的图像"。

## 6 测试

| 层 | 用例 |
| --- | --- |
| 后端缓存 | 同一文件两次请求只写一次；切换文件后新增条目且旧条目仍在；超过 8 条淘汰最旧；源文件指纹变化重建；缓存损坏重建；跨 tab 路径拒绝 |
| 后端接口 | `folder_source` 的 widget 配置为 `cached=true, origin=source, port=folder_path`；`imports`：`/node-components/widgets` 字段矩阵 |
| 前端 | 选择器在 `files.length>1` 时渲染于预览区内；切换后发出带新 `image_path` 的请求且旧请求被 abort；`cache_node` 随请求发送 |
| 回归 | `uv run pytest tests/nodes tests/backend tests/integration/test_node_components.py`、`pnpm -C frontend typecheck lint`、`vitest` |

## 7 风险

| 风险 | 对策 |
| --- | --- |
| 大目录（数千帧）列表请求慢 | 已在 `browseDirectory` 层面返回直接子项；若实测慢，再加大目录截断提示，不在本策略内扩展 |
| 逐端口 8 条上限过小或过大 | 常量集中在一处，按实测调整；淘汰只发生在写入路径 |
| 缓存目录结构变化 | 缓存随存储运行时重启清理，不做迁移；只需确认 `retire(scope)` 删除的是整个节点目录（现状是） |
| 切图时旧请求未取消导致错帧显示 | 依赖现有 `AbortController` 与 `renderedKey` 校验，补一条前端用例锁定 |

## 8 分步实施

| 步骤 | 内容 | 验收 |
| --- | --- | --- |
| S1 | `file_cache` 按文件分条 + 逐端口上限 + `forget` 签名 | 后端缓存用例通过；`导入文件` 行为与今日一致（同一文件只写一次） |
| S2 | `folder_source` 声明加 `cache_input="source"` | `/node-components/widgets` 显示 `cached=true`；切图后目录下出现第二个缓存文件 |
| S3 | `NodePreview` 增加多图选择器 props；`FileNodePreview` 改为传参 | 前端用例：选择器位置、切换请求 |
| S4 | 移除子帧组下拉与相关文案、文档更新、`node_locales` 重新生成 | 界面只剩路径行 + 预览 + 选择器；文档行一致 |
| S5 | 真机验收 | 重启宿主，用 ≥2 张图的文件夹验证：首次两张各一次写盘，来回切换不再写盘；缩放/拉伸切换不写盘 |
