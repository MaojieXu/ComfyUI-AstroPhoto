import { ref, type Ref } from 'vue';
import type { ComfyApp } from '../../../frontend/src/host/comfy';

export type PreviewFactor = 1 | 2 | 4 | 8;
type Node = Parameters<NonNullable<Parameters<ComfyApp['registerExtension']>[0]['nodeCreated']>>[0];
const property = 'astrophoto_preview_factor';
const nodeFactors = new WeakMap<Node, Ref<PreviewFactor>>();

export function usePreviewFactor(node: Node, canvas: () => ComfyApp["canvas"]) {
    const read = (): PreviewFactor => {
        const value = node.properties?.[property];
        return value === 1 || value === 4 || value === 8 ? value : 2;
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
    return { factor, change };
}
