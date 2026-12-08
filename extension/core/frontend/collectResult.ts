import type { ComfyApp } from '../../../frontend/src/host/comfy';
import { mountCommonNodePreview, type LGraphNode } from './CommonNodePreview';

export function mountCollectResult(host: ComfyApp, node: LGraphNode) {
  let assetId = '';
  const previous = node.onExecuted;
  node.onExecuted = function (output) {
    previous?.call(this, output);
    assetId = (output as { astrophoto_asset_id?: string[] }).astrophoto_asset_id?.[0] ?? '';
  };
  mountCommonNodePreview(host, node, async () =>
    assetId ? [{ label: '', source: assetId, registeredAsset: true }] : []);
}
