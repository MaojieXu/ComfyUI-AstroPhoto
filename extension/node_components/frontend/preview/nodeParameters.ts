import type { ComfyNodeDef, LGraphNode } from '@comfyorg/comfyui-frontend-types';
import { isRecord } from '../../../../frontend/src/api/client';
import type { ComfyApp } from '../../../../frontend/src/host/comfy';

export type ParameterValue = string | number | boolean;
export type PreviewField = { name: string; label: string; tooltip?: string; defaultValue: ParameterValue; options?: string[] };

export function previewFields(definition: ComfyNodeDef): PreviewField[] {
    const { required, optional } = definition.input ?? {};
    const fields: PreviewField[] = [];
    for (const [name, input] of Object.entries({ ...required, ...optional })) {
        if (!Array.isArray(input) || name.startsWith('astrophoto_')) continue;
        const [type, spec] = input;
        if (!isRecord(spec) || spec.hidden || spec.forceInput) continue;
        const label = typeof spec.display_name === 'string' ? spec.display_name : name;
        const tooltip = typeof spec.tooltip === 'string' ? spec.tooltip : undefined;
        const defaultValue = spec.default;
        if (type === 'COMBO' && typeof defaultValue === 'string' && Array.isArray(spec.options) &&
            spec.options.every((option): option is string => typeof option === 'string') && spec.options.includes(defaultValue)) {
            fields.push({ name, label, tooltip, defaultValue, options: spec.options });
        } else if ((type === 'BOOLEAN' && typeof defaultValue === 'boolean') ||
            ((type === 'FLOAT' || type === 'INT') && typeof defaultValue === 'number')) {
            fields.push({ name, label, tooltip, defaultValue });
        }
    }
    return fields;
}

export function updateNodeParameters(node: LGraphNode, canvas: ComfyApp['canvas'] | undefined, changes: Partial<Record<string, ParameterValue>>) {
    const graph = node.graph;
    if (!graph || canvas?.read_only || canvas?.selectOnly) return;
    const updates = (node.widgets ?? []).flatMap(widget => {
        const value = Object.hasOwn(changes, widget.name) ? changes[widget.name] : undefined;
        return value !== undefined && widget.value !== value ? [{ widget, value }] : [];
    });
    if (!updates.length) return;
    graph.beforeChange(node);
    canvas?.emitBeforeChange();
    try {
        for (const { widget, value } of updates) {
            const previous = widget.value;
            widget.value = value;
            node.onWidgetChanged?.(widget.name, value, previous, widget);
        }
        graph.change();
        node.setDirtyCanvas(true, true);
    } finally {
        graph.afterChange(node);
        canvas?.emitAfterChange();
    }
}
