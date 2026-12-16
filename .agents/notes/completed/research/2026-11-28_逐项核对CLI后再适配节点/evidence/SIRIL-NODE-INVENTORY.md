# Siril 节点重构：当前注册清单

@chat1：依据当前工作树的 Siril 1.4.5 命令表与 node_enabled 生成。此表是当前注册现状及核查入口，不代表已验证每个命令的实际输出、范围或适合合并。

单张与 seq 命令配对仅表示名称候选；calibrate / calibrate_single 是额外候选。各对须核对目标版本的输入、参数、产物及使用条件，用户确认具体节点方案后才调整。

坏像素修复是额外注册的业务节点，调用 find_cosme / find_cosme_cfa 及其序列版本；其参数边界需核对这些命令本身，不把 find_hot 的结论直接套用。

当前注册命令节点：160；另有坏像素修复业务节点 1 个。

## AstroPhoto/Siril/01 Preparation and Stacking/01 Calibration and Bad Pixels

| 节点 | 命令 | 当前接口 | Siril 命令语法 | 批量配对候选 |
| --- | --- | --- | --- | --- |
| 批量校准图像 | `calibrate` | 专用校准接口 | `calibrate sequencename [-bias=filename] [-dark=filename] [-flat=filename] [-cc=dark [siglo sighi] \|\| -cc=bpm bpmfile] [-cfa] [-debayer] [-fix_xtrans] [-equalize_cfa] [-opt[=exp]] [-all] [-prefix=] [-fitseq]` | `calibrate_single` |
| 校准图像 | `calibrate_single` | 专用校准接口 | `calibrate_single imagename [-bias=filename] [-dark=filename] [-flat=filename] [-cc=dark [siglo sighi] \|\| -cc=bpm bpmfile] [-cfa] [-debayer] [-fix_xtrans] [-equalize_cfa] [-opt[=exp]] [-prefix=]` | `calibrate` |
| 修正 X-Trans 伪影 | `fix_xtrans` | 专用校准接口 | `fix_xtrans` | 待核对 |
| 均衡 CFA 平场通道 | `grey_flat` | 专用校准接口 | `grey_flat` | 待核对 |

## AstroPhoto/Siril/01 Preparation and Stacking/02 Registration and Stacking

| 节点 | 命令 | 当前接口 | Siril 命令语法 | 批量配对候选 |
| --- | --- | --- | --- | --- |
| 查看参考帧 | `getref` | 通用命令接口 | `getref sequencename` | 待核对 |
| 加入实时叠加帧 | `livestack` | 通用命令接口 | `livestack filename` | 待核对 |
| 配准序列 | `register` | 通用命令接口 | `register sequencename [-2pass] [-selected] [-prefix=] [-scale=]
register sequencename ... [-layer=] [-transf=] [-minpairs=] [-maxstars=] [-nostarlist] [-disto=]
register sequencename ... [-interp=] [-noclamp]
register sequencename ... [-drizzle [-pixfrac=] [-kernel=] [-flat=]]` | 待核对 |
| 应用序列配准 | `seqapplyreg` | 通用命令接口 | `seqapplyreg sequencename [-prefix=] [-scale=] [-layer=] [-framing=]
seqapplyreg sequencename ... [-interp=] [-noclamp]
seqapplyreg sequencename ... [-drizzle [-pixfrac=] [-kernel=] [-flat=]]
seqapplyreg sequencename ... [-filter-fwhm=value[%\|k]] [-filter-wfwhm=value[%\|k]] [-filter-round=value[%\|k]] [-filter-bkg=value[%\|k]] [-filter-nbstars=value[%\|k]] [-filter-quality=value[%\|k]] [-filter-incl[uded]]` | 待核对 |
| 指定参考帧 | `setref` | 通用命令接口 | `setref sequencename image_number` | 待核对 |
| 叠加序列 | `stack` | 通用命令接口 | `stack seqfilename
stack seqfilename { sum \| min \| max } [-output_norm] [-out=filename] [-maximize] [-upscale] [-32b]
stack seqfilename { med \| median } [-nonorm, -norm=] [-fastnorm] [-rgb_equal] [-output_norm] [-out=filename] [-32b]
stack seqfilename { rej \| mean } [rejection type] [sigma_low sigma_high]  [-rejmap[s]] [-nonorm, -norm=] [-fastnorm] [-overlap_norm] [-weight={noise\|wfwhm\|nbstars\|nbstack}] [-feather=] [-rgb_equal] [-output_norm] [-out=filename] [-maximize] [-upscale] [-32b]` | 待核对 |
| 叠加全部序列 | `stackall` | 通用命令接口 | `stackall
stackall { sum \| min \| max } [-maximize] [-upscale] [-32b]
stackall { med \| median } [-nonorm, norm=] [-32b]
stackall { rej \| mean } [rejection type] [sigma_low sigma_high] [-nonorm, norm=] [-overlap_norm] [-weight={noise\|wfwhm\|nbstars\|nbstack}] [-feather=] [-rgb_equal] [-out=filename] [-maximize] [-upscale] [-32b]` | 待核对 |
| 启动实时叠加 | `start_ls` | 通用命令接口 | `start_ls [-dark=filename] [-flat=filename] [-rotate] [-32bits]` | 待核对 |
| 结束实时叠加 | `stop_ls` | 通用命令接口 | `stop_ls` | 待核对 |

