# AstroPhoto 节点清单

本页按业务分组列出 AstroPhoto 注册到 ComfyUI 的 73 个节点，供查找用途、可连线端口和源码：7 个公用节点，以及分属 16 个业务分组的 66 个 Siril 处理节点。Siril 节点取自 [命令表](../../src/astrophoto_software/siril/command_table.py) 201 条命令中公开的部分。节点集合由 [注册测试](../../tests/nodes/test_registration.py) 与 [Siril 注册测试](../../src/astrophoto_software/siril/tests/nodes/test_siril_registration.py) 锁定，分组名与命令归属见 [分组定义](../../src/astrophoto_software/siril/command_presentation.py)。登记范围以 [宿主注册入口](../../__init__.py) 为准。端口通用语义及执行规则见 [工作流](workflow.md)。

新增、移除、重命名或移动节点分组，或修改节点用途、端口条件、源码位置时，同步更新对应行；节点数和分组数变化时同步首段统计。输入、输出按 Schema 顺序列出。表中列出的端口用于连线，选图、参考帧选择和裁剪区域等控件参数由节点定义说明。

## 公用节点

| 节点名称 | 节点 ID | 用途 | 输入 | 输出 | 源码路径 |
| --- | --- | --- | --- | --- | --- |
| 导入文件 | `AstroPhotoFileSource` | 选择素材或本地文件，将路径交给下游。 | 无连线输入 | 来源文件 `IMAGE_PATH` | [file_source.py](../../src/astrophoto/nodes/file_source.py) |
| 导入文件夹 | `AstroPhotoFolderSource` | 选择本地文件夹或已登记集合，预览其中的图像并将路径交给下游。 | 无连线输入 | 来源文件夹 `FOLDER_PATH` | [folder_source.py](../../src/astrophoto/nodes/folder_source.py) |
| 汇集文件 | `AstroPhotoAggregate` | 将文件和所选目录第一层的文件复制到同一结果目录。 | 文件 `IMAGE_PATH`（可扩展），文件夹 `FOLDER_PATH`（可扩展） | 汇集结果文件夹 `FOLDER_PATH` | [aggregate.py](../../src/astrophoto/nodes/aggregate.py) |
| 提取单图 | `AstroPhotoExtractFile` | 按当前文件名选择一个首层文件，返回已有路径。 | `FOLDER_PATH` | `IMAGE_PATH` | [extract_file.py](../../src/astrophoto/nodes/extract_file.py) |
| 筛选文件 | `AstroPhotoExtractFiles` | 将选中成员复制到新目录，选一张也输出目录。 | `FOLDER_PATH` | `FOLDER_PATH` | [extract_files.py](../../src/astrophoto/nodes/extract_files.py) |
| 结果入库 | `AstroPhotoCollectResult` | 将连接的文件按入库设置导入素材库。 | 文件路径 `IMAGE_PATH`，入库设置控件 | 无 | [collect_result.py](../../src/astrophoto/nodes/collect_result.py) |
| 目录入库 | `AstroPhotoCollectFolder` | 仅将输入目录首层文件导入为一个子帧集合，跳过子目录。 | `FOLDER_PATH`，入库设置控件 | 无 | [collect_folder.py](../../src/astrophoto/nodes/collect_folder.py) |

结果入库首次打开「编辑入库设置」时，先选择主帧或图像结果，再填写对应表单。已保存设置的节点直接打开原表单，可用「返回」重新选择类型。「应用」保存设置，运行节点时提交导入任务。

## Siril

### 01 预处理/01 校准与坏像素

