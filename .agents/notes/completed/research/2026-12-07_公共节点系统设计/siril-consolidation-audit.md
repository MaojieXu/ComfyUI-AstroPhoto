# Siril 目录：公共节点设计下的收敛候选

## 范围和结论

本次按用户要求只读查看 `extension/siril/` 与主要消费者，以现有 Auto Stretch 和公共节点设计为线索，不代表逐文件完整审计，也不授权删除。下列均为设计候选：只有新声明、公共组件和调用方明确承接并完成验证后，才能判断对应旧代码是否可删除。已确认的目标是单文件节点声明和 extension 集合；具体迁移方案未批准。

## 可被替换或收敛的节点接入

| 文件/内容 | 当前职责与证据 | 建议的承接和删除前提 |
| --- | --- | --- |
| `node_definition.py` | Siril 旧节点元数据含 command、node_id、locale、load 和 catalogue 覆盖；64 个旧节点引用。 | 全部节点迁移至公共声明，目录及翻译消费者切换并验证后，可移除旧定义。与 `2026-12-06_节点接口单轨迁移` 已记录目标对齐，统计需迁移时复核。 |
| `registry.py` 的 `_registered_declaration` | Auto Stretch 和 Asinh 公共声明被包回旧类型，供旧注册、目录和翻译消费。 | 公共声明成为节点集合、目录和翻译输入后删除包装。节点集合本身仍需保留声明式登记；位置和名称随 extension 设计确定。 |
| `command_presentation.py` 的节点标题、说明、别名和分类 | `commands.py` 通过 `PRESENTATION` 提供节点目录及节点元数据；`scripts/siril_locales.py` 使用 `GROUPS`。 | 将属于节点的中英文文案、别名、分类归入对应节点文件，以声明生成；共享分类翻译与命令本身的信息需要分别盘点，不能推断整个文件均可删。 |
| `commands.py` 中节点目录、参数展示与预览特判 | `Command.parameters` 特判 autostretch、坏点；`fits_preview`、`describe`、`catalogue` 为目录/预览投影，`Command.values/arguments` 又服务实际校验和命令构造。 | 目录和 UI 元数据由节点声明提供；保留或等价承接参数边界校验、RGB 规则、受控命令调用；应按成员拆分，不直接删除整个文件。 |
| `frontend/optionLabels.ts` 的节点专属分支 | 按节点 ID、字段和值写死选项双语，部分值取共享 `optionLabels`。 | 把节点专属选项值的双语放入节点参数声明，前端通用渲染；保留共享翻译及实际显示行为，检查所有分支后再删除。 |
| `frontend/SirilNodes.tsx` 的节点 ID 映射/特判 | 现有 `singleImagePreviews`、`interactions`、Auto Stretch 分支及节点挂载包含节点专属规则，也承担预览、结果状态、取消、连线和 DOM 生命周期。 | 逐项转为节点声明和共享 UI 能力，前后端比对实际行为后删除已替代分支；不能按文件名直接删整文件。 |
| `preview_routes.py` 的 `start_single_image_preview` 分派 | 根据 kind 手动导入各节点命令并匹配字段，Auto Stretch 又有单独 `start_preview`。 | 由受控节点声明提供已注册的处理/参数契约后，可收敛重复映射；保留信任边界的 Pydantic/参数校验、任务状态、权限和路由消费者，不能接受任意函数或命令。 |
| `scripts/siril_locales.py`（目录外） | 从 Siril 注册表构建中文节点翻译和分类资源。 | 统一节点声明的翻译生成器覆盖所有节点、保留分类和已生成资源检查后，移除 Siril 专用生成分支或脚本；先核对脚本及打包消费者。 |

## 适合公共化但不是直接删除

- `frontend/CropRegion.tsx`、`cropRegion.css`：裁剪/选区交互可作为公共 UI 组件候选，由节点声明输入来源和参数映射；先核对坐标、FITS 朝向、状态恢复和对应 API。提取通用部分后，仍需要 Siril 裁剪处理与输入校验。
- `frontend/CommonNodePreview.tsx`、`SingleImagePreview.tsx` 及 Siril 节点内预览：可以比较与 `frontend/src/features/nodes/preview/declaredPreview.tsx` 的功能与生命周期，再设计共同组件。当前两条链路能力并不相同，特别是 Auto Stretch 的预览与正式结果复用，不可用简化候选预览直接覆盖。
- `node.py`：包含 runtime/storage 访问、scope、fingerprint 和路径结果/ExecutionBlocker 适配。若公共节点上下文和结果适配完整覆盖，可以迁移这些通用职责，再移除不再需要的 Siril 基类；当前旧节点和试点仍依赖它。
- `bundle.py` 与 `frontend/index.ts`：目前各自负责后端生命周期、路由及前端设置、软件状态和节点挂载。节点声明和 extension 声明可减少手写接线，但软件初始化、关闭、设置界面、可用性及前后端连接仍需所有者；不能仅因为有 extension 清单就移除这两端职责。
- `_dependencies.py`：当前支持宿主包与测试顶层包两种导入根；已有单轨迁移记录提及包内相对导入目标。只有同步调整实际宿主和测试导入、脚本及打包并验证后，才能判断是否移除这层兼容适配；不直接删除。

## 仍有明确 Siril 职责

- `software.py`、`cli.py`、`process_tree.py`、`session.py`：软件发现与验证、命令和进程调用、取消及恢复。公共节点声明不能替代这些能力。
- `processing.py`、`batch.py`、`cfa_extraction.py`、`publication.py`、`frame_identity.py` 及 `nodes/` 中处理函数：Siril 处理、批量结果及资源一致性。可调整职责归属，但不能因标准化声明删除行为。
- `previews.py`、`memory_preview.py`、`resident_preview.py`、`preview_worker.py`：Siril 预览处理和进程管理。Auto Stretch 的 `execute_current` 还负责候选复用、并发和正式结果发布；公共框架只有真正承接并验收这些行为后才能移除相应旧实现。
- `command_table.py`：除节点展示信息外还供命令执行、CLI/软件版本和能力判断使用；`schemas.py`、`routes.py`、`frontend/api.ts` 提供外部输入或前后端契约。应逐项审查消费者，不把它们整体当作冗余。
- `frontend/SirilSettings.tsx` 与软件配置文案：用于发现、配置和展示 Siril 软件状态，并非单个节点的声明内容。

## 走查局限与验证

本次检查目录清单、上述声明与主要消费者的静态引用、Auto Stretch 链路及部分代表节点；没有逐行审计全部 66 个节点、所有前端交互或每个测试，不能据此列出最终可删除文件清单。未运行新增测试，未操作宿主，未修改业务代码。后续应先完成公共声明、组件和 extension 契约设计，再逐项列出迁移对照、受影响引用和兼容性验收。
