import { expect, test, vi } from 'vitest';
import { extensionModuleName } from '../../src/host/extensionIdentity';
import { readNodeDefinitions, searchExtensionNodes } from '../../src/host/nodeSearch';
import { checkNodeAvailability, isNodeAvailable } from '../../src/bundles/nodeAvailability';
import type { FrontendBundle } from '../../src/bundles/types';

const source = 'custom_nodes.AstroPhoto';
const definitions = {
  ...Object.fromEntries(Array.from({ length: 11 }, (_, index) => {
    const id = `AstroPhotoExample${String(index).padStart(2, '0')}`;
    return [id, { python_module: source, display_name: id, category: 'Example', search_aliases: ['stretch'] }];
  })),
  AstroPhotoCore: { python_module: source, display_name: 'Import', category: 'Common' },
  other: { python_module: 'other', display_name: 'Example Copy', category: 'Example' },
  unknown: { display_name: 'Example Unknown', category: 'Example' },
} as unknown as Parameters<typeof searchExtensionNodes>[0];

test('paginate an eleven-node alias match without including other extensions', () => {
  const find = (request: Record<string, unknown>) =>
    searchExtensionNodes(definitions, source, () => true, () => true, request);
  const first = find({ query: 'Stretch' });
  expect(first.count).toBe(11);
  expect(first.items).toHaveLength(10);
  expect(first.items[0].node_type).toBe('AstroPhotoExample00');
  const last = find({ query: 'stretch', cursor: first.next_cursor });
  expect(last.items.map(item => item.node_type)).toEqual(['AstroPhotoExample10']);
  expect(last.next_cursor).toBeNull();
  expect(find({ query: 'missing' })).toEqual({ count: 0, items: [], next_cursor: null });
  expect(() => find({ query: 'Example', cursor: first.next_cursor })).toThrow('INVALID_CURSOR');
  expect(() => find({ query: 'Stretch', limit: 9, cursor: first.next_cursor })).toThrow('INVALID_CURSOR');
  expect(() => find({ query: 'Stretch', cursor: '{' })).toThrow('INVALID_CURSOR');
  expect(() => find({ query: '', limit: 11 })).toThrow('INVALID_CANVAS_COMMAND');
  expect(() => find({ query: '', source: 'other' })).toThrow('INVALID_CANVAS_COMMAND');
});

test('an exact ten-node page ends without a cursor', () => {
  const page = searchExtensionNodes(definitions, source, () => true, id => id !== 'AstroPhotoExample10', { query: 'stretch' });
  expect(page.count).toBe(10);
  expect(page.items).toHaveLength(10);
  expect(page.next_cursor).toBeNull();
});

test('search follows the current bundle availability and preserves core nodes', async () => {
  let enabled = false;
  const bundles = [{ id: 'example', nodeAvailability: {
    owns: (id: string) => id.startsWith('AstroPhotoExample'),
    available: async () => enabled,
  } }] as FrontendBundle[];
  async function search() {
    const checks = await Promise.all(checkNodeAvailability(bundles, new AbortController().signal));
    const available = Object.fromEntries(checks.map(({ id, value }) => [id, value]));
    return searchExtensionNodes(definitions, source, () => true,
      id => isNodeAvailable(bundles, available, id), { query: '' });
  }
  expect((await search()).items.map(item => item.node_type)).toEqual(['AstroPhotoCore']);
  enabled = true;
  expect((await search()).count).toBe(12);
});

test('derive identity from the extension URL, including renamed installations', () => {
  expect(extensionModuleName('http://localhost/extensions/Astro%20Photo/main.js')).toBe('custom_nodes.Astro Photo');
  expect(extensionModuleName('http://localhost/main.js')).toBeUndefined();
});

test('object_info rejects a JSON error response instead of reporting zero matches', async () => {
  const host = (status: number) => ({ api: { fetchApi: async () =>
    Response.json(status === 200 ? definitions : {error: 'unavailable'}, {status}) }
  }) as unknown as Parameters<typeof readNodeDefinitions>[0];
  await expect(readNodeDefinitions(host(503))).rejects.toThrow('NODE_DEFINITIONS_UNAVAILABLE');
  await expect(readNodeDefinitions(host(200))).resolves.toEqual(definitions);
});

test.each(['disabled','404','timeout','throw'])('availability %s isolates one provider and recovers', async fault => {
  const failed = vi.fn(async (): Promise<boolean> => {
    if (fault === 'disabled') return false;
    if (fault === 'timeout') return new Promise(() => {});
    throw new Error(fault);
  });
  const healthy = vi.fn(async () => true);
  const bundles = [
    { id:'one', nodeAvailability:{ owns:(id:string) => id.startsWith('A_'), available:failed } },
    { id:'two', nodeAvailability:{ owns:(id:string) => id.startsWith('B_'), available:healthy } },
  ] as FrontendBundle[];
  const ids = ['A_a','A_b','B_a','Core'];
  expect(checkNodeAvailability(bundles,undefined,[])).toHaveLength(0);
  expect(checkNodeAvailability(bundles,undefined,['Core'])).toHaveLength(0);
  const rows = await Promise.all(checkNodeAvailability(bundles,undefined,ids,20));
  expect(failed).toHaveBeenCalledOnce();
  expect(healthy).toHaveBeenCalledOnce();
  expect(Boolean(rows[0].error)).toBe(fault !== 'disabled');
  const states = Object.fromEntries(rows.map(({id,value}) => [id,value]));
  expect(ids.filter(id => isNodeAvailable(bundles,states,id))).toEqual(['B_a','Core']);
  failed.mockResolvedValueOnce(true);
  expect(await Promise.all(checkNodeAvailability(bundles,undefined,['A_a','A_b']))).toMatchObject([{id:'one',value:true}]);
  expect(healthy).toHaveBeenCalledOnce();
});

test('an unavailable host factory cannot make an indexed definition addable', () => {
  const result = searchExtensionNodes(definitions,source,() => false,() => true,{query:'Common'});
  expect(result.items).toMatchObject([{node_type:'AstroPhotoCore',addable:false}]);
});
