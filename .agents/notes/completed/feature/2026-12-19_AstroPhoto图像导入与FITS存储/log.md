# 图像导入时存为 FITS

## 当前状态

**已完成并归档。** 剩余实际使用验收统一在 [Phase 2 素材库](../../../abandoned/refactor/2026-12-16_AstroPhoto整体架构与业务重构/02_Asset/acceptance.md#媒体导入实际使用验收) 跟踪。

当前以[导入轻量化](../../../abandoned/refactor/2026-12-16_AstroPhoto整体架构与业务重构/02_Asset/plan.md#导入轻量化-0164)为准。文件采用四元身份，执行时不为身份读取内容。格式选择、重选确认和缺失修复以本轮决定为准。

首轮标准化 01～38 和本轮性能优化 A～E 01～36 已接入。两轮均按用户要求单人实施、跳过独立评审。未操作用户页面。详见[性能对照](../../../../../benchmark/storage/fits_batch.md#轻量导入复测)。

后续[事务专项](../../../abandoned/refactor/2026-12-16_AstroPhoto整体架构与业务重构/02_Asset/verification.md#分层校验与事务精简)按检查点批量读取库内复制来源，完成后复用任务明细释放上传。该路径只测库内组合与任务成本，不替代外部大图转换基准。

本轮按用户决定扩大图像导入支持；HEIC、HEIF、AVIF 明确不在本轮范围。新增 `imagecodecs==2026.11.11` 仅用于保留 16 位彩色 PNG 通道，已核对 BSD-3-Clause、Python 3.12～3.15、NumPy 依赖与 Windows `cp312-abi3` 轮子并写入锁文件。

## 需求

单图与序列每帧各存一份未压缩 FITS。外部原件不动，库内不另存原件副本。导入负责存储，处理负责计算。

- 保留逻辑尺寸、全部通道、有效精度和采样值。只做容器必需的轴序和数值表示转换，不推断图像用途，不自动拉伸、校正或丢弃通道。
- RAW 读取有效图像区域，不去马赛克、不扣黑电平。外部 FITS 也重新写入，仅生成必要结构及数值表示字段。附加头、EXIF、ICC、CFA 排列和黑白电平不随文件入库。

## 最小接入方案

1. [预检](../../../../../src/astrophoto/services/media/imports/preview.py)已有来源信息。外部图片统一计划为 `to_fits`，目标后缀为 `.fits`。库内组合和单帧另存直接复制已标准化文件。重选清单沿用原来源身份。
2. [新建发布](../../../../../src/astrophoto/services/media/imports/publish.py)和[序列追加](../../../../../src/astrophoto/services/media/imports/append.py)都调用 [prepare_file](../../../../../src/astrophoto/services/media/imports/prepare.py)。在此复用 [convert_to_fits](../../../../../src/astrophoto/services/media/decoding/fits.py)，外部 FITS 用 Astropy 延迟读取主图，忽略所有扩展，其他来源按对应 SDK 读取数组，fitsio 1.4.2 在内存写入，运行时核对类型、形状和编码长度。Astropy 逐像素回读移至测试。RAW 使用 rawpy 0.28.0 取有效区。
3. [新建素材](../../../../../src/astrophoto/services/media/imports/generated.py)直接写入一个独占暂存目录。整组序列按[并发预算](../../../../../docs/backend/config.md#媒体导入)分窗口并行写入，协调线程按顺序登记。独立 Image 并行转换、逐份发布。追加与异常恢复保留专门路径。

不新增格式转换接口、表、任务或页面。主图外的扩展不入库。TIFF 读取第一页，动画 PNG、WebP 读取第一帧并提示。保留空主图、截断、非法位深等必要拒绝。FITS 非标准 `BSCALE/BZERO` 与 `BLANK` 不再拒绝，保存原始存储样本且不应用或保留缩放、空值语义；读取禁止 Astropy 自动缩放。TIFF float16 无损提升为 float32；调色板 TIFF 展开为 uint16 RGB 或 RGBA；16 位 RGB、LA、RGBA PNG 保留完整 uint16 通道。RAW 后缀按 LibRaw/rawpy 可识别范围扩充，具体相机和文件仍按单文件预检裁决。设备 CFA 配置独立。

## 历史性能优化 01～36（摘要策略已替换）

- A、B：正式 FITS 产物只在内存计算一次摘要。去掉正常导入逐像素复验、重复探测和文件级二次搬运。目录移动前后只核对成员名和轻量文件身份。保留来源摘要、无覆盖发布、完整回滚和删除核验。
- C：每 64 份暂存指纹一个检查点，最后一批同时提交发布意图。素材与操作单元同事务登记，恢复依据已提交单元，结束时汇总回执。中断时未持久化身份的文件保留待核账。
- D：隔离测量后选择序列并行写入。保留串行预检、独立来源摘要、4 个转换名额与 2 GiB 估算总预算。未引入新接口。
- E：同规格 1000 张 24 MP 合成图像独立入库 155.21 s，千帧序列 142.20 s。自动化验证用临时库，[专项测试](../../../../../tests/integration/services/media/test_import_fast_path.py)覆盖摘要次数、事务预算、替换、刷盘失败、提交事实和中断恢复。相关组 136 项通过，后续受影响组 47 项通过，补充计数断言后单项通过，覆盖重叠。原宿主 HTTP 导入 6 帧序列（操作 14），MCP 导入单图（操作 16），两端回读且文件像素吻合，清理操作 15、17 完成。
- 快速路径不识别刻意保留大小、修改时间与文件号的原位修改。没有模拟真实掉电、浏览器千文件上传或完整用户验收。

## 首轮验收记录（优化前）

- A、C、E：[分段及批量报告](../../../../../benchmark/storage/fits_batch.md)。24 MP 千张独立 Image 用时 438.11 s，整份 Sequence 用时 400.45 s。单张未证实提速。保留发布前后身份核验和恢复意图。
- B、D：[真实解码和协调器测试](../../../../../tests/integration/services/media/test_fits_conversion.py)。覆盖整数极值、浮点非有限值、合成 DNG、顺序、内存、取消、部分成功、序列追加及库内复制。fitsio 一次性写入将无穷改为 NaN，浮点改用先建 HDU 再写；uint64 极值读取溢出，改用 Astropy 读取该类型。均已复测。
- 专项分组有交集，不累计为一次全量结果。首次 103 项通过（截断样本触发预期警告）。跨端与存储组 58 通过、1 个 uint64 失败后修复复测成功。最终协调器与 HTTP 21 项通过，工作台导入测试 31 项通过。Ruff、前端类型检查、ESLint 和构建通过。
- E：原宿主 8188 / 8765 在同一开发库实际导入专属素材。HTTP 任务 8、MCP 任务 11 分别登记 6、8 号素材，双方回读。Siril 1.4.5 离线读取并回写 HTTP 产物，128×256 uint16 数值一致。两个产物均无来源附加头，清理任务 9、12 完成，目录已释放。JS/CSS 与本机构建哈希一致。
- 限制：千张为本机临时库中的合成文件，未测试千张浏览器上传；RAW 只验证合成 DNG，其他机型按实际预检开放。未执行全量回归、用户界面验收或真实断电。

## 扩展支持验收

- FITS 非标准缩放与 `BLANK` 保存原始样本，标准 `uint16` 无符号编码保持不变。
- TIFF float16 输出的 FITS 值为原 float16 到 float32 的精确扩展；调色板输出 uint16 RGB 或 RGBA。
- 16 位 RGB、LA、RGBA PNG 保留低字节差异；有效透明度展开为 RGBA。
- RAW 扩充后缀进入 rawpy 探测；缺少真实机型的格式只证明路由和实际预检拒绝，不宣称真实解码通过。
- 媒体单测 52 项、媒体集成测试 127 项、HTTP/MCP 媒体契约 7 项通过。受影响的静态、扩展 Ruff 和格式检查通过；`uv pip check` 对项目与宿主环境均通过，`scripts/release.py check` 通过。
- 前端类型检查、ESLint 和 `pnpm watch` 构建通过；监听继续运行。`imagecodecs==2026.11.11` 已同步到项目 `.venv` 和宿主 `.venv`。
- 2026-12-20 重启原宿主至 `runtime_id=c45cdf47-549b-4eb8-9033-b1458a9687de`，沿用实例 `8a6bce0e-85eb-4ee2-9727-be269f4165fd`。通过 8188 HTTP 创建并导入 11 份专属素材：非标准缩放与 `BLANK` FITS、标准无符号加 `BLANK` FITS、TIFF float16、调色板 RGB/RGBA TIFF、16 位 RGB/LA/RGBA/RGB+tRNS PNG、16 位 APNG 和合成 DNG。逐项核对预检、任务完成、素材与文件元数据、输出长度、FITS 像素和输入原件不变，全部通过；专属素材、目录与临时脚本已删除。无效 `.x3f` 按 `raw_not_supported` 阻断，`.heic` 按 `heif_decoder_not_installed` 阻断。
- 将上述真实验证固化为 `tests/support/host/verify_media_imports.py`，并在 `docs/testing.md` 登记 `isolated`/`production` 模式。`isolated` 在 18188/8766 独立数据根完成 11 项写入、回读与清理；`production` 只读核对 8188/8765。两种模式均已通过。
- 全仓扩展 Ruff、格式检查、`scripts/release.py check` 均通过。相关测试（unit、contract、assets、media、storage、host）705 项通过；完整 `tests` 1107 项通过，唯一失败为未修改文件中的既有 MCP 测试 `test_invalid_guide_releases_socket_and_reloads`。

## 导入扩展评审修正（2026-12-20）

本批由主 Chat 单人实施，复用同范围两名 GPT-6.3 Astra High 的独立评审。沿用现有转换窗口、事务和宿主工具，不增加解码依赖。HEIC 系列仍不支持。

- A 01～07 已完成。解码目录 `raster.py` 用只读 mmap 提供 PNG16/APNG 输入，独立封面后的局部 RGB 首帧按帧矩形补透明背景，调色板只接收准确数量的 SHORT。实际 RAF 样本的预检尺寸 2500×2499 大于有效区 1448×2156，改按 rawpy 的边界裁切。切片结果与相机有效像素一致。`fits.py` 在复制前拒绝三维 RAW，精简样本类型返回。
- B 08～10 已完成。`tests/support/image_samples.py` 复用 TIFF、PNG 和合成 DNG 的样本构造。单元、集成和宿主各自断言结果。
- B 11～13 已完成。`test_decoding.py` 核对映射只读和释放、局部首帧实际像素、异常色表类型与数量、三维 RAW 不复制。`test_fits_conversion.py` 在四工作线程、两帧预算下核对两张并行及窗口释放。此为并发和缓冲区验证，未测进程 RSS 峰值。
- B 14～16 已完成。按[真实 RAW 样本清单](../../../../../docs/testing.md#可选-raw-相机回归)验证 9 份 CC0 文件。CR2、CR3、NEF、ARW、RAF、DNG、MRW、ERF 经临时库导入与 FITS 逐像素比对。Sigma DP1 X3F 解包为三通道，按约定拒绝，未计为成功导入。宿主脚本在删除后再次核对原件。`test_server.py` 补齐同级项目指南，之前的 MCP 失败用例已通过。
- C 17～18 已完成。媒体单元与集成、MCP 服务端、HTTP/MCP 媒体契约专项 205 项通过，未重跑全量。Ruff 常规与扩展检查通过，格式检查 329 个文件通过。
- C 19～20 已完成。`.artifact/tests/e2e/media-imports-isolated-343350ca9a/result.json` 记录 12 份专属素材、2 个负例、删除后原件不变、端口与锁释放。原宿主重启后 `media-imports-production-d9366929dc/result.json` 只读核对 8188/8765 通过，实例不变，未写日常库。
- C 21～22 已完成。已同步 `docs/backend/media.md`、`docs/testing.md` 和 Code Review 的 `references/testing.md`。后缀路由、打开、解包、入库和像素比对分别记录，不外推到整个机型系列。
