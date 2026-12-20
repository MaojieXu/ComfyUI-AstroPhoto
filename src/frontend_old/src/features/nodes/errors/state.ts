export const EXTRACT_FILES_NODE = 'AstroPhotoExtractFiles';

export type NodeFailure = {
  stage: string;
  reason: string;
};

export type ExtractFailure = NodeFailure & {
  missingCount?: number;
};

export type NodeErrorRecord = {
  code: string;
  nodeType: string;
  nodeTitle: string;
  promptId?: string;
  /** Host execution node id, normalised from the failure event. */
  executionNodeId?: string;
  timestamp?: number | string;
  exceptionType?: string;
  extractFailure?: ExtractFailure;
  failure?: NodeFailure;
};

/** Parse only the stable prefix or an exact uppercase code; never inspect free text. */
export function parseErrorCode(message: unknown): string | undefined {
  if (typeof message !== 'string') return undefined;
  const text = message.trim();
  const prefixed = /^AstroPhoto\/([A-Z][A-Z0-9_]*)\s*:/.exec(text);
  if (prefixed) return prefixed[1];
  return /^[A-Z][A-Z0-9_]*$/.test(text) ? text : undefined;
}

/** Parse the extract marker only. Host exception text never becomes UI copy. */
export function parseExtractFailure(message: string | undefined): ExtractFailure | undefined {
  const match = /^AstroPhoto\/[A-Z][A-Z0-9_]{0,63}: \[extract:([a-z][a-z0-9_]{0,63})\/([a-z][a-z0-9_]{0,63})(?:\/([1-9][0-9]{0,9}))?\]/.exec(message ?? '');
  if (!match) return undefined;
  const [, stage, reason, count] = match;
  return { stage, reason, missingCount: reason === 'selected_files_missing' && count ? Number(count) : undefined };
}

/** Parse structured Core evidence carried in a host exception. */
export function parseNodeFailure(message: string | undefined): NodeFailure | undefined {
  const match = /^AstroPhoto\/[A-Z][A-Z0-9_]{0,63}: \[failure:([a-z][a-z0-9_]{0,63})\/([a-z][a-z0-9_]{0,63})\]/.exec(message ?? '');
  return match ? { stage: match[1], reason: match[2] } : undefined;
}

/** Keep only the final class name from the host's exception type. */
export function exceptionClassName(value: unknown): string | undefined {
  if (typeof value !== 'string' || !value.trim()) return undefined;
  const match = /([A-Za-z_$][\w$]*)(?:\s*['"]?\s*>)?$/.exec(value.trim());
  return match?.[1];
}

export function timestampDate(value: unknown): Date | undefined {
  const numeric = typeof value === 'number' ? value
    : typeof value === 'string' && /^\d+(?:\.\d+)?$/.test(value) ? Number(value) : Number.NaN;
  const milliseconds = Number.isFinite(numeric)
    ? (numeric > 1e9 && numeric < 1e12 ? numeric * 1000 : numeric)
    : typeof value === 'string' ? Date.parse(value) : Number.NaN;
  if (!Number.isFinite(milliseconds)) return undefined;
  const date = new Date(milliseconds);
  return Number.isNaN(date.getTime()) ? undefined : date;
}

/** Error diagnostics include a small window around the event, or the last 30 minutes. */
export function diagnosticsWindow(timestamp: unknown, now = Date.now()) {
  const date = timestampDate(timestamp);
  const center = date?.getTime() ?? now;
  const radius = date ? 5 * 60 * 1000 : 30 * 60 * 1000;
  return { since: new Date(center - radius).toISOString(), until: new Date(center + radius).toISOString() };
}
