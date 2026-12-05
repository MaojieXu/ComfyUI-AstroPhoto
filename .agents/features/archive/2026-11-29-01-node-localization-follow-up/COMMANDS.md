# R14 — Siril CLI 命令处理清单

按本机 Siril 1.4.5 CLI 帮助顺序记录；本表是归并与产品判断，不表示真实宿主或所有外部引擎已验收。验证证据和限制见 [TEST](TEST.md)，具体决策见 [DEV](DEV.md)。

| 命令 | 处理结果 |
| --- | --- |
| `seqccm` | 颜色矩阵转换 |
| `seqextract_Green` | 绿色信号提取 |
| `seqextract_Ha` | Hα 信号提取 |
| `seqextract_HaOIII` | Hα/OIII 信号提取 |
| `seqmerge_cfa` | Bayer CFA 重建 |
| `seqsplit_cfa` | Bayer CFA 分解 |
| `spcc` | 光谱测光色彩校准 |
| `spcc_list` | 光谱数据库查询作为 SPCC 内部能力 |
| `split` | 色彩通道拆分 |
| `split_cfa` | Bayer CFA 分解 |
| `asinh` | 反双曲正弦拉伸 |
| `autoghs` | 自动广义双曲拉伸 |
| `autostretch` | 已有自动拉伸 |
| `clahe` | 局部对比度增强 |
| `ght` | 广义双曲拉伸（单图/原生序列，正/逆） |
| `invght` | 广义双曲拉伸（单图/原生序列，正/逆） |
| `invmodasinh` | 修改型反双曲正弦拉伸（单图/原生序列，正/逆） |
| `invmtf` | 中间调传递（单图正逆，序列正向） |
| `linear_match` | 线性匹配 |
| `linstretch` | 线性拉伸（单图/原生序列） |
| `log` | 暂不公开：位深尺度不一致、常量图非有限 |
| `modasinh` | 修改型反双曲正弦拉伸（单图/原生序列，正/逆） |
| `mtf` | 中间调传递（单图正逆，序列正向） |
| `neg` | 图像反相 |
| `seqght` | 广义双曲拉伸（单图/原生序列，正/逆） |
| `seqinvght` | 广义双曲拉伸（单图/原生序列，正/逆） |
| `seqinvmodasinh` | 修改型反双曲正弦拉伸（单图/原生序列，正/逆） |
| `seqlinstretch` | 线性拉伸（单图/原生序列） |
| `seqmodasinh` | 修改型反双曲正弦拉伸（单图/原生序列，正/逆） |
| `seqmtf` | 中间调传递（单图正逆，序列正向） |
| `denoise` | 非局部贝叶斯降噪 |
| `epf` | 保边滤波 |
| `fixbanding` | 条纹修正（单图/原生序列） |
| `fmedian` | 中值滤波 |
| `seqfixbanding` | 条纹修正（单图/原生序列） |
| `unpurple` | 紫边抑制；不暴露崩溃的星点蒙版 |
| `extract` | 小波分层提取 |
| `gauss` | 高斯模糊 |
| `makepsf` | 点扩散函数生成 |
| `rgradient` | 彗发径向梯度 |
| `rl` | Richardson–Lucy 反卷积（单图/原生序列） |
| `sb` | Split Bregman 反卷积（单图/原生序列） |
| `seqrl` | Richardson–Lucy 反卷积（单图/原生序列） |
| `seqsb` | Split Bregman 反卷积（单图/原生序列） |
| `seqwiener` | Wiener 反卷积（单图/原生序列） |
| `unsharp` | 非锐化掩模 |
| `wavelet` | 同一会话组合为小波尺度调整 |
| `wiener` | Wiener 反卷积（单图/原生序列） |
| `wrecons` | 同一会话组合为小波尺度调整 |
| `findstar` | 已评估、暂不公开；配准/PSF 使用 Siril 自身星点检测，不代表调用该 CLI |
| `seqfindstar` | 已评估、暂不公开；独立星表缺消费者，不代表配准调用该 CLI |
| `seqstarnet` | 星点分离（单图/原生序列，需外部引擎） |
| `setfindstar` | 会话星点检测配置，未作为独立节点，当前未接入该 CLI |
| `starnet` | 星点分离（单图/原生序列，需外部引擎） |
| `synthstar` | 合成星点蒙版 |
| `unclipstars` | 饱和星点修复 |
| `bg` | 背景统计：六个数值输出 |
| `bgnoise` | 背景统计：六个数值输出 |
| `cdg` | 图像重心测量 |
| `entropy` | 图像熵测量 |
| `findcompstars` | 差分光变曲线的在线比较星来源 |
| `histo` | 暂不公开：无直方图数据消费与展示契约 |
| `light_curve` | 差分光变曲线 |
| `profile` | 暂不公开：剖面数据消费和线选契约未定 |
| `psf` | 星点 PSF 测量（单图） |
| `seqprofile` | 暂不公开：剖面数据消费和线选契约未定 |
| `seqpsf` | 暂不公开：1.4.5 release 无可消费逐帧结果 |
| `seqstat` | 暂不公开：统计数据类型、单位与表格契约未定 |
| `seqtilt` | 暂不公开：缺结构化消费者且无星时结果不可靠 |
| `setphot` | 差分光变曲线的内部测光设置 |
| `stat` | 暂不公开：统计数据类型、单位与表格契约未定 |
| `addwcs` | WCS 解复制或清除 |
| `catquery` | 暂不公开：未来星表查询及展示业务 |
| `catsearch` | 暂不公开：仅会话内标注、无消费者 |
| `conesearch` | 暂不公开：未来星表查询及展示业务 |
| `platesolve` | 星空解析（单图/原生序列）；外部环境缺失及 Windows 本地 Astrometry.net 安全限制见 TEST |
| `seqplatesolve` | 星空解析（单图/原生序列）；外部环境缺失及 Windows 本地 Astrometry.net 安全限制见 TEST |
| `trixel` | 不公开：开发诊断且 -p 在目标版本崩溃 |
| `fdiv` | 图像算术：比例除法 |
| `ffill` | 暂不公开：几何对称不保证离散共轭 |
| `fftd` | 傅里叶正逆变换 |
| `ffti` | 傅里叶正逆变换 |
| `fill` | 图像区域填充 |
| `fmul` | 图像算术：标量乘法 |
| `iadd` | 图像算术：双图加减乘除 |
| `idiv` | 图像算术：双图加减乘除 |
| `imul` | 图像算术：双图加减乘除 |
| `isub` | 图像算术：双图加减乘除 |
| `limit` | 像素范围限制 |
| `nozero` | 零值或非正值替换 |
| `offset` | 图像算术：整数 ADU 偏移 |
| `pm` | 暂不公开：自由表达式安全与多源预览契约未定 |
| `threshlo` | 像素上下限（下限/上限/双侧） |
| `threshhi` | 像素上下限（下限/上限/双侧） |
| `thresh` | 像素上下限（下限/上限/双侧） |
| `capabilities` | 内部环境/会话/诊断，不独立公开 |
| `cd` | 内部环境/会话/诊断，不独立公开 |
| `exit` | 内部环境/会话/诊断，不独立公开 |
| `get` | 内部环境/会话/诊断，不独立公开 |
| `help` | 内部环境/会话/诊断，不独立公开 |
| `offline` | 内部环境/会话/诊断，不独立公开 |
| `online` | 内部环境/会话/诊断，不独立公开 |
| `parse` | 内部环境/会话/诊断，不独立公开 |
| `pwd` | 内部环境/会话/诊断，不独立公开 |
| `pyscript` | 不公开：任意脚本不符合受控执行边界 |
| `requires` | 内部环境/会话/诊断，不独立公开 |
| `set` | 内部环境/会话/诊断，不独立公开 |
| `set16bits` | 内部环境/会话/诊断，不独立公开 |
| `set32bits` | 内部环境/会话/诊断，不独立公开 |
| `setcpu` | 内部环境/会话/诊断，不独立公开 |
| `setmem` | 内部环境/会话/诊断，不独立公开 |
| `save` | 图像持久导出：多格式 |
| `savebmp` | 图像持久导出：多格式 |
| `savejpg` | 图像持久导出：多格式 |
| `savejxl` | 图像持久导出：多格式 |
| `savepng` | 图像持久导出：多格式 |
| `savepnm` | 图像持久导出：多格式 |
| `savetif` | 图像持久导出：多格式 |
| `savetif32` | 图像持久导出：多格式 |
| `savetif8` | 图像持久导出：多格式 |
| `setcompress` | 暂不暴露：压缩算法与科学精度待核实 |
| `setext` | 内部会话扩展名设置 |
| `find_cosme` | 坏像素修复（普通/CFA，单图/原生序列） |
| `find_cosme_cfa` | 坏像素修复（普通/CFA，单图/原生序列） |
| `seqfind_cosme` | 坏像素修复（普通/CFA，单图/原生序列） |
| `seqfind_cosme_cfa` | 坏像素修复（普通/CFA，单图/原生序列） |