## AstroPhoto/Siril/02 Basic Processing/01 Geometry and Composition

| 节点 | 命令 | 当前接口 | Siril 命令语法 | 批量配对候选 |
| --- | --- | --- | --- | --- |
| 像素合并 | `binxy` | 通用命令接口 | `binxy coefficient [-sum]` | 待核对 |
| 选择图像区域 | `boxselect` | 通用命令接口 | `boxselect [-clear] [x y width height]` | 待核对 |
| 裁剪图像 | `crop` | 通用命令接口 | `crop [x y width height]` | `seqcrop` |
| 上下翻转 | `mirrorx` | 通用命令接口 | `mirrorx [-bottomup]` | 待核对 |
| 规范 FITS 行序 | `mirrorx_single` | 通用命令接口 | `mirrorx_single image` | 待核对 |
| 左右翻转 | `mirrory` | 通用命令接口 | `mirrory` | 待核对 |
| 重采样图像 | `resample` | 通用命令接口 | `resample { factor \| -width= \| -height= \| -maxdim= } [-interp=] [-noclamp]` | `seqresample` |
| 旋转图像 | `rotate` | 通用命令接口 | `rotate degree [-nocrop] [-interp=] [-noclamp]` | 待核对 |
| 旋转 180° | `rotatePi` | 通用命令接口 | `rotatePi` | 待核对 |
| 序列 · 裁剪图像 | `seqcrop` | 通用命令接口 | `seqcrop sequencename x y width height [-prefix=]` | `crop` |
| 序列 · 重采样图像 | `seqresample` | 通用命令接口 | `seqresample sequencename { -scale= \| -width= \| -height= } [-interp=] [-prefix=]` | `resample` |

## AstroPhoto/Siril/02 Basic Processing/02 Background and Gradients

| 节点 | 命令 | 当前接口 | Siril 命令语法 | 批量配对候选 |
| --- | --- | --- | --- | --- |
| 序列 · 背景提取 | `seqsubsky` | 通用命令接口 | `seqsubsky sequencename { -rbf \| degree } [-nodither] [-samples=20] [-tolerance=1.0] [-smooth=0.5] [-prefix=]` | `subsky` |
| 背景提取 | `subsky` | 通用命令接口 | `subsky { -rbf \| degree } [-dither] [-samples=20] [-tolerance=1.0] [-smooth=0.5] [-existing]` | `seqsubsky` |

## AstroPhoto/Siril/02 Basic Processing/03 Color and Channels

