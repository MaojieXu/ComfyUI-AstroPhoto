import { mount } from '@vue/test-utils';
import { afterEach, expect, test, vi } from 'vitest';
import { page, userEvent } from 'vitest/browser';
import type { NodeCard } from '../../src/features/nodes/api';
import { DRAG_MIME } from '../../src/host/dragDrop';
import { NodesPage } from '../../src/features/nodes/NodesPage';
import { buildNodeTree } from '../../src/features/nodes/NodeTree';
import { createFrontendI18n } from '../../src/i18n';
import { app, settings } from '../host';

// Supplement to CASE-02 (02-A/02-B): the React migration moved the node catalog
// into Vue but left the host bookmark setting, sort preference, category filter
// and canvas drop wiring without a component-level regression test.

const sortKey = 'AstroPhoto.Nodes.Sort';
const bookmarkKey = 'Comfy.NodeLibrary.Bookmarks.V2';
const alpha: NodeCard = {
  id: 'AlphaNode', title: 'Alpha', description: 'first frame', category: 'AstroPhoto/Science',
  aliases: [], inputs: [['image_path', 'IMAGE_PATH']], outputs: [['image_path', 'IMAGE_PATH']],
};
const beta: NodeCard = {
  id: 'BetaNode', title: 'Beta', description: 'second frame', category: 'AstroPhoto/Science',
  aliases: [], inputs: [], outputs: [['image_path', 'IMAGE_PATH']],
};

test('numbered workflow folders keep their intended order in both catalog sort modes', () => {
  const nodes = ['05 Save and Export/01 Save and Format', '02 Basic Processing/04 Stretch and Contrast',
    '01 Preparation and Stacking/02 Registration and Stacking', '01 Preparation and Stacking/01 Calibration and Bad Pixels']
    .map((category, index) => ({ ...alpha, id: `node${index}`, category: `AstroPhoto/Workflow/${category}` }));
  for (const compare of [undefined, (a: string, b: string) => a.localeCompare(b)]) {
    const workflow = buildNodeTree(nodes, compare)[0];
    if (workflow.kind !== 'folder') throw new Error('Expected workflow folder');
    expect(workflow.children.map(entry => entry.label)).toEqual([
      '01 Preparation and Stacking', '02 Basic Processing', '05 Save and Export',
    ]);
    const preparation = workflow.children[0];
    if (preparation.kind !== 'folder') throw new Error('Expected preparation folder');
    expect(preparation.children.map(entry => entry.label)).toEqual(['01 Calibration and Bad Pixels', '02 Registration and Stacking']);
  }
});

function mountCatalog(data: NodeCard[] = [beta, alpha]) {
  const element = document.createElement('div');
  element.className = 'astrophoto-ui';
  document.body.append(element);
  const wrapper = mount(NodesPage, {
    attachTo: element,
    props: { active: true, resource: { state: 'ready' as const, data: { nodes: data, partial: false } }, refresh: () => {} },
    global: { plugins: [createFrontendI18n()] },
  });
  return { wrapper, element };
}

test('partial catalog remains usable and its notice clears when refreshed data is complete', async () => {
  const { wrapper, element } = mountCatalog([alpha]);
  await wrapper.setProps({ resource: { state: 'ready', data: { nodes: [alpha], partial: true } } });
  expect(wrapper.text()).toContain('Some node information could not be read. Refresh and try again.');
  await search(element, 'Alpha');
  expect(rows(element)).toEqual(['Alpha']);
  await wrapper.setProps({ resource: { state: 'ready', data: { nodes: [alpha], partial: false } } });
  expect(wrapper.text()).not.toContain('Some node information could not be read.');
  await wrapper.setProps({ resource: { state: 'ready', data: { nodes: [], partial: true } } });
  expect(wrapper.text()).not.toContain('No registered AstroPhoto nodes.');
  wrapper.unmount();
});

function rows(element: HTMLElement) {
  return [...element.querySelectorAll<HTMLButtonElement>('.ap-node-drag')].map(row => row.textContent?.trim());
}

