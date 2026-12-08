import { computed, ref, type Ref } from 'vue';
import { defaultPreviewFactor, type DisplayFactor } from './settings';

export type { DisplayFactor } from './settings';
type Settings = { factor: Ref<DisplayFactor>; linked: Ref<boolean> };
const settings = new WeakMap<object, Settings>();

/** Display preferences belong to a node instance and are never serialized. */
export function useDisplaySettings(node: object): Settings {
    let current = settings.get(node);
    if (!current) {
        const selected = ref<DisplayFactor>();
        current = {
            factor: computed({ get: () => selected.value ?? defaultPreviewFactor.value,
                set: value => { selected.value = value; } }),
            linked: ref(true),
        };
        settings.set(node, current);
    }
    return current;
}