| 节点 | 命令 | 当前接口 | Siril 命令语法 | 批量配对候选 |
| --- | --- | --- | --- | --- |
| 应用颜色校正矩阵 | `ccm` | 通用命令接口 | `ccm m00 m01 m02 m10 m11 m12 m20 m21 m22 [gamma]` | `seqccm` |
| 提取 CFA 绿色信号 | `extract_Green` | 通用命令接口 | `extract_Green` | `seqextract_Green` |
| 提取 Hα | `extract_Ha` | 通用命令接口 | `extract_Ha [-upscale]` | `seqextract_Ha` |
| 提取 Hα 和 O III | `extract_HaOIII` | 通用命令接口 | `extract_HaOIII [-resample=]` | `seqextract_HaOIII` |
| 指定 ICC 色彩配置 | `icc_assign` | 通用命令接口 | `icc_assign profile` | 待核对 |
| 转换 ICC 色彩配置 | `icc_convert_to` | 通用命令接口 | `icc_convert_to profile [intent]` | 待核对 |
| 移除 ICC 色彩配置 | `icc_remove` | 通用命令接口 | `icc_remove` | 待核对 |
| 合并 CFA 平面 | `merge_cfa` | 通用命令接口 | `merge_cfa file_CFA0 file_CFA1 file_CFA2 file_CFA3 bayerpattern` | 待核对 |
| 测光色彩校准 | `pcc` | 通用命令接口 | `pcc [-limitmag=[+-]] [-catalog=] [-bgtol=lower,upper]` | 待核对 |
| 合成 RGB 图像 | `rgbcomp` | 通用命令接口 | `rgbcomp red green blue [-out=result_filename] [-nosum]
rgbcomp -lum=image { rgb_image \| red green blue } [-out=result_filename] [-nosum]` | 待核对 |
| 抑制绿色偏色（SCNR） | `rmgreen` | 通用命令接口 | `rmgreen [-nopreserve] [type] [amount]` | 待核对 |
| 调整饱和度 | `satu` | 通用命令接口 | `satu amount [background_factor [hue_range_index]]` | 待核对 |
| 序列 · 应用颜色校正矩阵 | `seqccm` | 通用命令接口 | `seqccm sequencename [-prefix=]` | `ccm` |
| 序列 · 提取 CFA 绿色信号 | `seqextract_Green` | 通用命令接口 | `seqextract_Green sequencename [-prefix=]` | `extract_Green` |
| 序列 · 提取 Hα | `seqextract_Ha` | 通用命令接口 | `seqextract_Ha sequencename [-prefix=] [-upscale]` | `extract_Ha` |
| 序列 · 提取 Hα 和 O III | `seqextract_HaOIII` | 通用命令接口 | `seqextract_HaOIII sequencename [-resample=]` | `extract_HaOIII` |
| 合并 CFA 平面序列 | `seqmerge_cfa` | 通用命令接口 | `seqmerge_cfa sequencename0 sequencename1 sequencename2 sequencename3 bayerpattern [-prefixout=]` | 待核对 |
| 序列 · 拆分 CFA 平面 | `seqsplit_cfa` | 通用命令接口 | `seqsplit_cfa sequencename [-prefix=]` | `split_cfa` |
| 分光测光色彩校准 | `spcc` | 通用命令接口 | `spcc [-limitmag=[+-]] [ { -monosensor= [ -rfilter= ] [-gfilter=] [-bfilter=] \| -oscsensor= [-oscfilter=] [-osclpf=] } ] [-whiteref=] [ -narrowband [-rwl=] [-gwl=] [-bwl=] [-rbw=] [-gbw=] [-bbw=] ] [-bgtol=lower,upper] [ -atmos [-obsheight=] { [-pressure=] \| [-slp=] } ]` | 待核对 |
| 列出 SPCC 参考项 | `spcc_list` | 通用命令接口 | `spcc_list { oscsensor \| monosensor \| redfilter \| greenfilter \| bluefilter \| oscfilter \| osclpf \| whiteref }` | 待核对 |
| 拆分颜色通道 | `split` | 通用命令接口 | `split file1 file2 file3 [-hsl \| -hsv \| -lab]` | 待核对 |
| 拆分 CFA 平面 | `split_cfa` | 通用命令接口 | `split_cfa` | `seqsplit_cfa` |

