# 素材库与设备库 HTTP 分层实施

## 开发进度

| 需求 | 状态 | 集成责任 |
| --- | --- | --- |
| R1 宿主 HTTP 契约 | 已实现 | 公共注册、授权、解析、错误转换、安装依赖与清单生成已接入。 |
| R2 素材库 | 已实现 | 宿主导入、直传、文件登记、分类校准、项目树和受管文件协调器均已拆分，内部调用者和旧测试入口已迁移。 |
| R3 设备库 | 已实现 | 单台设备和组合贯通请求模型、事务、查询与写入；跨域解绑和快照的验证见 TEST。 |
| R4 测试、文档与接手 | 已实现 | 实际声明生成接口参考，CI 检查全域成功路径。隔离、消费端与实机证据见 [TEST](TEST.md) 和[方法对照](assets/http-behavior.md)。 |

## 本轮范围与代码位置

| 原入口 | 目标所有者与修改内容 |
| --- | --- |
| `astrophoto/api/routes.py`、`astrophoto/api/storage.py` | 宿主挂载业务声明，统一选择授权、正文策略和输出。每个路由描述绑定实际处理器及适用模型。 |
| `astrophoto/api/assets.py`、`astrophoto/api/direct_import.py` | `astrophoto/assets/imports/`、`astrophoto/assets/direct_imports/` 各自拥有宿主路径与浏览器上传业务，独立维护文件发布、持久任务和恢复操作。 |
| `astrophoto/api/library.py`、`astrophoto/api/catalog.py` | `astrophoto/assets/library/`、`catalog/`、`projects/` 按文件登记、分类和项目分工。类型化导入归入导入模块。两组删除入口共用受管删除协调器。 |
| `astrophoto/api/equipment.py`、`astrophoto/equipment/service.py`、`astrophoto/equipment/trains.py` | `astrophoto/equipment/devices/`、`astrophoto/equipment/trains/` 按业务资源提供入口与服务。 |
| `scripts/api_inventory.py`、`scripts/render_api_reference.py` | 从同一份实际注册声明与 Pydantic 模型生成 `docs/api/inventory.json` 和 HTTP 参考页，核对有无 Siril 两种组合。 |

## 设计决定

- 业务操作持有事务。写入函数接收已有会话，读取当前状态和修改状态的步骤共享同一事务。受管删除、改名和直传发布继续由具备恢复上下文的所有者协调。
- 路由声明按顺序注册，项目和子帧组专用路径先于有重叠的通用分类路径。真实请求检验最终匹配。
- 每个业务切片同时更新实现、内部调用方和行为用例。公共注册和生成产物集中整合。测试结果及覆盖缺口统一写入[测试记录](TEST.md)。

## 修改记录

2026-12-01 用户确认完整实施。需求、分工和重构前基线落入本目录的 `PRD.md`、`DEV.md`、`TEST.md`。

HTTP 注册、模型、授权和分派进入 `astrophoto/api/{contract,routes,security,dispatch}.py`，`astrophoto/api/storage.py` 保留存储业务入口。61 个处理器的实际模块从声明回读，宿主导入 10 条、直传 5 条、文件库 7 条、项目树 10 条、分类校准 15 条、设备和组合各 7 条。架构与测试入口更新于 `docs/architecture/{overview,ownership}.md`、`docs/development/{testing,setup-and-testing}.md` 和 `docs/domains/{assets,equipment}.md`。

`docs/product/requirements.md` 澄清子帧组的来源与目标。Reference 选择一个完整来源目录，Copy 可从多个目录选文件并写入一个工作区。预检前从 Copy 清单逐项移除的产品要求仍然有效，当前界面差异记录在 TEST。

受管文件协调器继续持有锁、事务和恢复日志。SQL 查询和写入分别移到 `astrophoto/assets/managed_queries.py`、`managed_writes.py`，导入组登记移到 `astrophoto/assets/groups/`。已清理磁盘目录的空组改名时更新同工作区的目录登记，补入 `docs/domains/storage.md` 和改名测试。

`mcp/tests/test_disclosure.py` 的完整性断言核对独立服务实际注册的工具名集合和远程调用可见的两项工具，继续覆盖自动、固定目标和远程模式。模块的生产工具清单沿用公开契约。

`.github/workflows/ci.yml` 的非宿主集成步骤启用 `tests/library_http_report.py`，按实际成功响应核对 61 个方法和模板，逐 Python 版本上传 JSON。接口提取器仅暂存和恢复 `COMFYUI_URL`，保留后续打包步骤使用的 Git 运行环境。

集成后统一重建 `docs/api/inventory.json` 与 `docs/api/http/routes.md`，同步 HTTP 操作契约及架构／测试导航。原 `astrophoto/api/{assets,catalog,direct_import,equipment,library}.py` 已移除。根依赖声明、`uv.lock`、发行清单及构件加载测试均按新的模块位置更新。

审查修正涉及 `astrophoto/assets/projects/schemas.py`、接口快照及其契约测试。项目列表分支的 JSON Schema 明确排除 `name`，与运行时选择按名查询分支的条件一致。覆盖观察器按实际注册处理器的声明确认方法、路径、分组与成功码，同路径的测试替身不会计入覆盖。
