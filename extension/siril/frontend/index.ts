import type { FrontendBundle } from '../../../frontend/src/bundles/types';
import { inspectSirilInput, registerSirilNodes, requestSirilPreview } from './SirilNodes';
import { SirilSettings, SirilSummary } from './SirilSettings';
import { getSiril } from './api';
import en from './locales/en/siril.json';
import zh from './locales/zh/siril.json';
import './siril.css';

export const sirilBundle: FrontendBundle = {
  id: 'siril',
  name: 'Siril',
  summary: SirilSummary,
  settings: SirilSettings,
  messages: { en: { siril: en, errors: en.errors }, zh: { siril: zh, errors: zh.errors } },
  registerNodes: registerSirilNodes,
  nodeAvailability: {
    owns: nodeType => nodeType.startsWith('AstroPhotoSiril'),
    available: async signal => {
      const status = await getSiril(signal);
      return status.enabled && status.state === 'ready';
    },
  },
  supportsNodePreview: nodeType => nodeType === 'AstroPhotoSirilAutoStretch',
  inspectNode: node => node.comfyClass === 'AstroPhotoSirilAutoStretch' ? inspectSirilInput(node) : undefined,
  onNodeParametersApplied: requestSirilPreview,
};
