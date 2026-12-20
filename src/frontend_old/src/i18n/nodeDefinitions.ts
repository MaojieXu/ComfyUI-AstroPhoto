import { shallowRef } from 'vue';
import { getJson, isRecord } from '../api/client';
import type { NodeCard } from '../features/nodes/api';

type Labels = {
    display_name?: string;
    description?: string;
    inputs?: Record<string, { name?: string; tooltip?: string }>;
    outputs?: Record<string, { name?: string }>;
};

// The host merges every custom node's `locales` folder; the trees below are its Chinese entries.
// Every lookup is optional, so a malformed entry falls back to the backend text instead of failing.
const definitions = shallowRef<Record<string, Labels>>({});
const categories = shallowRef<Record<string, string>>({});
let pending: Promise<void> | undefined;

/** Loads the host's merged node translations once; a failure leaves the backend text in place. */
export function loadNodeTranslations(): Promise<void> {
    pending ??= fetchTranslations();
    return pending;
}

async function fetchTranslations(): Promise<void> {
    try {
        const data = await getJson('/api/i18n');
        const chinese = isRecord(data) ? data.zh : undefined;
        if (!isRecord(chinese)) return;
        definitions.value = isRecord(chinese.nodeDefs) ? chinese.nodeDefs as Record<string, Labels> : {};
        categories.value = isRecord(chinese.nodeCategories) ? chinese.nodeCategories as Record<string, string> : {};
    } catch {
        pending = undefined;
    }
}

export function nodeInputLabel(nodeId: string, inputId: string, locale: string, name = inputId) {
    return (locale === 'zh' ? definitions.value[nodeId]?.inputs?.[inputId]?.name : undefined) ?? name;
}

export function nodeInputTooltip(nodeId: string, inputId: string, locale: string, fallback?: string) {
    return (locale === 'zh' ? definitions.value[nodeId]?.inputs?.[inputId]?.tooltip : undefined) ?? fallback;
}

export function nodeCategoryLabel(segment: string, locale: string) {
    return locale === 'zh' ? categories.value[segment.replace(/\./g, '_')] ?? segment : segment;
}

export function localizeNodeCard(node: NodeCard, locale: string): NodeCard {
    const translation = locale === 'zh' ? definitions.value[node.id] : undefined;
    const title = translation?.display_name ?? node.title;
    return {
        ...node,
        title,
        description: translation?.description ?? node.description,
        aliases: title === node.title ? node.aliases : [...node.aliases, node.title],
        inputs: node.inputs.map(([id, type]) =>
            [nodeInputLabel(node.id, id, locale, node.inputLabels?.[id]), type]),
        outputs: node.outputs.map(([name, type], index) => [translation?.outputs?.[index]?.name ?? name, type]),
    };
}
