import { ApiError, isRecord, requestParsedJson } from '../../api/client';

const base = '/astrophoto/v1';
export type AssetAttribute = string | number | string[] | null;
export type Attributes = Record<string, AssetAttribute>;
export type Document = { id: string; revision: number };
export type Asset = Document & {
  name: string;
  size_bytes: number;
  workspace_id: string;
  available: boolean;
  attributes: Attributes;
  import_group_id?: string | null;
  import_index?: number | null;
  catalog_resource?: string;
  warnings?: { collection_id: string; conflicts: string[]; unknown?: string[] }[];
};
export type ImportGroup = Document & { name: string; frame_type?: string; available?: boolean | null; count: number; workspaces: { id: string; name: string; count: number }[] };
type Documents = { assets: Asset; 'import-groups': ImportGroup };
export type DocumentKind = keyof Documents;
type Query = Record<string, string | undefined>;
type Page<T> = { items: T[]; next: string | null };
const path = (kind: DocumentKind, id?: string) =>
  `${base}/library/${kind}${id === undefined ? '' : '/' + encodeURIComponent(id)}`;

const nullableString = (value: unknown) => value == null || typeof value === 'string';
const ids = (value: unknown) => Array.isArray(value) && value.every(id => typeof id === 'string');
export function parsePageEnvelope(value: unknown): Page<unknown> {
  if (!isRecord(value) || !Array.isArray(value.items) ||
      !(value.next === null || typeof value.next === 'string' && value.next.length > 0)) throw new ApiError('schema');
  return { items: value.items, next: value.next };
}

export async function allCatalogRows<T extends { id: string; name: string }>(path: string, signal: AbortSignal,
  valid: (row: Record<string, unknown>) => boolean = () => true): Promise<T[]> {
  const rows: T[] = [];
  const cursors = new Set<string>();
  const ids = new Set<string>();
  let after: string | null = null;
  do {
    const page: Page<unknown> = await requestParsedJson(path + (path.includes('?') ? '&' : '?') + 'after=' + encodeURIComponent(after ?? ''), 'GET', value => {
      const page = parsePageEnvelope(value);
      if (!page.items.every(row => isRecord(row) && typeof row.id === 'string' && !!row.id &&
        typeof row.name === 'string' && !!row.name && valid(row))) throw new ApiError('schema');
      for (const row of page.items as T[]) {
        if (ids.has(row.id)) throw new ApiError('schema');
        ids.add(row.id);
        rows.push(row);
      }
      if (page.next && cursors.has(page.next)) throw new ApiError('schema');
      return page;
    }, { signal });
    after = page.next;
    if (after) cursors.add(after);
  } while (after);
  return rows;
}
export function listCatalogAssets<T extends { id: string; name: string }>(signal: AbortSignal,
  valid: (row: Record<string, unknown>) => boolean) {
  return allCatalogRows<T>(base + '/catalog/assets', signal, valid);
}

const attributes = (value: unknown) => isRecord(value) && Object.values(value).every(entry =>
  nullableString(entry) || ids(entry) || (typeof entry === 'number' && Number.isFinite(entry)));
const validators: Record<DocumentKind, (value: Record<string, unknown>) => boolean> = {
  assets: row => typeof row.name === 'string' && typeof row.size_bytes === 'number' &&
    typeof row.workspace_id === 'string' && typeof row.available === 'boolean' && attributes(row.attributes),
  'import-groups': row => typeof row.name === 'string' && Number.isSafeInteger(row.count) &&
    Array.isArray(row.workspaces) && row.workspaces.every(entry => isRecord(entry) &&
      typeof entry.id === 'string' && typeof entry.name === 'string' && Number.isSafeInteger(entry.count)),

};

function parse<K extends DocumentKind>(kind: K, value: unknown): Documents[K] {
  if (!isRecord(value) || typeof value.id !== 'string' || !Number.isSafeInteger(value.revision) ||
    !validators[kind](value)) throw new ApiError('schema');
  return value as Documents[K];
}

export async function listDocuments<K extends DocumentKind>(kind: K, query: Query, signal: AbortSignal): Promise<Page<Documents[K]>> {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) if (value) params.set(key, value);
  return readPage(kind, path(kind) + '?' + params, signal);
}

export function listCollectionAssets(id: string, after: string | undefined, signal: AbortSignal) {
  const params = new URLSearchParams({ view: 'assets' });
  if (after) params.set('after', after);
  return readPage('assets', base + '/catalog/subframe_collection/' + encodeURIComponent(id) + '/files?' + params, signal);
}

export async function allCollectionAssets(id: string, signal: AbortSignal) {
  const rows: Asset[] = [];
  const cursors = new Set<string>();
  let after: string | undefined;
  do {
    const page = await listCollectionAssets(id, after, signal);
    rows.push(...page.items);
    after = page.next ?? undefined;
    if (after && cursors.has(after)) throw new ApiError('schema');
    if (after) cursors.add(after);
  } while (after);
  return rows;
}

async function readPage<K extends DocumentKind>(kind: K, url: string, signal: AbortSignal): Promise<Page<Documents[K]>> {
  return requestParsedJson(url, 'GET', value => {
    const data = parsePageEnvelope(value);
    return { items: data.items.map(row => parse(kind, row)), next: data.next };
  }, { signal, cache: 'no-store' });
}

export async function allDocuments<K extends DocumentKind>(kind: K, query: Query, signal: AbortSignal) {
  const rows: Documents[K][] = [];
  const cursors = new Set<string>();
  let after: string | null = null;
  do {
    const page: Page<Documents[K]> = await listDocuments(kind, { ...query, after: after ?? undefined }, signal);
    rows.push(...page.items);
    after = page.next;
    if (after) {
      if (cursors.has(after)) throw new ApiError('schema');
      cursors.add(after);
    }
  } while (after);
  return rows;
}

export async function readDocument<K extends DocumentKind>(kind: K, id: string, signal: AbortSignal) {
  return requestParsedJson(path(kind, id), 'GET', data => parse(kind, data), { signal, cache: 'no-store' });
}

export async function writeDocument<K extends DocumentKind>(kind: K, fields: Record<string, unknown>,
    signal: AbortSignal, row?: Document) {
  return requestParsedJson(path(kind, row?.id), row ? 'PATCH' : 'POST', data => parse(kind, data), {
    body: row && kind !== 'assets' ? { ...fields, revision: row.revision } : fields, signal,
  });
}

export type CalibrationComparison = {
  id: string; name: string;
  fields: Record<string, { status: 'match' | 'difference' | 'unknown'; actual: unknown; expected: unknown }>;
  previous_master_id?: string | null; previous_master_name?: string | null;
  bias_exposure_seconds?: number | null; warnings?: string[];
};
