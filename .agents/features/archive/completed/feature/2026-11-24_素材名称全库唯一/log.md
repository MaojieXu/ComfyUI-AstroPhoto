# 素材名称全库唯一

## 当前状态

- 状态：已完成（`completed` / `feature`，2026-12-06 单场景建档归档）。
- 目标：子帧组、视频、主帧、图像结果共用一个名称空间；比较忽略首尾空格、大小写与 Unicode 规范形式；删除登记后释放名称，子帧文件名不占名。
- 当前进度：名称键与登记表已落地，本轮复跑通过。
- 剩余工作与待决定：无。
- 范围外：设备与设备组合的名称唯一（另有已完成场景）、项目节点的同级名称唯一（属项目树场景）。

## 当前需求

- R1（已确认，历史 PRD 紧凑素材导入表单段）：四类素材名称在整个素材库全局唯一；比较忽略首尾空格、大小写并按 Unicode NFC 规范化。
- R2（已确认，同一段）：导入和重命名遇到重名时拒绝并以当前界面语言提示；移除素材登记后名称可重新使用。
- R3（已确认，同一段）：子帧文件名不参与唯一约束；校准主帧与图像主帧同一文件身份只占一项。
- R4（现行，`docs/domains/assets.md`）：四类共用名称空间，冲突返回 `ASSET_NAME_CONFLICT`。

## 方案与决策

- 名称键统一为 NFC + `strip()` + `casefold()`（`astrophoto/assets/catalog/rules.py:48-49`），登记表 `AssetName` 按资源 ID 记录键值（`astrophoto/assets/catalog/writes.py:63-72`）。
- 校验分两处：预检提示冲突，发布事务再次原子登记以保护并发；重命名在同一事务更新，删除记录时释放（`astrophoto/assets/catalog/writes.py`、`deletion` 路径）。
- 历史数据处理：升级时把同名旧记录追加数字后缀，保留文件与引用；该操作在 2026-11-24 由用户授权，只针对测试数据。
- 来源为 2026-11-24 源 Feature 的 DEV-092 与 PRD 末段；属历史决策。

## 验收场景

### S1：跨四类重名被拒、删除后释放（关联 R1、R2、R3）

- 前置条件：隔离数据根，已登记一个子帧组。
- 操作与输入：用同一名称（含大小写、Unicode、首尾空格变体）登记视频、主帧、图像结果；再删除其中一条并用原名称登记；并发提交同一名称。
- 预期结果：跨类型重名被拒并提示；删除登记后名称可复用；并发只有一条成功，另一条冲突；子帧文件名不占用名称。
- 当前验证：本轮运行 `uv run pytest -q tests/integration/test_photography_library.py::test_catalog_names_unique_across_types_and_released_on_removal tests/integration/test_photography_library.py::test_concurrent_catalog_name_reservations_are_atomic`，与同批 14 项一并 **passed**。
- 未覆盖项：界面中英文冲突提示文案与字段定位；真实宿主下的输入法名称。

- 2026-12-07 复核（第七阶段 C3）：`test_catalog_names_unique_across_types_and_released_on_removal` 与 `test_concurrent_catalog_name_reservations_are_atomic` 同批 12 passed，退出码 0。跨类冲突含大小写、Unicode 组合字符与首尾空格变体；“子帧文件名不占名”仍无断言。

## 影响文件

- 2026-12-06｜新增｜`.agents/features/archive/completed/feature/2026-11-24_素材名称全库唯一/log.md`｜单一场景归档。
- 2026-12-06｜无附件搬迁｜—｜规则与用例都在源码与 `tests/` 内，源目录未提供独属附件。

## 关键变化

- 2026-11-24：DEV-092 建立全局名称表与唯一约束，升级三种测试重名记录。
- 2026-12-06：本场景自旧 Feature `2026-11-24_素材设备与存储整合` 的 S2 拆出（来源目录 `2026-11-24-03-asset-equipment-storage-integration`）。
- 2026-12-06：本轮复跑两条用例通过，判 completed；历史「8+6 项定向测试」只作旧版本记录，不替代本轮结果。