function bookmarkButton(element: HTMLElement, title: string) {
  const leaf = [...element.querySelectorAll<HTMLElement>('.ap-tree-leaf')]
    .find(entry => entry.querySelector('.ap-node-drag')?.textContent?.trim() === title);
  if (!leaf) throw new Error(`missing row ${title}`);
  return leaf.querySelector<HTMLButtonElement>('.ap-tree-bookmark')!;
}

function bookmarkHost(initial: string[]) {
  settings.set(bookmarkKey, initial);
  app.extensionManager.setting.set.mockImplementation((id, value) => {
    settings.set(id, value);
    app.ui.settings.dispatchEvent(new Event(`${id}.change`));
  });
}

// The tree only expands folders while a search is active, so every catalog case
// searches for a term shared by the fixtures before reading rendered rows.
async function search(element: HTMLElement, term: string) {
  const input = element.querySelector<HTMLInputElement>('.ap-search-field input')!;
  input.value = term;
  input.dispatchEvent(new InputEvent('input', { bubbles: true }));
  await expect.poll(() => rows(element).length > 0).toBe(true);
}

test('tree keyboard navigation opens details and restores focus', async () => {
  const { wrapper, element } = mountCatalog();
  await search(element, 'a');
  const folder = page.getByRole('treeitem', { name: 'Science' });
  const betaRow = page.getByRole('treeitem', { name: 'Beta' });
  (folder.element() as HTMLElement).focus();
  await userEvent.keyboard('{ArrowDown}');
  await expect.element(betaRow).toHaveFocus();
  await userEvent.keyboard('{Enter}');
  await expect.element(page.getByRole('heading', { name: 'Beta' })).toBeVisible();
  await page.getByRole('button', { name: 'Back' }).click();
  await expect.element(betaRow).toHaveFocus();
  wrapper.unmount();
});

test('category toggles with Enter and Space without changing focus', async () => {
  const { wrapper, element } = mountCatalog();
  await search(element, 'a');
  const folder = page.getByRole('treeitem', { name: 'Science' });
  (folder.element() as HTMLElement).focus();
  await expect.element(folder).toHaveAttribute('aria-expanded', 'true');
  await userEvent.keyboard('{Enter}');
  await expect.element(folder).toHaveAttribute('aria-expanded', 'false');
  await userEvent.keyboard(' ');
  await expect.element(folder).toHaveAttribute('aria-expanded', 'true');
  await expect.element(folder).toHaveFocus();
  wrapper.unmount();
});

test('bookmark actions stay separate from tree selection and restore focus after removal', async () => {
  bookmarkHost([]);
  const { wrapper, element } = mountCatalog();
  await search(element, 'Beta');
  const catalogRow = page.getByRole('treeitem', { name: 'Beta' });
  await catalogRow.getByRole('button', { name: 'Bookmark node' }).click();
  await expect.poll(() => settings.get(bookmarkKey)).toEqual(['BetaNode']);
  const favorites = page.getByRole('tree', { name: 'Bookmarked' });
  await favorites.getByRole('button', { name: 'Remove bookmark' }).click();
  await expect.poll(() => settings.get(bookmarkKey)).toEqual([]);
  await expect.element(page.getByRole('combobox', { name: 'Search nodes…' })).toHaveFocus();
  expect(wrapper.find('code').exists()).toBe(false);
  wrapper.unmount();
});

afterEach(() => {
  app.api.getSetting.mockReset();
  localStorage.removeItem(sortKey);
  delete (app as unknown as Record<string, unknown>).canvas;
  delete (app as unknown as Record<string, unknown>).isGraphReady;
  delete (app as unknown as Record<string, unknown>).clientPosToCanvasPos;
  delete (window as unknown as Record<string, unknown>).LiteGraph;
});

