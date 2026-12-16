import type { FrontendBundle } from '@/bundles/types';
import { nodeBindings } from '@/node_components/bindings';
import { shallowRef } from 'vue';
import { id, invalidate, refresh, status } from './api';
import { BasicNodesSettings, BasicNodesSummary, groups } from './BasicNodesSettings';
import en from './locales/en.json';
import zh from './locales/zh.json';

const registered = shallowRef(new Set<string>());

export const basicNodesBundle: FrontendBundle = {
  id,
  name: en.name,
  nameKey: 'basicNodes.name',
  summary: BasicNodesSummary,
  settings: BasicNodesSettings,
  messages: { en: { basicNodes: en }, zh: { basicNodes: zh } },
  visibility: {
    async init(host) {
      const entries = [...(await nodeBindings(host)).values()].filter(item => item.definition.bundle === id);
      registered.value = new Set(entries.map(item => item.node_type));
      groups.value = [...new Set(entries.flatMap(item => item.definition.category?.split('/').slice(-1) ?? []))];
    },
    enabled: () => status.value?.enabled === true,
    refresh,
    invalidate,
  },
  nodeAvailability: {
    owns: type => (status.value?.nodes ?? registered.value).has(type),
    available: async () => status.value?.enabled === true,
  },
};
