# 报告 03-架构：lane「架构文档」迁移记录

本轮把第二轮调查（report-02 系列）中已确定、且仅涉及架构页的 5 项结论落进 `docs/architecture/`，不改代码、测试、归档与其他 docs。CON-22（`api/contract.py` 开关无计划模型）与阶段 4/5 未完成项按任务要求保持现状，不写成已实现。

## 0. 读取与核对范围

| 依据 | 内容 |
| --- | --- |
| 规范 | `AGENTS.md`（根 + 扩展）、`docs/README.md`（文档权责与按任务加载） |
| 调查报告 | `report-02.md`（§4 分类汇总、§9 待决主题）、`report-02-a13-arch-backend.md`（F19/§3.3 C-2、B-2、D-1/D-2）、`report-02-a11-library-http.md`（§5 分层原则、分组映射）、`report-02-a7-contract-governance.md`（§4.6 B-04、§5 A1）、`report-01-docs-arch-dev.md:143-144,246`（ARCH-11 日志枚举） |
| 归档记录 | `.agents/features/archive/completed/refactor/2026-12-04_架构重设计与后端分层/log.md`（未完成 1/2/8 项） |
| 源码核对 | `astrophoto/app.py`、`astrophoto/api/{routes,contract,dispatch,security}.py`、`astrophoto/storage/{lifecycle,runtime,schemas,routes}.py`、`astrophoto/assets/groups/{queries,writes}.py`、`astrophoto/system/{runlog,diagnostics}.py`、`astrophoto/host/bootstrap.py`、`mcp/src/astrophoto_mcp/{api/http,runtime/runlog}.py`、`docs/api/inventory.json` |

核对中发现两处与任务前提不一致，按实际实现落笔：

1. **不存在 `astrophoto/api/host.py`。** 私有实例前缀由 `astrophoto/host/bootstrap.py:29` 生成，`astrophoto/api/routes.py:84-104` 逐条镜像注册并要求 `X-AstroPhoto-Agent: 1` + 单值 `X-AstroPhoto-Runtime-ID`。`report-02-a7` 引用的“`LibraryHTTP` 迁至 `api/host.py`”（`DEV.md:189`）已与现状不符，现 MCP 侧客户端在 `mcp/src/astrophoto_mcp/api/http.py`。
2. **`astrophoto/api/` 实际只有 `contract/dispatch/errors/routes/security`。** 各域路由在域包（`system/routes.py`、`storage/routes.py`、`assets/**/routes.py`、`equipment/{devices,trains}/routes.py`、`workflow/{canvas,preview}/routes.py`）。`docs/architecture/overview.md` 业务后端行的既有描述与此一致，无需修正（见 §2 第 6 行）。

## 1. 迁移条目表

| # | 源 | 目标章节 | 处置 |
| --- | --- | --- | --- |
| 1 | `report-02-a11-library-http.md` 分组映射行（`imports/direct_imports/library/catalog/projects/groups` 各有所有者）、`astrophoto/assets/groups/{queries,writes}.py` | `ownership.md`「素材与设备的调用边界」 | 已补 `groups/`：登记导入组与成员链接、汇总跨工作区分布；并注明它无独立路由（写入经导入事务、读取经 `library/` 的导入组路由） |
| 2 | `report-02-a13-arch-backend.md` F19 / §3.3 C-2：`storage/lifecycle.py:25,51` 引 `..app.AstroPhotoRuntime`；`report-02-a7` §4.6 B-04 | `ownership.md`「责任与依赖」`astrophoto/storage/` 行 | 该行按实现重写：存储持有开库/搬迁/重建状态机、锁与失败清理，但开库取得的是组合根的 `AstroPhotoRuntime`，业务服务构造与恢复仍在 `astrophoto/app.py`；存储不导入素材、设备模块。未新增依赖方向规则（不裁决 C-2 的“例外”问题） |
| 3 | `report-01-docs-arch-dev.md:143-144,246`（ARCH-11）、`report-02.md:210`（CON-18）：`astrophoto/system/runlog.py:149` 非法/缺失来源回落 `host`；`mcp/.../runtime/runlog.py:224` 写 `mcp.log` | `diagnostics.md`「结构化日志」字段表 `source` 行 | 已补 `host`、`mcp.log` 两个取值，并说明前者是回落值 |
| 4 | `mcp/.../runtime/runlog.py:281,313`（`outcome="rejected"`）、`report-02.md:210` | 同上 `outcome` 行 | 已补 `rejected` |
| 5 | `astrophoto/api/routes.py:84-104`、`astrophoto/host/bootstrap.py:29`、`mcp/.../api/http.py:19-20,101,114` | `overview.md`「生命周期与数据流」第 5 步 | 新增一句：启用 MCP 时宿主为每个运行时生成随机实例前缀，业务路由额外以 `/astrophoto-instance/{uuid}/astrophoto/v1/**` 注册镜像，内嵌 MCP 经该前缀与实例身份头访问，与浏览器入口隔离。只写实现与用途，不写头名、不写是否对外公开 |
| 6 | `astrophoto/api/`、`astrophoto/host/`、`astrophoto/{system,storage,assets,equipment,workflow}/routes.py`、`docs/api/inventory.json`（12 个分组） | `overview.md`「组成与技术栈」组成表 | 核对一致（api 只做注册/授权/分发，声明随域包组织），未改 |
| 7 | `report-02-a13-arch-backend.md` D-1/D-2（`overview.md:11-18`、`ownership.md:5-24`、`diagnostics.md:28-45` 已固化的模块职责与公共日志） | 三页现状 | 核对一致，未改 |
| 8 | `report-02-a13-arch-backend.md` F17/F18/B-2（阶段 4 声明收敛、阶段 5 计划模型未实施） | — | 三页均无“已收敛/已模型化”表述，保持现状，未加任何“已实现”措辞 |

