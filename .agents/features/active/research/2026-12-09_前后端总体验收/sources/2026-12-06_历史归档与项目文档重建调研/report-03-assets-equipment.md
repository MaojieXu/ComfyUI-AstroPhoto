# report-03：素材与设备领域迁移（assets / equipment）

| 项 | 值 |
| --- | --- |
| 日期 | 2026-12-06 |
| 范围 | lane「素材与设备领域」：`docs/domains/assets.md`、`docs/domains/equipment.md` |
| 依据 | `AGENTS.md`、`docs/README.md`、`report-02.md` §4、`report-02-a2-equipment-image.md`、`report-02-a3-asset-model.md`、`report-02-a11-library-http.md`、`archive/completed/feature/2026-11-24_素材设备与存储整合/log.md`，逐条回到源码与测试核对 |
| 未做 | 未改代码、测试、归档、其他 `docs`；无 git 写操作；未删除文件；未改 `report-03.md` |

## 1. 迁移条目表（源 → 目标章节）

| # | 源:行（事实/决定） | 迁移结论 | 目标章节 |
| --- | --- | --- | --- |
| 1 | `astrophoto/assets/catalog/rules.py:105,120`；`tests/backend/test_calibration_rules.py:16-37` | 温度参与比较：两侧都有值且 `abs(diff) <= 1` 为 match；任一侧 `None`/`unknown` 为 unknown，不计差异 | `assets.md` #项目与校准（首段） |
| 2 | `catalog/rules.py:59-60`；`tests/backend/test_calibration_rules.py:39-43` | 可绑定矩阵 Light→Dark/Bias/Flat、Flat→Bias/Dark Flat、Dark→Bias、Dark Flat→Bias、Bias 与未知→无；其他组合 `INVALID_CALIBRATION_MASTER` | `assets.md` #项目与校准（新表格） |
| 3 | `database/catalog_models.py:43-48`；`catalog/schemas.py:20`；`catalog/planning.py:50`；`catalog/service.py:53-54,321-330`；`catalog/writes.py:84-90,95-108` | 子帧组校准状态三值、默认 unknown、与帧类型和绑定独立；绑定/解绑不改状态 | `assets.md` #项目与校准（状态段） |
| 4 | 归档 DEV-092（`archive/2026-11-24-03-asset-equipment-storage-integration/04_DEV_LOG.md:564-569`）；`catalog/queries.py:34-41`；`catalog/writes.py:64-75`；`catalog/service.py:321-330`；`database/catalog_models.py:98-101`；`database/equipment_models.py` 的 `asset_name_remove_*` 触发器；`tests/integration/test_photography_library.py:1530-1563` | 四类素材共用一个名称空间（子帧不占名），NFC + 去空白 + 大小写折叠；重名返回 `ASSET_NAME_CONFLICT`；删除释放名称；不带分类信息的子帧导入按日期与首个文件名自动建组（`groups/writes.py:10-19`），组名被占用时追加 ` (2)`、` (3)` 并截断到 120 字符 | `assets.md` #导入和文件所有权（新段） |
| 5 | `astrophoto/database/models.py:37-47`；`database/catalog_models.py:48-55`；`report-02-a2` A-2、`report-02-a3` C1 | `asset_locations` 为 `workspace_id` + `relative_key` 单列相对键，二者联合唯一，无外部路径列 | `equipment.md` #SQLite 基线（表行） |
| 6 | `database/catalog_models.py:110-124`（`uq_project_node_resource` 含 `coalesce(parent_id,'')`）；`projects/service.py:113-114`；`tests/backend/test_projects.py:84-99` | 现行按父文件夹去重：同文件夹不能重复引用同一素材，不同文件夹可以；同一父节点内名称唯一（标注为「当前」现状，见 §3） | `assets.md` #项目与校准（项目引用段） |
| 7 | `report-02-a2` A-2 / `report-02-a11` B-1；`database/models.py:40-47` 无 `storage_mode`/`external_path`；`imports/service.py:551-613` 一律复制 | 删除「受管/引用位置」「复制导入（对照引用）」残留，改为受管副本表述 | `assets.md` #导入和文件所有权（首句）、`equipment.md` #SQLite 基线（表行）、#操作入口最后一条 |
| 8 | `catalog/queries.py:68-86`（`optical`）、`:94-109`（继承相机）、`:112-118`（`camera_binding`）；`catalog/rules.py:71-77`（成员按排序 ID 比较）、`:53-63`（滤镜快照）；`catalog/writes.py:174-181`（校准主帧同时建 `ImageResult`）；`imports/intake.py:45-56`（`calibration_master` 映射为 `image_result` 项目引用）；`tests/backend/test_calibration_rules.py:16-22`；`tests/integration/test_photography_library.py:557` | 快照内容、只读性、比较只读相机 ID / 排序成员 ID 集合 / 滤镜 ID；校准主帧共用素材身份并在库中为 `master_frame`，当前可加入项目（待确认） | `equipment.md` #SQLite 基线（快照片段）、`assets.md` #项目与校准（首段） |