test('02-A: the sort preference is stored locally and reorders the rendered tree', async () => {
  localStorage.removeItem(sortKey);
  const first = mountCatalog();
  await search(first.element, 'a');
  expect(rows(first.element)).toEqual(['Beta', 'Alpha']);

  await page.getByRole('button', { name: 'Sort', exact: true }).click();
  const menu = page.getByRole('menu', { name: 'Sort' });
  await expect.element(page.getByRole('menuitemradio', { name: 'Original order' })).toHaveAttribute('aria-checked', 'true');
  await menu.getByText('Alphabetical', { exact: true }).click();
  await expect.poll(() => rows(first.element)).toEqual(['Alpha', 'Beta']);
  expect(localStorage.getItem(sortKey)).toBe('alphabetical');
  first.wrapper.unmount();

  const second = mountCatalog();
  await search(second.element, 'a');
  expect(rows(second.element)).toEqual(['Alpha', 'Beta']);
});

test('CASE-02/04: equally named nodes retain their identities and descriptions render as text', async () => {
  const text = '<em data-test-description>Image metadata</em>';
  const { wrapper, element } = mountCatalog([
    { ...alpha, title: 'Shared name', category: 'AstroPhoto/Science/Deep', description: text },
    { ...beta, title: 'Shared name', category: '', description: '' },
  ]);
  await search(element, 'Shared name');
  await expect.poll(() => rows(element)).toEqual(['Shared name', 'Shared name']);
  const row = (index: number) => wrapper.findAll('.ap-node-drag')[index];
  await row(0).trigger('click');
  expect(wrapper.get('code').text()).toBe(alpha.id);
  expect(wrapper.text()).toContain(text);
  expect(wrapper.find('[data-test-description]').exists()).toBe(false);
  await wrapper.get('.ap-scroll:not([hidden]) button').trigger('click');
  await row(1).trigger('click');
  expect(wrapper.get('code').text()).toBe(beta.id);
  expect(wrapper.text()).toContain('No description provided by this node.');
});

test('02-A: bookmarking writes the host setting and a rejected write keeps the stored value', async () => {
  bookmarkHost([]);
  const { element } = mountCatalog();
  await search(element, 'a');

  bookmarkButton(element, 'Alpha').click();
  await expect.poll(() => settings.get(bookmarkKey)).toEqual(['AlphaNode']);
  await expect.element(page.getByText('No bookmarked nodes', { exact: true })).not.toBeInTheDocument();
  expect(rows(element)).toEqual(['Alpha', 'Beta', 'Alpha']);
  expect(bookmarkButton(element, 'Alpha').getAttribute('aria-pressed')).toBe('true');

  bookmarkButton(element, 'Alpha').click();
  await expect.poll(() => settings.get(bookmarkKey)).toEqual([]);
  await expect.element(page.getByText('No bookmarked nodes', { exact: true })).toBeInTheDocument();
  expect(rows(element)).toEqual(['Beta', 'Alpha']);

  app.extensionManager.setting.set.mockImplementationOnce(() => {});
  bookmarkButton(element, 'Alpha').click();
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.map(([title]) => title)).toContain('Could not save node bookmarks. Try again.');
  expect(settings.get(bookmarkKey)).toEqual([]);
  expect(bookmarkButton(element, 'Alpha').getAttribute('aria-pressed')).toBe('false');
  expect(rows(element)).toEqual(['Beta', 'Alpha']);
  bookmarkButton(element, 'Alpha').click();
  await expect.poll(() => settings.get(bookmarkKey)).toEqual(['AlphaNode']);
  await expect.element(page.getByRole('alert')).not.toBeInTheDocument();
});

test('bookmarking merges entries saved by another tab', async () => {
  bookmarkHost([]);
  const { element } = mountCatalog();
  await search(element, 'a');
  app.api.getSetting.mockResolvedValueOnce(['Other/LoadImage']);
  bookmarkButton(element, 'Alpha').click();
  await expect.poll(() => settings.get(bookmarkKey)).toEqual(['Other/LoadImage', 'AlphaNode']);
});