| 节点名称 | 节点 ID | 用途 | 输入 | 输出 | 源码路径 |
| --- | --- | --- | --- | --- | --- |
| 图像校准 | `AstroPhotoSirilCalibration` | 使用校准场对单张或一组图像进行校准。 | 待校准文件 `IMAGE_PATH`、文件夹 `FOLDER_PATH`（二选一），偏置场、暗场、平场、坏像素图（按配置连接，均为 `IMAGE_PATH`） | 校准结果文件 `IMAGE_PATH`、文件夹 `FOLDER_PATH`（按输入类型二选一） | [calibration.py](../../src/astrophoto_software/siril/nodes/calibration.py) |
| 坏像素修复 | `AstroPhotoSirilBadPixelRepair` | 检测并修复单张或一组图像的坏像素。 | 待修复文件 `IMAGE_PATH`、文件夹 `FOLDER_PATH`（二选一） | 修复结果文件 `IMAGE_PATH`、文件夹 `FOLDER_PATH`（按输入类型二选一） | [bad_pixels.py](../../src/astrophoto_software/siril/nodes/bad_pixels.py) |
| CFA 平场通道均衡 | `AstroPhotoSiril_grey_flat` | 均衡 CFA 平场各颜色通道的平均强度。 | 平场文件 `IMAGE_PATH` | 均衡结果文件 `IMAGE_PATH` | [flat.py](../../src/astrophoto_software/siril/nodes/flat.py) |
| X-Trans 伪影修正 | `AstroPhotoSiril_fix_xtrans` | 修正富士 X-Trans 暗场或偏置场中的自动对焦像素伪影。 | 待修正文件 `IMAGE_PATH` | 修正结果文件 `IMAGE_PATH` | [xtrans.py](../../src/astrophoto_software/siril/nodes/xtrans.py) |

### 01 预处理/02 对齐与叠加

| 节点名称 | 节点 ID | 用途 | 输入 | 输出 | 源码路径 |
| --- | --- | --- | --- | --- | --- |
| 星点对齐 | `AstroPhotoSiril_register` | 按参考帧对齐深空图像，Drizzle 模式保留叠加所需权重。 | 待配准文件夹 `FOLDER_PATH`，平场文件 `IMAGE_PATH`（Drizzle 可选） | 配准结果文件夹 `FOLDER_PATH` | [registration.py](../../src/astrophoto_software/siril/nodes/registration.py) |
| 图像叠加 | `AstroPhotoSiril_stack` | 将一组图像合成为一张图，可输出剔除图。 | 待叠加文件夹 `FOLDER_PATH` | 叠加结果、合并剔除图、低值剔除图、高值剔除图（均为 `IMAGE_PATH`，剔除图按所选模式产生） | [stacking.py](../../src/astrophoto_software/siril/nodes/stacking.py) |

### 01 预处理/03 CFA 信号与通道

| 节点名称 | 节点 ID | 用途 | 输入 | 输出 | 源码路径 |
| --- | --- | --- | --- | --- | --- |
| 绿色信号提取 | `AstroPhotoSiril_extract_Green` | 从 Bayer CFA 图像提取绿色信号。 | 待提取文件 `IMAGE_PATH`、文件夹 `FOLDER_PATH`（二选一） | 绿色信号文件 `IMAGE_PATH`、文件夹 `FOLDER_PATH`（按输入类型二选一） | [extract_green.py](../../src/astrophoto_software/siril/nodes/extract_green.py) |
| Hα 信号提取 | `AstroPhotoSirilExtractHa` | 从 Bayer CFA 图像提取红色滤镜信号，可放大结果。 | 待提取文件 `IMAGE_PATH`、文件夹 `FOLDER_PATH`（二选一） | Hα 信号文件 `IMAGE_PATH`、文件夹 `FOLDER_PATH`（按输入类型二选一） | [extract_ha.py](../../src/astrophoto_software/siril/nodes/extract_ha.py) |
| Hα / OIII 信号提取 | `AstroPhotoSiril_extract_HaOIII` | 从 Bayer CFA 图像分别提取 Hα 和 OIII，可匹配尺寸。 | 待提取文件 `IMAGE_PATH`、文件夹 `FOLDER_PATH`（二选一） | Hα、OIII 文件 `IMAGE_PATH` 和 Hα、OIII 文件夹 `FOLDER_PATH`（按输入类型选择） | [extract_haoiii.py](../../src/astrophoto_software/siril/nodes/extract_haoiii.py) |
| Bayer CFA 分解 | `AstroPhotoSiril_split_cfa` | 将 Bayer 图像分解为四路位置子图；批量保存对应帧身份。 | 待分解文件 `IMAGE_PATH` 或文件夹 `FOLDER_PATH` | CFA0–CFA3 文件或文件夹，按输入类型选择 | [split_cfa.py](../../src/astrophoto_software/siril/nodes/split_cfa.py) |
| Bayer CFA 重建 | `AstroPhotoSiril_merge_cfa` | 将同一原始帧的四张位置子图交织为 Bayer FITS；批量按帧身份匹配四路。 | CFA0–CFA3 文件或文件夹（二选一，须完整连接） | 重建结果文件 `IMAGE_PATH` 或文件夹 `FOLDER_PATH` | [merge_cfa.py](../../src/astrophoto_software/siril/nodes/merge_cfa.py) |