## 2. 改动与行数变化

| 文件 | 改动行 | 行数 | 字节 |
| --- | --- | --- | --- |
| `docs/architecture/ownership.md` | 2 行改写（storage 责任行；素材调用边界首段） | 47 → 47 | 6,994 → 7,421（+427） |
| `docs/architecture/overview.md` | 1 行改写（生命周期第 5 步） | 34 → 34 | 4,573 → 4,881（+308） |
| `docs/architecture/diagnostics.md` | 2 行改写（`source`、`outcome`） | 63 → 63 | 6,096 → 6,238（+142） |

均为原地替换，无新增章节、无删除段落、无新增链接。`docs/architecture/frontend.md` 的改动属其他 lane，本轮未触碰。

## 3. 保留待决项

| # | 事项 | 现状与原因 |
| --- | --- | --- |
| D1 | CON-22：`astrophoto/api/contract.py:96-113` 的声明开关（`raw/native/typed/requires_storage/body_required/single_query_values/quiet`）无“显式路由种类”模型，阶段 4 未实施；阶段 5 计划模型同样缺失 | 任务明确不裁决。三页未新增相关描述，`ownership.md`/`overview.md` 现有“按域声明 + 集中注册”表述与实现一致，不构成误述 |
| D2 | `outcome` 实际还有 `ready`（`astrophoto/storage/lifecycle.py` 的 `storage.open/relocate/reset`） | 不在任务列出的 3 个缺失枚举内，本轮未补；是否应改成 `succeeded` 属生命周期语义决定，需另行裁定 |
| D3 | `source` 不校验白名单：`_SOURCE` 正则（`astrophoto/system/runlog.py:27`）接受任意 `[a-z][a-z0-9_.]{1,63}` | report-01 建议加一句“未登记值不会被拒绝”，本轮按“仅补缺失枚举”要求未写入，避免新增规则 |
| D4 | 私有实例前缀是否在 `docs/api/http/README.md` 公开（DEC-07） | 本轮只在架构页说明用途与隔离目标；URL 规则、身份头名称、是否对外公开仍待产品/API 决定 |
| D5 | `report-02-a14` 记录的两处 diagnostics 相关偏差：`SIRIL_GUI_ONLY` 未在 `error_catalog.py` 登记（文档读起来像已登记）、`StorageError.message` 实际只能经 `str(exc)` 取得 | 属“改文档还是改实现”的选择，需用户裁定；且 `message` 表述同时出现在 `docs/development/standardization.md`，超本轮可写范围 |
| D6 | `report-02-a7` A1：`pending_deletion_cleanup` 未进 `docs/api/http/contracts.md` 与 `routes.md` | 目标文件不在本轮可写范围 |

## 4. 验证命令与结果

| 命令 | 结果 |
| --- | --- |
| `uv run pytest tests/packaging/test_document_navigation.py -q` | 4 passed（文档链接与行锚门禁） |
| `uv run pytest tests/packaging -q` | 1 failed, 31 passed。失败项 `test_frontend_translation_keys.py::test_public_frontend_literal_keys_use_public_dictionaries_only` 缺 `fits.emptyFolder` 词条（`frontend/src/features/nodes/sources/fitsSource.tsx:269` 使用，`frontend/src/i18n/locales/*` 未定义），与三份架构页无关，属工作树既有前端缺口 |
| `git diff --stat -- docs/architecture/` | `diagnostics.md` / `overview.md` / `ownership.md` 各 2 行内替换（`frontend.md` 为其他 lane 改动） |
| `git show HEAD:<file> \| wc -l` 对照 | 三页行数均未变（47/34/63） |

未运行：后端、集成、MCP 测试，前端 typecheck/lint，`scripts/api_inventory.py`，真实宿主 8188。

## 5. 未覆盖

1. 只核对任务指定的三页；`docs/product/**`、`docs/api/**`、`docs/domains/**`、`docs/integrations/mcp.md` 中与实例前缀、日志字段、存储分层相关的表述未逐页复核。`docs/integrations/mcp.md` 现无实例前缀说明，本轮未回填（不在可写范围）。
2. 实例前缀只做静态核对（`routes.py` 的注册与头部校验分支、MCP 客户端拼接），未启动宿主验证 403 与镜像路由实际可达。
3. `docs/api/inventory.json` 未重新生成，12 个分组的计数口径未复算。
4. 依赖方向以 `grep` 与 import 表判断，未做导入图实测；`# 依赖方向` 的“单向”声明是否需写成例外，仍按 C-2 待决。
5. 未改 `report-03.md`，未运行 `report-03` 相关汇总流程。
