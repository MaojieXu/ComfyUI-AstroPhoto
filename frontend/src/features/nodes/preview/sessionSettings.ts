import { ref, type Ref } from 'vue';

export type DisplayFactor = 1 | 2 | 4 | 8;
type Settings = { factor: Ref<DisplayFactor>; linked: Ref<boolean> };
const settings = new WeakMap<object, Settings>();

/** Display preferences belong to a node instance and are never serialized. */
export function useDisplaySettings(node: object): Settings {
    let current = settings.get(node);
    if (!current) {
        current = { factor: ref<DisplayFactor>(2), linked: ref(true) };
        settings.set(node, current);
    }
    return current;
}
