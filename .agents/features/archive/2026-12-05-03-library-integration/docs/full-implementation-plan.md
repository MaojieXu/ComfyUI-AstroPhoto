# 素材库与 MCP 全面实施计划

## 目标与范围

完成本 Feature 的素材、设备、相机预设、校准场和项目需求，全面梳理相关 MCP Tool，把业务用例优先收敛到 astrophoto，并完成前端、公开 API、后端和 MCP 的联调。前端和 Agent 共享后端业务规则；MCP Tool 只承担轻量的工具和协议适配。

目标行为以 PRD.md 与 assets-projects.md、equipment-presets.md、calibration.md、mcp-integration.md 为准；现状证据见 seven-step-inventory.md。用户可见前端具体方案须由主 Agent 设计并获用户明确确认后修改业务代码。

## 当前相关 Tool 与处理范围

- 设备和组合：mcp/src/astrophoto_mcp/tools/equipment.py 中 equipment_*、optical_train_* 的查询、创建、更新、归档和删除。现有名称列表与详情的多次解析、修改结果与关联影响逐项检查；设备成员名称处理先核对后端现有实现并复用。
- 素材和校准：mcp/src/astrophoto_mcp/tools/catalog.py 中 library_list、library_get、library_list_subframes、library_inspect_folder、library_import、library_import_status、library_add_subframes、library_update、library_deletion_impact、library_remove、library_remove_subframe、library_find_calibration、library_bind_calibration、library_unbind_calibration。新增预设和批量所需能力。
- 项目：mcp/src/astrophoto_mcp/tools/projects.py 中 project_list、project_get、project_create、project_update、project_delete、project_create_folders、project_add_assets、project_update_node、project_remove_node、project_impact。
- 同时核对相关 clients、models、runtime、公开 HTTP API、前端消费者、工具说明及测试。清单作为本次盘点起点，实施前以实际注册结果和最新工作树逐项复核，覆盖所有相关 Tool，不能只改示例函数。

## 三端职责与重构

- astrophoto 领域服务优先持有项目/素材名称及逻辑路径解析、关联查询、素材摘要、校准匹配及替换、相机预设收录去重、项目引用、删除影响重核、事务与文件恢复。必要时扩展公开 API，让前端和 MCP 使用一致的后端用例。
- MCP tools 负责工具声明、输入输出适配与公开 API 调用；MCP 可保留自身协议所需续页状态、目标实例绑定、会话确认、外部响应边界验证和回执不明时查询原目标。不能把原业务代码仅从 tools 移到 MCP clients 冒充业务下沉。
- 具体例子：project_get 的项目定位、路径解析、文件夹与素材引用分支、跨实体查询和业务投影由后端查询用例承担；Tool 只准备参数与 MCP 续页/目标信息、调用公开接口并适配结果。后端必须根据实际数据库读取边界定义一致性；单次 HTTP 不自动保证跨页快照。
- 项目批量添加的名称解析和引用验证在后端事务内完成；素材名称/子帧定位、校准预检与替换同样按业务所有者收敛。用户确认与 MCP 续页机制保留在协议边界，删除提交时后端重核影响。
- 单次查询不可仅凭当前名称推断身份；保留实例、资源身份与变更校验，未知回执先查询原目标；业务错误不应被伪装为输入错误或空结果。

## 实施顺序和每步结果

1. **契约及工具基线**：以当前工作树复核 Tool 清单、前端入口、API、数据库、现有测试及并行数据目录/MCP 生命周期 Feature；为每个 Tool 标注当前用例、后端目标和必须保留的协议能力。
2. **设备与预设**：扩展设备常用字段和历史快照；新增独立相机预设表与公开能力，按用户确认的未知值、1°C、自动收录、默认 Binning 和删除规则实现，保证写事务一致。
3. **素材**：Collection 共用参数；文件名仅作辅助，不读取或写入 FITS 元数据，不检查内容重复；实现批量操作、项目关联和可区分的部分成功。
4. **校准**：后端统一适用类型、差异及未知、温差、Bias 状态、同类型替换及批量绑定/解除；无可靠尺寸通道信息时提示未知，不恢复 FITS 读取。
5. **项目与 MCP 业务下沉**：实现跨项目及同项目不同文件夹引用、删除影响及确认；project_get、项目批量引用和相关素材/设备 Tool 的业务查询及编排由 astrophoto 公开用例承接。MCP 随每个领域同步接入，而非最后才移植。
6. **跨端联调**：对照每项需求及 Tool 验证 UI、公开 API、数据库和 MCP 的结果、错误、事务和状态一致；同步长期产品、领域、API 文档与受影响工具说明。
7. **完整验证与验收**：每个增量先做风险相称的验证；用户明确收尾或要求全量时按 Feature Pipeline 执行 Feature 测试和受影响模块回归。在真实 ComfyUI 和 Pi 验证主要流程，用户自行预览并确认界面；分别记录自动化、模拟、宿主、Pi 和用户确认，不能互相替代。

## 联调与安全边界

- 不引入历史兼容层或迁移；新预设表与数据目录生命周期协调，Schema 变化仅在明确隔离的测试数据根验证。后端修改后按项目要求核对宿主、端口和数据根，重启并确认加载。
- MCP 使用当前宿主绑定和公开 API，不访问业务数据库或自启存储。数据目录与 MCP 生命周期 Feature 的进行中修改须在实施及集成时重读和协调。
- UI/UX 由主 Agent 负责；具体可见方案获用户明确确认后再修改相关业务代码，真实宿主界面由用户预览确认。常规字段、内部组织、错误映射及测试细节由实施者按现有代码和项目规范处理，不逐项打断用户。
- 成功标准：每条已确认需求与每个相关 Tool 都有业务责任、公开入口和验证证据；重点验证 project_get 的路径、素材引用、递归、续页、目标变化，以及校准匹配、预设并发、项目删除与批量部分成功。未覆盖项如实记录。
