import type { Graph } from './graph';
import type { NodeBinding, Source } from '../bindings';

export type MissingPreview =
  | { kind:'input'; ports:string[] }
  | { kind:'file' | 'folder' | 'selection' };

// Follow the effective snapshot, including bypass and mute, only along the requested branch.
export function missingPreview(graph:Graph, bindings:Map<string,NodeBinding>, id:string, source:Source, chinese:boolean) {
  const visited = new Set<string>();
  function check(key:string, only?:string):MissingPreview | undefined {
    if (visited.has(key)) return;
    visited.add(key);
    const row = graph[key];
    const binding = row && bindings.get(row.type);
    if (binding?.mode!=='declared') return;
    const def = chinese ? binding.zh : binding.definition;
    const ports:string[] = [];
    const parents:string[] = [];
    for (const field of [...def.inputs,...def.extra_inputs]) {
      if (only && field.id!==only) continue;
      const value=row.inputs[field.id];
      if (field.required && (value==null || value==='' || (Array.isArray(value) && !value.length))) {
        if (field.type==='ASTRO_FILE_SOURCE') return {kind:'file'};
        if (field.type==='ASTRO_FOLDER_SOURCE') return {kind:'folder'};
        ports.push(key===id ? field.display_name : def.display_name+' · '+field.display_name);
      }
      for (const link of Array.isArray(value) ? value : [value]) {
        if (link && typeof link==='object' && 'node' in link) parents.push(link.node);
      }
    }
    if (ports.length) return {kind:'input',ports};
    if (!only && def.inputs.length && def.inputs.every(field=>field.prefix) && !parents.length)
      return {kind:'input',ports:def.inputs.map(field=>field.display_name)};
    for (const parent of parents) {
      const missing=check(parent);
      if (missing) return missing;
    }
    if (!only && def.parameters.some(field=>
      (field.type==='FileSelection' && row.inputs[field.id]==='') ||
      (field.type==='FileSelections' && row.inputs[field.id]==='[]'))) return {kind:'selection'};
  }
  return check(id,source.direction==='input'?source.port:undefined);
}