## AstroPhoto/Siril/02 Basic Processing/04 Stretch and Contrast

| 节点 | 命令 | 当前接口 | Siril 命令语法 | 批量配对候选 |
| --- | --- | --- | --- | --- |
| 反双曲正弦拉伸 | `asinh` | 通用命令接口 | `asinh [-human] stretch { [offset] [-clipmode=] }` | 待核对 |
| 自动双曲拉伸 | `autoghs` | 通用命令接口 | `autoghs [-linked] shadowsclip stretchamount [-b=] [-hp=] [-lp=] [-clipmode=]` | 待核对 |
| 自动拉伸 | `autostretch` | 专用图像参数与预览 | `autostretch [-linked] [shadowsclip [targetbg]]` | 待核对 |
| 局部对比度（CLAHE） | `clahe` | 通用命令接口 | `clahe cliplimit tileSize` | 待核对 |
| 广义双曲拉伸 | `ght` | 通用命令接口 | `ght -D= [-B=] [-LP=] [-SP=] [-HP=] [-clipmode=] [-human \| -even \| -independent \| -sat] [channels]` | `seqght` |
| 反向广义双曲拉伸 | `invght` | 通用命令接口 | `invght -D= [-B=] [-LP=] [-SP=] [-HP=] [-clipmode=] [-human \| -even \| -independent \| -sat] [channels]` | `seqinvght` |
| 反向改进反双曲正弦拉伸 | `invmodasinh` | 通用命令接口 | `invmodasinh -D= [-LP=] [-SP=] [-HP=] [-clipmode=] [-human \| -even \| -independent \| -sat] [channels]` | `seqinvmodasinh` |
| 反向中间调变换 | `invmtf` | 通用命令接口 | `invmtf low mid high [channels]` | 待核对 |
| 匹配参考亮度 | `linear_match` | 通用命令接口 | `linear_match reference low high` | 待核对 |
| 线性拉伸 | `linstretch` | 通用命令接口 | `linstretch -BP= [-sat] [-clipmode=] [channels] [-clipmode=]` | `seqlinstretch` |
| 对数拉伸 | `log` | 通用命令接口 | `log` | 待核对 |
| 改进反双曲正弦拉伸 | `modasinh` | 通用命令接口 | `modasinh -D= [-LP=] [-SP=] [-HP=] [-clipmode=] [-human \| -even \| -independent \| -sat] [channels]` | `seqmodasinh` |
| 中间调变换 | `mtf` | 通用命令接口 | `mtf low mid high [channels]` | `seqmtf` |
| 反相 | `neg` | 专用图像参数与预览 | `neg` | 待核对 |
| 序列 · 广义双曲拉伸 | `seqght` | 通用命令接口 | `seqght sequence -D= [-B=] [-LP=] [-SP=] [-HP=] [-clipmode=] [-human \| -even \| -independent \| -sat] [channels] [-prefix=]` | `ght` |
| 序列 · 反向广义双曲拉伸 | `seqinvght` | 通用命令接口 | `seqinvght sequence -D= [-B=] [-LP=] [-SP=] [-HP=] [-clipmode=] [-human \| -even \| -independent \| -sat] [channels] [-prefix=]` | `invght` |
| 序列 · 反向改进反双曲正弦拉伸 | `seqinvmodasinh` | 通用命令接口 | `seqinvmodasinh sequence -D= [-LP=] [-SP=] [-HP=] [-clipmode=] [-human \| -even \| -independent \| -sat] [channels] [-prefix=]` | `invmodasinh` |
| 序列 · 线性拉伸 | `seqlinstretch` | 通用命令接口 | `seqlinstretch sequence -BP= [channels] [-sat] [-prefix=]` | `linstretch` |
| 序列 · 改进反双曲正弦拉伸 | `seqmodasinh` | 通用命令接口 | `seqmodasinh sequence -D= [-LP=] [-SP=] [-HP=] [-clipmode=] [-human \| -even \| -independent \| -sat] [channels] [-prefix=]` | `modasinh` |
| 序列 · 中间调变换 | `seqmtf` | 通用命令接口 | `seqmtf sequencename low mid high [channels] [-prefix=]` | `mtf` |

