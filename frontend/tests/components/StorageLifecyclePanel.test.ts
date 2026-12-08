import { mount } from '@vue/test-utils';
import { computed, ref, shallowRef } from 'vue';
import { expect, test, vi } from 'vitest';
import StorageLifecyclePanel from '../../src/features/storage/StorageLifecyclePanel.vue';
import type { StorageLifecycleController } from '../../src/features/storage/useStorageLifecycle';
import { createFrontendI18n } from '../../src/i18n';
import type { StorageLifecycle } from '../../src/api/status';

function controllerFor(phase: string, reset: StorageLifecycle['reset'] = null) {
  const lifecycle = shallowRef<StorageLifecycle>({
    status: phase, lifecycle_status: phase, step: null, data_root: { path: 'C:/data' },
    error: null, next_retry_at: null, notices: [], reset,
  });
  const confirmReset = vi.fn();
  const controller = {
    lifecycle,
    recoveryBusy: ref(false),
    confirmingReset: ref(false),
    phase: computed(() => phase),
    canReset: computed(() => ['ready', 'waiting_user', 'waiting_retry'].includes(phase)),
    confirmReset,
  } as unknown as StorageLifecycleController;
  return { controller, confirmReset };
}

function mountPanel(controller: StorageLifecycleController) {
  return mount(StorageLifecyclePanel, { props: { controller }, global: { plugins: [createFrontendI18n()] } });
}

test('keeps the completed rebuild receipt visible after the toast', () => {
  const { controller } = controllerFor('ready', {
    step: 'completed', backup_path: 'D:/backups/rebuild-1', moved: [],
    workspace_path: 'D:/media', workspace_created: true,
  });
  const wrapper = mountPanel(controller);
  try {
    expect(wrapper.text()).toContain('AstroPhoto data rebuilt.');
    expect(wrapper.text()).toContain('D:/backups/rebuild-1');
    expect(wrapper.text()).toContain('New media will be stored in D:/media.');
  } finally {
    wrapper.unmount();
  }
});

test('the rebuild entry follows the rebuildable phases and is disabled while resetting', async () => {
  for (const phase of ['ready', 'waiting_retry', 'waiting_user']) {
    const { controller, confirmReset } = controllerFor(phase);
    const wrapper = mountPanel(controller);
    const button = wrapper.get('.ap-storage-actions button');
    expect(button.text()).toBe('Rebuild AstroPhoto data…');
    expect(button.attributes('disabled')).toBeUndefined();
    await button.trigger('click');
    expect(confirmReset).toHaveBeenCalledTimes(1);
    wrapper.unmount();
  }

  for (const phase of ['not_open', 'opening', 'closing', 'closed']) {
    const wrapper = mountPanel(controllerFor(phase).controller);
    expect(wrapper.find('.ap-storage-actions').exists()).toBe(false);
    wrapper.unmount();
  }

  const resetting = controllerFor('resetting', {
    step: 'backing_up', backup_path: 'D:/backups/rebuild-2', moved: [],
  });
  const wrapper = mountPanel(resetting.controller);
  try {
    const button = wrapper.get('.ap-storage-actions button');
    expect(button.attributes('disabled')).toBeDefined();
    await button.trigger('click');
    expect(resetting.confirmReset).not.toHaveBeenCalled();
  } finally {
    wrapper.unmount();
  }
});
