# 第三轮子报告：产品需求与场景页迁移（产品 lane）

## 0. 元信息与写入边界

| 项 | 值 |
| --- | --- |
| 任务 | 迁移 lane「产品需求与场景页」：按已定决定与实现事实回填 `docs/product/` 下的 L0 与 4 篇场景页，不裁决未决项 |
| 执行方 | `worker` 子 Agent（运行时未披露模型标识，不冒充上一轮的 `deepseek-v4.1-flash`） |
| 基线 | 工作树相对 `d9807ba`；本轮接手时 `docs/domains/*`、`docs/integrations/*`、`docs/development/*` 已被同批其他 lane 修改，本报告只读它们作为证据 |
| 写入文件 | 5 篇，见 §2；本报告 1 篇 |
| 未做 | 未改代码、测试、归档材料、其他 `docs`；未执行 git 写操作；未删除任何文件；未运行 pytest 之外的工具链 |
| 依据性质 | 决定来自 `.agents/features/2026-12-06_.../report-02*.md` 与现行 `docs`；实现事实来自只读源码与前端核对。**未启动真实宿主、未做用户预览** |

## 1. 迁移条目表（源:行 → 目标章节）

### 1.1 数据目录搬迁（条目 1）

| 源:行 | 事实或决定 | 目标 |
| --- | --- | --- |
| `astrophoto/storage/routes.py:206-208` | `POST /storage/data-root/preflight` 与 `POST /storage/data-root/move`（202，`caller="browser"`）已注册 | `场景/AstroPhoto 数据目录 生命周期.md` §7.3 |
| `frontend/src/api/status.ts:98-110`；`frontend/src/features/storage/DataRootSection.vue:1-117` | 面板「设置 → 存储 → 数据目录」调用预检与搬迁，可查看阻断任务、目录外工作区并重试 | 同上 §7.3 |
| `docs/domains/storage.md:149-153` | 预检/搬迁的用户流程、入参、阶段与失败处理 | 同上 §7.3（只给入口与结果，契约留在领域页） |
| 原页 `场景/AstroPhoto 数据目录 生命周期.md:186`（HEAD） | 过期陈述「暂不提供整个数据目录或素材存储目录的搬迁功能」 | 删除，改为按实现描述 |
| 原页 `:136-159`（HEAD） | 开库枚举 4 组、共 18 条子项，与领域页重复，且首建触发点写成「安装后重启即创建」 | 压缩为 4 条体验描述 + 链接 `docs/domains/storage.md`；首建改为「打开面板时前端发起开库」 |
| `docs/domains/storage.md:17,35` | 开库由前端发起、页面隐藏暂停查询；设置页可新增/重命名/移除存储位置并设容量上限 | §2、§3.1、§7.1 |
| `.agents/.../report-02-a1-storage.md` §B-1（部分素材转移） | 能力在 API 层存在，前端与 MCP 无入口 | §7.4 记为「待确认」，未裁决 |

### 1.2 MCP 单包内置（条目 2）

| 源:行 | 事实或决定 | 目标 |
| --- | --- | --- |
| `docs/development/publishing.md:3` | 「MCP 是 Extension 的内置组件……不单独发布或安装 MCP 包」 | `requirements.md` §安装、升级与兼容性 |
| `docs/development/publishing.md:22` | Registry 构件包含 `mcp/src/astrophoto_mcp/` 运行源码与依赖声明（任务描述的 `:30` 实为 `:22`） | `requirements.md` §跨模块验收 2 |
| `docs/integrations/mcp.md:7,11` | 单包交付、固定 `127.0.0.1:8765`、`on_load` 启动、失败只记状态；面板状态点/详情/复制/重试已实现，真实宿主界面与五客户端兼容待验收 | `requirements.md` §安装、升级与兼容性；`场景/AstroPhoto MCP 生命周期.md` 页首；`场景/项目初期.md` §日常启动、§后续再次使用和更新 |
| `astrophoto/system/runlog.py:34-35,209`；`mcp/src/astrophoto_mcp/runtime/runlog.py:75` | 宿主与 MCP 共用 `runtime/logs/`、同一保留规则（7 天 / 100 MiB） | `场景/AstroPhoto MCP 生命周期.md` §5 末段 |
| 原页 `场景/项目初期.md:14-21,31-32,33`（HEAD） | 过期叙事：pip 管理 MCP 版本、Extension 自动安装/升级 MCP、失败时给安装命令 | 改为随 Extension 单包交付；依赖缺失给修复命令并可重试 |
| `.agents/.../report-02-a15`（经 report-02 D12/D13） | 五客户端兼容与 Manager 装/卸验收未执行 | 三处均保留「未验收」，未写成已验证 |

