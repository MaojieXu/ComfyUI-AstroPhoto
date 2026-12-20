import { expect, test, vi } from 'vitest';
import { resolvePatch, validateWorkflow, type Draft } from '../../src/host/workflowDocument';

vi.mock('../../src/host/canvas', () => ({
  canvasFactory: () => ({ registered_node_types: { Source: {}, Transform: {} },
    isValidConnection: (a: string, b: string) => a === b }),
}));

function draft(version = 0.4) {
  return {
    version, extra: { 'a/b': { '~x': [1, 2, 3] } },
    nodes: [
      { id: 1, type: 'Source', pos: [0, 0], outputs: [{ name: 'file_path', type: 'IMAGE_PATH', links: [9] }] },
      { id: 12, type: 'Transform', pos: [10, 20], inputs: [{ name: 'image', type: 'IMAGE_PATH', link: 9 }] },
    ],
    links: version === 1
      ? [{ id: 9, origin_id: 1, origin_slot: 0, target_id: 12, target_slot: 0, type: 'IMAGE_PATH' }]
      : [[9, 1, 0, 12, 0, 'IMAGE_PATH']],
  };
}

test.each([0.4, 1])('both sides of native links agree in version %s', version => {
  const valid = draft(version);
  const check = (document: Draft) => validateWorkflow(document, () => true);
  check(valid);
  expect(() => validateWorkflow(valid, type => type !== 'Transform')).toThrow('NODE_NOT_REGISTERED');
  const mutations: ((copy: Draft) => void)[] = [
    g => g.nodes.push(g.nodes[0]), g => { g.nodes[0].type = 'Missing'; },
    g => { g.nodes[0].pos[0] = Infinity; }, g => g.links.push(g.links[0]),
    g => { g.links = []; }, g => { g.nodes[0].outputs![0].links = []; },
    g => { g.nodes[1].inputs![0].link = null; }, g => { g.nodes[1].inputs![0].type = 'INT'; },
    g => { g.nodes[0].outputs![0].type = 'INT'; },
  ];
  for (const mutate of mutations) {
    const copy = structuredClone(valid);
    mutate(copy);
    expect(() => check(copy)).toThrow();
  }
});

test('six operations are sequential, detached and respect escaped keys and post-removal indices', () => {
  const before = draft();
  const result = resolvePatch(before, [
    { op: 'test', path: '/nodes/1/id', value: 12 },
    { op: 'copy', from: '/extra/a~1b/~0x', path: '/extra/list' },
    { op: 'move', from: '/extra/list/0', path: '/extra/list/2' },
    { op: 'remove', path: '/extra/list/0' },
    { op: 'add', path: '/extra/list/-', value: 4 },
    { op: 'replace', path: '/nodes/1/pos/0', value: 500 },
  ]);
  expect(result).toMatchObject({ state: 'ready', graph: { extra: { ...before.extra, list: [3, 1, 4] } } });
  expect(result.graph?.nodes[1].pos).toEqual([500, 20]);
  expect(before).toEqual(draft());
});

test('a failing second operation reports its exact path and cannot leak the first write', () => {
  for (const op of [
    ...['/nodes/01', '/nodes/999', '/nodes/-1', '/nodes/-', '/extra/~2'].map(path => ({ op: 'remove', path })),
    { op: 'test', path: '/nodes/0/id', value: 27 },
    { op: 'move', path: '/nodes/0/pos', from: '/nodes/0' },
    { op: 'move', path: '/nodes/2', from: '/nodes/0' },
    { op: 'copy', path: '/nodes/-', from: '/missing' },
  ]) {
    const before = draft();
    expect(resolvePatch(before, [{ op: 'replace', path: '/nodes/1/pos/0', value: 500 }, op]))
      .toMatchObject({ state: 'rejected', failed_index: 1, path: op.path });
    expect(before).toEqual(draft());
  }
});
