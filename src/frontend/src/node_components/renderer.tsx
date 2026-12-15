import { defineComponent, ref, onMounted, onBeforeUnmount, type VNodeChild } from 'vue';
import { useI18n } from 'vue-i18n';
import type { LGraphNode } from '@comfyorg/comfyui-frontend-types';
import type { ComfyApp } from '@/host/comfy';
import { mountWidget } from '@/host/mountWidget';
import { trackDomWidget } from '@/host/domWidgetMounts';
import { configureResultScope } from '@/host/nodeResultScope';
import type { Declared, NodeBinding, Field } from './bindings';
import { bindParameters } from './parameterBinding';
import { ParameterControl } from './controls';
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
    if (!definition.parameters.some(field=>field.id===widget.name && ['Rect','Points'].includes(field.type))) continue;
    widget.hidden = true;
    widget.computeSize = () => [0,0];
  }
  if (!definition.components.some(item=>item.type==='Preview')) return;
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
    const model = bindParameters(host,node,definition.parameters);
    return () => {
      const def = locale.value.startsWith('zh') ? config.zh : definition;
      const control = (field: Field) => <ParameterControl key={field.id} field={field} kind={bound.get(field.id)} model={model}/>;
      const children: VNodeChild[] = [];
      for (const item of def.components) {
        if (item.type === 'Preview') {
          children.push(<DeclaredPreview key={item.id} host={host} node={node} def={def} viewer={item} bindings={bindings}
            model={model} controls={()=><><InspectorWidgets node={node}/>{def.parameters.filter(f=>!f.relative_to && !['ImportCatalog','FileSelection','FileSelections'].includes(f.type)).map(control)}</>}/>);
        }
      }
      return <div>{children}</div>;
    };
  });
  const dispose = mountWidget(host,element,View,{});
  const remove = widget.onRemove;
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