## AstroPhoto/Siril/03 Image Enhancement/01 Noise and Artifacts

| 节点 | 命令 | 当前接口 | Siril 命令语法 | 批量配对候选 |
| --- | --- | --- | --- | --- |
| 降噪 | `denoise` | 通用命令接口 | `denoise [-nocosmetic] [-mod=m] [ -vst \| -da3d \| -sos=n [-rho=r] ] [-indep]` | 待核对 |
| 保边滤波 | `epf` | 通用命令接口 | `epf [-guided] [-d=] [-si=] [-ss=] [-mod=] [-guideimage=]` | 待核对 |
| 去除条带 | `fixbanding` | 通用命令接口 | `fixbanding amount sigma [-vert[ical]]` | `seqfixbanding` |
| 中值滤波 | `fmedian` | 通用命令接口 | `fmedian ksize modulation` | 待核对 |
| 序列 · 去除条带 | `seqfixbanding` | 通用命令接口 | `seqfixbanding sequencename amount sigma [-prefix=] [-vert[ical]]` | `fixbanding` |
| 抑制紫边 | `unpurple` | 通用命令接口 | `unpurple [-starmask] [-blue=value] [-thresh=value]` | 待核对 |

## AstroPhoto/Siril/03 Image Enhancement/02 Sharpening and Detail

| 节点 | 命令 | 当前接口 | Siril 命令语法 | 批量配对候选 |
| --- | --- | --- | --- | --- |
| 提取小波层 | `extract` | 通用命令接口 | `extract NbPlans` | 待核对 |
| 高斯模糊 | `gauss` | 专用图像参数与预览 | `gauss sigma` | 待核对 |
| 构建反卷积 PSF | `makepsf` | 通用命令接口 | `makepsf clear
makepsf load filename
makepsf save [filename]
makepsf blind [-l0] [-si] [-multiscale] [-lambda=] [-comp=] [-ks=] [-savepsf=]
makepsf stars [-sym] [-ks=] [-savepsf=]
makepsf manual { -gaussian \| -moffat \| -disc \| -airy } [-fwhm=] [-angle=] [-ratio=] [-beta=] [-dia=] [-fl=] [-wl=] [-pixelsize=] [-obstruct=] [-ks=] [-savepsf=]` | 待核对 |
| 径向梯度滤波 | `rgradient` | 通用命令接口 | `rgradient xc yc dR dalpha` | 待核对 |
| Richardson–Lucy 反卷积 | `rl` | 通用命令接口 | `rl [-loadpsf=] [-alpha=] [-iters=] [-stop=] [-gdstep=] [-tv] [-fh] [-mul]` | `seqrl` |
| Split Bregman 反卷积 | `sb` | 通用命令接口 | `sb [-loadpsf=] [-alpha=] [-iters=]` | `seqsb` |
| 序列 · Richardson–Lucy 反卷积 | `seqrl` | 通用命令接口 | `seqrl sequencename [-loadpsf=] [-alpha=] [-iters=] [-stop=] [-gdstep=] [-tv] [-fh] [-mul]` | `rl` |
| 序列 · Split Bregman 反卷积 | `seqsb` | 通用命令接口 | `seqsb sequencename [-loadpsf=] [-alpha=] [-iters=]` | `sb` |
| 序列 · 维纳反卷积 | `seqwiener` | 通用命令接口 | `seqwiener sequencename [-loadpsf=] [-alpha=]` | `wiener` |
| 反锐化遮罩 | `unsharp` | 通用命令接口 | `unsharp sigma multi` | 待核对 |
| 小波分解 | `wavelet` | 通用命令接口 | `wavelet nbr_layers type` | 待核对 |
| 维纳反卷积 | `wiener` | 通用命令接口 | `wiener [-loadpsf=] [-alpha=]` | `seqwiener` |
| 重组小波层 | `wrecons` | 通用命令接口 | `wrecons c1 c2 c3 ...` | 待核对 |

