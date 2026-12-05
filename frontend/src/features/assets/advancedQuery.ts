import { ApiError, getJson, isRecord } from '../../api/client';

export async function advancedAssetIds(filters: Record<string, string>, signal?: AbortSignal) {
  const query = new URLSearchParams(filters);
  const ids: string[] = []; const cursors = new Set<string>(); const seen = new Set<string>(); let after = '';
  do {
    if (after) query.set('after', after); else query.delete('after');
    const page = await getJson('/astrophoto/v1/catalog/assets?' + query, signal);
    if (!isRecord(page) || !Array.isArray(page.items) || !(page.next === null || typeof page.next === 'string') ||
        !page.items.every(row => isRecord(row) && typeof row.id === 'string')) throw new ApiError('schema');
    for (const row of page.items) {
      const id = String(row.id);
      if (seen.has(id)) throw new ApiError('schema');
      seen.add(id); ids.push(id);
    }
    after = page.next || '';
    if (after && cursors.has(after)) throw new ApiError('schema');
    if (after) cursors.add(after);
  } while (after);
  return ids;
}
