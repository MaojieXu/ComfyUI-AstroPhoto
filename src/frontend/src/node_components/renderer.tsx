import { defineComponent, ref, onMounted, onBeforeUnmount, onUnmounted, type VNodeChild } from 'vue';
import { useI18n } from 'vue-i18n';
import type { LGraphNode } from '@comfyorg/comfyui-frontend-types';
import type { ComfyApp } from '@/host/comfy';
import { mountWidget } from '@/host/mountWidget';
import { trackDomWidget } from '@/host/domWidgetMounts';
import { configureResultScope } from '@/host/nodeResultScope';
import type { Declared, NodeBinding, Field } from './bindings';
import { ParameterControl, type Parameters } from './controls';
import { DeclaredPreview } from './preview/DeclaredPreview';

/** Temporarily host the same native file widgets in Inspector, retaining the original model. */
const InspectorWidgets = defineComponent((props:{node:LGraphNode})=>{
  const container = ref<HTMLElement>();
  const restore: (()=>void)[] = [];
  onMounted(()=>{
    for (const widget of props.node.widgets ?? []) {
      if (!['astrophoto-source','astrophoto-file-selection','astrophoto-import-settings'].includes(widget.type)) continue;
      if (!('element' in widget) || !(widget.element instanceof HTMLElement)) continue;
      const element = widget.element;
      const holder = document.createElement('div');
      holder.className = element.className;
      holder.append(...element.childNodes);
      container.value?.append(holder);
      restore.push(()=>element.append(...holder.childNodes));
    }
  });
  onBeforeUnmount(()=>restore.forEach(move=>move()));
  return ()=><div ref={container}/>;
},{props:['node']});

export function mountDeclared(host: ComfyApp, node: LGraphNode, config: Declared, bindings: Map<string, NodeBinding>) {
  configureResultScope(node);
  const definition = config.definition;
  const bound = new Map(definition.components.flatMap(item => item.type === 'Preview' ? [] : [[item.bind,item.type] as const]));
  for (const widget of node.widgets ?? []) {
    if (!bound.has(widget.name)) continue;
    widget.hidden = true;
    widget.computeSize = () => [0,0];
  }
  if (!definition.components.length) return;
  const element = document.createElement('div');
  element.className = 'astrophoto-ui ap-declared-node';
  let height = 40;
  const widget = node.addDOMWidget('astrophoto_view','astrophoto-declared',element,{
    serialize:false,hideOnZoom:false,getMinHeight:()=>height,getMaxHeight:()=>height,
  });
  widget.serialize = false;
  trackDomWidget(widget);
  const View = defineComponent(() => {
    const {locale} = useI18n();
    const tick = ref(0);
    const fields = new Map((node.widgets ?? []).map(w => [w.name,w]));
    let last = definition.parameters.map(f => fields.get(f.id)?.value);
    const timer = window.setInterval(() => {
      if (definition.parameters.some((f,i)=>fields.get(f.id)?.value !== last[i])) {
        last = definition.parameters.map(f => fields.get(f.id)?.value);
        tick.value++;
      }
    },150);
    onUnmounted(()=>window.clearInterval(timer));
    const model: Parameters = {
      tick,
      read(key) {
        void tick.value;
        return fields.get(key)?.value;
      },
      write(key,value) {
        if (host.canvas?.read_only || host.canvas?.selectOnly) return;
        const target = fields.get(key);
        if (!target || Object.is(target.value,value)) return;
        node.graph?.beforeChange(node);
        Object.assign(target,{value});
        target.callback?.(target.value, host.canvas, node, undefined, undefined);
        node.graph?.afterChange(node);
        node.graph?.change();
        tick.value++;
      },
    };
    return () => {
      const def = locale.value.startsWith('zh') ? config.zh : definition;
      const control = (field: Field) => <ParameterControl key={field.id} field={field} kind={bound.get(field.id)} model={model}/>;
      const children: VNodeChild[] = [];
      for (const item of def.components) {
        if (item.type === 'Preview') {
          children.push(<DeclaredPreview key={item.id} host={host} node={node} def={def} viewer={item} bindings={bindings}
            model={model} controls={()=><><InspectorWidgets node={node}/>{def.parameters.filter(f=>!f.relative_to && f.type!=='ImportCatalog').map(control)}</>}/>);
        } else if (!('view' in item)) {
          const field = def.parameters.find(f=>f.id===item.bind);
          if (field) children.push(control(field));
        }
      }
      return <div>{children}</div>;
    };
  });
  const dispose = mountWidget(host,element,View,{});
  const remove = widget.onRemove;
  widget.onRemove = ()=>{dispose();remove?.call(widget);};
  const observer = new ResizeObserver(([entry])=>{
    const next = Math.ceil(entry.contentRect.height)+8;
    if (next !== height && node.graph && next>8) {
      height = next;
      node.setSize([node.size[0],node.computeSize()[1]]);
    }
  });
  observer.observe(element.firstElementChild ?? element);
  widget.onRemove = ()=>{observer.disconnect();dispose();remove?.call(widget);};
}
