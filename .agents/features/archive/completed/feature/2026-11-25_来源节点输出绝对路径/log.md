# 来源节点输出绝对路径

## 当前状态

- 状态：已完成（2026-12-06 本阶段实测通过）。节点显示名称与选择器界面另有场景，不在本特征内。
- 目标：文件来源与文件夹来源节点向画布下游提供可直接消费的绝对路径；子帧组来源取真实目录而不是虚构路径。
- 范围：AstroPhotoFileSource、AstroPhotoFolderSource 的执行结果与路径类型端口。不含聚合复制。
- 当前进度：实现存在且通过节点执行用例；本轮实际运行。
- 剩余工作：无（本场景范围内）。
- 待决定事项：无。

## 当前需求

- R1（已确认 2026-11-25，v2）：文件来源接受宿主本地单文件以及素材库或项目中的非组素材，提供文件绝对路径；格式校验由需要 FITS 的处理节点负责。来源：历史记录 2026-11-25-07 的 PRD.md 第 24-27 行。
- R2（已确认）：文件夹来源接受宿主本地文件夹与素材库或项目中的子帧组；本地目录给真实目录路径，跨位置子帧组按成员聚合输入，不虚构单一目录。
- R3（已确认）：素材库与项目单文件拖入、素材身份绑定、运行时解析位置等要求保留。
- R4（已由后续决定更新）：节点显示改为「选择文件」「文件夹 / 子帧组」，端口显示为「用于整理」；现行实现使用英文节点名与端口名，节点双语由独立 Feature 负责。

## 方案与决策

- 实现：nodes/scientific.py 第 32-68 行的 PathSourceNode 基类与两个子类，输出端口为 ImagePath / FolderPath 类型，子帧组经 catalog 目录登记解析到真实目录。
- 历史取舍：v2 用两个来源节点加一个聚合节点替换 v1 的单素材来源与四个旧节点，不保留双轨。
- 现行形态：SOURCE_NODES 现含四个节点（文件来源、文件夹来源、汇集文件、提取文件），第四个来自后续节点精简需求，不属于本场景。

## 验收场景

### S1：素材与目录来源返回绝对路径（关联 R1、R2、R3）
- 前置条件：数据根内已有受管素材与子帧组目录登记；本机存在一个普通文件夹。
- 操作与输入：文件来源节点分别以素材 ID、绝对路径、子帧组 ID 执行；文件夹来源节点以绝对路径执行。
- 预期结果：文件来源返回该文件的绝对路径；子帧组返回其登记的受管目录而不是虚构路径；文件夹来源返回传入目录。
- 当前验证：已执行。`pytest tests/nodes/test_sources.py tests/backend/test_aggregation.py tests/backend/test_library_notifications.py -q -p no:cacheprovider` 得 11 passed，其中 test_registered_source_nodes_return_absolute_paths 断言素材、路径、子帧组三种来源的结果与真实目录。
- 2026-12-07 复核：`uv run pytest -q tests/nodes/test_sources.py tests/backend/test_aggregation.py tests/backend/test_library_notifications.py -p no:cacheprovider` → **11 passed**（退出码 0；2 + 7 + 2）。`tests/nodes/test_sources.py:7-53` 依次断言素材 ID、绝对路径、本地文件夹与登记子帧组目录四种输入，并断言资产记录删除后报 `SOURCE_NOT_FOUND`。
- 未覆盖项：真实宿主画布中两种渲染模式下的拖入与工作流重开；跨物理卷的子帧组。

## 影响文件

- 2026-12-06｜新增｜.agents/features/archive/completed/feature/2026-11-25_来源节点输出绝对路径/log.md｜单一场景完成归档。
- 2026-12-07｜修改｜.agents/features/archive/completed/feature/2026-11-25_来源节点输出绝对路径/log.md｜追加第七阶段复核命令与结果；未改实现、需求与结论。
- 未改动：nodes/scientific.py、astrophoto/storage/**、tests/nodes/test_sources.py、locales/。

## 关键变化

- 2026-12-06：从旧 Feature 2026-11-25-07-agent-knowledge-software 的 FR-chat3-001（v2）拆出正常路径场景。判为完成：需求已确认，当前版本有对应该场景的实测通过的节点执行用例；界面与真实宿主属其他场景或未覆盖项。
- 2026-12-07：第七阶段复核，复跑 11 passed，维持 completed；真实宿主画布拖入与工作流重开仍未验收。