### 1.3 拍摄预设与设备技术参数（条目 3）

| 源:行 | 事实或决定 | 目标 |
| --- | --- | --- |
| `astrophoto/database/equipment_models.py:46` | 独立表 `camera_presets` | `场景/素材设备预设与项目.md` §4.1 末段 |
| `astrophoto/equipment/devices/presets.py:18-50`；`astrophoto/equipment/devices/routes.py:38-51` | 预设列表/新增/删除/删除影响；无名称，字段一致且温差 ≤1°C 视为匹配 | §4.1、§4.2 |
| `astrophoto/assets/catalog/service.py:292-301`（`collect_capture_preset`） | 导入素材时自动收录可用拍摄参数为预设 | §4.1.5 |
| `mcp/src/astrophoto_mcp/tools/equipment.py:30-54`；`mcp/src/astrophoto_mcp/tools/library/assets.py:101-104` | `equipment_preset_list/create/delete/deletion_impact`、`library_apply_preset` | §4.2 |
| `frontend/src/features/equipment/CameraPresets.vue`；`frontend/src/features/assets/BatchActions.vue:163-190` | 相机详情内预设增删与重复提示；素材批量操作中按相机选预设并应用 | §4.1.1、§4.1.4 |
| `mcp/src/astrophoto_mcp/api/equipment/models.py:13-31`；`docs/domains/equipment.md:13,23-27` | 设备技术参数为固定字段（非键值对），预设规则权威页 | §1.2、§2.1、§2.2 末段 |
| 原页 `:5,27,71,88`（HEAD） | 过期：「预设属于目标」「未发现预设记录/页面/MCP 工具」「设备技术参数属待确认」 | 全部按实现改写 |

### 1.4 状态标注与证据（条目 4）

| 源:行 | 处理 | 目标 |
| --- | --- | --- |
| `requirements.md` 原 `:46,48`（HEAD） | 「现有双包发行与目标的差异及实现方案待本 Feature 完成」「双包发布」 | 改为现状 + 未验收项，补 `publishing.md`、`integrations/mcp.md` 链接 |
| `requirements.md` 原 `:60`（HEAD） | 「现有双包发布流程尚待按此目标调整」 | 改为现状「构件已含 MCP 源码与依赖声明」+ 未验收项 + `tests/packaging/test_contents.py` 证据 |
| `requirements.md` 原 `:76`（HEAD） | 路线图「双包发行检查」 | 改「发行构件检查」 |
| `场景/素材设备预设与项目.md` §8 | 使用场景第 3、6 步仍把预设写成「待实现」 | 区分已实现的预设与未定的拍摄组合 |

## 2. 改动与行数变化

| 文件 | 行数 | diff | 主要改动 |
| --- | --- | --- | --- |
| `docs/product/requirements.md` | 82 → 82 | +4 / −4 | 安装升级段、跨模块验收 2、路线图 P0 措辞 |
| `docs/product/场景/AstroPhoto 数据目录 生命周期.md` | 200 → 181 | +9 / −28 | §2 首建触发点；§3 开库枚举压缩并链接领域页；§7 重写搬迁与存储位置 |
| `docs/product/场景/AstroPhoto MCP 生命周期.md` | 54 → 54 | +2 / −2 | 页首现状与未验收清单；§5 日志现状 |
| `docs/product/场景/素材设备预设与项目.md` | 138 → 141 | +22 / −19 | 预设由目标改现状（§4 重写）、设备技术参数、§8 步骤 |
| `docs/product/场景/项目初期.md` | 39 → 35 | +8 / −12 | MCP 不再单独安装；开库触发点；更新方式；完成后的体验 |

合计 +45 / −65，净 −20 行。

## 3. 保留的未决项（原样保留，未裁决）