test('an unverified bookmark write never overwrites another tab and readback recovers the catalog', async () => {
  const initial = ['Other/LoadImage'];
  const otherTab = 'BetaNode';
  bookmarkHost(initial);
  let persisted = initial;
  let canRead = true;
  app.api.getSetting.mockImplementation(async () => {
    if (!canRead) throw new Error('network unavailable');
    return persisted;
  });
  const { wrapper, element } = mountCatalog();
  await search(element, 'a');

  app.extensionManager.setting.set.mockImplementationOnce((id, value) => {
    settings.set(id, value);
    persisted = [...value as string[], otherTab];
    canRead = false;
    app.ui.settings.dispatchEvent(new Event(`${id}.change`));
  });
  bookmarkButton(element, 'Alpha').click();
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.map(([title]) => title)).toContain('Could not confirm whether the node bookmark was saved.');
  expect(persisted).toEqual([...initial, 'AlphaNode', otherTab]);
  expect(app.extensionManager.setting.set).toHaveBeenCalledTimes(1);
  expect(bookmarkButton(element, 'Alpha').getAttribute('aria-pressed')).toBe('false');

  canRead = true;
  window.dispatchEvent(new Event('online'));
  await expect.poll(() => rows(element)).toEqual(['Alpha', 'Beta', 'Beta', 'Alpha']);
  await expect.element(page.getByRole('alert')).not.toBeInTheDocument();
  expect(app.extensionManager.setting.set).toHaveBeenCalledTimes(1);
  wrapper.unmount();
});

test('02-A: a synchronous host setting rejection leaves the catalog unbookmarked and reports it', async () => {
  bookmarkHost([]);
  const { element } = mountCatalog();
  await search(element, 'a');
  app.extensionManager.setting.set.mockImplementationOnce(() => {
    throw new Error('settings-unavailable');
  });

  bookmarkButton(element, 'Alpha').click();
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.map(([title]) => title)).toContain('Could not save node bookmarks. Try again.');
  expect(settings.get(bookmarkKey)).toEqual([]);
  expect(bookmarkButton(element, 'Alpha').getAttribute('aria-pressed')).toBe('false');
  expect(rows(element)).toEqual(['Beta', 'Alpha']);
});

test('CASE-06: top-level and folder references are separate and a missing definition returns by ID', async () => {
  bookmarkHost(['AstroPhoto/AlphaNode', 'Favorites/AlphaNode', 'ForeignNode', 'Favorites/']);
  const { wrapper, element } = mountCatalog();
  await search(element, 'a');
  const buttons = () => [...element.querySelectorAll<HTMLButtonElement>('.ap-tree-bookmark')];
  const topShortcut = () => buttons().find(button => button.parentElement?.textContent?.trim() === 'Alpha' &&
    button.getAttribute('aria-pressed') === 'false')!;
  topShortcut().click();
  await expect.poll(() => settings.get(bookmarkKey)).toEqual([
    'AstroPhoto/AlphaNode', 'Favorites/AlphaNode', 'ForeignNode', 'Favorites/', 'AlphaNode',
  ]);
  await expect.poll(() => buttons().filter(button => button.getAttribute('aria-pressed') === 'true').length).toBe(4);
  const folder = [...element.querySelectorAll<HTMLButtonElement>('.ap-tree-folder')]
    .find(button => button.textContent?.trim() === 'AstroPhoto')!;
  folder.parentElement?.querySelector<HTMLButtonElement>('.ap-tree-bookmark')?.click();
  await expect.poll(() => settings.get(bookmarkKey)).toEqual(['Favorites/AlphaNode', 'ForeignNode', 'Favorites/', 'AlphaNode']);
  await wrapper.setProps({ resource: { state: 'ready', data: { nodes: [beta], partial: false } } });
  expect(rows(element)).toEqual(['Beta']);
  expect(settings.get(bookmarkKey)).toContain('Favorites/AlphaNode');
  await wrapper.setProps({ resource: { state: 'ready', data: { nodes: [beta, alpha], partial: false } } });
  expect(rows(element).filter(row => row === 'Alpha')).toHaveLength(3);
  expect(app.extensionManager.setting.set).toHaveBeenCalledTimes(2);
});