### 02 线性处理/01 背景与参考匹配

| 节点名称 | 节点 ID | 用途 | 输入 | 输出 | 源码路径 |
| --- | --- | --- | --- | --- | --- |
| 背景提取 | `AstroPhotoSiril_background` | 拟合并减去单张图像或一组图像的背景梯度。 | 待提取文件 `IMAGE_PATH`、文件夹 `FOLDER_PATH`（二选一） | 提取结果文件 `IMAGE_PATH`、文件夹 `FOLDER_PATH`（按输入类型二选一） | [background.py](../../src/astrophoto_software/siril/nodes/background.py) |
| 线性匹配 | `AstroPhotoSiril_linear_match` | 依据已对齐参考图拟合图像亮度。 | 待匹配文件和参考文件（均为 `IMAGE_PATH`） | 匹配结果文件 `IMAGE_PATH` | [linear_matching.py](../../src/astrophoto_software/siril/nodes/linear_matching.py) |

### 02 线性处理/02 天球解析与色彩校准

| 节点名称 | 节点 ID | 用途 | 输入 | 输出 | 源码路径 |
| --- | --- | --- | --- | --- | --- |
| 星空解析 | `AstroPhotoSiril_platesolve` | 为单张或一组图像求解天球坐标。 | 待解析文件 `IMAGE_PATH` 或文件夹 `FOLDER_PATH` | 解析结果文件 `IMAGE_PATH` 或文件夹 `FOLDER_PATH` | [platesolving.py](../../src/astrophoto_software/siril/nodes/platesolving.py) |
| WCS 解复制或清除 | `AstroPhotoSiril_addwcs` | 从参考图复制 WCS 或清除目标图的 WCS，不改变像素。 | 目标图像 `IMAGE_PATH`，参考图像 `IMAGE_PATH`（复制时必需） | 结果图像 `IMAGE_PATH` | [wcs_edit.py](../../src/astrophoto_software/siril/nodes/wcs_edit.py) |
| 测光色彩校准 | `AstroPhotoSiril_pcc` | 使用星表校准已完成星空解析的单张 RGB 图像。 | 待校准文件 `IMAGE_PATH` | 校准结果文件 `IMAGE_PATH` | [pcc.py](../../src/astrophoto_software/siril/nodes/pcc.py) |
| 光谱测光色彩校准 | `AstroPhotoSiril_spcc` | 利用恒星光谱和传感器响应校准已解析的 RGB 图像。 | 待校准文件 `IMAGE_PATH`，本地 Gaia XP 星表文件夹 `FOLDER_PATH`（按模式需要） | 校准结果文件 `IMAGE_PATH` | [spcc.py](../../src/astrophoto_software/siril/nodes/spcc.py) |

### 02 线性处理/03 通道与色彩管理