| 编号 | 未决事项 | 本次处理 |
| --- | --- | --- |
| D4 | 「拍摄组合」概念去留（无实现、无否决记录） | `素材设备预设与项目.md:5,13,53,84,91,136` 保留为「待确认的目标概念」，只把「预设尚未实现」与它拆开 |
| D1/D2/D3 | 预览倍率语义、跨节点传递是否放弃、1/16 档位 | 未改。`requirements.md` 待核对表第 3 行（预览行）保持原文；场景页未涉及 |
| D5 | 引用导入/外部路径登记是否为目标能力 | 未改。`requirements.md` 安全条 2 的「不支持引用导入」按现状保留 |
| D8 | 开库 9 状态是否写进人读文档 | 未改。场景页 §3 只链接 `docs/domains/storage.md`，9 状态表留在领域页（由 storage lane 处理） |
| D9 | 部分素材转移是否需要产品入口 | `数据目录 生命周期.md` §7.4 新增一句「是否提供只转移部分素材的界面入口待确认」，未定为内部能力或入口 |

## 4. 验证

| 命令 | 结果 | 说明 |
| --- | --- | --- |
| `uv run pytest tests/packaging/test_document_navigation.py -q` | **4 passed** | 文档链接、锚点与入口门禁（grep 全部新增链接目标存在：`docs/domains/storage.md`、`docs/domains/equipment.md`、`docs/integrations/mcp.md`、`docs/development/publishing.md`、`tests/packaging/test_contents.py`、`mcp/src/astrophoto_mcp/tools/{equipment,library/assets}.py`、`astrophoto/equipment/{devices,trains}/schemas.py`） |
| `git diff --numstat -- docs/product/` | 5 文件，+45/−65 | 只含本 lane 允许的 5 个文件 |
| `git diff --cached --stat` | 空 | 无暂存文件 |
| `wc -l` 对比 `git show HEAD:<file>` | 见 §2 | 行数变化已核对 |

未运行：`ruff`、前端 typecheck/lint/build（本轮无 Python/前端改动）、真实宿主 8188 预览。

## 5. 未覆盖与遗留（已发现、未在本 lane 迁移）

1. **`数据目录 生命周期.md` §1 目录树仍是「重新设计的目标结构」**：`state/recovery/`、`extension/<software_name>/` 在 `astrophoto/storage/initializer.py:58,119,126` 的实际顶层目录（`config`/`database`/`storage`/`runtime`）中不存在。页首已声明是目标结构，未改。
2. **§1.1.1 `config.json` 示例含 `preview.longest_edge`**：`report-02-a12` C4 指出该用户可见设置项已按决定移除（`astrophoto/storage/config.py` 的 `_PreviewSettings` 只剩 `canvas`），`longest_edge` 仅作内部渲染参数存在。该示例与预览 D1–D3 相邻，本 lane 未裁决，留待预览决定后统一。
3. **§1.3.4 日志细节**：7 天 / 100 MiB 与实现一致（`astrophoto/system/runlog.py:34-35`），但「正在写入的日志如何轮转，以及多进程写入方式待确定」已由 `runlog.py` 的活动文件标记与租约实现，句子未更新。
4. **§6 备份与还原通篇是目标叙述**：实现只有 `POST /storage/reset`（强制先备份再重建，`astrophoto/storage/routes.py:166`、`docs/api/http/contracts.md:19`、`docs/domains/storage.md:170`），没有独立的备份/还原接口与设置入口，页面却按已存在描述。属产品范围问题（是否保留该目标），本 lane 未裁决。
5. **`requirements.md` 模块表未补「相机预设」**：素材管理行仍写「已接入素材、项目、校准绑定、设备与光路组合」。补写需与 `docs/product/assets/overview.md`（另一 lane 在改）对齐，未动。
6. **`requirements.md` 待核对表未新增条目**：本轮的「部分素材转移入口」（D9）与「拍摄组合」（D4）只写进场景页，未进待核对表，避免与主需求页的跨模块口径重复。
7. **未在真实宿主预览**：面板搬迁入口、MCP 状态点、预设界面均按源码与既有 `docs` 描述，未做用户可见验收。
8. **`.agents/features/archive/2026-12-01-02-preview-optimization/PRD.md#L7` 行锚**仍在 `requirements.md` 待核对表中；该 Feature 未归档，锚点有效，未改。
