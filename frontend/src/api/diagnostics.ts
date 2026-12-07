import { app } from '../host/comfy';
import { ApiError, httpError } from './client';

export type DiagnosticsRequest = {
  operation_id?: string;
  run_id?: string;
  since?: string;
  until?: string;
  include_raw_output?: boolean;
  raw_acknowledged?: boolean;
};

export type DiagnosticsArchive = { blob: Blob; filename: string };

/** Download a complete archive only after the server has produced it. */
export async function fetchDiagnostics(body: DiagnosticsRequest, signal?: AbortSignal): Promise<DiagnosticsArchive> {
  let response: Response;
  try {
    response = await app.api.fetchApi('/astrophoto/v1/diagnostics/export', {
      method: 'POST', signal,
      headers: { 'X-AstroPhoto-Local': '1', 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new ApiError('network');
  }
  if (!response.ok) throw await httpError(response);
  const contentType = response.headers.get('content-type')?.split(';')[0];
  if (contentType !== 'application/zip') throw new ApiError('schema');
  const match = /filename="?([^";]+)"?/i.exec(response.headers.get('content-disposition') || '');
  const blob = await response.blob();
  return { blob, filename: match?.[1] || 'astrophoto-diagnostics.zip' };
}

export function saveArchive(archive: DiagnosticsArchive) {
  const url = URL.createObjectURL(archive.blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = archive.filename;
  link.rel = 'noopener';
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