| 节点名称 | 节点 ID | 用途 | 输入 | 输出 | 源码路径 |
| --- | --- | --- | --- | --- | --- |
| RGB / LRGB 合成 | `AstroPhotoSiril_rgbcomp` | 合成已对齐的 R、G、B 单通道图像，可加入亮度；或将 RGB 图像与亮度合成。 | 红、绿、蓝、RGB、亮度文件 `IMAGE_PATH`（按组合连接） | 合成结果文件 `IMAGE_PATH` | [rgb_composition.py](../../src/astrophoto_software/siril/nodes/rgb_composition.py) |
| 颜色矩阵转换 | `AstroPhotoSiril_ccm` | 对单张或一组 RGB 图像应用 3×3 颜色矩阵。 | 待转换文件 `IMAGE_PATH`、文件夹 `FOLDER_PATH`（二选一） | 转换结果文件 `IMAGE_PATH`、文件夹 `FOLDER_PATH`（按输入类型二选一） | [ccm.py](../../src/astrophoto_software/siril/nodes/ccm.py) |
| ICC 色彩配置 | `AstroPhotoSiril_icc` | 指定、转换或移除单张 RGB FITS 的 ICC 配置。 | 待处理图像 `IMAGE_PATH`，外部 ICC 配置文件 `IMAGE_PATH`（选择外部配置时连接） | 处理结果文件 `IMAGE_PATH` | [icc.py](../../src/astrophoto_software/siril/nodes/icc.py) |

### 03 拉伸与非线性处理/01 图像拉伸

| 节点名称 | 节点 ID | 用途 | 输入 | 输出 | 源码路径 |
| --- | --- | --- | --- | --- | --- |
| 自动拉伸 | `AstroPhotoSirilAutoStretch` | 按图像背景计算非线性拉伸，显示暗弱细节。 | 待拉伸文件 `IMAGE_PATH` | 拉伸结果文件 `IMAGE_PATH`， `ASTROPHOTO_FORMAL_RESULT` | [autostretch.py](../../src/astrophoto_software/siril/nodes/autostretch.py) |
| 反双曲正弦拉伸 | `AstroPhotoSiril_asinh` | 调整单张图像的暗弱信号与亮部表现。 | 待拉伸文件 `IMAGE_PATH` | 拉伸结果文件 `IMAGE_PATH` | [asinh.py](../../src/astrophoto_software/siril/nodes/asinh.py) |
| 自动广义双曲拉伸 | `AstroPhotoSiril_autoghs` | 根据图像统计自动选择对称点并应用广义双曲拉伸。 | 待拉伸文件 `IMAGE_PATH` | 拉伸结果文件 `IMAGE_PATH` | [auto_ghs.py](../../src/astrophoto_software/siril/nodes/auto_ghs.py) |
| 广义双曲拉伸 | `AstroPhotoSiril_ght` | 对单张或一组图像执行广义双曲正向或逆向变换。 | 待拉伸文件 `IMAGE_PATH` 或文件夹 `FOLDER_PATH` | 拉伸结果文件 `IMAGE_PATH` 或文件夹 `FOLDER_PATH` | [ght.py](../../src/astrophoto_software/siril/nodes/ght.py) |
| 修改型反双曲正弦拉伸 | `AstroPhotoSiril_modasinh` | 对单张或一组图像执行修改型反双曲正弦正向或逆向变换。 | 待拉伸文件 `IMAGE_PATH` 或文件夹 `FOLDER_PATH` | 拉伸结果文件 `IMAGE_PATH` 或文件夹 `FOLDER_PATH` | [modasinh.py](../../src/astrophoto_software/siril/nodes/modasinh.py) |
| 中间调传递 | `AstroPhotoSiril_mtf` | 手动调整黑点、中间调和白点；单图支持逆向。 | 待处理文件 `IMAGE_PATH` 或文件夹 `FOLDER_PATH` | 处理结果文件 `IMAGE_PATH` 或文件夹 `FOLDER_PATH` | [midtones.py](../../src/astrophoto_software/siril/nodes/midtones.py) |

### 03 拉伸与非线性处理/02 色彩与对比度调整

