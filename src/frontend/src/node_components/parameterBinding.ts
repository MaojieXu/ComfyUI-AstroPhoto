import { ref } from 'vue';
import type { LGraphNode } from '@comfyorg/comfyui-frontend-types';
import type { ComfyApp } from '@/host/comfy';
import type { Field } from './bindings';

export function validParameter(field: Field, value: unknown) {
  const coordinates = (item: unknown, length: number) => Array.isArray(item) && item.length === length &&
    item.every(v => Number.isSafeInteger(v) && v >= 0);
  switch (field.type) {
    case 'FileSelections': {
      if (typeof value!=='string') return false;
      try {
        const names:unknown = JSON.parse(value);
        return Array.isArray(names) && names.every(name=>typeof name==='string' && name.length>0 &&
          name!=='.' && name!=='..' && !/[:/\\]/.test(name)) && new Set(names).size===names.length;
      } catch { return false; }
    }
    case 'Rect': return value === null || (Array.isArray(value) && coordinates(value,4) && value[2]>0 && value[3]>0);
    case 'Points': return value === null || (Array.isArray(value) && value.every(p=>coordinates(p,2)));
    case 'Boolean': return typeof value === 'boolean';
    case 'Combo': return typeof value === 'string' && field.options?.includes(value) === true;
    case 'Float':
    case 'Int': {
      if (typeof value !== 'number' || !Number.isFinite(value) ||
          (field.type==='Int' && !Number.isInteger(value)) ||
          (field.min!=null && value<field.min) || (field.max!=null && value>field.max)) return false;
      if (!field.step) return true;
      const steps = (value-(field.min ?? 0))/field.step;
      return Math.abs(steps-Math.round(steps))<=1e-7;
    }
    default: return typeof value === 'string';
  }
}

export function writeWidget(host: ComfyApp, node: LGraphNode, target: NonNullable<LGraphNode['widgets']>[number], value: unknown) {
  const old = target.value;
  Object.assign(target,{value});
  target.callback?.(target.value,host.canvas,node,undefined,undefined);
  node.onWidgetChanged?.(target.name,target.value,old,target);
}

// Host widgets own values, including native edits, workflow loads and undo.
export function bindParameters(host: ComfyApp, node: LGraphNode, fields: Field[]) {
  const tick = ref(0);
  const widget = (key: string) => node.widgets?.find(item=>item.name===key);
  const rendered = new Map<string,unknown>();
  function read(key: string) {
    void tick.value;
    const value = widget(key)?.value;
    rendered.set(key,value);
    return value;
  }
  function apply(changes: [Field, unknown][]) {
    if (host.canvas?.read_only || host.canvas?.selectOnly) return;
    const graph = node.graph;
    let started = false;
    try {
      for (const [field,value] of changes) {
        const target = widget(field.id);
        if (!target || target.disabled || Object.is(target.value,value)) continue;
        if (!validParameter(field,value)) continue;
        if (!started) { graph?.beforeChange(node); started=true; }
        writeWidget(host,node,target,value);
      }
    } finally {
      if (started) {
        graph?.afterChange(node);
        graph?.change();
        tick.value++;
      }
    }
  }
  return {
    tick, read,
    sync() {
      // An input-only view does not include algorithm parameters in its preview dependencies.
      for (const [key,value] of rendered) {
        if (!Object.is(widget(key)?.value,value)) {
          rendered.clear();
          tick.value++;
          return;
        }
      }
    },
    write(key:string,value:unknown) {
      const field=fields.find(f=>f.id===key);
      if (field) apply([[field,value]]);
    },
    resetAll() {
      apply(fields.filter(f=>f.default!==undefined && !['ImportCatalog','FileSelection','FileSelections'].includes(f.type))
        .map(f=>[f,f.default]));
    },
  };
}
export type Parameters = ReturnType<typeof bindParameters>;
