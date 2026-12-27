# 1.1 迁移底稿 · 节点与执行系统

[阶段计划](plan.md) · [验证底稿](verification-map.md) · [Core 联调](../phase2/step-2.3.md#core-迁移清单) · [Phase 4 清理](../../../../abandoned/refactor/2026-12-15_Siril声明式节点适配/plan.md#删除条件)

## 1.1a–b 调研起点

2026-12-14，7 个 GPT-6 Luna High 只读分工覆盖 Core、Siril、文件生命周期、消费者、试点、S1–7/13–14、S8–12 与发行。主 Agent 对照登记顺序、节点模块和快照汇总。仅输出本目录两份底稿。未改业务、测试，未启动宿主、执行算法或运行用例。

- Git 根 `C:/Users/Administrator/Desktop/WorkSpace/ComfyUI-0.46.0/custom_nodes/ComfyUI_AstroPhoto`，分支 `main`，HEAD `9320b5ca01b25fe8679c3a490c9604dc7cb56bc9`。起始 `git status -sb` 仅有 main...origin/main，无待归属改动。无 .codegraph，按源码追踪。
- 预期加载目录即上述 custom_nodes 子目录，宿主树 `../../comfyui_version.py` 为 0.46.0。盘点时系统 TCP 8188 监听数为 0。无法确认运行实例、实际加载路径、数据根、启用状态或前端产物版本。
- `C:/Program Files/Siril/bin/siril-cli.exe` 的文件产品版本为 1.4.5。扩展配置是否指向该文件、软件能否运行、插件和星表是否就绪，留到 Closure 分别取证。

## 1.1c 登记与计数

**Step 1.3 回填。** 已切换 FileSource，现有业务迁移为 1/71。测试扩展独立登记 4 份 NODE，派生 5 个类型，不计入业务分母。FolderSource 只作为演示的上游，仍在 2.3 迁移。下文保留盘点时的依赖与清理依据。

根 `__init__.py:comfy_entrypoint` 注入 SirilBundle。下文 A 指 `src/astrophoto/`，S 指 `src/astrophoto_software/siril/`。A/host/extension.py 的 AstroPhotoExtension 当前最多接受一个处理扩展。get_node_list 先取 A/nodes/bundle.py 的 Core 类型，再取 S/bundle.py 的 node_types。_bind_runtime 绑定类，on_load 按 astrophoto_definition.preview 收集公共预览。registered 闭包依赖 Core 第一项是 FileSource，改顺序前须解除此假设。

A/workflow/node_definition.py 的 load 构造 V3 类，define_schema 生成插槽，execute 调 backend 再交 node_output。S/registry.py 的 node_types 依序 load。AutoStretch 和 Asinh 的 DECLARATION 仍由 _registered_declaration 包回私有记录，实际 load 传入 SirilNode。其余 64 项为私有 DEFINITION。与历史 5 + 64 + 2 一致，现有 71 项业务登记、71 个不同旧 ID，迁入新版 NODE 的数量按本次基线计 0。此数不代表当前可添加数。

分配建议按旧能力各迁一次，1.3 一项（FileSource，Python 函数仅供测试）、2.3 四项、Phase 4 全部 66 项（A 36、B 13、C 16、D 1）。目标暂按 71 份声明规划，若其中 B 份最终声明单图加目录双类型，且无合并新增，则类型数为 71 + B。旧快照有 25 项含 FOLDER_PATH 输入，含 SPCC 星表目录、Stack 整组输入等，不能据此推断 B。Phase 4.1 以实际切换记录逐项求差，4.9 冻结 ID。

### Core 逐项去向

源和拟改写目标均为 A/nodes/<模块>.py。现有常量见 registry.py，迁移为 NODE 后保持本地文件能力独立于 Siril。批次按 Phase 2 第 2.3 节补齐。共同验证 S1–4、S6、S13。

| 步骤 | 模块与原声明 | 类型 ID | 输入、产物及迁移约束 |
|---|---|---|---|
| 1.3 | file_source / NODE | AstroPhotoFileSource | 已切换新 Registration。ASTRO_FILE_SOURCE → resolve_file → file_path，保留素材 ID 与本地路径及原有 Widget 的文件预览 |
| 2.3 | folder_source / FOLDER_SOURCE | AstroPhotoFolderSource | source → folder_path。resolve_folder 解析目录或集合，按成员预览，不接管来源 |
| 2.3 | aggregate / AGGREGATE | AstroPhotoAggregate | 动态 files、folders → folder_path。保留首层展开与独立结果目录，防止在每条下游连线再次复制 |
| 2.3 | extract_files / EXTRACT_FILES | AstroPhotoExtractFiles | folder_path、selection → file_path、folder_path。恰好一张才开放单图，选集单独交付，S7 核对 100→17→12 |
| 2.3 | collect_result / COLLECT_RESULT | AstroPhotoCollectResult | source、catalog → 无数据输出，回执 astrophoto_import_task。预览只读，正式入库保留任务关联 |

## 1.1c/f Siril 逐项去向

按 S/registry.py 的 NODE_DEFINITIONS 顺序列出。每行源文件 S/nodes/<模块>.py，建议原位改写为同模块 NODE，原 DEFINITION 或 DECLARATION 停用后移除。登记键取源码，66 个不同主键均只表示目录关联，一次执行可含多个软件命令。输入参数与输出取 S/tests/fixtures/siril_schema.json，66 个 ID 与声明集合双向相符。? 为快照 optional，省略公共 astrophoto_result_scope。参数约束详见对应快照输入第三项。运行时端口、条件输出与最终新 ID 待实测回填。

所有行均需 S1–3、S13。4A 核对尺寸、参考图、PSF 和插件，4B 核对帧集合、CFA 位置和固定参考，4C 核对星表、空间参数及非图像结果，4D 核对显式用户文件。双模式端口在确认 Batch 后按类型分离，固定参考不展开。跨节点共用的消费者和退出条件见下节。

| 批次 | 模块 | 旧类型 ID | 登记键 | 旧输入及参数 | 旧输出 |
|---|---|---|---|---|---|
| 4A | autostretch | AstroPhotoSirilAutoStretch | autostretch | image_path, shadowsclip, targetbg, linked | output_path, formal_result |
| 4A | asinh | AstroPhotoSiril_asinh | asinh | image_path, strength, offset, human, clip | output_path |
| 4A | auto_ghs | AstroPhotoSiril_autoghs | autoghs | image_path, shadowsclip, stretchamount, b, lp, hp, linked | output_path |
| 4A | clahe | AstroPhotoSiril_clahe | clahe | image_path, clip_limit, grid_size | image_result |
| 4A | ght | AstroPhotoSiril_ght | ght | image_path?, folder_path?, direction, strength, shape, shadows, pivot, highlights, color, channels, clip | image_result, folder_result |
| 4A | midtones | AstroPhotoSiril_mtf | mtf | image_path?, folder_path?, direction, low, mid, high, channels | image_result, folder_result |
| 4A | linear_matching | AstroPhotoSiril_linear_match | linear_match | image_path, reference_path, low, high | image_result |
| 4A | linear_stretch | AstroPhotoSiril_linstretch | linstretch | image_path?, folder_path?, blackpoint, channels, saturation | image_result, folder_result |
| 4A | modasinh | AstroPhotoSiril_modasinh | modasinh | image_path?, folder_path?, direction, strength, shadows, pivot, highlights, color, channels, clip | image_result, folder_result |
| 4A | invert | AstroPhotoSiril_neg | neg | image_path | image_result |
| 4A | denoise | AstroPhotoSiril_denoise | denoise | image_path, cosmetic, modulation, mode, iterations, rho, independent | image_result |
| 4A | edge_preserving | AstroPhotoSiril_epf | epf | image_path, guide_path?, mode, diameter, intensity, spatial, modulation | image_result |
| 4A | banding | AstroPhotoSiril_fixbanding | fixbanding | image_path?, folder_path?, direction, amount, sigma | image_result, folder_result |
| 4A | median_filter | AstroPhotoSiril_fmedian | fmedian | image_path, size, amount | image_result |
| 4A | purple_reduction | AstroPhotoSiril_unpurple | unpurple | image_path, blue, threshold | output_path |
| 4A | gaussian_blur | AstroPhotoSiril_gauss | gauss | image_path, sigma | image_result |
| 4A | wavelet_extract | AstroPhotoSiril_extract | extract | image_path, layers | folder_result |
| 4A | wavelet_adjust | AstroPhotoSiril_wavelet | wavelet | image_path, layers, method, weight1, weight2, weight3, weight4, weight5, weight6 | image_result |
| 4A | rgradient | AstroPhotoSiril_rgradient | rgradient | image_path, x, y, radial, angle | image_result |
| 4A | unsharp | AstroPhotoSiril_unsharp | unsharp | image_path, sigma, amount | output_path |
| 4A | wiener | AstroPhotoSiril_wiener | wiener | image_path?, folder_path?, psf_path?, alpha | image_result, folder_result |
| 4A | split_bregman | AstroPhotoSiril_sb | sb | image_path?, folder_path?, psf_path?, alpha, iters | image_result, folder_result |
| 4A | psf_generation | AstroPhotoSiril_makepsf | makepsf | image_path, mode, symmetric, fwhm, angle, ratio, beta, diameter, focal_length, wavelength, pixel_size, obstruction, regularization, kernel_size, multiscale | output_path |
| 4A | synthstar | AstroPhotoSiril_synthstar | synthstar | image_path | image_result |
| 4A | richardson_lucy | AstroPhotoSiril_rl | rl | image_path?, folder_path?, psf_path, iterations, method, step, regularization, alpha, stop_enabled, stop | image_result, folder_result |
| 4A | star_separation | AstroPhotoSiril_starnet | starnet | image_path?, folder_path?, stretch, upscale, starmask, stride | starless_image, star_image, starless_folder, star_folder |
| 4A | unclip_stars | AstroPhotoSiril_unclipstars | unclipstars | image_path | image_result |
| 4C | background_statistics | AstroPhotoSiril_background_statistics | bg | image_path | background_0, background_1, background_2, noise_0, noise_1, noise_2 |
| 4C | center_of_gravity | AstroPhotoSiril_cdg | cdg | image_path | x, y |
| 4C | entropy | AstroPhotoSiril_entropy | entropy | image_path | entropy |
| 4C | star_psf_measurement | AstroPhotoSiril_star_psf | psf | image_path, rectangle, channel | fwhm_x, fwhm_y, unit, peak, snr |
| 4C | arithmetic | AstroPhotoSiril_arithmetic | iadd | image_path, second_path?, operation, scalar, offset | image_result |
| 4C | wcs_edit | AstroPhotoSiril_addwcs | addwcs | image_path, reference_path?, mode, flip | image_result |
| 4C | platesolving | AstroPhotoSiril_platesolve | platesolve | image_path?, folder_path?, solver, catalog, coordinates, focal, pixel_size, order, radius, force, downscale, blind_position, blind_resolution | image_result, folder_result |
| 4C | light_curve | AstroPhotoSiril_light_curve | light_curve | folder_path, star_source, channel, target_x, target_y, references, target_name, catalog, field, delta_mag, delta_color, magnitude_error, annulus, inner, outer, aperture_mode, aperture, dynamic_ratio, gain, minimum, maximum | folder_result |
| 4C | fourier | AstroPhotoSiril_fft | fftd | image_path?, modulus_path?, phase_path?, direction | modulus_result, phase_result, image_result |
| 4C | region_fill | AstroPhotoSiril_fill | fill | image_path, rectangle?, mode, value | image_result |
| 4C | pixel_limits | AstroPhotoSiril_limit | limit | image_path, mode | image_result |
| 4C | replace_nonpositive | AstroPhotoSiril_nozero | nozero | image_path, value | image_result |
| 4C | pixel_thresholds | AstroPhotoSiril_thresh | thresh | image_path, mode, low, high | image_result |
| 4D | image_export | AstroPhotoSiril_export | save | image_path, format, filename, tiff_depth, astro, deflate, jpeg_quality, checksum, jxl_effort, jxl_8bit | export_path |
| 4C | background | AstroPhotoSiril_background | subsky | image_path?, folder_path?, model, degree, samples, tolerance, smooth, dither | image_result, folder_result |
| 4A | binning | AstroPhotoSiril_binxy | binxy | image_path, factor, method | output_path |
| 4A | cropping | AstroPhotoSiril_crop | crop | image_path?, folder_path?, rectangle | image_result, folder_result |
| 4B | xtrans | AstroPhotoSiril_fix_xtrans | fix_xtrans | image_path | output_path |
| 4B | flat | AstroPhotoSiril_grey_flat | grey_flat | image_path | output_path |
| 4B | registration | AstroPhotoSiril_register | register | folder_path, flat?, reference_mode, reference_file, transform, layer, minpairs, maxstars, scale, mode, interp, clamp, pixfrac, kernel | folder_result |
| 4B | stacking | AstroPhotoSiril_stack | stack | folder_path, method, rejection, low, high, maps, normalization, fastnorm, weight, feather, rgb_equal, maximize, overlap, upscale, output_norm, bits32 | stacked_image, rejection_map, rejection_map_low, rejection_map_high |
| 4B | bad_pixels | AstroPhotoSirilBadPixelRepair | find_cosme | image_path?, folder_path?, image_type, cold_sigma, hot_sigma | image_result, folder_result |
| 4B | calibration | AstroPhotoSirilCalibration | calibrate | image_path?, folder_path?, bias?, dark?, flat?, bad_pixel_map?, bias_level, correction, cold_sigma, hot_sigma, cfa, debayer, equalize_cfa, fix_xtrans, dark_optimization | image_result, folder_result |
| 4A | flip | AstroPhotoSiril_flip | mirrorx | image_path, direction | output_path |
| 4A | rotate | AstroPhotoSiril_rotate | rotate | image_path, angle, expand, interpolation, clamp | output_path |
| 4A | resampling | AstroPhotoSiril_resample | resample | image_path?, folder_path?, mode, scale, size, interpolation, clamp | image_result, folder_result |
| 4B | extract_green | AstroPhotoSiril_extract_Green | extract_Green | image_path?, folder_path? | image_result, folder_result |
| 4B | extract_ha | AstroPhotoSirilExtractHa | extract_Ha | image_path?, folder_path?, upscale | image_result, folder_result |
| 4B | extract_haoiii | AstroPhotoSiril_extract_HaOIII | extract_HaOIII | image_path?, folder_path?, resample | ha_image_result, oiii_image_result, ha_folder_result, oiii_folder_result |
| 4A | icc | AstroPhotoSiril_icc | icc_assign | image_path, profile_path?, operation, profile, intent | output_path |
| 4B | merge_cfa | AstroPhotoSiril_merge_cfa | merge_cfa | cfa0?, cfa1?, cfa2?, cfa3?, cfa0_folder?, cfa1_folder?, cfa2_folder?, cfa3_folder?, pattern | output_path, folder_result |
| 4B | split_cfa | AstroPhotoSiril_split_cfa | split_cfa | image_path?, folder_path? | cfa0, cfa1, cfa2, cfa3, cfa0_folder, cfa1_folder, cfa2_folder, cfa3_folder |
| 4C | pcc | AstroPhotoSiril_pcc | pcc | image_path, catalog, mag_mode, magnitude, low, high | image_result |
| 4C | spcc | AstroPhotoSiril_spcc | spcc | image_path, catalog_folder?, sensor_type, catalog, monosensor, rfilter, gfilter, bfilter, oscsensor, oscfilter, osclpf, whiteref, mag_mode, magnitude, low, high, narrowband, rwl, gwl, bwl, rbw, gbw, bbw | image_result |
| 4A | green_reduction | AstroPhotoSiril_rmgreen | rmgreen | image_path, method, amount, preserve | output_path |
| 4B | rgb_composition | AstroPhotoSiril_rgbcomp | rgbcomp | red?, green?, blue?, rgb?, luminance?, sum_exposure | output_path |
| 4A | saturation | AstroPhotoSiril_satu | satu | image_path, amount, background, hue | output_path |
| 4A | ccm | AstroPhotoSiril_ccm | ccm | image_path?, folder_path?, m00, m01, m02, m10, m11, m12, m20, m21, m22, gamma | image_result, folder_result |
| 4B | color_split | AstroPhotoSiril_split | split | image_path, model | component_1, component_2, component_3 |

## 1.1d 文件读写与释放

| 对象 | 当前生产者、读者和释放位置 | 迁移边界 |
|---|---|---|
| 原件与预览 | A/workflow/execution/inputs.py 解析原件。A/workflow/preview/routes.py 的 display_fits_preview → file_chain.display_cached → file_cache.input_frame 按来源修订和倍率准备线性 FITS，渲染 PNG。evict 每端口保留最近 8 个输入，A/storage/node_results.py 的 sync_page 管理标签、节点退役 | Phase 2 保留不依赖 Siril 的本地取图。前端与 Agent 共用计算版本，展示 PNG 不向下游传递。preview/current、best 引用 data，原件不计入可回收文件 |
| 目录结果 | A/workflow/execution/inputs.py:_publish_collection 暂存复制再发布，Aggregate、ExtractFiles 下游读新目录。S/processing.py:prepare_result 和 S/batch.py:process_batch 在工作区准备后交 scope.publish | 1.3 核对来源、输出归属与本轮必需端口。A/storage/node_results.py:publish 替换 outputs/previews 并清退旧目录。作用域 use 或特定版本 reader 不能证明普通路径跨发布仍可读。用 S13 验证末位读者释放 |
| AutoStretch | 原正式处理依赖旧预览会话、output_path 与 formal_result | 4.5 处理正式路径、读者和预览分离。该软件不参与 1.3 验证 |
| 批量 | S/batch.py:111–161 对 SIRIL_RUN_FAILED 递归拆组重试序列命令（没有切到单图 Backend），部分成功可发布并报告 failed。全败报错 | 1.3 在执行前选路径。默认 stop，不发布半套目录。可判每帧时才提供 skip，失败清单分开。已启动的原生任务失败不自动重跑。公共 node_output 只校验返回数量，须另核对启用端口和同轮归属 |
| 导出与入库 | S/nodes/image_export.py:export_image 在宿主 output 暂存、校验、唯一命名，保留用户文件。A/host/node_import.py:import_source 交素材库任务，CollectResult 回传任务号 | 2.3、4D 保留显式副作用。临时文件由创建方清理，已导出或入库成果独立于缓存。S/processing.py:formal_run 另写 workspace outputs 和 manifest，未定位现行生产调用，删除前查测试和外部使用 |

## 1.1e 消费者与最后切换条件

F 指 src/frontend/src/。下面是仓库内已识别的依赖，外部 HTTP 客户端使用情况无法仅凭本仓库排除。替换协议时分别核对。

| 旧入口与实际调用 | 切换阶段与移除门槛 |
|---|---|
| S/node_definition.py:describe → COMMANDS，S/commands.py:catalogue → S/routes.py 的 GET /software/siril/commands → S/frontend/api.ts:getCommands → SirilNodes.tsx 按 node_id 读参数并挂载预览 | 1.2 派生目录，2 接控件，4 全部切换后才能移除私有包装和旧描述依赖。S/session.py:170、preview_routes.py:36/53、processing.py:536 还用 command_for 验证操作、URL 和回执，保留独立校验 |
| scripts/node_locales.py 读取两组 NODE_DEFINITIONS 的 node_id、locale 及 GROUPS，生成 locales/zh/nodeDefs.json 与类别。F/i18n/nodeDefinitions.ts 读 /api/i18n，S/frontend/nodeLabels.ts 另有控件文案 | 1.2 按字段派生，4 核对全部类别、提示、搜索和缺译回退。独立控件仍用的键保留 |
| A/workflow/preview/routes.py:get_node_widgets → /node-components/widgets → F/node_components/bindings.ts:nodeBindings → index.ts 挂载控件 | 2 替换端口绑定、来源、Inspector 与选择器，旧响应无读者后退出。旧 Siril PreviewService 须等全部预览与正式消费者迁出 |
| A/mcp/discovery.py:category_for 将能力散在 canvas、node、workflow，A/mcp/tools/{canvas,node_tuning,workflow}.py 提供查询、调参与任务 | 3 统一渐进发现，验证 node_search、node_describe 与前端可用集合。A/workflow/preview/inspection.py 的 inspect/compare 迁到版本取图后再退旧比较。文件和任务工具单独保留对应能力 |
| canvas_apply 的 set_parameters → A/host/services/canvas.py:CanvasCalls.dispatch → A/workflow/canvas/service.py:CanvasBroker → /canvas/socket → F/host/canvasBridge.ts:handle → canvasActions.ts:applyEdits → routes.py:socket → finish/_valid_edit。回执无效可变为 unconfirmed | 3 转按名写入与整图/补丁。核对控件回调、草稿修订、预览失效。add_node/remove_node 保持插槽及缓存清理，connect/disconnect 核对全图 links 和两端。新链可按原 ID 查回再退旧命令 |
| A/workflow/canvas/routes.py 的 POST /canvas/commands 及 GET /canvas/commands/{id} 与 MCP canvas_command_status 共享 Broker。MCP 直连公开服务。F/host/workflowActions.ts 处理文件，canvasRun.ts 提交队列，A/host/services/workflow.py 查状态、取消及产物 | 3 核对目标前台、保存、幂等和回执。独立 HTTP 路由逐项确认替代和使用者，不能从 MCP 直连推断可删除 |
| docs/modules/{nodes,workflow,siril,mcp}.md、docs/api/、scripts/release.py:registry_files、tests/packaging、S/tests/fixtures/siril_schema.json 和各注册测试 | 1–4 同步长期契约与派生资源，Closure 更新旧断言和快照，按验证底稿 S2/S3/S10 检查发行包、API 清单及真实宿主 |

## 1.1f 试点与限制

下表为已有能力和待验证的候选组合。依据上表同名节点模块。AutoStretch 在 4.5 首次迁移。

| 用例 | 现有操作及约束 | 待取证 |
|---|---|---|
| 单图拉伸 | autostretch.execute 使用 shadowsclip、targetbg、linked，S/processing.py:stretch 准备本轮文件。Asinh 的 strength 下限为 1 | 4.5 直读全尺寸 FITS，核对色彩处理、输出像素、取消与 I-020。4.5 分离显示拉伸 |
| 降噪及逐帧 | denoise_image 通过 denoise_command 构造 NL-Bayes，modulation 在 (0,1]，当前单图 | 建议作为声明逐帧试点，共享参数且逐张独立。需确认每帧结果等价，不能假设有原生序列 |
| 裁剪及原生批量 | cropping.crop_images 对单图 crop，目录 seqcrop。共用 rectangle，检查每帧边界和 CFA 周期，拒绝不适用的 drizzle 权重 | 比较同矩形两种路径的像素与尺寸，核对坐标换算与失败帧可辨性 |
| 背景与 SPCC | background 的 subsky/seqsubsky 支持 samples 自动布点。spcc 输入已解算 RGB、WCS、传感器/滤镜及SPCC 光谱库及可用 Gaia XP 星表（本地模式不得回退远程）。catalog_folder 是资源，low/high 是容限 | 现有节点没有手动点集或背景框传参证据。4.4 追到实际软件输入，无法表达时保留选择并明确拒绝，避免静默使用自动值 |
| CFA 与 RGB | split_cfa/seqsplit_cfa 一次出四个位置平面。要求未去马赛克的单通道 2×2 Bayer、零偏移，奇数边裁去末行或末列。merge_cfa 按排列联合四路。rgb_composition 接已对齐三路单色、可加亮度，或 RGB 加亮度 | 核对 Bayer 位置与颜色、同帧四路和缺帧。RGB 按角色一次调用，不能按端口逐项展开 |
| 叠加及固定参考 | stacking 接完整目录一次，有 .seq 时复制序列与权重，否则先 convert。按 maps 和剔除模式决定附加图。registration、light_curve 也有整组依赖。校准的 bias、dark、flat 是固定来源 | 对 17→12 成员变更检查 .seq、drizztmp 和权重是否仍有效，逐图复制不保证保留序列关系。以校准补证固定参考不展开 |

后续在对应行回填实际文件移动、字段差异、派生 ID、软件可用条件、未切换调用方和 Closure 证据。当前分批是调研建议，未执行任何迁移。
