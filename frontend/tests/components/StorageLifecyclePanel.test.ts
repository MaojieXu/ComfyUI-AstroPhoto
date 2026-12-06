import { mount } from '@vue/test-utils';
import { computed, ref, shallowRef } from 'vue';
import { expect, test } from 'vitest';
import StorageLifecyclePanel from '../../src/features/storage/StorageLifecyclePanel.vue';
import type { StorageLifecycleController } from '../../src/features/storage/useStorageLifecycle';
import { createFrontendI18n } from '../../src/i18n';
import type { StorageLifecycle } from '../../src/api/status';

test('keeps the completed rebuild receipt visible after the toast', () => {
  const lifecycle = shallowRef<StorageLifecycle>({
    status: 'ready', lifecycle_status: 'ready', step: null,
    data_root: { path: 'C:/data' }, error: null, next_retry_at: null, notices: [],
    reset: { step: 'completed', backup_path: 'D:/backups/rebuild-1', moved: [],
      workspace_path: 'D:/media', workspace_created: true },
  });
  const controller = {
    lifecycle,
    recoveryBusy: ref(false),
    confirmingReset: ref(false),
    phase: computed(() => 'ready'),
    canReset: computed(() => true),
    confirmReset: () => {},
  } as unknown as StorageLifecycleController;
  const wrapper = mount(StorageLifecyclePanel, {
    props: { controller },
    global: { plugins: [createFrontendI18n()] },
  });
  try {
    expect(wrapper.text()).toContain('AstroPhoto data rebuilt.');
    expect(wrapper.text()).toContain('D:/backups/rebuild-1');
    expect(wrapper.text()).toContain('New media will be stored in D:/media.');
  } finally {
    wrapper.unmount();
  }
});
