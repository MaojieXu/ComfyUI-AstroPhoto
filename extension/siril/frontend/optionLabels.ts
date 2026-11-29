import en from './locales/en/siril.json';
import zh from './locales/zh/siril.json';

const labels: Record<'en' | 'zh', Record<string, string>> = { en: en.optionLabels, zh: zh.optionLabels };

export function sirilOptionLabel(nodeId: string, field: string, value: string, locale: 'en' | 'zh') {
    if (nodeId === 'AstroPhotoSiril_split' && field === 'model') {
        return value === 'lab' ? 'CieLAB' : value.toUpperCase();
    }
    if (nodeId === 'AstroPhotoSiril_asinh' && field === 'clip') {
        const names = locale === 'zh'
            ? { rgbblend: 'RGB 混合', clip: '裁剪', globalrescale: '整体缩放' }
            : { rgbblend: 'RGB blend', clip: 'Clip', globalrescale: 'Global rescale' };
        return names[value as keyof typeof names] ?? value;
    }
    if (['AstroPhotoSiril_ght', 'AstroPhotoSiril_modasinh', 'AstroPhotoSiril_mtf', 'AstroPhotoSiril_linstretch', 'AstroPhotoSiril_fft'].includes(nodeId)) {
        const zh: Record<string, string> = { forward: '正向', inverse: '逆向', independent: '独立通道', human: '人眼加权', even: '等权', saturation: '饱和度', all: '全部', rgbblend: 'RGB 混合', clip: '裁剪', rescale: '逐像素缩放', globalrescale: '整体缩放' };
        const en: Record<string, string> = { forward: 'Forward', inverse: 'Inverse', independent: 'Independent', human: 'Human weighted', even: 'Even weighted', saturation: 'Saturation', all: 'All', rgbblend: 'RGB blend', clip: 'Clip', rescale: 'Per-pixel rescale', globalrescale: 'Global rescale' };
        return (locale === 'zh' ? zh : en)[value] ?? value;
    }
    if (nodeId === 'AstroPhotoSiril_denoise' && field === 'mode') {
        return (locale === 'zh' ? { standard: '普通', vst: 'VST', da3d: 'DA3D', sos: 'SOS' } : { standard: 'Standard', vst: 'VST', da3d: 'DA3D', sos: 'SOS' })[value as 'standard' | 'vst' | 'da3d' | 'sos'] ?? value;
    }
    if (nodeId === 'AstroPhotoSiril_epf' && field === 'mode') {
        return (locale === 'zh' ? { bilateral: '双边', guided: '引导' } : { bilateral: 'Bilateral', guided: 'Guided' })[value as 'bilateral' | 'guided'] ?? value;
    }
    if (nodeId === 'AstroPhotoSiril_fixbanding' && field === 'direction') {
        return (locale === 'zh' ? { horizontal: '水平', vertical: '垂直' } : { horizontal: 'Horizontal', vertical: 'Vertical' })[value as 'horizontal' | 'vertical'] ?? value;
    }
    if (nodeId === 'AstroPhotoSiril_wavelet' && field === 'method') {
        return value === 'bspline' ? (locale === 'zh' ? 'B 样条' : 'B-spline') : (locale === 'zh' ? '线性' : 'Linear');
    }
    if (nodeId === 'AstroPhotoSiril_spcc') {
        const zh: Record<string, string> = { mono: '单色', osc: '彩色', remote: '远程', local: '本地', auto: '自动', offset: '相对调整', absolute: '指定值' };
        const en: Record<string, string> = { mono: 'Mono', osc: 'Color', remote: 'Remote', local: 'Local', auto: 'Auto', offset: 'Offset', absolute: 'Absolute' };
        return (locale === 'zh' ? zh : en)[value] ?? value;
    }
    if (nodeId === 'AstroPhotoSiril_rl') {
        const zh: Record<string, string> = { gradient: '梯度', multiplicative: '乘法', none: '无', tv: '全变分', fh: 'Hessian 范数' };
        const en: Record<string, string> = { gradient: 'Gradient', multiplicative: 'Multiplicative', none: 'None', tv: 'Total variation', fh: 'Hessian norm' };
        return (locale === 'zh' ? zh : en)[value] ?? value;
    }
    if (nodeId === 'AstroPhotoSiril_makepsf' && field === 'mode') {
        const zh: Record<string, string> = { stars: '星点估计', gaussian: '高斯', moffat: 'Moffat', disc: '圆盘', airy: '艾里斑', blind_l0: '盲估计 L0' };
        const en: Record<string, string> = { stars: 'Stars', gaussian: 'Gaussian', moffat: 'Moffat', disc: 'Disc', airy: 'Airy', blind_l0: 'Blind L0' };
        return (locale === 'zh' ? zh : en)[value] ?? value;
    }
    if (nodeId === 'AstroPhotoSiril_addwcs' && field === 'mode') {
        return (locale === 'zh' ? { copy: '复制', clear: '清除' } : { copy: 'Copy', clear: 'Clear' })[value as 'copy' | 'clear'] ?? value;
    }
    if (nodeId === 'AstroPhotoSiril_platesolve') {
        const zh: Record<string, string> = { siril: 'Siril', local_asnet: '本地 Astrometry.net', auto: '自动', localgaia: '本地 Gaia' };
        const en: Record<string, string> = { siril: 'Siril', local_asnet: 'Local Astrometry.net', auto: 'Auto', localgaia: 'Local Gaia' };
        return (locale === 'zh' ? zh : en)[value] ?? value;
    }
    if (nodeId === 'AstroPhotoSiril_arithmetic' && field === 'operation') {
        const zh: Record<string, string> = { add_image: '图像加法', sub_image: '图像减法', mul_image: '图像乘法', div_image: '图像除法', scaled_divide: '比例除法', multiply: '标量乘法', offset: 'ADU 偏移' };
        const en: Record<string, string> = { add_image: 'Add images', sub_image: 'Subtract images', mul_image: 'Multiply images', div_image: 'Divide images', scaled_divide: 'Scaled division', multiply: 'Multiply by factor', offset: 'ADU offset' };
        return (locale === 'zh' ? zh : en)[value] ?? value;
    }
    if (nodeId === 'AstroPhotoSiril_light_curve') {
        const zh: Record<string, string> = { red: '红色／单通道', green: '绿色', blue: '蓝色', manual: '手动', automatic: '自动', dynamic: '动态', fixed: '固定', online: '在线查找', apass: 'APASS', nomad: 'NOMAD', wide: '宽视场', narrow: '窄视场' };
        const en: Record<string, string> = { red: 'Red / mono', green: 'Green', blue: 'Blue', manual: 'Manual', automatic: 'Automatic', dynamic: 'Dynamic', fixed: 'Fixed', online: 'Online lookup', apass: 'APASS', nomad: 'NOMAD', wide: 'Wide field', narrow: 'Narrow field' };
        return (locale === 'zh' ? zh : en)[value] ?? value;
    }
    if (['AstroPhotoSiril_fill', 'AstroPhotoSiril_limit', 'AstroPhotoSiril_thresh', 'AstroPhotoSiril_export'].includes(nodeId)) {
        const zh: Record<string, string> = { whole: '整图', region: '区域', clip: '裁切', positive: '正值缩放', rescale: '整体缩放', lower: '限制低值', upper: '限制高值', both: '双侧限制', fits: 'FITS', png: 'PNG', jpeg: 'JPEG', tiff: 'TIFF', bmp: 'BMP', pnm: 'PNM', jxl: 'JPEG XL' };
        const en: Record<string, string> = { whole: 'Whole image', region: 'Region', clip: 'Clip', positive: 'Positive rescale', rescale: 'Rescale', lower: 'Lower limit', upper: 'Upper limit', both: 'Both limits', fits: 'FITS', png: 'PNG', jpeg: 'JPEG', tiff: 'TIFF', bmp: 'BMP', pnm: 'PNM', jxl: 'JPEG XL' };
        return (locale === 'zh' ? zh : en)[value] ?? value;
    }
    let key = value;
    if (nodeId === 'AstroPhotoSiril_pcc') key = `pcc_${field}_${value}`;
    if (nodeId === 'AstroPhotoSiril_extract_HaOIII' && field === 'resample') {
        const values: Record<string, string> = { none: 'noResample', ha: 'upscaleHa', oiii: 'downscaleOiii' };
        key = values[value] ?? value;
    }
    if (field === 'rejection' && value === 'linear') key = 'linearRejection';
    if (field === 'rejection' && value === 'median') key = 'medianRejection';
    if (nodeId === 'AstroPhotoSiril_rotate' && field === 'interpolation' && value === 'default') key = 'sirilDefault';
    return labels[locale][key] ?? value;
}
