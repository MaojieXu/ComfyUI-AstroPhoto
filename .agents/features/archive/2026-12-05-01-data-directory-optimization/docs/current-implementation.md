# 数据目录：当前实现梳理

本页是源码静态阅读所得的现状，不代表优化后的设计，也不代表真实宿主已验证。

## 1. 概念与位置

- 数据目录保存配置、SQLite、默认素材工作区和运行数据。默认是运行 ComfyUI 的用户目录下 `~/.astrophoto`；现有代码还允许通过 `ASTROPHOTO_HOME` 覆盖。路径解析见 `astrophoto/core/paths.py`。
- 素材工作区是受管文件的存放位置。默认工作区在数据目录的 `storage/Local/`，也支持登记其他路径；它与数据目录本身的路径不是一回事。
- 已有实现支持整库位置登记、离线搬迁和回滚，也支持素材工作区迁移。这是现状，不等于目前产品要求。

## 2. 从启动到开库

1. ComfyUI 调用 `AstroPhotoExtension.on_load()`。`astrophoto/host/extension.py` 创建宿主运行时并注册路由、节点和清理回调；此时数据目录尚未打开。
2. 打开 AstroPhoto 面板时，`frontend/src/api/status.ts` 先请求 `GET /astrophoto/v1/status`；存储不是 ready 时调用 `POST /astrophoto/v1/storage/open`。侧栏调用入口位于 `frontend/src/features/sidebar/Sidebar.tsx`。
3. `astrophoto/storage/routes.py` 将开库请求交给 `StorageLifecycle.open()`。`astrophoto/storage/lifecycle.py` 管理 not_open、opening、ready、failed、closing、closed 状态，并合并并发开库请求。
4. 常规宿主路径经 `DataRoots.open()` 找到有效数据根、取得协调锁，再由 `StorageRuntime.initialize()` 初始化。相应实现位于 `astrophoto/storage/data_root.py` 和 `astrophoto/storage/runtime.py`。
5. 首次创建时生成库与初始工作区身份，写入 `config/manifest.json`、`config/settings.json`，建立 `database/assets.db`、默认工作区及缓存等必要内容，完成后将 manifest 标记为已初始化。主要逻辑位于 `astrophoto/storage/initializer.py` 和 `astrophoto/storage/runtime.py`。
6. 已有库打开时读取配置、核对身份及数据库；已初始化的数据库缺失时报告 `RECOVERY_REQUIRED`，不会直接创建新库。初始化还会检查默认工作区并恢复相关未完成操作。
7. 成功后生命周期发布服务，前端和 MCP 才可通过宿主 API 使用素材等业务。MCP 不主动开库；未开库时提示先打开 AstroPhoto 面板，见 `mcp/src/astrophoto_mcp/runtime/target.py`。
8. 开库失败时服务不发布；状态保存错误码、有限的公开详情和诊断 ID，前端可重试。宿主退出时生命周期负责关闭服务及释放资源。

## 3. 当前目录的主要内容

```text
.astrophoto/
├── config/               # manifest、settings、数据根位置登记及协调锁
├── database/             # SQLite 数据库及按需出现的 WAL/SHM
├── storage/Local/        # 默认工作区、身份标记、受管素材及暂存
└── runtime/              # 锁、缓存、日志与操作恢复相关内容
```

其他工作区可在数据目录之外；缓存也有宿主临时目录参与。实际文件会随运行和操作按需产生，上图不是完整清单。

## 4. 对外接口与内部职责

| 位置 | 当前职责 |
| --- | --- |
| `astrophoto/host/extension.py`、`bootstrap.py` | 宿主装配、注册接口、创建生命周期与退出清理。 |
| `astrophoto/storage/routes.py`、`schemas.py` | aiohttp 路由声明与 Pydantic 请求、响应契约。包括状态、打开、设置、工作区、缓存与迁移接口。 |
| `astrophoto/storage/lifecycle.py` | 管理开关状态、并发请求和对外错误。 |
| `astrophoto/storage/data_root.py` | 根位置登记、锁、整库搬迁及回滚。 |
| `astrophoto/storage/initializer.py` | 创建和校验初始目录、manifest、settings 与身份标记。 |
| `astrophoto/storage/runtime.py` | 初始化数据库与工作区、组合素材/设备/导入等服务、恢复操作、关闭资源；目前承载多种职责。 |
| `astrophoto/storage/locations.py`、`migration.py` | 工作区登记与检查、工作区搬迁。 |
| `astrophoto/database/manager.py` | SQLite 连接、结构与数据库身份管理。 |
| `frontend/src/api/status.ts`、`frontend/src/features/sidebar/Sidebar.tsx` | 面板查询状态并发起开库。 |
| `mcp/src/astrophoto_mcp/runtime/target.py` | 探测宿主与开库状态并选择目标。 |

`GET /astrophoto/v1/storage` 可查询存储详情；`POST /astrophoto/v1/storage/init` 是已开库后的布局检查操作，不是首次开库接口。

## 5. 和现行产品描述的主要差异

| 议题 | 产品文档中的方向 | 当前实现 |
| --- | --- | --- |
| 数据目录地址 | 固定于运行用户目录。 | 默认用户目录，允许 `ASTROPHOTO_HOME`。 |
| 配置 | 需求描述合并为 `config/config.json`。 | 分别使用 `manifest.json`、`settings.json` 等文件。 |
| 搬迁 | 暂不提供整个数据目录或素材存储目录的搬迁功能。 | 存在整库预检及离线搬迁、回滚，也有工作区迁移接口。 |
| 打开时机 | 生命周期文档描述启动检查。 | 前端打开面板后调用 API 开库；这是此前单独确认过的设计，需要统一文档措辞。 |

产品方向见 `docs/product/场景/AstroPhoto 数据目录 生命周期.md`；实际契约和已实现行为还应对照 `docs/domains/storage.md`。本 Feature 尚未决定如何处理现存数据和接口，不据此直接删除或重建任何目录。
