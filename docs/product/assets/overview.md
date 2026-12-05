# 素材管理

**FR-02 · 部分实现**。用户可管理天文摄影素材、设备及拍摄上下文，用项目组织素材，并为后续处理保留校准关系。[产品总览](../requirements.md)

用户与 Agent 协同使用素材、设备、预设和项目的目标场景见[素材设备预设与项目](../场景/素材设备预设与项目.md)。

## 子能力与验收

| 子能力 | 负责的需求 |
| --- | --- |
| [素材库](#素材库) | 分类、详情、设备绑定、历史快照、素材删除、结果收录与画布来源。 |
| [素材导入](#素材导入) | 浏览器直传、宿主路径导入、预检、文件身份、重试和原件保留。 |
| [项目引用](#项目引用) | 分组、批量引用、移动和删除逻辑记录。 |
| [校准主帧与绑定](#校准主帧与绑定) | 手动绑定、差异提示、类型适用性及规划中的自动推荐。 |
| [设备与光路](#设备与光路) | 设备档案、光路组合、归档、部分更新和删除后的关联。 |

素材和设备操作由宿主公开 HTTP 服务处理，外部 MCP 通过这些公开接口接入。查阅[素材与设备的架构职责](../../architecture/ownership.md#素材与设备的调用边界)、[HTTP 操作契约](../../api/http/contracts.md)和[MCP 产品契约](../../api/mcp/contracts.md)。

各页的测试链接表示源码覆盖。历史运行范围单独参考[素材库与设备库 HTTP Feature 验收记录](../../../.agents/features/archive/2026-12-01-01-library-equipment-http/TEST.md)。

## 素材库
**FR-02 · 部分实现**。用户可以检索已登记素材、维护拍摄属性、保留设备历史，再从素材位置进入处理工作流。[素材管理](#素材管理)

### 已实现范围
| 序号 | 需求与适用条件 | 当前实现与限制 | 状态 | 需求来源 | 证据 |
| ---: | --- | --- | --- | --- | --- |
| 1 | 浏览和筛选素材 | 列表按全部、子帧组、视频、主帧及图像结果组织，可按实际属性筛选及分页。缺失、不可读取和工作区离线有可用状态与原因，内部存储故障仍报错。 | 已实现 | [素材结构](../../../.agents/features/archive/2026-11-24-03-asset-equipment-storage-integration/01_PRD.md#L23) · [素材可用性规则](../../domains/assets.md#导入和文件所有权) | [显示类别](../../../frontend/src/features/assets/AssetsPanel.vue#L30) · [目录查询与分页](../../../astrophoto/assets/catalog/queries.py#L234) · [素材可用性](../../../astrophoto/assets/library/service.py#L30) · [内部故障用例](../../../tests/integration/test_photography_library.py#L21) |
| 2 | 核对和修改拍摄信息 | 组详情显示帧类型、校准状态、组级参数及成员。单帧详情显示所属组和文件位置，组参数在组级维护。视频、主帧和图像结果展示各自的目录记录。分类编辑同时更新版本和关联信息。 | 已实现 | [素材结构](../../../.agents/features/archive/2026-11-24-03-asset-equipment-storage-integration/01_PRD.md#L23) · [分类规则](../../domains/assets.md#项目与校准) | [详情和成员查询](../../../astrophoto/assets/catalog/queries.py#L121) · [分类编辑](../../../astrophoto/assets/catalog/service.py#L118) · [组与成员事务用例](../../../tests/integration/test_photography_library.py#L508) |
| 3 | 编辑名称并保留文件对应关系 | 目录名称在素材类别间统一核对。若名称改动要求改受管目录，保存同时协调目录移动、数据库和恢复记录。遇到未知目录或历史状态损坏时报告问题。 | 已实现 | [分类与受管改名](../../domains/assets.md#项目与校准) | [编辑前的名称保留](../../../astrophoto/assets/catalog/service.py#L118) · [受管改名协调](../../../astrophoto/assets/library/managed_rename.py#L70) · [并发名称用例](../../../tests/integration/test_photography_library.py#L1250) |
| 4 | 登记设备组合和滤镜并保留历史 | 组、视频、主帧及图像结果可按对应入口绑定组合和滤镜。滤镜来自所选组合，可记录未知或无滤镜。重新绑定生成当前快照；后续改动设备或组合，不改写既有素材快照。 | 已实现 | [设备数据关联历史需求](../../../.agents/features/archive/2026-11-24-03-asset-equipment-storage-integration/01_PRD.md#L19) · [历史快照](../../domains/equipment.md#操作入口和数据规则) | [组合和滤镜解析](../../../astrophoto/assets/catalog/queries.py#L52) · [素材绑定编辑](../../../astrophoto/assets/catalog/service.py#L105) · [视频快照用例](../../../tests/integration/test_photography_library.py#L1697) · [图像结果绑定用例](../../../tests/integration/test_photography_library.py#L1475) |
| 5 | 删除素材或子帧前确认影响 | 影响预览列出项目、校准及来源关联，删除时按最新快照和版本检查。确认后删除受管副本并解除登记和关联，保留外部原件。删除最后一个子帧时，组仍可访问。 | 已实现 | [删除影响与文件所有权](../../domains/assets.md#项目与校准) | [确认与影响快照](../../../astrophoto/assets/library/deletion_impact.py#L10) · [删除组和单文件](../../../astrophoto/assets/library/managed_delete.py#L62) · [受管与外部文件用例](../../../tests/integration/test_unified_asset_removal.py#L221) · [空组用例](../../../tests/integration/test_photography_library.py#L1520) |
| 6 | 文件和登记只完成一部分时获知结果 | 删除回执列出已删除和待处理成员。若已删除文件而目录事务状态未确认，界面提示先刷新查询。MCP 表明目标的文件身份和结果边界，不盲目重试。 | 已实现 | [素材库 Feature R2](../../../.agents/features/archive/2026-12-01-01-library-equipment-http/PRD.md#L12) · [删除回执规则](../../domains/assets.md#项目与校准) | [部分删除回执](../../../astrophoto/assets/library/managed_delete.py#L62) · [未确认结果协调](../../../astrophoto/assets/library/managed_delete.py#L115) · [浏览器删除](../../../frontend/src/features/assets/deleteAsset.ts#L15) · [目录未确认的隔离用例](../../../tests/integration/test_unified_asset_removal.py#L356) |
| 7 | 在宿主中使用最新素材并添加来源节点 | 相应目录通知或宿主重新连接后刷新。用户可将单文件或组添加到画布；画布来源区分文件和组。已选素材移除后的节点行为见[工作流文件契约](../../domains/workflow.md)。 | 已实现 | [素材通知规则](../../domains/assets.md#导入和文件所有权) | [宿主事件订阅](../../../frontend/src/host/libraryChanges.ts#L4) · [侧栏刷新](../../../frontend/src/features/assets/AssetsPanel.vue#L144) · [来源节点添加](../../../frontend/src/features/assets/AssetsPanel.vue#L220) |
| 8 | 正式处理结果收录到目录 | 正式结果先由流程登记为可收录输出，再主动收录为图像结果。重复收录同一正式结果返回已有素材；如果结果不存在或大小已变化，报告对应错误。 | 已实现 | [素材与存储权责](../../architecture/ownership.md#素材与设备的调用边界) | [结果登记和收录](../../../astrophoto/assets/library/service.py#L185) · [收录公开入口](../../../astrophoto/assets/library/routes.py#L21) · [历史真实宿主重复收录记录](../../../.agents/features/archive/2026-12-01-01-library-equipment-http/TEST.md#L46) |

### 后续范围
| 序号 | 需求与适用条件 | 当前实现与限制 | 状态 | 需求来源 | 证据 |
| ---: | --- | --- | --- | --- | --- |
| 1 | 按完整拍摄会话索引 | 当前支持素材和拍摄信息查询，完整 Capture Profile 与拍摄会话索引仍规划。支持的科学格式详见[导入](#素材导入)。 | 规划 | [设备领域规划](../../domains/equipment.md#操作入口和数据规则) | [目录过滤生产入口](../../../astrophoto/assets/catalog/queries.py#L218)表明现有查询边界。 |

查看[素材领域规则](../../domains/assets.md)、[素材 MCP 契约](../../api/mcp/library.md)和[架构与源码责任](../../architecture/ownership.md#素材与设备的调用边界)。

## 素材导入
**FR-02 · 部分实现**。用户可从浏览器直传文件，受信本机 Agent 可以使用宿主路径。素材导入统一复制到受管工作区并保留原件，不支持引用导入。处理结果需要加入素材库时，通过节点重新导入。

### 导入需求对照
| 序号 | 需求与适用条件 | 当前实现与限制 | 状态 | 需求来源 | 证据 |
| ---: | --- | --- | --- | --- | --- |
| 1 | 按素材类别选取来源 | 浏览器提供子帧组、视频、主帧、图像结果四种导入。子帧组可以从多个目录添选文件，预检前可展开并逐条移除，预检将整组分配到同一工作区和目录。其他入口只收一个文件。 | 已实现 | [统一导入历史需求](../../../.agents/features/archive/2026-11-24-03-asset-equipment-storage-integration/01_PRD.md#L125) | [选取和移除](../../../frontend/src/features/assets/ImportAssets.vue#L349) · [直传分配](../../../astrophoto/assets/direct_imports/service.py#L156) · [逐帧移除已通过 Chromium 组件用例](../../../frontend/tests/components/AssetsLibrary.test.ts#L753) |
| 2 | 预检浏览器选取的文件再开始直传 | 预检验证类别、设置版本、重复名称、目标位置和容量。先生成计划，确认后产生可查询作业，浏览器上传字节。计划失效、设置变化或提交键冲突时拒绝继续。 | 已实现 | [素材库 Feature R2](../../../.agents/features/archive/2026-12-01-01-library-equipment-http/PRD.md#L12) | [直传预检](../../../astrophoto/assets/direct_imports/service.py#L156) · [开始作业](../../../astrophoto/assets/direct_imports/service.py#L200) · [失效和冲突的隔离 HTTP 用例](../../../tests/integration/test_direct_import.py#L973) |
| 3 | 宿主路径导入和检查来源目录 | 受信本机入口可读取指定目录或文件的宿主路径。预检报告文件数、大小、空间和失败项。目录扫描中已知的不可读或消失项单独报告，内部错误继续传播。短任务可在服务内先预检，再受理复制。 | 已实现 | [Agent 导入历史需求](../../../.agents/features/archive/2026-11-25-04-agent-asset-management/01_PRD.md#L41) · [文件所有权](../../domains/assets.md#导入和文件所有权) | [来源扫描](../../../astrophoto/assets/imports/service.py#L164) · [预检与短任务](../../../astrophoto/assets/imports/service.py#L214) · [目录失败的隔离 HTTP 用例](../../../tests/integration/test_photography_library.py#L84) |
| 4 | 复制原件并将文件登记到目录 | 受管副本记录独立的文件身份，组保存拍摄参数和绑定。预检与发布不改原始文件，也不重写 FITS 科学头。主帧与图像结果共享素材身份模型，类别随导入类型区分。 | 已实现 | [素材库 Feature R2](../../../.agents/features/archive/2026-12-01-01-library-equipment-http/PRD.md#L12) | [复制与登记](../../../astrophoto/assets/imports/service.py#L524) · [分类发布](../../../astrophoto/assets/catalog/service.py#L190) · [FITS 字节与头信息用例](../../../tests/integration/test_photography_library.py#L1881) |
| 5 | 向已有子帧组追加来源 | 追加使用现有组和工作区。重复来源或受管目标冲突会被识别，已存在且已登记的帧不被覆盖。组外文件变化不会自动登记。 | 已实现 | [导入与文件所有权](../../domains/assets.md#导入和文件所有权) | [追加路径入口](../../../astrophoto/assets/catalog/routes.py#L38) · [已存在来源检查](../../../astrophoto/assets/imports/service.py#L123) · [追加与校准隔离 HTTP 用例](../../../tests/integration/test_library_http_contracts.py#L175) |
| 6 | 导入中断、取消或部分失败 | 可按原作业查询进度、已复制项和失败项。直传恢复可重新提供缺失的原文件；宿主路径任务另用剩余项重试，仅处理失败或未完成项并保护已登记副本。保留同一工作区分配。 | 已实现 | [素材库 Feature R2](../../../.agents/features/archive/2026-12-01-01-library-equipment-http/PRD.md#L12) | [直传作业状态](../../../astrophoto/assets/direct_imports/service.py#L226) · [宿主路径剩余项重试](../../../astrophoto/assets/imports/service.py#L318) · [直传恢复用例](../../../tests/integration/test_direct_import.py#L615) · [宿主复制重试用例](../../../tests/integration/test_photography_library.py#L1839) |
| 7 | 发布完成但请求回执失败 | 按原作业 ID 查实际状态，已经发布的文件及登记仍可读。提交键用于识别同一次提交，不能据此断言不同请求或不同来源的内容相同。 | 已实现 | [素材库 Feature R2](../../../.agents/features/archive/2026-12-01-01-library-equipment-http/PRD.md#L12) | [直传发布](../../../astrophoto/assets/direct_imports/service.py#L417) · [同 ID 回查完成的隔离 HTTP 用例](../../../tests/integration/test_direct_import.py#L335) |
| 8 | 导入后补做关联 | 主帧绑定失败可返回可重试错误而保留已入库素材；项目引用在入库后另行管理。 | 已实现 | [项目与校准规则](../../domains/assets.md#项目与校准) | [导入后绑定](../../../astrophoto/assets/catalog/service.py#L221) · [绑定失败与素材保留用例](../../../tests/integration/test_photography_library.py#L1610) |
| 9 | 扩展拍摄会话索引、元数据与格式支持 | 已可保留复制的 FITS 原件及其头信息，素材查询可以区分可用状态。后续仍需明确逐格式科学解析范围、元数据原始值及标准值的来源标记，并核对指纹和重新定位的产品入口。 | 部分实现 | [素材库后续范围](#后续范围) · [素材领域规则](../../domains/assets.md#导入和文件所有权) | [素材可用性](../../../astrophoto/assets/library/service.py#L30) · [FITS 原始字节回归](../../../tests/integration/test_photography_library.py#L1881)，不构成对 TIFF、PNG、JPEG、SER 或 XISF 统一解析的验收。 |
| 10 | 所有素材导入入口统一复制到受管工作区，不支持引用导入 | 浏览器直传及宿主路径导入已有受管复制流程。所有入口及节点重新导入是否完全符合该规则仍需核对。 | 部分实现 | [数据目录使用场景](../场景/AstroPhoto%20数据目录%20生命周期.md#4-使用与关闭) | [浏览器直传](../../../astrophoto/assets/direct_imports/service.py#L156) · [宿主路径复制](../../../astrophoto/assets/imports/service.py#L524) |

### 导入验收

1. 分别用浏览器和受信本机路径导入固定样本。
2. 核对预检类别、逐帧选取、受管位置、同一作业的重复提交和部分失败重试。
3. 保留原件，以新的作业或原作业查询验证已复制项未被覆盖。

[历史隔离与真实宿主记录](../../../.agents/features/archive/2026-12-01-01-library-equipment-http/TEST.md#L45)可定位当时覆盖。该记录的逐帧移除缺口由现行组件代码和组件用例核对。

查看[素材领域规则](../../domains/assets.md)、[受管存储](../../domains/storage.md)、[HTTP 接口](../../api/http/README.md)和[素材 MCP 契约](../../api/mcp/library.md)。FITS 官方库参考：[Astropy FITS](https://docs.astropy.org/en/stable/io/fits/)。

## 项目引用
**FR-02 · 已实现**。用户可用项目和逻辑文件夹组织已登记素材。[素材管理](#素材管理)

### 项目引用需求对照
| 序号 | 需求与适用条件 | 当前实现与限制 | 状态 | 需求来源 | 证据 |
| ---: | --- | --- | --- | --- | --- |
| 1 | 创建和查找项目、建文件夹及行内重命名 | 工具栏可搜索。空白区右键创建项目，项目或文件夹菜单提供新建文件夹和添加素材。有效的重命名可失焦保存，新建行失焦取消。 | 已实现 | [项目组织历史需求](../../../.agents/features/archive/2026-11-24-03-asset-equipment-storage-integration/01_PRD.md#L51) | [行内编辑](../../../frontend/src/features/assets/CatalogProjects.vue#L235) · [项目和文件夹操作](../../../astrophoto/assets/projects/service.py#L68) |
| 2 | 向指定文件夹批量添加素材 | 选择器显示目标项目和逻辑文件夹，可搜索及筛选四类素材、跨类多选并区分已引用项。确认后整批提交；任一引用不合法时整批回滚，前端保留选择。 | 已实现 | [素材库 Feature R2](../../../.agents/features/archive/2026-12-01-01-library-equipment-http/PRD.md#L12) | [添加视图和批量提交](../../../frontend/src/features/assets/CatalogProjects.vue#L328) · [批量引用写事务](../../../astrophoto/assets/projects/service.py#L144) · [批量回滚后端用例已通过](../../../tests/backend/test_projects.py#L70) |
| 3 | 路径定位和移动 | 项目文件夹是逻辑目录。路径解析限定项目树，不能将节点移到自身或后代，也不能通过其他项目修改同一节点。指定版本的更新要求版本一致。 | 已实现 | [项目领域规则](../../domains/assets.md#项目与校准) | [节点写入与版本核对](../../../astrophoto/assets/projects/service.py#L97) · [树父链验证](../../../astrophoto/assets/projects/tree.py#L34) · [跨项目隔离用例](../../../tests/integration/test_photography_library.py#L853) |
| 4 | 移除项目或项目节点 | 移除目标项目或其逻辑后代，只改变项目树。素材登记和文件保持。发现持久化环等损坏时要求恢复，不把损坏当空树继续删除。 | 已实现 | [项目领域规则](../../domains/assets.md#项目与校准) | [项目移除](../../../astrophoto/assets/projects/service.py#L161) · [子树验证](../../../astrophoto/assets/projects/tree.py#L62) · [持久化环用例](../../../tests/integration/test_photography_library.py#L53) |
| 5 | 在项目浏览中进入处理工作流 | 可在项目内拖动引用，亦可把项目中的单文件或组拖到画布创建相应素材来源。 | 已实现 | [项目领域规则](../../domains/assets.md#项目与校准) | [项目内拖动及素材交付](../../../frontend/src/features/assets/CatalogProjects.vue#L397) · [画布来源接收](../../../frontend/src/features/assets/AssetsPanel.vue#L220) |

### 项目引用验收

1. 批量添加不同类别的素材，确认项目定位正确、拒绝重复和失败后可重试。
2. 尝试跨项目移动或删除节点，确认拒绝越权目标。
3. 移除项目后检查素材登记和文件仍在。

归档 Feature 的[隔离验证记录](../../../.agents/features/archive/2026-12-01-01-library-equipment-http/TEST.md#L14)涉及批量回滚、跨项目保护及关联行为。

查看[素材领域规则](../../domains/assets.md)及[项目 MCP 契约](../../api/mcp/projects.md)。素材本身的移除及引用清理由[素材库](#已实现范围)维护。

## 校准主帧与绑定
**FR-02 · 部分实现**。用户可登记主帧、比较拍摄属性并手动配置绑定。自动推荐仍属规划。[素材管理](#素材管理)

### 校准绑定需求对照
| 序号 | 需求与适用条件 | 当前实现与限制 | 状态 | 需求来源 | 证据 |
| ---: | --- | --- | --- | --- | --- |
| 1 | 登记校准用途与拍摄参数 | 校准主帧由主帧入口登记。已知用途可选 Dark、Bias、Dark Flat 或 Flat；用途省略时，普通主帧统一保存为未知。主帧可关联来源组，来源必须与用途兼容。 | 已实现 | [校准场历史需求](../../../.agents/features/archive/2026-11-24-03-asset-equipment-storage-integration/01_PRD.md#L87) | [导入模型](../../../astrophoto/assets/imports/schemas.py#L47) · [主帧来源和用途](../../../astrophoto/assets/catalog/service.py#L51) · [未知用途直传用例](../../../tests/integration/test_direct_import.py#L65) |
| 2 | 预检、提交及解除手动绑定 | Light 子帧组可绑定 Dark、Bias、Flat；Flat 子帧组可绑定 Bias、Dark Flat。预检只读，确认后才添加关系，可独立解除。绑定不修改组的校准处理状态。 | 已实现 | [项目与校准规则](../../domains/assets.md#项目与校准) | [可绑定用途](../../../astrophoto/assets/catalog/rules.py#L69) · [预检和提交](../../../astrophoto/assets/catalog/service.py#L170) · [绑定与编辑隔离用例](../../../tests/integration/test_photography_library.py#L1109) |
| 3 | 解释参数和设备差异 | 按用途比较可得的相机、ISO 或 Gain、Offset、Binning、读出模式和相关曝光或滤镜信息。区分相符、差异、未知；差异与未知不阻止手动绑定。温度保存但不参与当前比较。 | 已实现 | [校准场历史需求](../../../.agents/features/archive/2026-11-24-03-asset-equipment-storage-integration/01_PRD.md#L87) | [逐用途比较](../../../astrophoto/assets/catalog/rules.py#L73) · [只在提交时添加绑定](../../../astrophoto/assets/catalog/service.py#L170) |
| 4 | 历史资料参与比较且校验完整性 | 设备和滤镜历史快照有效时，即使当前档案已删除，仍用于历史素材比较。缺失或错配的快照要求恢复，不能用当前资料补造。 | 已实现 | [设备快照规则](../../domains/equipment.md#sqlite-基线) | [历史滤镜和相机读取](../../../astrophoto/assets/catalog/rules.py#L56) · [删除设备后保留主帧历史的用例](../../../tests/integration/test_photography_library.py#L684) |
| 5 | 变更分类后同步关联 | 修改组帧类型时，在同一事务中清理不适用的绑定和不匹配来源，并更新组成员用途。普通主帧可修改用途；不能保留不适用关系。 | 已实现 | [项目与校准规则](../../domains/assets.md#项目与校准) | [组类型及成员用途更新](../../../astrophoto/assets/catalog/service.py#L32) · [主帧用途更新](../../../astrophoto/assets/catalog/service.py#L74) · [解绑不兼容主帧用例](../../../tests/integration/test_photography_library.py#L485) |
| 6 | 入库完成后单独重试绑定 | 已完成复制或直传时，绑定失败回报具体原因并保留已登记文件。可以对同一组和所选主帧补做绑定。 | 已实现 | [素材库 Feature R2](../../../.agents/features/archive/2026-12-01-01-library-equipment-http/PRD.md#L12) | [入库后尝试绑定](../../../astrophoto/assets/catalog/service.py#L221) · [浏览器重试入口](../../../frontend/src/features/assets/RetryCalibrationBinding.vue#L14) · [失败但保留已发布组的用例](../../../tests/integration/test_photography_library.py#L1610) |
| 7 | 按拍摄条件自动推荐校准场 | 现有比较针对用户或 Agent 指定的主帧。规划考虑 Light 与主帧或单张校准场推荐，包括温度、相机模式和光路等条件，并说明理由、证据缺口及冲突。最终由用户或 Agent 确定。 | 规划 | [设备领域规划](../../domains/equipment.md#操作入口和数据规则) | 已有[手动比较入口](../../../astrophoto/assets/catalog/service.py#L170)，该入口不证明自动推荐已交付。 |

### 校准绑定验收

1. 使用已知差异和缺少属性的素材，验证差异提示、未知显示和手动提交。
2. 切换组类别后核查失效关系，模拟绑定失败后只补绑已登记文件。
3. 自动推荐独立验收。

查看[素材领域规则](../../domains/assets.md)、[设备快照规则](../../domains/equipment.md)和[素材 MCP 契约](../../api/mcp/library.md)。

## 设备与光路
**FR-02 · 已实现**。设备档案和光路组合归入[素材管理](#素材管理)。素材使用绑定时的[历史快照](#已实现范围)。

### 设备与光路需求对照
| 序号 | 需求与适用条件 | 当前实现与限制 | 状态 | 需求来源 | 证据 |
| ---: | --- | --- | --- | --- | --- |
| 1 | 设备登记和查询 | 可登记相机、望远镜或摄影镜头、光学附件、滤镜和其他设备。名称及产品名必填，备注可空。设备列表支持按类型、查询词和归档状态筛选；详情提供关联组合。 | 已实现 | [设备领域规则](../../domains/equipment.md#操作入口和数据规则) | [设备请求模型](../../../astrophoto/equipment/devices/schemas.py#L13) · [列表与详情](../../../astrophoto/equipment/devices/service.py#L12) |
| 2 | 名称唯一和归档恢复 | 名称按去首尾空白、Unicode NFC 和大小写折叠比较。设备与组合分别约束名称。归档保留当前记录与名称，可恢复。 | 已实现 | [设备领域规则](../../domains/equipment.md#操作入口和数据规则) | [规范化](../../../astrophoto/equipment/rules.py#L8) · [设备写入](../../../astrophoto/equipment/devices/service.py#L30) · [归档恢复的隔离 HTTP 用例已通过](../../../tests/integration/test_library_http_contracts.py#L41) |
| 3 | 编辑设备和组合的部分字段 | 修改请求只影响提交字段，省略备注会保留原值，显式空值会清空可空备注。组合每次更新同一份当前配置。 | 已实现 | [设备库 Feature R3](../../../.agents/features/archive/2026-12-01-01-library-equipment-http/PRD.md#L13) | [设备字段写入](../../../astrophoto/equipment/devices/writes.py#L12) · [组合更新](../../../astrophoto/equipment/trains/service.py#L31) · [两类 PATCH 的隔离 HTTP 用例已通过](../../../tests/integration/test_library_http_contracts.py#L41) |
| 4 | 创建和调整光路组合 | 可保存不完整组合。相机、主光学设备、附件各至多一个，滤镜及其他设备可以有多个。相机和主光学设备齐备时显示已配置。原有归档成员可保留或移除，不能新增归档设备、重复成员或不匹配角色的设备。 | 已实现 | [设备领域规则](../../domains/equipment.md#操作入口和数据规则) | [组合详情和状态](../../../astrophoto/equipment/trains/queries.py#L31) · [成员校验](../../../astrophoto/equipment/snapshots.py#L37) · [组合隔离 HTTP 用例](../../../tests/integration/test_equipment_api.py#L256) |
| 5 | 永久删除设备 | 在同一事务中解除光路、素材登记属性和目录中的当前引用，再删除设备；素材和校准主帧的有效历史快照仍可读取或用于比较。当前组合成员损坏时拒绝删除。 | 已实现 | [设备库 Feature R3](../../../.agents/features/archive/2026-12-01-01-library-equipment-http/PRD.md#L13) | [设备删除事务](../../../astrophoto/equipment/devices/service.py#L50) · [目录当前引用](../../../astrophoto/assets/catalog/writes.py#L169) · [隔离 HTTP 删除及组合引用用例已通过](../../../tests/integration/test_equipment_api.py#L174) · [主帧历史快照隔离用例已通过](../../../tests/integration/test_photography_library.py#L684) |
| 6 | 删除光路组合 | 普通列表和新绑定入口不再提供这个组合，原名称可复用。仍可按原 ID 读取已删除记录。重新绑定时使用有效组合的当前资料。 | 已实现 | [设备删除规则](../../domains/equipment.md#sqlite-基线) | [组合删除](../../../astrophoto/equipment/trains/service.py#L47) · [查询和名称规则](../../../astrophoto/equipment/trains/queries.py#L13) · [新素材绑定](../../../astrophoto/assets/catalog/queries.py#L52) |
| 7 | 发现组合成员数据损坏 | 读取组合、检查引用和生成新快照时核对成员。悬空成员、重复、错误角色或持久格式损坏返回恢复要求，避免显示为空组合或生成不完整快照。 | 已实现 | [设备读取与快照规则](../../domains/equipment.md#sqlite-基线) | [持久组合成员校验](../../../astrophoto/equipment/snapshots.py#L18) · [恢复错误的隔离 HTTP 用例](../../../tests/integration/test_equipment_api.py#L77) |

### 设备与光路验收

1. 分别验证设备和组合的归档恢复及部分更新。
2. 删除已关联设备后，查找当前光路与素材登记引用，确认原素材与校准主帧仍保留有效历史快照。

[Feature 验收记录](../../../.agents/features/archive/2026-12-01-01-library-equipment-http/TEST.md#L13)包含隔离 HTTP 和临时 SQLite 证据，另记录[指定宿主的 HTTP 验证](../../../.agents/features/archive/2026-12-01-01-library-equipment-http/TEST.md#L46)。

具体请求与错误见[设备 MCP 契约](../../api/mcp/equipment.md)和[设备组合 MCP 契约](../../api/mcp/equipment_groups.md)。
