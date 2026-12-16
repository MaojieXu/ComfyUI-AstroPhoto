import type { Component } from 'vue';
import type { ComfyApp } from '@comfyorg/comfyui-frontend-types';

type HostNode = Parameters<NonNullable<Parameters<ComfyApp['registerExtension']>[0]['nodeCreated']>>[0];
export type PreviewInspection = {
  source: string;
  parameters: Record<string, number | boolean>;
  provenance: { sources: Record<string, number[]>; sourceRefs: string[] }[];
};

export interface FrontendBundle {
  readonly id: string;
  readonly name: string;
  readonly nameKey?: string;
  readonly visibility?: {
    init(host: ComfyApp): Promise<void>;
    enabled(): boolean;
    refresh(): Promise<void>;
    invalidate(): void;
  };
  readonly summary: Component<{ onOpen: () => void }>;
  readonly settings: Component;
  readonly messages: Readonly<Record<'en' | 'zh', Record<string, unknown>>>;
  registerNodes?(host: ComfyApp, bundles: readonly FrontendBundle[]): void;
  inspectNode?(node: HostNode): PreviewInspection | undefined;
  onNodeParametersApplied?(node: HostNode): void;
  nodeAvailability?: {
    owns(nodeType: string): boolean;
    available(signal: AbortSignal): Promise<boolean>;
  };
}
