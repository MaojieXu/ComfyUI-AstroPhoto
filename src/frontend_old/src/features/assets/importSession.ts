import { defineComponent, h, onMounted, onScopeDispose, ref, shallowRef, watch } from 'vue';
import { app } from '@/host/comfy';
import { mountWidget } from '@/host/mountWidget';
import ImportAssets from './ImportAssets.vue';

type Listener = (event: 'close' | 'completed' | 'changed') => void;
let current: ReturnType<typeof createImport> | undefined;

export function hasImportSession() {
  return !!current;
}

export function endImportSession() {
  const session = current;
  current = undefined;
  session?.dispose();
}

// The page owns one live editor, including native File objects, calibration fields
// and the active transfer. Only its DOM location belongs to the sidebar.
function createImport(resumeTaskId?: string) {
  const element = document.createElement('div');
  element.style.display = 'contents';
  const active = ref(false);
  const editor = shallowRef<InstanceType<typeof ImportAssets>>();
  let listener: Listener | undefined;
  function notify(event: Parameters<Listener>[0]) {
    if (current?.element !== element) return;
    listener?.(event);
    if (event !== 'changed') endImportSession();
  }
  const view = defineComponent(() => () => h(ImportAssets, {
    ref: editor, active: active.value, resumeTaskId,
    onClose: () => notify('close'), onChanged: () => notify('changed'), onCompleted: () => notify('completed'),
  }));
  const dispose = mountWidget(app, element, view, {});
  return { element, editor, active, dispose, subscribe(callback?: Listener) { listener = callback; } };
}

export const ImportSessionView = defineComponent({
  props: { active: Boolean, resumeTaskId: String },
  emits: ['changed','close','completed'],
  setup(props, { emit, expose }) {
    const target = ref<HTMLElement>();
    const session = (current ??= createImport(props.resumeTaskId));
    session.subscribe(event => emit(event));
    watch(() => props.active, active => { session.active.value = active; }, { immediate: true });
    onMounted(() => target.value?.append(session.element));
    onScopeDispose(() => {
      session.active.value = false;
      session.subscribe();
      session.element.remove();
    });
    expose({
      discardDraft: () => session.editor.value?.discardDraft(),
      hasTask: (id: string) => session.editor.value?.hasTask(id),
    });
    return () => h('div', { ref: target, style: { display: 'contents' } });
  },
});
