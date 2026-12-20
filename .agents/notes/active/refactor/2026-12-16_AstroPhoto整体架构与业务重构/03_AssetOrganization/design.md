# Phase 3 · 项目管理技术设计

## 调用链和所有权

ProjectsPage → projectService → HTTP 或 Agent → MCP，两个入口均复用 ProjectService。项目只保存引用，媒体、帧及其资料由 Asset 管理。工作流不属于项目。

## 数据与版本

Project 1:N ProjectFolder，目录通过父 ID 形成树。ProjectFolder 1:N ProjectAsset N:1 Asset。同一目录中的素材 ID 唯一。项目和目录删除只清理对应位置。更新以项目 expected_version 为准，实际变化在调用方事务内推进版本，全部跳过不推进。提交后通知刷新。

## 共享查询

扩展 [queries.py](../../../../../../src/astrophoto_new/database/repositories/assets/queries.py) 共享过滤条件。项目通过 EXISTS 判断成员资格，避免 JOIN 扩大文件数和曝光。组织条件和已有设备、名称、时间条件取交集。按现有排序和 ID 续页，游标绑定范围、筛选与排序，切换时清空旧页。目录树显示直接位置数，项目总数按素材去重。

## 接口与发现

项目列表使用 ProjectQuery。P 为 /projects，F 为 P/{id}/folders，R 为 F/{folder_id}/assets。HTTP 及 MCP 复用相同的输入约束。实现见 [路由](../../../../../../src/astrophoto_new/api/routes/projects.py) 与 [工具](../../../../../../src/astrophoto_new/mcp/operations/projects.py)。

## 写入与故障处理

### 添加项目引用

project_add_assets 示例为 {"project_id":3,"folder_id":7,"expected_version":4,"asset_ids":[12,13]}。HTTP 请求体仅包含 expected_version 与 asset_ids。一次选择非空且无重复，目录必须属于项目，所有素材均须存在。重复位置跳过，失败回滚，不复制媒体文件。

### 导入

- 从项目进入通用导入时，路径仅用于显示。HTTP 和 MCP 预检的可选 `project_target` 为 `{"project_id":3,"folder_id":7}`，追加帧不接受。预检和首次提交核对目标归属，重排与重试沿用原 ID。后台在新素材登记事务内写入 ProjectAsset，推进项目版本并沿用库变化通知。目标消失时仅跳过引用，在操作项记录 project_skipped，任务回执 project_skipped_count 跨页统计。其他写入错误按原流程回滚和恢复。

### 永久删除

素材删除影响包含所有具体项目位置。确认后即使引用数不变，若位置或路径变化也需重新确认。删除完成后刷新受影响项目，文件身份保护和恢复流程沿用 Phase 2。

## 工作台与文件边界

- [项目](../../../../../../src/frontend_new/src/features/assets/projects/ProjectsPage.vue)使用目录树，目录加号提供添加已有素材、导入新素材和新建文件夹。目录 ID 及父级在项目详情中一次读取，成员展开后分页。树节点区分目录、位置与素材，跨目录同一素材不能争用展开状态。

## 验收反例

项目同一素材两个位置，项目总数只计一次。移除一处保留另一处和原文件。过期版本写入失败，不自动重放。导入目标失效保留成功入库部分，见[验收](plan.md#验证记录)。
