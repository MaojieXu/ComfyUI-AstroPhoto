# Phase 2 · 分批验证记录

[当前结论与未覆盖项](acceptance.md#当前结论) · [验收矩阵](acceptance.md#验收计划) · [能力交付矩阵](plan.md#能力交付矩阵)

下列证据按各批次当时的实现与样本解释。后续改动优先看对应新记录；相同用例的多次执行不累计。命令和数值是历史记录，不自动触发重跑。

## 完整评审后修复

用户指定单人实施，沿用上一轮评审，不追加独立评审。本次不使用 Computer Use，不向开发库写测试素材。

- AS13、AS24、P2-06、08、17～19：同名错误文件连续两轮拒绝，最后恢复正确文件只登记一次。重选不能将新建改为追加或接受新版本。局部重试排队失败后重送原提交不再调度成功项。同一重试预检不能再用于普通提交。覆盖 HTTP 普通键、原操作号加重试键、未知键，回读不暴露内部元数据。
- AS62～67：在实际修复工作线程暂存后、发布后、业务提交后模拟退出，再运行恢复。缺少可信暂存身份或移动后身份不符时保留现场。导出外部暂存清理失败不持续占用源素材。真实 PNG 改变 FITS 校验时间后仍可按原始字节恢复。真实 HTTP 上传区分正确与错误扩展名，使用原始名称。验证特殊透明键、灰度 TIFF 多余通道和调色板预算。未覆盖全部相机与视频样本。
- AS73、AS76、AS77、AS86：绑定后解除相机，回读 SQL NULL 并验证设备可删；改名不改登记快照。单图与视频不返回序列曝光合计，库存仍独立计算。MCP 以准确相机名和 ID 查询，11 份按名排序得到 10+1。序列另存不预填整组开始时间，明确输入后保留微秒。
- 前端验证保留组合时省略独立设备字段、编辑冲突和丢回执后显式读取最新资料、保留修改且不自动重送，任务列表第二页与原序列目标重检。旧追加回执夹具已补原目标版本。Chromium 组件用例使用项目测试环境，不能替代 8188 页面操作。
- 导出受理使用两帧各 12 字节的隔离样本，逐次哈希时用另一连接尝试零等待写入。改动前 4 次读取中 2 次写入受阻，改后 2 次读取均未占写锁。只证明该阶段的读取次数及锁范围，不外推吞吐量。其他破坏性操作保留原校验。
- 后端首轮 231 项中 230 项通过，修正省略字段断言后，后续四批分别通过 65、36、44、35 项，包含复测和新增用例。最终同范围仅收集 254 项，各批有重叠，未按最终修订逐项核对全部用例。截断 FITS 样本产生预期 Astropy 警告。前端首轮 97 项中 94 项通过，更新追加回执夹具后，相关 24 项中 23 项通过，新增用例缺少清单数据。补齐后定向复测 1 项通过，12 项未选中。另一次导入专项 25 项通过，不累计。两项类型检查、ESLint、Ruff、相关格式检查和生产构建通过。
- 原宿主重载一次。HTTP 8188 状态 ready，库身份未变，单个扩展入口，JS、CSS 响应哈希与本地构建一致。MCP 8765 可发现 27 个素材操作，按名称排序查 M31、准确相机名筛选、任务 2 回执、库存统计成功。M31 库存为 2 份、2 个文件。未操作可见工作台、画布或真实外部导出。
- CI 评估：现工作流仍检查旧前端。建议先增加独立新版前端作业，冻结 pnpm 锁、执行两套类型检查、ESLint、Vitest（含 Chromium）和生产构建，验证通过后再决定是否接入发行依赖。未修改工作流或发行范围。

专项入口（分批执行，复测不累计）

~~~powershell
.venv\Scripts\python.exe -m pytest tests_new/integration/services/assets tests_new/integration/services/media tests_new/integration/storage/media tests_new/unit/services/media tests_new/contract/http/test_assets.py tests_new/contract/http/test_media_management.py tests_new/contract/mcp/test_media.py tests_new/integration/host/test_services.py tests_new/contract/mcp/test_assets.py tests_new/integration/database/repositories/assets tests_new/integration/database/test_assets.py tests_new/integration/database/test_media_operations.py tests_new/unit/schemas/test_assets.py -q --tb=short
pnpm -C src/frontend_new test src/features/tasks src/features/assets src/api/media
pnpm -C src/frontend_new typecheck
pnpm -C src/frontend_new typecheck:test
pnpm -C src/frontend_new build
~~~

## 方案 C 媒体职责拆分

### 前一批修复与测量

- 文件身份、改名恢复、未确认任务核账、入队失败与取消、长序列分页、单元占用、上传撤销和清单预算、设备选择及任务栏回执已接入。跨实例保留原键，导入重试要求新来源时仅处理失败单元。见[媒体操作归属](../../../../../../docs/backend/media.md#媒体操作归属)。
- 上一批的 SQLAlchemy 读引擎计数针对成功任务释放上传阶段。1 个与 8 个上传原先分别产生 8 和 43 次操作查询，批量核对引用后同为 4 次。不是全流程耗时。Chromium 的原生 IntersectionObserver 与模拟分页服务复现折叠分组加载 150 条，修复后折叠期间续页 0 次。上次实机验证因用户停止界面操作而中断，本次另行验证。

### 本批实施与检查

1. 原素材服务与受管存储专项收集 106 项，按操作迁移后同范围仍为 106 项。原测试工厂移至 tests_new/integration/services/conftest.py，媒体辅助数据移至 media/helpers.py。测试不再从用例模块借用设施。下方旧批次的命令仅保留历史依据。
2. HTTP 与 MCP 共用显式传入 MediaRuntime 的业务函数。存储操作直接使用路径与文件身份模块，无旧服务转发。素材列表、详情和统计投影独立。工作台将查询、草稿、选择、导入计划、回执和任务轮询分开维护。
3. 4 名独立 GPT-6.3 Astra High 只读评审覆盖装配、交互、测试和文件恢复。补齐并发实际入队次数、临时目录 MCP 导出及凭据隔离、移动重试身份、删帧终态、恢复冲突解除、已发布导出核验、迟到回执及预检撤销失效。拆分前文件未全部跟踪，不推断所有问题均由拆分引入。
4. 后端首轮 160 项中 157 通过。两项宿主夹具改为在实际上传模块注入故障。跨协议导入期间一次遇到 unsafe_sidecar，原样复测通过，未确认根因，未放宽文件保护。新增发布后终态写入失败用例曾发现目录名缺操作号，修正后单项通过。最终下列范围收集 168 项。执行与复测分批进行，未在最终修订上整批重跑。截断 FITS 样本触发 Astropy 预期警告，Pillow 样本改用像素类型推断，相关用例通过。
5. 前端素材浏览与选择、导入和任务栏专项分别覆盖 27、24、11 项，包含 Chromium 组件测试。清单翻译作用域问题已修复。两项 Vue 类型检查、相关 ESLint、生产构建、后端 Ruff 检查及相关格式检查通过。各项复测不累计。
6. 原宿主 8188 集中重启一次，运行身份变化，库身份未变。HTTP 状态 ready，单个扩展入口的 JS 与 CSS 响应内容哈希均与构建一致。独立 Brave 窗口从素材树展开 M31 测试序列，选中匹配帧，详情显示来源 M31；任务栏导入 #2 已完成，创建 1 项，失败和剩余均为 0。MCP 8765 回读原任务及素材 2，旧版本 1 的文件查询返回 REVISION_CONFLICT，按当前版本 3 读取文件 2 成功，帧名与工作台一致。未在开发库写入、删除或制造故障，未操作画布。

当前专项范围可按需复现。实际执行分首轮、局部补测与复测，以下是合并入口。

```powershell
.venv\Scripts\python.exe -m pytest tests_new/integration/services/assets tests_new/integration/services/media tests_new/integration/storage/media tests_new/unit/services/media tests_new/contract/http/test_assets.py tests_new/contract/http/test_media_management.py tests_new/contract/mcp/test_media.py tests_new/integration/host/test_services.py tests_new/contract/mcp/test_assets.py tests_new/integration/host/test_entrypoint.py -q --tb=short
pnpm -C src/frontend_new test src/features/tasks useAssetLibrary.test.ts AssetLibrary.browser.test.ts useAssetImport.test.ts AssetImportDialog.browser.test.ts
```

当时保留的设备名称与曝光合计偏差已在后续修复。真实多帧、视频和用户验收仍开放。

## 统一资源详情

Q01～Q07 均采用 A。原宿主 8188 通过 M31 测试序列的第一个文件进入详情，匹配帧正常，未再出现 INVALID_REQUEST。核对标题栏编辑与更多、序列文件旁添加图像、帧操作菜单、空使用位置。经来源跳到 M31 单图，再从使用位置回到测试序列，逐层返回恢复最初匹配帧。单图实际读取 FITS、4 × 3、16 bit、5.63 KiB、直接导入。实测标题 sticky、单图占位高 180px。主镜 80 APO PRO 的标题与基本信息正常。运行实例与存储正常，JS、CSS 与构建哈希一致。

后端专项 15 项通过。前端首轮 51 项中 50 项通过，修正翻页后悬停事件触发路径并定向复测通过，追加首帧失败重试、来源分页和返回等断言。源码与测试类型、ESLint、Ruff 和构建通过。真实视频、设备组合、破坏性写入未在开发库实测，M5 不在本轮范围内。

## 排序与从单图创建序列

原宿主 8188 实测排序菜单四种依据、两个时间方向，默认创建时间最新在前。「＋」提供导入和从单图创建序列。使用用户授权的 M31 单图，新建且仅新建「M31 测试序列」。未选择时不能提交；选择后直接检查，改名后复检，显示预计新增 5.6 KiB。通过「查看新序列」进入详情，展开树看到一帧与原单图共存。

MCP 复核原图 ID 1、文件 ID 1、版本 2；序列 ID 2、文件 ID 2、版本 1。来源指回原图与文件，原图未删除。开发库保留两项。下方历史验收中「序列 0」对应此前样本状态。

查询专项 9 项通过，包括未知拍摄时间连续翻页。前端专项覆盖排序参数、菜单分离、取消选择、复检及重复提交保护。两套类型检查、ESLint、Ruff、构建通过。最后调整复检文案与空间间距后重测弹窗并核对 8188 产物哈希，未重复创建。多图跨页、磁盘不足与断线未在日常库实测。

## 工具栏多级筛选

原宿主 8188 实测菜单包含八个维度和一个「清除筛选」。选已校正后单图数从 1 变 0，继续选未校正恢复到 1，列表保持可见。Esc 返回一级菜单，清除后关闭。脚本及样式哈希与本次构建一致。

Chromium 覆盖 224px 窄栏、详情返回与移除标签保留搜索、连续多选、按需读取设备、停用设备搜索和日期区间校验。前端两套类型检查、专项 ESLint 和构建通过。未写入开发库，用户体验待确认。

## 序列目录与详情占位

Q01、Q10 已接入。五份前端专项测试共 13 项通过，新增折叠时取消请求断言后定向复测通过。Chromium 配合模拟数据核对展开按需读取、跨页、取消、点击位置不连续的帧并核对定位、整组详情和视频占位。类型检查、ESLint 与构建通过。

8188 主脚本和样式与产物哈希一致。当时库内序列 0、单图 1、视频 0。该轮 M31 详情按当时要求无占位，未向开发库写样本。后续[统一资源详情](#统一资源详情)已改为单图也保留占位，并验证单帧序列。M5 解码、播放和拉伸未实施。

## 素材行悬停摘要

- 占位区域补验。AssetPreviewCard、AssetLibrary 和 ResourcePreview 三份专项共 8 项通过，覆盖三种媒体的中英文提示、图标和非交互边界。测试类型检查与构建通过。8188 中文 M31 实测卡宽 240px，顶部占位 214.4 × 120.6px，图标 24px，名称与校正状态正常。序列及视频只做组件验证，未实现 M5 解码和播放。

- AS75。原宿主 8188 中文左侧栏，M31 行顶部 264px、高 36px，视频行顶部 300px。鼠标进入后在右侧画布出现 240px 宽摘要，顶部约 249px，显示单张图像、拍摄素材、未校正，移出后关闭。未写入素材。
- 四个专项测试文件共 9 项通过，覆盖左右避让、尺寸变化、清理、键盘焦点、切换目标、Esc、滚动、触摸和单图、序列、视频的字段差异。源码及测试类型检查、专项 ESLint 与构建通过。
- 右侧定位与多媒体类型由独立测试覆盖，未在原宿主实测所有缩放、右侧栏与跨库切换。仅显示元数据，未接入 M5。

## 素材工作台方案 B

用户批准 A～F 与本轮相关未跟踪文件，采用侧栏浏览、详情编辑和三步导入。四名独立 Reviewer 只读复核，以下按实际证据记录，多轮结果存在交集，不求和。

| 批次 | 已接入及验证 | 证据边界 |
|---|---|---|
| A | 状态派生追加、库内复制。设备使用位置按组合和素材分别续页，组合使用位置支持素材分页。临时库核对同号、翻页与删除保护。 | 存储不可用时所有已声明能力均禁用。 |
| B | 搜索常驻，更多菜单提供排序与组合。筛选独立编辑，应用后查询，设备取完分页。Chromium 核对 224px 侧栏宽度、键盘摘要、筛选生效时点及来源续页。 | 未做超大库性能实验。 |
| C | 改名、设备补录、实拍字段差量、同库重连确认、异库清空、搜索命中帧及分页错误重试。设备编辑用模拟 HTTP 验证同次提交原版本、名称和设备依据。 | 逐项禁用设备选择沿用原生控件与统一输入框样式。 |
| D | 三步导入、清单调整复检、回执不明核账、同号任务重试、文件操作与详情卸载保护。导入专项 15 项，设备和素材编辑专项 14 项，文件操作 Chromium 7 项和任务重试 2 项。 | 使用隔离或模拟服务。开发库未实际执行追加、修复和删除。 |
| E | 可信本机 asset_resolve_files 已注册。临时库两帧序列验证缺失时整组失败、指定健康帧成功、错父拒绝。带时区和小数秒的序列发布与单帧另存回读通过。 | 路径只在本次显式授权定位时交付；未向外部应用传文件。 |
| F | 后端首批专项 103 项通过，另有媒体专项 27 项及协议、错误、分页补测。19 个 Python 文件 Ruff 检查与格式通过。前端受影响 ESLint、两套类型检查和构建通过。 | 复测限失败和受影响路径，未执行全量回归。 |

原宿主 8188 沿用同一开发库，HTTP 状态 ready，asset_append 与 asset_library_copy 均可用。8765 的 assets 分类实际发现 27 项。工作台通过正式 HTTP 读取 Phase2-Acceptance-338e243a，与 MCP asset_get 的 ID 1 对应，单图、1 文件、未校正一致。实际主脚本和样式与 js_new 构建文件 SHA-256 一致。独立命令行详情请求被调用者策略拒绝，未放宽访问控制。实机检查了中文首页、筛选、三步导入入口和详情，英文与窄栏依赖 Chromium 测试。未验证所有业务写入、真实换库、真实多帧和视频体验，用户验收保持开放。M5 与 Phase 4 独立推进。

## Batch A～C 修复与原宿主复验

**单 FITS 贯穿通过，Phase 2 完整体验待验。** 在原宿主 8188 用 HTTP 导入合成 FITS，8765 FastMCP 回读，双方得到 ID 1、名称 Phase2-Acceptance-338e243a、版本 1、文件数 1、未校正。浏览器经「天文 → 素材 → 素材库 → 单张图像」看到同名文件和未校正。最终重载后 HTTP 再次读到同一记录，MCP 状态 running。保留开发样本，未取得用户最终体验确认。

- A：按发布指纹处理追加补偿；高位深彩色 PNG 和不支持的 TIFF 颜色解释在预检拒绝。删除后保留存活帧位置，追加从最大位置向后分配。导出在目的卷暂存整组，核验后发布；按任务类型取消。队列满记录可核账的阻塞回执。提交不明、清理待办及重启清扫分别处理。
- B：工作台按开始编辑时的实例、版本和字段差量保存；任务与版本匹配后回读文件页。修复入口可识别当前页的缺失文件。公开任务可跨入口读取，重试按原操作和原重试键核账。目录来源使用直属文件的宿主目录入口。capture 默认未校正，合格 Master 偏好单独管理。
- C：共享媒体 HTTP 客户端、类型及解析归入前端 api/media。任务栏测试在 DOM 环境收集。已重新生成 js_new。
- 测量：32 个 64 KiB 文件加入同一暂存序列，按实际执行的文件指纹读取统计，优化前 560 次、35 MiB，优化后 64 次、4 MiB；最终发布前仍核验完整清单。数据不代表端到端提速比例。
- 验证：受影响后端 91 项通过（截断 FITS 与 Pillow 测试数据各一条警告）；Node/DOM 专项 20 项通过。Chromium 素材用例按失败项复测通过。生产和测试类型检查、lint、Ruff 与前端构建通过。故障注入限定临时库；原宿主只贯穿代表性的单 FITS 流程。

## 数据库专项验收

数据库专项测试仅使用临时 SQLite 与项目 Schema。整合命令 `uv run pytest tests_new/integration/database tests_new/unit/schemas/test_assets.py -q` 结果 **220 passed in 5.74s**。未运行全量新后端测试、Ruff、宿主、真实媒体或协议验收。

[DB01～DB09 验收条件](acceptance.md#数据库专项验收)

### DB1～DB4 实际结果

- DB1：`tests_new/integration/database/test_schema.py` 与 `test_assets.py` 验证正式模型注册、干净库初始化、关闭后重开、三表结构、约束、外键删除方向及整数 ID 不复用。
- DB2：`tests_new/unit/schemas/test_assets.py` 验证共享模型的输入边界、查询筛选、时区规范化、`MISSING` 与显式 `null`、PATCH 差量和结果投影。
- DB3：`tests_new/integration/database/repositories/assets/` 使用临时数据库验证统一过滤、搜索分页、时间空值排序、匹配文件去重、库存统计、设备依据与来源查询。
- DB4：上述整合命令共 220 项通过。首次发现的数据库夹具外键顺序、ORM 会话关闭后的读取及可空搜索列问题已修复，并由最终整合运行覆盖。
- DB 阶段使用受控行，空素材与跨行规则另由登记事务验证。文件、任务和浏览器证据见下文及页首。

## 后端业务与工作台接入

以下是最初接入批次的实现与验证状态，能力缺口以[现状](plan.md#能力交付矩阵)为准。接口文档中的完整清单是目标契约，不代表所有未来依赖能力都已注册。

| 能力 | 本次实现 | 验证与限制 |
|---|---|---|
| Service | 接入正式 `build_services()`，共享 Asset 身份实现库存查询、导入、序列追加/组合/另存、来源、任务回执、导出、删除、修复及启动恢复 | D 专项覆盖临时库和文件根，原宿主单图登记见页首 |
| Q78 | 设备及组合删除按当前组合和素材实际引用阻止；只有 `first_used_at_utc` 不再单独阻止删除。设备类型纠错与组合核心编辑的历史保护仍在 | `tests_new/integration/services/equipment/` 与运行时相关测试纳入 216 项综合后端测试 |
| HTTP | Asset 查询/编辑与媒体导入、任务、导出、删除、修复路由接入同一组 Services | HTTP 合约与进程内实际 HTTP 路由测试纳入本页 D 专项运行；原宿主已验证单图导入与查询 |
| MCP | Asset 查询/编辑与媒体操作共用 `assets` 类别及同一组 Services；导入 Skill 与管理 Skill 独立加载 | MCP 合约及 FastMCP 客户端进程内调用通过；8765 已按同一 ID 回读单图 |
| 前端 | 正式素材页和任务栏已接入。按钮可用性另依赖状态能力 | 单图详情可见；追加、组合及帧另存的能力键缺口已在后续批次修正。用户体验待确认 |
| 待接入依赖 | 该轮文件定位尚未注册，后来已接入；H06 等待校准关系，M5 交互随后确认 | 依赖到位后验证真实路径；禁止以示例结果补齐 |

接入批次的后端 216 项、前端 Node 282 项与组件 85 项属于媒体链路扩展前的结果。后续 D 的自动化范围与最终修复复测分别记录。

## D. Phase 2 联合验收实测记录

### 自动化专项

使用项目 `.venv` 对临时 SQLite、临时受管文件根和进程内协议装配执行：

```powershell
.venv\Scripts\python.exe -m pytest tests_new/integration/services/assets tests_new/integration/database/repositories/assets tests_new/integration/database/test_assets.py tests_new/integration/database/test_media_operations.py tests_new/integration/storage/test_media_files.py tests_new/contract/http/test_assets.py tests_new/contract/http/test_media_management.py tests_new/contract/mcp/test_assets.py tests_new/contract/mcp/test_media.py tests_new/unit/services/assets/test_decoding.py -q --tb=short
```

D 初轮结果：**127 passed**。本批涉及的后端、Schema 与测试文件 Ruff `check` 通过，`format --check` 确认 13 个文件已格式化。该轮未运行 `tests_new/` 全量测试、前端测试、全量构建或 CI。

| D 场景 | 本次证据 | 边界 |
|---|---|---|
| HTTP、MCP 读取同一素材 | `test_phase2_protocols.py` 通过真实 aiohttp 路由和 FastMCP Client，共用一个临时 Application/数据库；HTTP 导入后，MCP 按同一整数 ID 回读详情及文件身份 | 两个协议客户端在进程内；不代表外部 8188/8765 监听已联调 |
| Image、Sequence、Video 身份和文件数 | Service 与媒体测试覆盖单图一文件、序列一 Asset/多有序文件、SER Video 一 Asset/原始文件；解码单测另验证真实 FITS 结构、栅格转换和 SER 头 | Service 的 SER 登记测试替换了探测函数；真实宿主未导入 SER |
| 设备筛选、帧定位、引用和来源 | 跨协议用例覆盖相机筛选、序列详情、`start_position=1` 定位第二帧、Image 到 Sequence 的引用和来源投影 | 同一临时库，未核对用户开发库中的资料 |
| 并发、重复提交、文件故障和删除确认 | 覆盖双线程同版本更新单一胜者、同预检并发提交单一操作、幂等回执、导入/导出/修复/删除故障恢复及删除影响凭据 | 故障注入与恢复均使用临时根，不触及日常数据 |

### 真实宿主与用户验收

初轮沙箱无法确认端口和进程，独立宿主日志显示扩展加载但从该环境请求超时，隔离根已清理。后续从宿主环境核对实际监听、进程与库身份，原宿主联调结果见[后续复验](#batch-ac-修复与原宿主复验)。重建空开发库时曾发生锁探针失败后命令继续执行，缺少删除前已释放锁的证据。后续重建遵循[失败即停](../../../../../../docs/development.md#宿主验证)。
