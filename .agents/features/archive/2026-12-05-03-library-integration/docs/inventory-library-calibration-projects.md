# 素材、校准、项目和 MCP 现状盘点

本次按已确认需求只读检查源码和测试入口，没有运行测试，也未验证真实宿主。设备和 FITS 另见 inventory-equipment-presets.md、inventory-fits-import.md。

## 素材与导入
- 数据库现将拍摄参数及设备快照放在 Collection，Subframe 只存身份、组和顺序，与已确认的共享模型方向一致。见 astrophoto/database/catalog_models.py。
- 前端已有部分类型、帧类型、设备及滤镜筛选；后端已有部分拍摄参数筛选。项目、拍摄参数完整覆盖及独立未知值筛选仍需逐入口核对，MCP 尚未暴露全部参数筛选。见 frontend/src/features/assets/assetFacets.ts、astrophoto/assets/catalog/schemas.py、mcp/src/astrophoto_mcp/tools/catalog.py。
- 现有单资源编辑、删除影响、删除、子帧追加及删除入口；本次检查未发现批量编辑/删除的对应路由，需继续核对已有辅助能力并设计部分成功回执。见 astrophoto/assets/catalog/routes.py。
- 宿主路径导入存在输入及组内来源路径去重，基于组和路径的键不是文件内容哈希；不能据此认定已支持跨路径内容重复识别及用户选择。见 astrophoto/assets/imports/service.py、queries.py；浏览器直传另需核对。
- 候选测试：tests/integration/test_direct_import.py、test_library_http_contracts.py、test_unified_asset_removal.py、test_photography_library.py、tests/backend/test_subframe_groups.py、test_catalog_query_contract.py、mcp/tests/test_catalog_tools.py、frontend/tests/components/AssetsLibrary.test.ts。

## 校准
- 前端、API 和 MCP 已支持单 Collection 查询候选、差异/未知、绑定和解除；现有限制为 Light 对 Dark/Bias/Flat，Flat 对 Bias/Dark Flat，尚不支持 Dark 或 Dark Flat 对 Bias。见 frontend/src/features/assets/CatalogCalibration.vue、astrophoto/assets/catalog/rules.py、routes.py。
- 现有比较涵盖相机 ID、部分参数、曝光及设备组合 ID 和滤镜；温度、1°C 规则、尺寸/通道和 Flat 的历史组合成员比较未覆盖。具体字段及未知语义需逐项核对。
- 数据库存储主帧和绑定，但目前无 Bias 校准状态；同一 Collection 可绑定多个同类型主帧，MCP 亦明确允许，与新需求的替换确认不同。当前 API/MCP 以单 Collection 为目标，缺少多 Collection 批量绑定与解除。见 astrophoto/database/catalog_models.py、astrophoto/assets/catalog/service.py、mcp/src/astrophoto_mcp/tools/catalog.py。
- 现有测试对温度不比较等旧行为有断言，实施时按新契约调整。相关测试见 tests/integration/test_photography_library.py、mcp/tests/test_catalog_tools.py、frontend/tests/components/AssetsLibrary.test.ts。

## 项目
- 跨项目引用已有支持。同一素材在同一项目不同文件夹各引用一次的目标与当前数据库按项目、类型、资源的唯一约束、领域层全项目检查、前端全项目禁用相冲突；需同步调整，特别核对 SQLite 根目录空 parent 的唯一语义。见 astrophoto/database/catalog_models.py、astrophoto/assets/projects/service.py、frontend/src/features/assets/CatalogProjects.vue。
- 已有项目树、别名、移动、文件夹和素材批量添加，以及删除影响查询；本次检查前端与 MCP 的项目和节点删除直接执行，尚未发现符合新需求的影响展示与确认。项目删除保留素材已有测试源码。见 astrophoto/assets/projects/service.py、mcp/src/astrophoto_mcp/tools/projects.py、tests/backend/test_projects.py。
- 现有批量添加项目引用在同一事务失败回滚；不能未经确认把素材批量编辑/删除的部分成功要求扩展到该操作。

## MCP 职责与验证
- equipment.py、catalog.py、projects.py 混有协议、结果投影、分页、名称解析及写入编排；逐项判断业务规则和协议适配，不能简单按文件全部迁移。扩展领域持有事务与不变量，MCP 使用公开接口。
- 现有 MCP 测试涉及项目、别名、目标身份和不确定回执；详见 tests/integration/test_library_mcp.py、mcp/tests/test_project_update_summary.py。测试源码存在不代表测试已通过或真实 Pi 已验证。

## 后续
补齐前端/API/数据库/MCP/测试逐项矩阵与准确位置；设计已确认的预设独立表，核对文件名辅助，确认可见方案后实施。以上差距为源码核对结论，全面清单和实测仍未完成。

## 跨层对应矩阵

以下“已有”仅表示找到源码入口，未证明端到端可用。

| 场景 | 前端 | 公开 API / 领域 | 数据库 | MCP | 测试入口 |
| --- | --- | --- | --- | --- | --- |
| Collection 与素材 | AssetsPanel.vue、ImportAssets.vue；组参数和导入需按新契约核对 | catalog/routes.py、direct_imports/service.py、imports/service.py 提供单项及导入入口 | catalog_models.py 将拍摄参数存组，Subframe 存身份与顺序 | tools/catalog.py 有查询、导入与单项修改删除；批量与预检需补齐 | test_direct_import.py、test_photography_library.py、mcp/tests/test_catalog_tools.py |
| 组合筛选 | assetFacets.ts 已有部分条件；项目和拍摄参数待补齐 | catalog/schemas.py 有部分拍摄参数过滤；未知筛选待核对 | 当前参数位于 Collection 等记录 | catalog.py 暴露部分筛选，完整参数及项目条件待补齐 | tests/backend/test_catalog_query_contract.py |
| 校准绑定 | CatalogCalibration.vue 支持单组候选、差异与绑定；类型、批量待扩展 | catalog/routes.py、service.py、rules.py 支持单组；匹配及替换契约待更新 | catalog_models.py 保存绑定；Bias 状态及同类型替换待设计 | catalog.py 为单组 find/bind/unbind；需支持目标能力 | test_photography_library.py、mcp/tests/test_catalog_tools.py |
| 项目引用 | CatalogProjects.vue 有树、移动及别名；按全项目禁用重复、删除确认待调整 | projects/service.py 全项目限制重复，已有影响查询及增删 | catalog_models.py 按项目、类型和资源唯一；需支持跨文件夹并处理根目录 | tools/projects.py 有树和引用操作；删除确认契约待调整 | tests/backend/test_projects.py、tests/integration/test_library_mcp.py |

- 矩阵为已检查入口，不代表穷举，也不代表测试通过。设备和预设的矩阵见 inventory-equipment-presets.md，FITS 细节见 inventory-fits-import.md。
- 历史的源路径去重为现状，不应视为用户要求的内容重复检查；用户已撤销内容查重，但受管路径安全和冲突处理仍须维护。
