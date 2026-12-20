import { mount } from '@vue/test-utils';
import { expect, test, vi } from 'vitest';
import { page } from 'vitest/browser';
import CatalogProjects from '../../src/features/assets/CatalogProjects.vue';
import { createFrontendI18n } from '../../src/i18n';
import { app } from '../host';

const prefix = '/astrophoto/v1';
const catalog = prefix + '/catalog';
const projectA = { id: 'project-a', name: 'Alpha', revision: 3, notes: 'alpha notes' };
const projectB = { id: 'project-b', name: 'Beta', revision: 7, notes: 'beta notes' };

function projects(writes: { path: string; body: Record<string, unknown> }[]) {
  app.api.fetchApi.mockImplementation(async (path: string, request: RequestInit = {}) => {
    if (request.method === 'PATCH' && path.startsWith(catalog + '/projects/')) {
      writes.push({ path, body: JSON.parse(String(request.body)) });
      return Response.json({});
    }
    if (path.startsWith(catalog + '/projects?')) return Response.json({ items: [projectA, projectB], next: null });
    if (path === catalog + '/projects/' + projectA.id) return Response.json({ project: projectA, items: [] });
    if (path === catalog + '/projects/' + projectB.id) return Response.json({ project: projectB, items: [] });
    return Response.json({});
  });
}

async function projectMenu(row: string) {
  const target = [...document.querySelectorAll<HTMLButtonElement>('.ap-project-row-name')]
    .find(element => element.textContent?.trim() === row)!;
  const rect = target.getBoundingClientRect();
  target.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: rect.left + 5, clientY: rect.bottom }));
}

test('an open project draft is saved into the project it was opened for', async () => {
  const writes: { path: string; body: Record<string, unknown> }[] = [];
  projects(writes);
  const container = document.createElement('div');
  document.body.append(container);
  const wrapper = mount(CatalogProjects, { attachTo: container, global: { plugins: [createFrontendI18n()] } });
  try {
    await expect.element(page.getByRole('button', { name: 'Alpha' })).toBeVisible();
    await projectMenu('Alpha');
    await page.getByRole('menuitem', { name: 'Edit project', exact: true }).click();
    const name = page.getByRole('textbox', { name: 'Name', exact: true });
    await name.fill('Alpha edited');
    await page.getByRole('button', { name: 'Beta' }).click();
    await new Promise(resolve => setTimeout(resolve, 400));
    (wrapper.findAll('button').find(button => button.text() === 'Save')!.element as HTMLButtonElement).click();
    await new Promise(resolve => setTimeout(resolve, 100));
    await vi.waitFor(() => expect(writes).toHaveLength(1));
    expect(writes[0].path).toBe(catalog + '/projects/' + projectA.id);
    expect(writes[0].body).toEqual({ name: 'Alpha edited', notes: 'alpha notes', revision: 3 });
  } finally {
    wrapper.unmount();
    container.remove();
  }
});