test('02-A: the category filter narrows the tree and the all-categories choice restores it', async () => {
  const optics: NodeCard = { ...beta, id: 'OpticsNode', title: 'Optics', category: 'AstroPhoto/Optics' };
  const { element } = mountCatalog([beta, alpha, optics]);
  await search(element, 'a');
  expect(new Set(rows(element))).toEqual(new Set(['Beta', 'Optics', 'Alpha']));

  await page.getByRole('button', { name: 'Filter categories', exact: true }).click();
  const group = page.getByRole('menu', { name: 'Filter categories' });
  await expect.element(group.getByRole('menuitemcheckbox', { name: 'All categories' })).toHaveAttribute('aria-checked', 'true');
  await group.getByText('Optics', { exact: true }).click();
  await expect.poll(() => rows(element)).toEqual(['Optics']);

  await group.getByText('Science', { exact: true }).click();
  await expect.poll(() => new Set(rows(element))).toEqual(new Set(['Optics', 'Beta', 'Alpha']));

  await group.getByText('Science', { exact: true }).click();
  await expect.poll(() => rows(element)).toEqual(['Optics']);

  await group.getByText('All categories', { exact: true }).click();
  await expect.poll(() => new Set(rows(element))).toEqual(new Set(['Beta', 'Optics', 'Alpha']));
});

function canvasFixture() {
  const graph = {
    beforeChange: () => {}, afterChange: () => {}, change: () => {},
    add(node: unknown) { (node as { graph: unknown }).graph = graph; return node; },
    remove: () => true,
  };
  const created: string[] = [];
  const surface = document.createElement('canvas');
  document.body.append(surface);
  Object.assign(app, {
    isGraphReady: true,
    clientPosToCanvasPos: () => [12, 34],
    canvas: {
      graph, canvas: surface, read_only: false, selectOnly: false, allow_interaction: true,
      ds: { visible_area: [0, 0, 100, 100] },
      emitBeforeChange: () => {}, emitAfterChange: () => {},
    },
  });
  (window as unknown as Record<string, unknown>).LiteGraph = {
    NODE_TITLE_HEIGHT: 30,
    registered_node_types: { AlphaNode: {}, BetaNode: {} },
    createNode: (id: string) => { created.push(id); return { pos: [0, 0], graph: null }; },
  };
  return { created, graph, surface, replaceSurface: (next: HTMLCanvasElement) => Object.assign(app.canvas, { canvas: next }) };
}

function dragPayload(element: HTMLElement) {
  const source = [...element.querySelectorAll('.ap-node-drag')].find(row => row.textContent?.trim() === 'Alpha')!;
  const data = new DataTransfer();
  source.dispatchEvent(new DragEvent('dragstart', { bubbles: true, cancelable: true, dataTransfer: data }));
  return data;
}

function drop(surface: HTMLElement, data: DataTransfer) {
  const rect = surface.getBoundingClientRect();
  const event = new DragEvent('drop', {
    bubbles: true, cancelable: true, dataTransfer: data,
    clientX: Math.ceil(rect.left), clientY: Math.ceil(rect.top),
  });
  surface.dispatchEvent(event);
  return event.defaultPrevented;
}

test('02-B: canvas drops accept owned node payloads, ignore foreign drags and detach on unmount', async () => {
  const { created, surface } = canvasFixture();
  const { wrapper, element } = mountCatalog();
  await search(element, 'a');

  const payload = dragPayload(element);
  expect(drop(surface, payload)).toBe(true);
  expect(created).toEqual(['AlphaNode']);
  expect(app.extensionManager.toast.success).toHaveBeenCalledWith(expect.stringContaining('Node created.'), expect.anything());

  const foreign = new DataTransfer();
  foreign.setData('text/plain', 'AlphaNode');
  expect(drop(surface, foreign)).toBe(false);
  expect(created).toEqual(['AlphaNode']);

  const unknown = dragPayload(element);
  const original = JSON.parse(unknown.getData(DRAG_MIME));
  unknown.setData(DRAG_MIME, JSON.stringify({ ...original, nodeId: 'OtherNode' }));
  expect(drop(surface, unknown)).toBe(true);
  expect(created).toEqual(['AlphaNode']);
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.length).toBeGreaterThan(0);

  wrapper.unmount();
  const afterUnmount = new DataTransfer();
  afterUnmount.setData(DRAG_MIME, JSON.stringify({ v: 1, kind: 'node', nodeId: 'AlphaNode' }));
  drop(surface, afterUnmount);
  expect(created).toEqual(['AlphaNode']);
});