附带修正（同一行内，避免新增段落）：

- `assets.md` 主帧 Bias 状态提示按 `catalog/queries.py:141-153` 写实：绑定 Bias 提示核对曝光；绑定集合同时含 Bias 与其他主帧时，已校准提示可能重复扣除、未知提示无法判断、未校准则不提示（原文「结合现有绑定提示可能重复扣除或无法判断」过泛）。
- `assets.md` 补「视频不参与校准」：`CalibrationBinding` 只外键到 `subframe_collections`。

## 2. 改动文件与行数

| 文件 | 前 → 后（行） | +/− | 主要改动 |
| --- | --- | --- | --- |
| `docs/domains/assets.md` | 75 → 89 | +18 / −4 | 导入首句、名称唯一段、温度判据、绑定矩阵表、状态三值与 Bias 提示、项目按父文件夹去重、主帧项目引用 |
| `docs/domains/equipment.md` | 59 → 61 | +4 / −2 | 素材/主帧快照挂接表述、`asset_locations` 表行、快照内容与比较读取段 |

## 3. 保留待确认项（未裁决）

| 项 | 本轮处理 | 证据 |
| --- | --- | --- |
| D5 引用导入是否为目标能力 | 正文只按现状写「导入把来源文件复制为受管副本」，不宣称该能力永久取消 | `database/models.py:40-47`；`imports/service.py:551-613`；`report-02-a11` B-1（能力曾实现、`0f35c74` 删除且无决定记录） |
| D6 项目内去重规则是否仍要求 | 正文用「当前」标注按父文件夹去重，不定为长期规则 | `catalog_models.py:110-124`；`tests/backend/test_projects.py:84-99` |
| D7 独立校准主帧能否加入项目 | 正文写「可按 `image_result` 资源引用加入项目（长期是否保留待确认）」 | `report-02-a3` B1 的前提与现行代码/测试不符：`catalog/writes.py:174-181` 在发布时同时建 `ImageResult`，`imports/intake.py:45-56` 把 `calibration_master` 显式映射为 `image_result` 项目引用，`tests/integration/test_photography_library.py:557` 断言加入成功且 `asset_type=master_frame`。现状是「可以」，是否需要保持仍未决 |

跨 lane 残余（不在本 lane 可改范围）：

- `docs/product/assets/overview.md:100` 仍写「温度保存但不参与当前比较」，与本轮校正后的 `assets.md` 与 `catalog/rules.py:120` 相反。
- `docs/domains/equipment.md:5` 仍有「适用于 AstroPhoto Extension / MCP 0.0.1」版本行；本轮按「不加版本说明」未扩写，也未删除。

## 4. 验证命令与结果

| 命令 | 结果 | 说明 |
| --- | --- | --- |
| `uv run pytest tests/backend/test_calibration_rules.py -q` | 4 passed | 覆盖温度 ±1°C、未知、类型矩阵、同类型替换与确认令牌 |
| `uv run pytest tests/backend/test_projects.py tests/backend/test_calibration_batch_names.py -q` | 14 passed | 覆盖按父文件夹去重、名称解析与冲突 |
| `uv run pytest tests/integration/test_photography_library.py -q -k "catalog_names_unique"` | 1 passed | 四类共用名称空间、NFC/大小写折叠、改名冲突、删除释放 |
| `uv run pytest tests/integration/test_photography_library.py -q -k "calibration_master_project_reference"` | 1 passed | 校准主帧以 `image_result` 加入项目、`master_frame` 展示、删除后项目节点清理 |
| `uv run pytest tests/packaging/test_document_navigation.py -q` | 4 passed | 首次运行 1 项失败来自同轮其他 lane 的 `report-03-cleanup-map.md` 占位链接 `[target]`；该项由对应 lane 修复后复跑通过 |
| 只读复现文档链接检查（`docs/**` 全域，与门禁同规则） | `docs errors: []` | 本 lane 两篇文档无断链、无越界行锚 |

## 5. 未覆盖

1. 未运行前端、构建与真实宿主；素材侧栏文案与表单字段未复核。
2. 名称后缀规则只有源码证据（`catalog/service.py:321-330`），没有对应测试；带 `attributes` 且无 `catalog` 的宿主路径导入才有该分支。
3. 未逐条核对 `docs/api/http/contracts.md`、`docs/api/mcp/*` 与本次新增措辞的一致性（属 API lane）。
4. 未改 `docs/domains/storage.md`、`docs/product/**`，因此两处跨 lane 冲突（§3 末）仍存在。
5. 未复核 `optical_trains` 的滤镜/其他设备上限（50）与前端呈现，正文沿用「多个滤镜及其他设备」的既有写法。