| 节点名称 | 节点 ID | 用途 | 输入 | 输出 | 源码路径 |
| --- | --- | --- | --- | --- | --- |
| 局部对比度增强 | `AstroPhotoSiril_clahe` | 对单张图像执行自适应直方图均衡。 | 待增强文件 `IMAGE_PATH` | 增强结果文件 `IMAGE_PATH` | [clahe.py](../../src/astrophoto_software/siril/nodes/clahe.py) |
| 色彩饱和度 | `AstroPhotoSiril_satu` | 调整单张 RGB FITS 的饱和度，可保护暗背景并限定色相。 | 待调整文件 `IMAGE_PATH` | 饱和度调整结果 `IMAGE_PATH` | [saturation.py](../../src/astrophoto_software/siril/nodes/saturation.py) |
| 绿色偏色抑制 | `AstroPhotoSiril_rmgreen` | 使用 SCNR 减弱单张 RGB 图像中的绿色偏色。 | 待处理文件 `IMAGE_PATH` | 处理结果文件 `IMAGE_PATH` | [green_reduction.py](../../src/astrophoto_software/siril/nodes/green_reduction.py) |
| 紫边抑制 | `AstroPhotoSiril_unpurple` | 降低单张 RGB 图像中的紫色像素，可能影响真实紫色天体。 | 待处理文件 `IMAGE_PATH` | 处理结果文件 `IMAGE_PATH` | [purple_reduction.py](../../src/astrophoto_software/siril/nodes/purple_reduction.py) |

### 04 跨阶段图像处理/01 几何与构图

| 节点名称 | 节点 ID | 用途 | 输入 | 输出 | 源码路径 |
| --- | --- | --- | --- | --- | --- |
| 裁剪图像 | `AstroPhotoSiril_crop` | 用同一矩形裁剪单张图像或一组 FITS 帧。 | 待裁剪文件 `IMAGE_PATH`、文件夹 `FOLDER_PATH`（二选一） | 裁剪结果文件 `IMAGE_PATH`、文件夹 `FOLDER_PATH`（按输入类型二选一） | [cropping.py](../../src/astrophoto_software/siril/nodes/cropping.py) |
| 翻转图像 | `AstroPhotoSiril_flip` | 上下或左右翻转单张图像。 | 待翻转文件 `IMAGE_PATH` | 翻转结果文件 `IMAGE_PATH` | [flip.py](../../src/astrophoto_software/siril/nodes/flip.py) |
| 旋转图像 | `AstroPhotoSiril_rotate` | 按指定角度旋转单张图像。 | 待旋转文件 `IMAGE_PATH` | 旋转结果文件 `IMAGE_PATH` | [rotate.py](../../src/astrophoto_software/siril/nodes/rotate.py) |
| 图像缩放 | `AstroPhotoSiril_resample` | 按倍率或目标尺寸缩放单张图像，或按倍率缩放一组 FITS 帧。 | 待缩放文件 `IMAGE_PATH`、文件夹 `FOLDER_PATH`（二选一） | 缩放结果文件 `IMAGE_PATH`、文件夹 `FOLDER_PATH`（按输入类型二选一） | [resampling.py](../../src/astrophoto_software/siril/nodes/resampling.py) |
| 像素合并 | `AstroPhotoSiril_binxy` | 将方形像素块按平均或求和合并。 | 待处理文件 `IMAGE_PATH` | 合并结果文件 `IMAGE_PATH` | [binning.py](../../src/astrophoto_software/siril/nodes/binning.py) |

### 04 跨阶段图像处理/02 降噪与条纹

| 节点名称 | 节点 ID | 用途 | 输入 | 输出 | 源码路径 |
| --- | --- | --- | --- | --- | --- |
| 非局部贝叶斯降噪 | `AstroPhotoSiril_denoise` | 对单张图像执行 NL-Bayes 降噪。 | 待降噪文件 `IMAGE_PATH` | 降噪结果文件 `IMAGE_PATH` | [denoise.py](../../src/astrophoto_software/siril/nodes/denoise.py) |
| 保边滤波 | `AstroPhotoSiril_epf` | 使用双边或引导滤波减少噪声。 | 待滤波文件 `IMAGE_PATH`，可选引导文件 `IMAGE_PATH` | 滤波结果文件 `IMAGE_PATH` | [edge_preserving.py](../../src/astrophoto_software/siril/nodes/edge_preserving.py) |
| 条纹修正 | `AstroPhotoSiril_fixbanding` | 修正单张或一组图像的行列条纹。 | 待修正文件 `IMAGE_PATH` 或文件夹 `FOLDER_PATH` | 修正结果文件 `IMAGE_PATH` 或文件夹 `FOLDER_PATH` | [banding.py](../../src/astrophoto_software/siril/nodes/banding.py) |
| 中值滤波 | `AstroPhotoSiril_fmedian` | 按可选核大小和强度平滑单张图像。 | 待滤波文件 `IMAGE_PATH` | 滤波结果文件 `IMAGE_PATH` | [median_filter.py](../../src/astrophoto_software/siril/nodes/median_filter.py) |

