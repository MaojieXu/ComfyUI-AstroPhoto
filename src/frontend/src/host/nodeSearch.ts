import type { ComfyApp } from './comfy';
import { isRecord } from '../api/client';

type Definitions = Awaited<ReturnType<ComfyApp['api']['getNodeDefs']>>;

export function searchExtensionNodes(definitions: Definitions, source: string,
  isRegistered: (id: string) => boolean, isAvailable: (id: string) => boolean, request: Record<string, unknown>) {
  const query = request.query;
  const limit = request.limit ?? 10;
  if (typeof query !== 'string' || query.length > 200 || request.source !== undefined ||
      typeof limit !== 'number' || !Number.isInteger(limit) || limit < 1 || limit > 10)
    throw new Error('INVALID_CANVAS_COMMAND');
  const term = query.trim().toLowerCase();
  let after: string | undefined;
  if (request.cursor !== undefined) {
    let cursor: unknown;
    try {
      if (typeof request.cursor === 'string' && request.cursor.length <= 8192)
        cursor = JSON.parse(request.cursor);
    } catch {
      throw new Error('INVALID_CURSOR');
    }
    if (!isRecord(cursor) || cursor.query !== term || cursor.limit !== limit ||
        typeof cursor.after !== 'string' || !cursor.after)
      throw new Error('INVALID_CURSOR');
    after = cursor.after;
  }
  const ids = Object.keys(definitions).filter(id => {
    const item = definitions[id];
    return item.python_module === source && isAvailable(id) &&
      [id, item.display_name, item.category, ...(item.search_aliases ?? [])]
        .some(value => value?.toLowerCase().includes(term));
  }).sort();
  const lastId = after;
  const start = lastId === undefined ? 0 : ids.findIndex(id => id > lastId);
  const page = start < 0 ? [] : ids.slice(start, start + limit);
  return {
    count: ids.length,
    items: page.map(id => ({
      node_type: id, title: definitions[id].display_name || id,
      category: definitions[id].category ?? '', source, addable: isRegistered(id),
    })),
    next_cursor: start >= 0 && start + limit < ids.length
      ? JSON.stringify({ query: term, limit, after: page.at(-1) }) : null,
  };
}
