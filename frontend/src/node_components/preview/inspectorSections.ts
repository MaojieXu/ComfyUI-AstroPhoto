import { previewFactorLabels, type DisplayFactor } from './settings';
import type { StretchMode } from './fitsPreview';

export type AnalysisContext = {
    sourceLabel?: string;
    width?: number;
    height?: number;
    channels?: number;
    bitpix?: number;
    stretchMode: StretchMode;
    factor: DisplayFactor;
};

type Translate = (key: string, values?: Record<string, unknown>) => string;

/** Every analysis row the renderer knows; the backend declaration must stay inside it. */
export const ANALYSIS_KINDS = ['source', 'size', 'channels', 'bitpix', 'stretch', 'factor'] as const;

/** Build the analysis rows a node declares for its detail window. */
export function analysisRows(kinds: string[], context: AnalysisContext, t: Translate) {
    // A kind this build does not know yet is skipped; one missing row must not blank the window.
    return kinds.filter(kind => (ANALYSIS_KINDS as readonly string[]).includes(kind)).map(kind => {
        switch (kind) {
            case 'source':
                return { label: t('nodePreview.source'), value: context.sourceLabel ?? '' };
            case 'size':
                return { label: t('nodePreview.size'), value: context.width && context.height ? `${context.width} × ${context.height}` : '' };
            case 'channels':
                return { label: t('nodePreview.channels'), value: context.channels === 3 ? t('nodePreview.channelsRgb') : context.channels === 1 ? t('nodePreview.channelsMono') : '' };
            case 'bitpix':
                return { label: t('nodePreview.bitpix'), value: bitpixLabel(context.bitpix, t) };
            case 'stretch':
                return { label: t('nodePreview.stretch'), value: t('nodePreview.stretchModes.' + context.stretchMode) };
            case 'factor':
                return { label: t('nodePreview.factor'), value: t(previewFactorLabels[context.factor]) };
            default:
                return { label: kind, value: '' };
        }
    });
}

function bitpixLabel(bitpix: number | undefined, t: Translate) {
    if (bitpix === undefined || !Number.isFinite(bitpix)) return '';
    const bits = Math.abs(bitpix);
    return bitpix < 0 ? `${bits}-bit ${t('nodePreview.float')}` : `${bits}-bit ${t('nodePreview.integer')}`;
}