test('02-B: the mounted catalog follows a replacement canvas and ignores the old element', async () => {
  const { created, surface, replaceSurface } = canvasFixture();
  const { wrapper, element } = mountCatalog();
  await search(element, 'a');
  const next = document.createElement('canvas');
  document.body.append(next);
  const stale = dragPayload(element);
  replaceSurface(next);
  expect(drop(next, stale)).toBe(false);
  const payload = dragPayload(element);

  expect(drop(surface, payload)).toBe(false);
  expect(drop(next, payload)).toBe(true);
  expect(created).toEqual(['AlphaNode']);
  wrapper.unmount();
  expect(drop(next, payload)).toBe(false);
});

test('CASE-07: an in-flight drag cannot survive a graph change, refresh or tab change', async () => {
  const { created, surface } = canvasFixture();
  const { wrapper, element } = mountCatalog();
  await search(element, 'a');
  const beforeGraphChange = dragPayload(element);
  surface.dispatchEvent(new CustomEvent('litegraph:set-graph'));
  expect(drop(surface, beforeGraphChange)).toBe(false);

  const beforeRefresh = dragPayload(element);
  await wrapper.setProps({ resource: { state: 'loading' } });
  expect(drop(surface, beforeRefresh)).toBe(false);
  await wrapper.setProps({ resource: { state: 'ready', data: { nodes: [beta, alpha], partial: false } } });
  const beforeNavigation = dragPayload(element);
  await wrapper.setProps({ active: false });
  await wrapper.setProps({ active: true });
  expect(drop(surface, beforeNavigation)).toBe(false);
  expect(created).toEqual([]);
});

test('02-C: the node detail adds through the host canvas and reports a rejected insertion', async () => {
  const { created, graph } = canvasFixture();
  const { element } = mountCatalog();
  await search(element, 'a');
  [...element.querySelectorAll<HTMLButtonElement>('.ap-node-drag')][0].click();
  await expect.element(page.getByRole('heading', { name: 'Beta', exact: true })).toBeVisible();
  expect(document.activeElement?.getAttribute('aria-label')).toBe('Back');
  await page.getByRole('button', { name: 'Add to canvas', exact: true }).click();
  expect(created).toEqual(['BetaNode']);
  expect(app.extensionManager.toast.success).toHaveBeenCalledWith(expect.stringContaining('Node created.'), expect.anything());

  graph.add = () => null;
  await page.getByRole('button', { name: 'Add to canvas', exact: true }).click();
  expect(created).toEqual(['BetaNode', 'BetaNode']);
  await expect.poll(() => app.extensionManager.toast.error.mock.calls.length).toBeGreaterThan(0);
  await page.getByRole('button', { name: 'Back' }).click();
  expect(document.activeElement?.textContent?.trim()).toBe('Beta');
});


test('node canvas actions use host notifications when available', async () => {
  const toast = { success: vi.fn(), error: vi.fn() };
  Object.assign(app.extensionManager, { toast });
  try {
    const { graph } = canvasFixture();
    const { element } = mountCatalog();
    await search(element, 'a');
    [...element.querySelectorAll<HTMLButtonElement>('.ap-node-drag')][0].click();
    await page.getByRole('button', { name: 'Add to canvas', exact: true }).click();
    expect(toast.success).toHaveBeenCalledWith(expect.stringContaining('Node created.'), expect.anything());
    graph.add = () => null;
    await page.getByRole('button', { name: 'Add to canvas', exact: true }).click();
    expect(toast.error).toHaveBeenCalled();
    await expect.poll(() => app.extensionManager.toast.error.mock.calls.length).toBeGreaterThan(0);
  } finally { Reflect.deleteProperty(app.extensionManager, 'toast'); }
});