### 04 跨阶段图像处理/03 细节与反卷积

| 节点名称 | 节点 ID | 用途 | 输入 | 输出 | 源码路径 |
| --- | --- | --- | --- | --- | --- |
| 高斯模糊 | `AstroPhotoSiril_gauss` | 对单张图像进行高斯平滑。 | 待模糊文件 `IMAGE_PATH` | 模糊结果文件 `IMAGE_PATH` | [gaussian_blur.py](../../src/astrophoto_software/siril/nodes/gaussian_blur.py) |
| 非锐化掩模 | `AstroPhotoSiril_unsharp` | 对单张图像进行局部边缘增强。 | 待锐化文件 `IMAGE_PATH` | 锐化结果文件 `IMAGE_PATH` | [unsharp.py](../../src/astrophoto_software/siril/nodes/unsharp.py) |
| 小波分层提取 | `AstroPhotoSiril_extract` | 将单张浮点图像分解为多个小波尺度。 | 待分层文件 `IMAGE_PATH` | 小波分层文件夹 `FOLDER_PATH` | [wavelet_extract.py](../../src/astrophoto_software/siril/nodes/wavelet_extract.py) |
| 小波尺度调整 | `AstroPhotoSiril_wavelet` | 调整单张图像各小波尺度的权重并重建。 | 待调整文件 `IMAGE_PATH` | 调整结果文件 `IMAGE_PATH` | [wavelet_adjust.py](../../src/astrophoto_software/siril/nodes/wavelet_adjust.py) |
| 彗发径向梯度 | `AstroPhotoSiril_rgradient` | 围绕目标中心提取径向结构。 | 待分析文件 `IMAGE_PATH` | 梯度结果文件 `IMAGE_PATH` | [rgradient.py](../../src/astrophoto_software/siril/nodes/rgradient.py) |
| 点扩散函数生成 | `AstroPhotoSiril_makepsf` | 从图像星点或指定模型生成可复用的 PSF。 | 参考图像 `IMAGE_PATH` | PSF 文件 `IMAGE_PATH` | [psf_generation.py](../../src/astrophoto_software/siril/nodes/psf_generation.py) |
| Richardson–Lucy 反卷积 | `AstroPhotoSiril_rl` | 使用指定 PSF 复原单张或一组图像。 | 待处理文件或文件夹（二选一），PSF 文件（必需） | 反卷积结果文件或文件夹 | [richardson_lucy.py](../../src/astrophoto_software/siril/nodes/richardson_lucy.py) |
| Split Bregman 反卷积 | `AstroPhotoSiril_sb` | 对单张或一组图像执行 Split Bregman 反卷积。 | 待处理文件或文件夹（二选一），PSF 文件（批量必需） | 反卷积结果文件或文件夹 | [split_bregman.py](../../src/astrophoto_software/siril/nodes/split_bregman.py) |
| Wiener 反卷积 | `AstroPhotoSiril_wiener` | 对单张或一组图像执行 Wiener 反卷积。 | 待处理文件或文件夹（二选一），PSF 文件（批量必需） | 反卷积结果文件或文件夹 | [wiener.py](../../src/astrophoto_software/siril/nodes/wiener.py) |

### 04 跨阶段图像处理/04 星点处理

