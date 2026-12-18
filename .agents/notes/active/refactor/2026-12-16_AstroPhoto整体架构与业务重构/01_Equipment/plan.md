# Phase 1 设备与设备组合

[进度](../log.md) · [边界](../overview.md) · [Q10、Q11](../decisions.md)

## 已确认方案 C

数据库、HTTP、前端及 MCP 的设备、组合与成员 ID 统一为正整数。MCP 读取还支持精确名称，修改和删除复用已核实的整数 ID。无双轨、无迁移。见[数据约束](database.md)、[MCP 参数](mcp.md)及[验收](acceptance.md#方案-c-身份验收)。

## 当前开发依据

先按操作核对[设备规则](../../../../../../docs/modules/equipment.md)、[共享契约](../../../../../../docs/contracts.md)和实际调用方。前端实现见[前端接入](../../../../../../docs/frontend/development.md)，业务层见[业务服务](../../../../../../docs/backend/services.md)。证据见[验收矩阵](acceptance.md)。

## 前置条件

复用 [Phase 0 公共设施](../00_Infrastructure/architecture.md)的运行时、存储绑定、状态与身份、MCP 发现、提交后通知及恢复。测试服务不进入生产注册。两组实际路由和能力为 equipment 与 equipment_setups，共用 equipment 通知范围。

## 设计基线与交付边界

[本轮五项决定](../decisions.md#phase-1-设备详细设计复核) 已确认。本目录描述目标契约。以下工程取值按当前单用户场景设计，可按实测调整，变更时同步两端示例及测试。实际接入和覆盖限制见本阶段验收。

| 核对点（相对仓库根） | 沿用能力 | Phase 1 增量 |
|---|---|---|
| src/astrophoto_new/app.py、api/registry.py、schemas/status.py | 正式路由组合、运行时和存储绑定、能力对象 | 注入共享设备服务，逐项注册设备与组合。未提供的能力省略；已接入但不可服务时 available=false，附安全 reason_code |
| database/models/__init__.py、core/receipts.py、host/events.py | 显式模型导入、提交回执、提交后通知 | 三表进入正式元数据，成功写入按 resource_id 核对，通知 equipment |
| api/middleware/security.py、api/errors.py、mcp/entrypoints.py | 存储双身份、错误分级、公开详情白名单 | 两入口补齐受控领域冲突与校验详情，不能直接输出内部异常 |
| mcp/discovery.py、mcp/operations/、mcp/registry.py | 四入口、按类别返回模型生成的 Schema、调用时复核 | 一个 equipment 分类，逐项开放 14 个操作，不公开内部工具 |
| src/frontend_new/src/runtime/、host/runtimeEvents.ts、api/ | Sidebar 统一持有身份、资源刷新、草稿保护、反馈与传输 | 声明两组存储路由，绑定目标，接入真实业务查询、回执解析与错误恢复 |

正式装配从 src/astrophoto_new/host/extension.py 的 services、routes、catalog 三个入口核对。服务工厂接收 Database，构造路由和目录时不借库。前端按 docs/frontend/components.md 先查 shared/ui 和 shared/components，沿用宿主公开能力。阶段设计不要求复制公共控件或基础设施。

### 业务服务边界

HTTP 与 MCP 将协议输入转换成同一组业务参数。每次调用只借一次当前库服务。两个资源分别提供以下操作，类型名和字段以 [HTTP 数据字典](http.md) 为准。实现可沿用现有模块风格，不要求另建通用 CRUD 框架。

| 服务操作 | 返回与副作用 |
|---|---|
| list(query)、get(目标) | 各自的 Page、Detail。查询不改变版本、使用记录或排序 |
| create(input) | Committed 携带新 ID 回读依据及 Detail。组合另存同样走创建，无复制源写入 |
| update(id, expected_version, changes) | 有效变更通过 Committed 返回最新 Detail，无变化直接返回 Detail。只合并显式字段，原位修改遵守两个领域的保护规则 |
| usage(目标, query)、deletion_impact(目标) | UsagePage、Impact。检查当前依赖，预检不预留删除权 |
| delete(id, expected_version, confirmation) | Committed 携带已删除 ID。HTTP 映射为 204，MCP 映射为结构化结果 |

每个变更只针对一个目标。服务拥有事务及提交结果，协议层负责输入、身份、输出和脱敏。UI 和 Agent 不能自行判定无引用。业务拒绝、已确认提交、结果未知分别处理。无变化不产生通知。

只读详情、引用和预检在 MCP 可传精确名称或整数 ID，HTTP 路径使用整数 ID。名称与 ID 的适用范围见 [MCP](mcp.md)。

### 接入次序

1. 1.1 一并建好三表及引用查询基础，避免组合未开放时把未知依赖当作空。1.2～1.3 优先开放单件列表、详情、创建、编辑，1.4～1.6 接入组合。按实际已提供的操作注册，不提前暴露未实现写入。
2. 能力键 equipment 与 equipment_setups 各自代表对应领域完整的七项操作。分批开发时可内部联调已有路由，正式界面只有该组能力完整才开放；单件能力不依赖组合管理界面。1.7 是两组保护规则联合核验，单组上线前自身保护已生效。
3. 1.8 使用同一组资料完成 [P1 验收](acceptance.md)，分别记录隔离数据、8188 正式入口、8765 工具和用户体验。禁止以旧接口或 Probe 填补能力缺口。

## 交付结果

R5、R6、R9、R10。用户可仅凭名称和产品描述登记相机，在设备页组装常用配置，在 MCP 查回同一配置。之后即使出售相机也能识别旧组合。设备页不依赖素材库已有数据。保留既有侧栏，排除硬件控制、光学计算、参数推断与拍摄调度。

## 阅读顺序与职责

1. [单件设备](equipment.md) 和 [设备组合](equipment_setup.md) 定义身份、成员及允许的操作。
2. [交互](ui.md) 定义页面、返回与异常行为。[数据库](database.md) 定义持久化和事务。
3. [HTTP](http.md) 和 [MCP](mcp.md) 共享业务操作与错误语义。
4. [验收](acceptance.md) 区分本期可验证项和后续真实集成项。

## 实施批次

| 顺序 | 工作及依赖 | 完成标志 | 当前状态及相关用例 |
|---|---|---| ---|
| 1.0 | 对照新版公共 API、权限、状态能力、存储与测试入口，定稿请求样例 | 前后端对同一示例能解释空值、错误、版本和分页 | 已核对 · P1-01、07、13 |
| 1.1 | 设备表、身份与类型约束、服务 | 同型号分开保存，冲突无部分写入 | 已实现 · P1-01、03、06 |
| 1.2 | 设备 HTTP、MCP 及契约测试 | 两入口同一 ID 可互查 | 已接入 · P1-07、15 |
| 1.3 | 设备树、详情、创建、编辑与中英文 | 旧规格移除，返回与冲突不丢输入 | 已实现 · P1-08、09、16 |
| 1.4 | 组合及有序成员服务 | 角色校验、成员复用、原子更新 | 已实现 · P1-02～06 |
| 1.5 | 组合 HTTP、MCP 与契约测试 | 列表、详情和另存回读一致 | 已接入 · P1-10～15 |
| 1.6 | 组合表单、成员详情、快速建档 | 取消可返回，保存后选中正确 ID | 已实现 · P1-04、16 |
| 1.7 | 联通停用、恢复、使用查询、删除预检与历史保护 | 两端均不能绕过依赖，阻止原因可定位 | 当前依赖已实现 · P1-10～12，真实素材见 2.4 |
| 1.8 | 隔离数据联调、真实 MCP、用户预览 | 记录可验收结果和后续依赖，不用模拟替代实机 | 自动化分批通过，P1-16 最终体验待用户确认 |

## 迁移与边界

- 新后端在 src/astrophoto_new，公共测试在 tests_new。复用公共数据库会话、异常、权限和日志。HTTP 与 MCP 只适配协议，写规则集中在业务服务。
- 前端在 src/frontend_new/src/features/equipment。页面与树只使用 EquipmentSetup 和当前能力声明。按[总览 R7](../overview.md#当前需求与决定)当场清理残留的旧组合别名、单附件格式、旧规格解析及专属测试，不维护双契约。
- 每批同步测试。获准实施后直接接入 8188 新版工作台与 8765 MCP，按真实设备接口与可用能力验证。未接入功能明确提示。自动化测试独立，正式发行另行安排。
- 本期实现设备与组合间的真实引用保护。素材历史分支用明确输入验证业务判断。Phase 2 在开放素材关联前同批落实历史标记、快照、引用查询和并发复核。Phase 3 接入会话反查。缺失已启用依赖的核验结果时不能放行删除。
- 不开发额外设备版本库、影像解析或模拟线上素材。业务实施、脚本与用户验收分别记录。