## AstroPhoto/Siril/03 Image Enhancement/03 Star Processing

| 节点 | 命令 | 当前接口 | Siril 命令语法 | 批量配对候选 |
| --- | --- | --- | --- | --- |
| 检测星点 | `findstar` | 通用命令接口 | `findstar [-out=] [-layer=] [-maxstars=]` | `seqfindstar` |
| 序列 · 检测星点 | `seqfindstar` | 通用命令接口 | `seqfindstar sequencename [-layer=] [-maxstars=]` | `findstar` |
| 序列 · 移除星点（StarNet） | `seqstarnet` | 通用命令接口 | `seqstarnet sequencename [-stretch] [-upscale] [-stride=value] [-nostarmask]` | `starnet` |
| 设置星点检测 | `setfindstar` | 通用命令接口 | `setfindstar [reset] [-radius=] [-sigma=] [-roundness=] [-focal=] [-pixelsize=] [-convergence=] [ [-gaussian] \| [-moffat] ] [-minbeta=] [-relax=on\|off] [-minA=] [-maxA=] [-maxR=]` | 待核对 |
| 移除星点（StarNet） | `starnet` | 通用命令接口 | `starnet [-stretch] [-upscale] [-stride=value] [-nostarmask]` | `seqstarnet` |
| 合成星点 | `synthstar` | 通用命令接口 | `synthstar` | 待核对 |
| 修复饱和星点 | `unclipstars` | 通用命令接口 | `unclipstars` | 待核对 |

## AstroPhoto/Siril/04 Analysis and Advanced Tools/01 Image Measurement

| 节点 | 命令 | 当前接口 | Siril 命令语法 | 批量配对候选 |
| --- | --- | --- | --- | --- |
| 测量背景 | `bg` | 通用命令接口 | `bg` | 待核对 |
| 测量背景噪声 | `bgnoise` | 通用命令接口 | `bgnoise` | 待核对 |
| 测量图像重心 | `cdg` | 通用命令接口 | `cdg` | 待核对 |
| 测量图像熵 | `entropy` | 通用命令接口 | `entropy` | 待核对 |
| 寻找比较星 | `findcompstars` | 通用命令接口 | `findcompstars star_name [-narrow\|-wide] [-catalog={nomad\|apass}] [-dvmag=3] [-dbv=0.5] [-emag=0.03] [-out=nina_file.csv]` | 待核对 |
| 导出直方图 | `histo` | 通用命令接口 | `histo channel (channel=0, 1, 2 with 0: red, 1: green, 2: blue)` | 待核对 |
| 生成光变曲线 | `light_curve` | 通用命令接口 | `light_curve sequencename channel [-autoring] { -at=x,y \| -wcs=ra,dec } { -refat=x,y \| -refwcs=ra,dec } ...
light_curve sequencename channel [-autoring] -ninastars=file` | 待核对 |
| 测量线剖面 | `profile` | 通用命令接口 | `profile -from=x,y -to=x,y [-tri] [-cfa] [-arcsec] { [-savedat] \| [-filename=] } [-layer=] [-width=] [-spacing=] ["-title=My Plot"]` | `seqprofile` |
| 测量恒星 PSF | `psf` | 通用命令接口 | `psf [channel]` | `seqpsf` |
| 序列 · 测量线剖面 | `seqprofile` | 通用命令接口 | `seqprofile sequence -from=x,y -to=x,y [-tri] [-cfa] [-arcsec] [-savedat] [-layer=] [-width=] [-spacing=] [ {-xaxis=wavelength \| -xaxis=wavenumber } ] [{-wavenumber1= \| -wavelength1=} -wn1at=x,y {-wavenumber2= \| -wavelength2=} -wn2at=x,y] ["-title=My Plot"]` | `profile` |
| 序列 · 测量恒星 PSF | `seqpsf` | 通用命令接口 | `seqpsf sequencename [channel] [{ -at=x,y \| -wcs=ra,dec }] [-followstar]` | `psf` |
| 导出序列统计 | `seqstat` | 通用命令接口 | `seqstat sequencename output_file [option] [-cfa]` | 待核对 |
| 序列 · 测量传感器倾斜 | `seqtilt` | 通用命令接口 | `seqtilt sequencename` | 待核对 |
| 设置测光参数 | `setphot` | 通用命令接口 | `setphot [-inner=20] [-outer=30] [-aperture=10] [-dyn_ratio=4.0] [-gain=2.3] [-min_val=0] [-max_val=60000]` | 待核对 |
| 读取图像统计 | `stat` | 通用命令接口 | `stat [-cfa] [main]` | 待核对 |

