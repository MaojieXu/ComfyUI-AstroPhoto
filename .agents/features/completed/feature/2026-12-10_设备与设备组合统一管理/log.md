# 设备与设备组合统一管理

## 当前状态
- 完成，已归档。全量自动化与独立审查通过。真实宿主与外部客户端未验收。
- 已检索暂缓区，未发现暂缓 Feature。

## 当前需求
- R1：设备与设备组合在 MCP 的 `equipment` 分类统一发现，保留现有十个工具的能力。
- R2：保留渐进式发现；初始工具列表不注入业务工具。
- R3：设备组合工具采用 `equipment_group_` 前缀，直接替换旧名称。
- R4：将两类工具声明合并至 `tools/equipment.py`，保留现行 operations、API 和 protocol 职责边界。

## 方案与决策
- 现状：`discovery.py` 将 `equipment_` 和 `optical_train_` 分到两个分类；两个工具文件分别注册五个工具，共用 EquipmentAPI。
- 名称映射：`optical_train_list/get/create/deletion_impact/delete` 分别改为 `equipment_group_list/get/create/deletion_impact/delete`；设备工具名称不变。
- 1. 合并工具定义，调整 `server.py` 导入及注册；保留参数、返回、注解和业务行为。
- 2. 将两类工具归入 `equipment` 分类，更新分类说明和使用指南；保留初始发现入口和调用方式。
- 3. 更新 `operations/equipment/groups.py` 的分页操作标识、管理 Skill 和其他调用方；分页绑定与失效规则保持现行职责。
- 4. 重新生成 `docs/api/inventory.json`，核对并更新 `docs/api/README.md`、`docs/modules/mcp.md`、契约和示例中受影响的分类、名称和数量；以运行时生成结果为准。
- 5. Feature 闭环阶段调整设备、分页、发现及清单测试，执行项目全量测试和必需检查。业务实现阶段不编写或运行测试。
- 保留后端业务规则、公开 HTTP 边界、预检与删除确认；不按此前已撤销的六工具重构方案修改。
- 已完成历史参考：`.agents/features/completed/feature/2026-11-22_MCP设备与组合工具复用公开接口/log.md`；历史记录不自动作为当前设计依据。

## 验收场景
### S1：渐进式发现（关联 R1、R2、R3）
- 操作：列出初始工具和分类，再查看设备分类。
- 预期：初始列表保留发现入口；设备分类包含十个工具及新名称，不再单列设备组合分类。
- 验证：已通过进程内客户端与回环 HTTP 验证四个入口、统一分类、新旧工具名及生成清单。
### S2：现有能力与分页（关联 R1、R3、R4）
- 操作：调用设备和组合的查询、创建、预检及确认删除，执行组合列表续页。
- 预期：新工具名可调用；现有结果、分页绑定、删除预检和确认行为保持。
- 验证：已通过设备 MCP 与公开 HTTP 集成、分页和删除确认测试。真实 ComfyUI 宿主与外部客户端未验收。

## 影响文件
- 2026-12-10｜新增｜.agents/features/active/feature/2026-12-10_设备与设备组合统一管理/log.md｜记录需求、方案与验收。
- 2026-12-10｜修改｜mcp/src/astrophoto_mcp/tools/equipment.py｜集中注册十个设备与组合工具。
- 2026-12-10｜删除｜mcp/src/astrophoto_mcp/tools/equipment_groups.py｜工具声明已合并。
- 2026-12-10｜修改｜mcp/src/astrophoto_mcp/server.py｜使用统一的设备注册入口。
- 2026-12-10｜修改｜mcp/src/astrophoto_mcp/discovery.py｜统一设备分类并更新使用指南。
- 2026-12-10｜修改｜mcp/src/astrophoto_mcp/operations/equipment/groups.py｜同步组合分页操作标识。
- 2026-12-10｜修改｜mcp/src/astrophoto_mcp/skills/astrophoto-management/SKILL.md｜同步分类与调用说明。
- 2026-12-10｜修改｜docs/api/mcp/contracts.md｜更新组合工具名称与分类。
- 2026-12-10｜修改｜docs/api/mcp/examples.md｜更新组合示例标题和工具引用。
- 2026-12-10｜修改｜docs/api/inventory.json｜从运行时生成设备分类清单。
- 2026-12-10｜修改｜docs/api/README.md｜更新分类数量。
- 2026-12-10｜修改｜docs/modules/mcp.md｜说明设备统一分类并引用数量口径。
- 2026-12-10｜修改｜.agents/features/active/feature/2026-12-10_设备与设备组合统一管理/log.md｜记录实现与验证边界。

- 2026-12-10｜修改｜mcp/tests/domains/equipment/test_equipment.py｜核对改名后工具。
- 2026-12-10｜修改｜mcp/tests/domains/equipment/test_equipment_names.py｜更新注册与改名后的查询及删除用例。
- 2026-12-10｜修改｜mcp/tests/domains/equipment/test_equipment_public_api.py｜经公开 API 验证设备和组合。
- 2026-12-10｜修改｜mcp/tests/domains/pagination/test_short_continuation.py｜验证统一分类和组合分页。
- 2026-12-10｜修改｜mcp/tests/protocol/discovery/test_disclosure.py｜验证十个工具集中发现、旧入口退出及初始列表。
- 2026-12-10｜修改｜mcp/tests/protocol/connection/test_entry_handshake.py｜更新回环 HTTP 握手中的设备指南断言。
- 2026-12-10｜修改｜tests/integration/test_equipment_api.py｜经集成环境验证改名后的组合工具。
- 2026-12-10｜修改｜tests/packaging/test_api_inventory.py｜更新生成页分类。
- 2026-12-10｜修改｜frontend/scripts/check-proxy.mjs｜同步仓库中已移除的预览扩展，保留代理路径检查。

- 2026-12-10｜移动｜.agents/features/active/feature/2026-12-10_设备与设备组合统一管理/log.md → .agents/features/completed/feature/2026-12-10_设备与设备组合统一管理/log.md｜自动化及独立审查通过后归档，原路径为历史路径。

## 关键变化
- 2026-12-10：用户要求设备与设备组合统一在设备模块管理，保留渐进式发现。
- 2026-12-10：用户确认设备组合工具统一改用 `equipment_group_` 前缀，并将两类工具声明合并为一个文件；整体实施计划待审阅。
- 2026-12-10：按用户要求实施。生成清单列出 59 个业务工具、6 个分类，其中 equipment 含 10 个。未发现 8188 或 8765 监听，未执行宿主重启。闭环时更新设备、分页、发现、清单和设备 HTTP 集成测试，并执行全量检查。
- 2026-12-10：专项 83 项通过，前端 420 项通过，Ruff、前端类型检查、lint、构件及代理检查通过。Python 全量首轮受旧握手断言、沙箱权限及临时 Git 目录影响，结果 1556 通过、9 失败、6 错误、58 跳过、1 排除。已更新握手断言，并在正常权限下复测 7 个 Siril 和文件链接用例，全部通过。代理检查已同步 b32c9ba9 移除的预览扩展预期。
- 2026-12-10：正常 Windows 权限下全量 Python 复测通过，1571 通过、58 跳过、1 个 host 用例排除、1 条 Astropy FITS 日期修正警告；Ruff 和 git diff --check 通过。MCP 单独运行 376 项通过。独立审查基线 cd54f0e9a39e0aa77025e81b83860d9573e7e46e。
- 2026-12-10：独立审查无 P0–P2 发现。逐项比较工具 Schema、描述和注解，确认仅发生预定命名、归类和源码位置变化。归档为 completed/feature。