| 节点名称 | 节点 ID | 用途 | 输入 | 输出 | 源码路径 |
| --- | --- | --- | --- | --- | --- |
| 星点分离（StarNet） | `AstroPhotoSiril_starnet` | 将单张或一组图像分离为无星图及可选星点图。 | 待分离文件 `IMAGE_PATH` 或文件夹 `FOLDER_PATH` | 无星及星点文件或文件夹，按输入及选项产生 | [star_separation.py](../../src/astrophoto_software/siril/nodes/star_separation.py) |
| 合成星点蒙版 | `AstroPhotoSiril_synthstar` | 从单张含星图像生成理想化星点蒙版。 | 含星图像 `IMAGE_PATH` | 星点蒙版 `IMAGE_PATH` | [synthstar.py](../../src/astrophoto_software/siril/nodes/synthstar.py) |
| 饱和星点修复 | `AstroPhotoSiril_unclipstars` | 估计并修复单张图像中的饱和星点。 | 待修复图像 `IMAGE_PATH` | 修复结果 `IMAGE_PATH` | [unclip_stars.py](../../src/astrophoto_software/siril/nodes/unclip_stars.py) |

### 05 分析与高级运算/01 图像测量

| 节点名称 | 节点 ID | 用途 | 输入 | 输出 | 源码路径 |
| --- | --- | --- | --- | --- | --- |
| 背景统计 | `AstroPhotoSiril_background_statistics` | 测量单张图像各通道的背景与背景噪声近似值。 | 待测量图像 `IMAGE_PATH` | 背景及噪声六个 `FLOAT` 槽，单色图仅对应通道可用 | [background_statistics.py](../../src/astrophoto_software/siril/nodes/background_statistics.py) |
| 图像重心测量 | `AstroPhotoSiril_cdg` | 测量符合 Siril 阈值的图像区域中心。 | 待测量图像 `IMAGE_PATH` | 中心 X、Y `FLOAT` | [center_of_gravity.py](../../src/astrophoto_software/siril/nodes/center_of_gravity.py) |
| 图像熵测量 | `AstroPhotoSiril_entropy` | 测量单张图像的通道直方图熵总和。 | 待测量图像 `IMAGE_PATH` | 图像熵 `FLOAT` | [entropy.py](../../src/astrophoto_software/siril/nodes/entropy.py) |
| 星点 PSF 测量 | `AstroPhotoSiril_star_psf` | 测量单张图像中选定星点的拟合宽度等数值。 | 待测量图像 `IMAGE_PATH` | FWHM、单位、峰值及信噪比 | [star_psf_measurement.py](../../src/astrophoto_software/siril/nodes/star_psf_measurement.py) |
| 差分光变曲线 | `AstroPhotoSiril_light_curve` | 对一组已对齐、带观测时间的图像进行差分测光。 | 观测序列 `FOLDER_PATH` | 光变结果 `FOLDER_PATH` | [light_curve.py](../../src/astrophoto_software/siril/nodes/light_curve.py) |

### 05 分析与高级运算/02 像素与频域

| 节点名称 | 节点 ID | 用途 | 输入 | 输出 | 源码路径 |
| --- | --- | --- | --- | --- | --- |
| 图像算术 | `AstroPhotoSiril_arithmetic` | 对图像执行加减乘除、比例除法或 ADU 偏移。 | 图像 A `IMAGE_PATH`，图像 B `IMAGE_PATH`（按操作需要） | 运算结果 `IMAGE_PATH` | [arithmetic.py](../../src/astrophoto_software/siril/nodes/arithmetic.py) |
| 傅里叶变换 | `AstroPhotoSiril_fft` | 将图像变换为幅值与相位，或从匹配的一对频谱重建图像。 | 图像或幅值、相位文件（均为 `IMAGE_PATH`，按模式连接） | 幅值、相位或重建图像（`IMAGE_PATH`，按模式产生） | [fourier.py](../../src/astrophoto_software/siril/nodes/fourier.py) |
| 图像区域填充 | `AstroPhotoSiril_fill` | 将单张图像的整图或矩形区域填充为指定 ADU 值。 | 待填充图像 `IMAGE_PATH` | 填充结果 `IMAGE_PATH` | [region_fill.py](../../src/astrophoto_software/siril/nodes/region_fill.py) |
| 像素范围限制 | `AstroPhotoSiril_limit` | 裁切或缩放单张图像的浮点像素范围。 | 待限制图像 `IMAGE_PATH` | 限制结果 `IMAGE_PATH` | [pixel_limits.py](../../src/astrophoto_software/siril/nodes/pixel_limits.py) |
| 零值或负值替换 | `AstroPhotoSiril_nozero` | 按图像位深替换零值或非正值像素。 | 待处理图像 `IMAGE_PATH` | 替换结果 `IMAGE_PATH` | [replace_nonpositive.py](../../src/astrophoto_software/siril/nodes/replace_nonpositive.py) |
| 像素上下限 | `AstroPhotoSiril_thresh` | 按 ADU 阈值限制单张图像的像素。 | 待限制图像 `IMAGE_PATH` | 限制结果 `IMAGE_PATH` | [pixel_thresholds.py](../../src/astrophoto_software/siril/nodes/pixel_thresholds.py) |