## AstroPhoto/Siril/04 Analysis and Advanced Tools/02 Coordinates and Catalogs

| 节点 | 命令 | 当前接口 | Siril 命令语法 | 批量配对候选 |
| --- | --- | --- | --- | --- |
| 传递 WCS 坐标 | `addwcs` | 通用命令接口 | `addwcs [filename [-flip]]` | 待核对 |
| 导出星表查询 | `catquery` | 通用命令接口 | `catquery [limit_magnitude] [-cat=] [-ra=] [-dec=] [-radius=] [-obscode=] [-out=filename]` | 待核对 |
| 查找星表天体 | `catsearch` | 通用命令接口 | `catsearch name` | 待核对 |
| 搜索天区 | `conesearch` | 通用命令接口 | `conesearch [limit_magnitude] [-cat=] [-phot] [-obscode=] [-tag={on\|off}] [-log={on\|off}] [-trix=] [-out=]` | 待核对 |
| 图像天文定位 | `platesolve` | 通用命令接口 | `platesolve [-force] [image_center_coords] [-focal=] [-pixelsize=]
platesolve ... [-noflip] [-downscale] [-order=] [-radius=] [-disto=]
platesolve ... [-limitmag=[+-]] [-catalog=] [-nocrop]
platesolve ... [-localasnet [-blindpos] [-blindres]]` | `seqplatesolve` |
| 序列 · 图像天文定位 | `seqplatesolve` | 通用命令接口 | `seqplatesolve sequencename [image_center_coords] [-focal=] [-pixelsize=]
seqplatesolve sequencename ... [-downscale] [-order=] [-radius=] [-force] [-noreg] [-disto=]
seqplatesolve sequencename ... [-limitmag=[+-]] [-catalog=] [-nocrop] [-nocache]
seqplatesolve sequencename ... [-localasnet [-blindpos] [-blindres]]` | `platesolve` |
| 查看天区三角网格 | `trixel` | 通用命令接口 | `trixel [-p]` | 待核对 |

## AstroPhoto/Siril/04 Analysis and Advanced Tools/03 Pixel and Frequency

| 节点 | 命令 | 当前接口 | Siril 命令语法 | 批量配对候选 |
| --- | --- | --- | --- | --- |
| 除以参考图像 | `fdiv` | 通用命令接口 | `fdiv filename scalar` | 待核对 |
| 用浮点值填充 | `ffill` | 通用命令接口 | `ffill value [x y width height]` | 待核对 |
| 正向傅里叶变换 | `fftd` | 通用命令接口 | `fftd modulus phase` | 待核对 |
| 逆傅里叶变换 | `ffti` | 通用命令接口 | `ffti modulus phase` | 待核对 |
| 用 ADU 值填充 | `fill` | 通用命令接口 | `fill value [x y width height]` | 待核对 |
| 乘以常数 | `fmul` | 通用命令接口 | `fmul scalar` | 待核对 |
| 图像相加 | `iadd` | 通用命令接口 | `iadd filename` | 待核对 |
| 图像相除 | `idiv` | 通用命令接口 | `idiv filename` | 待核对 |
| 图像相乘 | `imul` | 通用命令接口 | `imul filename` | 待核对 |
| 图像相减 | `isub` | 通用命令接口 | `isub filename` | 待核对 |
| 限制像素范围 | `limit` | 通用命令接口 | `limit { -clip \| -posrescale \| -rescale }` | 待核对 |
| 替换零值像素 | `nozero` | 通用命令接口 | `nozero level` | 待核对 |
| 添加像素偏移 | `offset` | 通用命令接口 | `offset value` | 待核对 |
| 像素数学表达式 | `pm` | 通用命令接口 | `pm "expression" [-rescale [low] [high]] [-nosum]` | 待核对 |
| 限制下阈值 | `threshlo` | 通用命令接口 | `threshlo level` | 待核对 |
| 限制上阈值 | `threshhi` | 通用命令接口 | `threshi level` | 待核对 |
| 限制像素上下阈值 | `thresh` | 通用命令接口 | `thresh lo hi` | 待核对 |

