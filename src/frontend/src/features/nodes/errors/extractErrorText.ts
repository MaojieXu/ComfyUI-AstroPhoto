import type { Translate } from '../../../i18n/errorText';
import type { ExtractFailure } from './state';

export function extractErrorText(t: Translate, failure: ExtractFailure | undefined) {
  const missingReason = t('extractErrors.missingEvidence');
  if (!failure) return { summary: t('extractErrors.summary', { reason: missingReason }), stage: '' };
  const stage = t(`extractErrors.stages.${failure.stage}`, {}, '');
  const reason = failure.reason === 'selected_files_missing' && failure.missingCount !== undefined
    ? t('extractErrors.missingFiles', { count: failure.missingCount })
    : t(`extractErrors.reasons.${failure.reason}`, {}, missingReason);
  return {
    summary: t('extractErrors.summary', { reason }),
    stage: stage.startsWith('extractErrors.stages.') ? '' : stage,
  };
}
