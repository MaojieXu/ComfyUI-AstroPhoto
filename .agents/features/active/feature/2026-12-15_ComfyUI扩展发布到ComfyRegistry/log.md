# 将 AstroPhoto 扩展发布到 Comfy Registry

## 当前状态

- 2026-12-15，活动中，发布分支已完成源码和发行物清理。用户首次要求「先创建 Feature，记录阻塞项和完整验收方案」。
- 目标是把 AstroPhoto 作为一个 ComfyUI 扩展提交到 Comfy Registry，并验证用户能在 ComfyUI-Manager 找到、安装和加载同一版本。
- 已核对本地 `main` 的 [5fb63867](https://github.com/MaojieXu/ComfyUI-AstroPhoto/commit/5fb638673d9fb557ae3b83c215590820d5d2b0ab)、对应 GitHub Actions 日志、发布脚本、锁定的 comfy-cli 1.26.0 和 Registry 公开查询结果。该提交仅为调查基线。发布分支基于该提交独立准备。
- 发布分支 `codex/comfy-registry-release` 已推送 `320a2812`。用户确认通过 GitHub Actions 发布 `maojiexu` 的 `ComfyUI_AstroPhoto` 版本 `0.0.1`。本地验证详情见下文，正式版本状态以 Registry 回查为准。

## 需求背景

维护者已经有打包脚本和 GitHub Actions 工作流，但原基线的 CI 在打包之前中断。即使本地能生成 ZIP，也还需要验证 Registry 接收、版本可用和 Manager 实际安装这三个环节。

典型场景是维护者发布一个确定版本，使用 Python 3.12 的用户在没有 AstroPhoto 源码副本的 ComfyUI 中搜索扩展，选择该版本安装并重启。用户能打开侧栏、加载一张本地 FITS，宿主报告的版本与选择的版本一致。

## 当前需求

- R1（用户目标）跑通 ComfyUI 扩展发布。本项目按[发行与安装](../../../../../docs/development.md#发行与安装)以 Comfy Registry 为发布目标。
- R2（用户更新发布范围）以根 `pyproject.toml` 为版本来源，沿用单一扩展包，包含 Core、内置 MCP、前端构件和翻译。发布分支全量移除 Siril 的源码、注册、UI、专属测试、词条、发布配置与产品文档。保留通用扩展接口和历史 Feature 证据。
- R3（建议验收范围）对同一提交验证跨平台测试、构件清单、正式上传和 Registry 状态，保留可回查的版本、工作流和失败证据。
- R4（建议验收范围）用真实 Manager 安装发布版本，验证宿主注册、存储就绪、前端、基本节点和内置 MCP。分开记录自动化检查、外部服务结果和用户界面确认。
- R5（用户决定）初次仅建档，随后授权在发布分支移除前后端 Siril Bundle。之后用户明确要求全量移除，并允许本轮提前清理、运行受影响测试。

## 方案与决策

### 原基线的 CI 阻塞（历史证据）

[GitHub Actions 运行 49528793456](https://github.com/MaojieXu/ComfyUI-AstroPhoto/actions/runs/49528793456/job/152487280463) 是 `main` 的 push CI。Linux、Python 3.12.16 的第 17 步 `Native aiohttp integration (no ComfyUI process)` 得到 535 passed、1 failed、1 skipped、1 deselected。后续打包测试、MCP 测试、版本检查和 Registry 构件生成均跳过。该次运行没有发生 Registry 上传。

1. [PreviewService 初始化](https://github.com/MaojieXu/ComfyUI-AstroPhoto/blob/5fb638673d9fb557ae3b83c215590820d5d2b0ab/src/astrophoto_software/siril/previews.py#L93-L94)只在 Windows 且有运行环境时创建常驻预览服务，内存预览服务依赖它。Linux 上 `_memory` 为 `None`。
2. [画布集成用例](https://github.com/MaojieXu/ComfyUI-AstroPhoto/blob/5fb638673d9fb557ae3b83c215590820d5d2b0ab/tests/integration/test_canvas_api.py#L351-L363) `test_agent_tunes_and_reads_current_canvas_result` 无条件替换 `_memory.available` 和 `_memory.prepare`，第 362 行即报 `AttributeError: None has no attribute 'available'`，尚未执行画布业务断言。
3. [生产处理路径](https://github.com/MaojieXu/ComfyUI-AstroPhoto/blob/5fb638673d9fb557ae3b83c215590820d5d2b0ab/src/astrophoto_software/siril/previews.py#L943-L966)允许内存服务缺席，走文件处理路径。发布分支现用独立预览替身和真实 FITS 比较验证结果和源文件变更，不依赖该服务。

### 发布身份与版本

| 核对项 | 2026-12-15 只读观察 | 发布前需要确认 |
| --- | --- | --- |
| 发布者 | [项目配置](../../../../../pyproject.toml)原为 `MaojieXu`，本次按用户确认改为 `maojiexu`。[同名查询](https://api.comfy.org/publishers/MaojieXu)返回 HTTP 404，[小写查询](https://api.comfy.org/publishers/maojiexu)返回 `id=maojiexu`、`PublisherStatusActive`。本机 CLI 从配置原样读取发布者并拼入发布 URL | 对照发布者后台和凭据所属账号。公开 GET 结果不能证明账号归属或断定发布请求必然失败 |
| 节点包 | `project.name = "ComfyUI_AstroPhoto"`，显示名 `ComfyUI-AstroPhoto`。[原名](https://api.comfy.org/nodes/ComfyUI_AstroPhoto)、[小写下划线](https://api.comfy.org/nodes/comfyui_astrophoto)、[小写连字符](https://api.comfy.org/nodes/comfyui-astrophoto)均返回 HTTP 404 | 按[元数据规范](https://docs.comfy.org/registry/specifications)确认永久 ID 和仓库归属。查不到公开条目不保证可注册，也不排除待审核版本 |
| 版本与提交 | 根配置与 `uv.lock` 当前为 `0.0.1`，按现有规则对应 `v0.0.1` | 核对目标 SHA、远端标签和 Registry 已有版本。用户已选定 0.0.1，首次推送前未查到同名远端标签 |
| 发布权限 | [发布工作流](../../../../../.github/workflows/release.yml)使用 `comfy-registry` 环境及 `COMFY_REGISTRY_TOKEN` | 核对环境保护规则、目标标签能否访问 Secret 及发布者授权。只记检查结果，日志不保存密钥或签名上传地址 |

### 现有流程与后续执行顺序

```text
获准的提交和版本 → 推送 vX.Y.Z → release.yml 调用 ci.yml
  ├─ 测试、版本或构件检查失败 → 停止，记录首个失败步骤
  └─ 通过 → distributions / registry.zip → 复核并解压到 dist/registry
      → 从该目录运行 comfy node publish → Registry 创建版本、CLI 打包并上传
          ├─ 上传中断或状态不明 → 查询该版本和上传状态后决定恢复方式
          ├─ 等待扫描或标记复核 → 记录 Registry 原始状态和原因，跟进处理
          └─ 版本可下载 → Manager 安装指定版本 → 重启并验证宿主
```

1. 正式打标签前，在候选提交上先完成 S1–S3。按照[开发指南](../../../../../docs/development.md#常用命令)使用隔离环境和锁文件。[CI](../../../../../.github/workflows/ci.yml)检查现有 JS/CSS，发布准备时另行核对独立构建与提交内容一致。
2. [打包脚本](../../../../../scripts/release.py)会收集 Git 跟踪文件和未忽略的新文件，再按 [.comfyignore](../../../../../.comfyignore)筛选。使用干净的候选提交，避免把并行工作带入本地构件。仅供后续本地核对的示例如下。

   ```sh
   uv run --frozen --group test-nodes pytest tests/integration/test_canvas_api.py::test_agent_tunes_and_reads_current_canvas_result
   pnpm -C src/frontend build
   uv run --frozen --group test-nodes python scripts/release.py check --tag v0.0.1
   uv run --frozen --group test-nodes python scripts/release.py registry
   uv run --frozen --group test-nodes python scripts/release.py artifacts --registry dist/registry.zip
   ```

3. 正式发布沿用标签工作流，只在已校验的解压目录执行发布。comfy-cli 1.26.0 先请求创建版本，再重新压缩并上传。记录 CI ZIP 的 SHA-256，核对 Registry 下载包时比较解压后的路径和文件内容，不能假设两个 ZIP 字节一致。
4. 依照[官方发布指南](https://docs.comfy.org/registry/publishing)、[版本与扫描说明](https://docs.comfy.org/registry/overview)和[安全标准](https://docs.comfy.org/registry/standards)核对结果。

### 与历史记录的边界

已检索四个状态目录。[暂缓的 Siril 声明式适配](../../../paused/refactor/2026-12-15_Siril声明式节点适配/log.md)负责节点迁移，保持暂缓。[Siril 发布剥离](../../../abandoned/refactor/2026-12-09_Siril发布剥离/log.md)已放弃，本次依据新决定独立实施。沿用[发行物可加载验收](../../../completed/research/2026-12-09_前后端总体验收/sources/2026-12-01_发行物可加载验收/log.md)与[安装验收](../../../completed/research/2026-12-09_前后端总体验收/sources/2026-12-06_MCP客户端连接与安装验收/log.md)中的隔离加载和真实安装场景。独立 MCP wheel、五客户端联调及 Siril 节点迁移不纳入本次发布方案。

## 验收场景

S1 在 Windows 和本机 WSL Ubuntu 分别执行，远程 Actions 未运行。S2 仅做过公开查询和本地版本核对，S3 已完成本地构建和清单检查，真实宿主加载及 S4–S8 未执行。

| 场景 | 前置与操作 | 预期结果和证据 |
| --- | --- | --- |
| S1 跨平台回归（R3） | Linux CI 与 Windows 隔离环境分别复测上述画布用例，再运行对应集成组及项目全量检查 | 用例均执行到结果就绪、输入与当前图像比较、改写源文件后返回 `SOURCE_CHANGED`。保存平台、提交、通过与跳过统计，核实 CI 后续步骤实际执行 |
| S2 发布身份与错误输入（R1、R3） | 对照后台、配置、仓库、环境权限、远端标签与版本。离线用不匹配的标签运行 `check --tag` | 正确标签与版本匹配，错误标签被拒绝。身份未确认、无授权或版本已占用时停止在上传前，不用真实错误凭据试发 |
| S3 构件与隔离加载（R2、R3） | 从候选提交构建前端和 Registry ZIP，执行清单校验与打包测试，在独立宿主中仅从解压包加载 | 运行依赖与生成的 `requirements.txt` 一致。包含入口、Core、MCP/Skill、JS/CSS 与翻译，不含 Siril Bundle、开发测试节点、数据库、日志、样本或密钥。记录清单、哈希和加载结果 |
| S4 正式提交（R1、R3） | S1–S3 完成并获准发布后，对目标 SHA 推送匹配标签，查看 `verify` 和 `registry` 两个作业 | 复用 CI 的 `distributions`，暂存目录发布成功。记录 SHA、标签、Actions 链接、包 ID、版本及 Registry 回执，单独核实上传完成 |
| S5 扫描与下载（R1、R3） | 回查精确版本、发布者与仓库，检查状态并下载对应版本 | 版本可公开获取，下载包解压后的文件清单与内容和 S4 标签工作流实际使用的构件一致。留存条目链接、实际状态和核对结果。待审、被标记或不可下载时保持未通过 |
| S6 Manager 实装（R4） | 在没有同名源码副本的隔离 ComfyUI、Python 3.12 和独立数据根中，通过 Manager 搜索并安装 S5 的指定版本，重启 | 记录宿主、Manager、Python 和安装版本及加载路径。实装后检查 `GET /astrophoto/v1/status` 与 `GET /object_info`。扩展版本匹配、节点和路由注册、存储最终为 `ready`，`AstroPhotoFileSource` 输出 `IMAGE_PATH` |
| S7 用户使用（R2、R4） | 用户打开 AstroPhoto 侧栏，在画布添加 Core「导入文件」节点，选取一张有效 FITS 并预览。另在启用内置 MCP 后用实际客户端列出工具 | 侧栏、翻译及预览可用，Core 场景无需安装 Siril。分别记录用户确认和 MCP 发现结果。确认无 Siril 节点和设置入口 |
| S8 中断与恢复（R3） | 按上传前失败、版本已创建但上传中断、扫描待复核和安装失败分别核对处理路径。若实际发生，保存脱敏日志和关联编号 | 上传前失败修复后重验。结果不明时先回查版本，已发布版本不可覆盖，内容修正需新版本。复核按平台反馈处理，安装失败保留依赖与加载日志。区分流程推演和实际恢复 |

若本次是首个公开版本，缺少旧版时不宣称升级已验证。真实升级、卸载及共享依赖清理是否纳入本次验收待确定，不为测试额外发布版本。

### 本地 CI 复测（删除四项测试前）

- 最终结果（2026-12-15）：Windows Python 3.12.15 全量 pytest 1870 通过、4 跳过、0 失败。WSL Ubuntu 22.04.5 使用发布工作树快照、Python 3.12.13、uv 0.13.8、Node 26.13.1、pnpm 11.13.1。按 CI 分组分别通过节点与后端 718、天文算法 142、HTTP 集成 534、发行边界 66、MCP 410，共 1870 通过、3 跳过、1 排除、0 失败。
- 两端均缺少第二本地卷和跨卷备份目录，3 项存储用例跳过。真实宿主用例在 Windows 未配置 COMFYUI_TEST_URL 而跳过，Linux 按 CI 条件排除。未在 GitHub 托管运行器执行，也未上传构件。
- 两端 Ruff、前端类型检查、lint、Vitest Chromium（492/492）、构建检查和反向代理检查通过。版本 0.0.1 与模拟标签 v0.0.1 匹配，未创建标签。两个 ZIP 均通过校验，276 项路径一致，元数据与依赖文件有换行差异，JS 仅依赖路径注释不同。Linux 最终 ZIP SHA-256 为 `eb80d8aa81ddd745142c8309e9ddaeb86fa680279083bbd13ce2155e51afe38a`。
- 本地证据保存在 Git 忽略的 `.artifact/release-ci-1215/`，含 Windows 的 `final.xml`、`final.log` 与 Linux 的 `linux-final/results`、各组日志、`library-http-coverage.json` 和 `registry.zip`。

- 2026-12-15 首轮 Windows 全量 pytest 1868 项通过、4 项跳过。WSL Ubuntu 的集成组 532 项通过，但覆盖率插件以 70/71 退出 1，唯一缺项为 `GET /fits/assets`。原有两处成功请求都在随处理扩展删除的测试文件中，路由仍由核心素材库注册。
- 经用户确认，在 [通用 FITS 集成测试](../../../../../tests/integration/test_fits_assets.py) 中恢复访问限制、空列表和素材查询，使用真实导入流程验证名称、ID 和分页游标，另恢复预览设置的访问控制、修订号冲突与错误输入。未改动业务逻辑、HTTP 统计插件或通过标准。
- Linux 集成组复测 534 项通过，按 `-m "not host"` 排除 1 项。覆盖报告 71/71，`GET /fits/assets` 的 200 回执归属 `test_fits_assets_lists_registered_frames_for_local_widgets`。

### 发布分支实施记录

- 工作树按不区分大小写搜索，除 `.agents/features/` 记录和证据外，跟踪文件内容无 Siril 命中。移除阶段的 `dist/registry.zip` 共 276 个文件，逐项扫描路径和解压内容均无命中，SHA-256 为 `1870EA37F0E54764BF511A143591EEE45240E2E4AC9D6D0A301E8569A292BBFF`。
- 使用项目开发 Python 环境。Windows pytest 首轮将文档导航单独执行，其余 1860 通过、2 失败、4 跳过。两项失败分别为兼容性仍期望第三个组件、重开存储仍期望删除未登记的同名文件。修改为核对两个实际组件并验证用户文件在重开前后均保留。最终定向复测含这两项、全部打包和文档导航、注册、画布、预览和日志等，107 通过。Ruff 通过。修正后未再跑整套 pytest，无 Linux 或远端 CI 通过结论。

- 2026-12-15 用户将范围从仅剥离发行包改为发布分支全量移除。接手时工作树中原 Bundle 的 172 个跟踪文件已处于删除状态，保留这些删除。清理两端装配、专属路由、版本、错误、日志、输出回执、翻译、开发脚本、测试和文档。仅保留通用接口和历史记录。工作区移除只处理登记输出，不再认领旁边的 manifest.json。
- Core 保留 7 个节点。重新生成的 API 清单含 116 个 HTTP 路由和 69 个分类工具，另有 4 个 MCP 入口工具。节点范围由注册测试锁定。
- 已获用户确认提前进行测试。更新旧断言，通用画布比较改为预览替身与真实 FITS，覆盖原图、结果、像素与 SOURCE_CHANGED。另测无处理服务时撤销结果和存在预览时的释放。
- Windows 独立构建、类型检查、lint、构建内容及 Chromium 反向代理检查通过。Vitest 61 个文件共 492 项通过。未进行真实宿主 UI、深浅色、窄栏或键盘验收。现有侧栏、节点样式和标签未重新设计。
- 文档导航首次比对发现已删除源码链接和独立工作树没有本地参考仓库。历史源码改为链接原提交，宿主参考改为上游固定提交。

## 影响文件

- 2026-12-15｜修改｜`pyproject.toml`｜核准小写发布者 ID，更新公开简介以反映实际交付范围。

- 2026-12-15｜修改｜`tests/backend/test_storage.py`、`tests/backend/test_storage_reset.py`｜按用户要求删除跨卷导入、跨卷重置备份、跨卷备份失败保留原件三个测试。
- 2026-12-15｜删除｜`tests/integration/test_host_runtime.py`｜删除唯一的真实宿主状态与节点注册用例。同步清理 `pyproject.toml`、`.github/workflows/ci.yml`、`docs/development.md` 和本日志中的旧入口。

- 2026-12-15｜新增｜`tests/integration/test_fits_assets.py`｜恢复通用 FITS 列表与预览设置测试。同步更新 Feature 目录下的 `changes.tsv` 与本日志。

- 2026-12-15｜本分支相对基线的逐文件清单见 [changes.tsv](changes.tsv)，A 为新增、M 为修改、D 为删除，包含前轮改动。

- 2026-12-15｜修改｜`__init__.py`、`src/frontend/frontend-entry.ts`｜移除两端装配。
- 2026-12-15｜修改｜`.comfyignore`、`scripts/release.py`｜排除 Siril，限制发行源码为 astrophoto 包。
- 2026-12-15｜重新构建｜`js/main.js`、`js/assets/main.css`｜更新发行前端。

- 2026-12-15｜新增｜`.agents/features/active/feature/2026-12-15_ComfyUI扩展发布到ComfyRegistry/log.md`｜记录首轮需求、CI 失败证据、发布身份风险、现行流程和拟验收场景。

## 关键变化

- 2026-12-15 用户提出创建 Feature 跑通 ComfyUI 扩展发布。核对现有工作流后，以 Comfy Registry 和 Manager 实装作为方案主线。
- 2026-12-15 用户选择本轮先建档，记录阻塞项和完整验收方案。后续先核对候选提交的 CI 与发布身份，再决定发布版本和实际执行范围。
- 2026-12-15 用户指定独立发布分支并确认前后端 Siril Bundle 都移除，取代原 R2 完整包计划。S3、S6、S7 按新范围验收。
- 2026-12-15 用户要求全量移除，并明确允许同步清理和验证测试。此前保留发布分支源码和将测试留到闭环的决定已被取代。
- 2026-12-15 用户要求全量 Python 测试及本地 CI 验证。发现通用用例漏迁后，用户同意补回并复测 Linux CI。HTTP 覆盖率从 70/71 恢复为 71/71。
- 2026-12-15 用户指定删除上述四项测试。保留其他存储用例、独立宿主脚本和 Manager 实装验收。删除前的跳过与排除统计保留为历史结果。
- 删除后 Windows pytest 收集数由 1874 降为 1870。对比收集清单，除设备测试运行时生成的 UUID 外，仅少指定四项。两份存储测试和文档导航共 71 项通过，Ruff 和 git diff --check 通过。删除后未重跑完整 CI。
- 2026-12-15 用户确认发布者和正式首发版本。采用 `v0.0.1` 标签触发既有发布流程，保留包 ID 和显示名。