### 05 分析与高级运算/03 通用图像运算

| 节点名称 | 节点 ID | 用途 | 输入 | 输出 | 源码路径 |
| --- | --- | --- | --- | --- | --- |
| 色彩通道拆分 | `AstroPhotoSiril_split` | 将单张 RGB 图像拆分为所选色彩模型的三个分量。 | 待拆分文件 `IMAGE_PATH` | 分量 1、2、3 文件（均为 `IMAGE_PATH`） | [color_split.py](../../src/astrophoto_software/siril/nodes/color_split.py) |
| 图像反相 | `AstroPhotoSiril_neg` | 对单张图像执行负片变换。 | 待反相文件 `IMAGE_PATH` | 反相结果文件 `IMAGE_PATH` | [invert.py](../../src/astrophoto_software/siril/nodes/invert.py) |
| 线性拉伸 | `AstroPhotoSiril_linstretch` | 调整单张或一组图像的黑点。 | 待拉伸文件 `IMAGE_PATH` 或文件夹 `FOLDER_PATH` | 拉伸结果文件 `IMAGE_PATH` 或文件夹 `FOLDER_PATH` | [linear_stretch.py](../../src/astrophoto_software/siril/nodes/linear_stretch.py) |

### 06 输出

| 节点名称 | 节点 ID | 用途 | 输入 | 输出 | 源码路径 |
| --- | --- | --- | --- | --- | --- |
| 导出图像 | `AstroPhotoSiril_export` | 将单张图像以选择的格式持久保存到宿主输出目录。 | 待导出图像 `IMAGE_PATH` | 导出路径 `STRING` | [image_export.py](../../src/astrophoto_software/siril/nodes/image_export.py) |

## 状态与未完成项

| 项 | 状态 | 承接 |
| --- | --- | --- |
| 全部节点迁移到公共声明、不保留长期双轨 | 已确认目标、未实施；当前 2 个 Siril 节点用公共声明，64 个仍用 `NodeDefinition` | [节点接口单轨迁移](../../.agents/features/completed/refactor/2026-12-06_节点接口单轨迁移/log.md) |
| 高斯模糊与图像反相节点保留 | 已确认保留（2026-12-07）；参数面与真实界面未验收，历史「暂缓」为历史评审 | [高斯模糊](../../.agents/features/completed/feature/2026-11-28_高斯模糊/log.md) · [图像反相](../../.agents/features/completed/feature/2026-11-28_图像反相/log.md) |
| 新增、移除或移动节点后的宿主验收 | 每次按变更执行，历史记录不代表当前版本 | 见[开发指南](../development.md#宿主验证) |

## 代码与测试入口

| 范围 | 入口 |
| --- | --- |
| 注册表 | `src/astrophoto/nodes/registry.py`、`src/astrophoto_software/siril/registry.py`、`src/astrophoto_software/siril/command_presentation.py` |
| 测试 | `tests/nodes/test_registration.py`、`tests/nodes/`、`src/astrophoto_software/siril/tests/nodes/`、`src/frontend/tests/components/ScientificNodes.test.ts` |
