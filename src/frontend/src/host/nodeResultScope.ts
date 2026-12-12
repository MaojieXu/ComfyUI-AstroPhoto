import type { LGraphNode } from '@comfyorg/comfyui-frontend-types';
import { requestJson } from '../api/client';
import { app } from './comfy';
import { workflowCache } from './workflowCache';

/** A scope is specific to this in-memory node instance and is not saved in the workflow. */
export function attachNodeResultScope(node: LGraphNode, scope: string = crypto.randomUUID()): string {
  configureResultScope(node, scope);
  const previous = node.onRemoved;
  node.onRemoved = function () {
    previous?.call(this);
    retireNodeResultScope(scope);
  };
  return scope;
}

export function configureResultScope(node: LGraphNode, fallback = '') {
  const widget = node.widgets?.find(item => item.name === 'astrophoto_result_scope');
  if (widget) {
    widget.hidden = true;
    widget.serialize = false;
    widget.serializeValue = async () => {
      const tab = await workflowCache(app)?.tabId();
      return tab ? 'tab:' + tab : fallback;
    };
  }
}

export function retireNodeResultScope(scope: string) {
  void requestJson('/astrophoto/v1/node-results/' + scope, 'DELETE').catch(error =>
    console.warn('AstroPhoto node result cleanup failed', error));
}
