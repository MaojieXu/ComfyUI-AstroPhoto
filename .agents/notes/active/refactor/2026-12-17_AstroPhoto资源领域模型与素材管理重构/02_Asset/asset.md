# 素材管理 · 三种独立资源

[范围](../overview.md) · [序列文件](sequence.md) · [导入](import.md) · [存储](storage.md) · [接口](contracts.md) · [访问与结果](access.md)

## 身份与所有权

一份素材只有一个 Asset ID。类型在导入时由用户或 Agent 明确选择。项目可以引用同一个 Asset 多次，但素材之间不借用对方的正式文件。

| 类型 | 一次导入的结果 | 文件归属 | 组织和选择单位 |
|---|---|---|---|
| Image 单张图像 | 每份图像文件建立一个 Image | 自有一份受管 FITS | 单图 |
| Sequence 图像序列 | 一份有序图像清单建立一个 Sequence | 自有一到多份受管 FITS | 整组 |
| Video 视频 | 每段录像建立一个 Video | 自有一份原样受管视频 | 整段 |

```text
项目 SHO ─┐
          ├→ 序列 A ─→ A/001.fits、A/002.fits
项目 HOO ─┘
             序列 B ─→ B/001.fits、B/002.fits
             单图 C ─→ C/001.fits
             视频 D ─→ D/Jupiter.ser
```

上图路径只说明归属。A、B 即使从同一清单导入，也有不同 ID、文件和资料。C 即使与 A 的第一帧字节相同，仍是独立文件。两个项目指向 A 只增加引用，不增加 A 的文件数。删除或移动项目引用不会改变 A，永久删除 A 只处理 A 自己的文件及关联。

## 分类与填写

| 维度 | 工程取值 | 权威来源 |
|---|---|---|
| media_type | image、sequence、video | Asset 创建时确定，不靠改名转换 |
| frame_type | light、dark、flat、bias、dark_flat、unknown | 按本素材声明，不适用可空 |
| role | capture、master、intermediate、result、unknown | 对整份素材生效 |
| origin | imported、workflow | 外部导入或正式结果交付，具体来源另记 |

- 名称允许重复，界面按身份、类型和位置消歧。单图、序列、视频各自维护名称、用途、角色、备注、可选设备、实际滤镜、拍摄会话与用户填写的实际条件。序列只填一套。不同条件需要分别管理时由调用方分开导入。
- 原始图像或序列按声明用途进入校准素材视图。只有明确声明为四种校准用途的 Master Image 经登记才成为主帧。Image 和 Sequence 可分别绑定，Video 首期不提供校准绑定。
- 用户或 Agent 明确写入业务资料。文件读取限于技术解码、校验与预览，不推断缺失值。拍摄资料可空。单图或影片的处理结果保留可核实的直接来源，来源关系不赋予文件所有权。

## 数据库逻辑模型

```text
assets(id PK, media_type, name, name_key, origin, role, frame_type?, notes?,
       camera_id?, equipment_setup_id?, filter_id?, capture_session_id?,
       capture_fields?, equipment_snapshot?, row_version, created_at_utc, updated_at_utc)
managed_files(id PK, asset_id FK → assets.id, position, storage_location_id,
              relative_key, original_filename, file_format, size_bytes,
              content_sha256, registered_fingerprint, media_properties, created_at_utc)
UNIQUE(asset_id, position)
UNIQUE(storage_location_id, relative_key)
```

每个正式文件恰有一个所有者。Image、Video 仅有位置 0，Sequence 按 position 从 0 连续排列。文件 ID 用于稳定定位，顺序变化不会生成新身份。类型、文件数和非空约束在正式发布时统一验证。尺寸、通道、实际 CFA、视频帧率和转换依据按文件保存，允许各帧技术描述不同。业务资料不按帧拆表。受管路径只能由存储服务使用。

## 前端布局与交互

复用官方风格目录树、同高工具栏、表单与预览能力，支持中英文、键盘焦点、窄栏自动收缩和返回恢复。无重复标题、常驻刷新或未接入的占位操作。

```text
节点  项目  素材  设备
素材库    拍摄会话    校准库
[搜索文件名…             ] [筛选] [排序]
⌄ 图像序列
    › NGC 7000 Ha                 46
    › NGC 7000 OIII               38
    › NGC 7000 SII                52
⌄ 单张图像
      Master Dark
      Master Light Ha
⌄ 视频
      Jupiter.ser
```

图像序列、单张图像、视频三个目录直接按类型列出。组数与帧数分开。搜索命中某帧时返回所属序列及定位信息，不制造单图条目。一个序列多帧命中，序列仍只计一次。按完整查询结果筛选、排序和分页。

详情保持现有侧栏习惯，显示预览、技术信息、已填的素材资料、关联设备、会话、项目位置和可得来源。无资料不要求补齐。单图无所属序列操作，序列展开只浏览自己的帧，视频预览不登记新素材。项目入口只移除引用，库内永久删除先展示影响。

- 正式实施面向 `src/frontend_new/`、`src/astrophoto_new/` 与 `tests_new/`。旧版 `src/frontend/src/features/assets/`、`src/astrophoto/assets/` 和 `src/astrophoto/mcp/tools/library/` 只查业务能力和风险。正式替换时同步清理对应预览和专属测试，不改写其他团队记录。
