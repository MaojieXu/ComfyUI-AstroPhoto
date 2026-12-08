import { computed, ref, type Ref } from 'vue';
import type { ComfyApp } from '../../../../frontend/src/host/comfy';
import { defaultPreviewFactor, isDisplayFactor, type DisplayFactor } from './settings';

export type PreviewFactor = DisplayFactor;
type Node = Parameters<NonNullable<Parameters<ComfyApp['registerExtension']>[0]['nodeCreated']>>[0];
const property = 'astrophoto_preview_factor';
const nodeFactors = new WeakMap<Node, Ref<PreviewFactor | undefined>>();

export function usePreviewFactor(node: Node, canvas: () => ComfyApp["canvas"]) {
    const read = (): PreviewFactor | undefined => {
        const value = node.properties?.[property];
        return isDisplayFactor(value) ? value : undefined;
    };
    const existing = nodeFactors.get(node);
    const factor = existing ?? ref(read());
    const sync = () => { factor.value = read(); };
    if (!existing) {
        nodeFactors.set(node, factor);
        const configure = node.onConfigure;
        node.onConfigure = function (serialized) {
            configure?.call(this, serialized);
            sync();
        };
    }
    const change = (value: PreviewFactor) => {
        if (!node.graph || canvas()?.read_only || canvas()?.selectOnly || value === read()) return;
        (node.properties ??= {})[property] = value;
        sync();
        node.graph.change();
    };
    return { factor: computed(() => factor.value ?? defaultPreviewFactor.value), change };
}