## AstroPhoto/Siril/04 Analysis and Advanced Tools/04 Runtime and Session

| 节点 | 命令 | 当前接口 | Siril 命令语法 | 批量配对候选 |
| --- | --- | --- | --- | --- |
| 查看 CLI 能力 | `capabilities` | 通用命令接口 | `capabilities` | 待核对 |
| 切换工作目录 | `cd` | 通用命令接口 | `cd directory` | 待核对 |
| 结束会话 | `exit` | 通用命令接口 | `exit` | 待核对 |
| 读取设置 | `get` | 通用命令接口 | `get { -a \| -A \| variable }` | 待核对 |
| 查看命令帮助 | `help` | 通用命令接口 | `help [command]` | 待核对 |
| 禁用会话联网 | `offline` | 通用命令接口 | `offline` | 待核对 |
| 启用会话联网 | `online` | 通用命令接口 | `online` | 待核对 |
| 展开 Siril 字符串表达式 | `parse` | 通用命令接口 | `parse str [-r]` | 待核对 |
| 查看工作目录 | `pwd` | 通用命令接口 | `pwd` | 待核对 |
| 运行 Python 脚本 | `pyscript` | 通用命令接口 | `pyscript [-async] scriptname.py [script_argv]` | 待核对 |
| 检查版本要求 | `requires` | 通用命令接口 | `requires min_version [obsolete_version]` | 待核对 |
| 设置会话首选项 | `set` | 通用命令接口 | `set { -import=inifilepath \| variable=value }` | 待核对 |
| 使用 16 位处理 | `set16bits` | 通用命令接口 | `set16bits` | 待核对 |
| 使用 32 位处理 | `set32bits` | 通用命令接口 | `set32bits` | 待核对 |
| 设置处理线程数 | `setcpu` | 通用命令接口 | `setcpu number` | 待核对 |
| 设置内存比例 | `setmem` | 通用命令接口 | `setmem ratio` | 待核对 |

## AstroPhoto/Siril/05 Save and Export/01 Save and Format

| 节点 | 命令 | 当前接口 | Siril 命令语法 | 批量配对候选 |
| --- | --- | --- | --- | --- |
| 保存 FITS | `save` | 通用命令接口 | `save filename [-chksum]` | 待核对 |
| 导出 BMP | `savebmp` | 通用命令接口 | `savebmp filename` | 待核对 |
| 导出 JPEG | `savejpg` | 通用命令接口 | `savejpg filename [quality]` | 待核对 |
| 导出 JPEG XL | `savejxl` | 通用命令接口 | `savejxl filename [-effort=] [-quality=] [-8bit]` | 待核对 |
| 导出 PNG | `savepng` | 通用命令接口 | `savepng filename` | 待核对 |
| 导出 PNM | `savepnm` | 通用命令接口 | `savepnm filename` | 待核对 |
| 导出 16 位 TIFF | `savetif` | 通用命令接口 | `savetif filename [-astro] [-deflate]` | 待核对 |
| 导出 32 位 TIFF | `savetif32` | 通用命令接口 | `savetif32 filename [-astro] [-deflate]` | 待核对 |
| 导出 8 位 TIFF | `savetif8` | 通用命令接口 | `savetif8 filename [-astro] [-deflate]` | 待核对 |
| 设置 FITS 压缩 | `setcompress` | 通用命令接口 | `setcompress 0/1 [-type=] [q]` | 待核对 |
| 设置 FITS 扩展名 | `setext` | 通用命令接口 | `setext extension` | 待核对 |
