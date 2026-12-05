import { ApiError, getJson, isRecord } from '../../api/client';
export interface NodeCard {
  id: string; title: string; description: string; category: string; aliases: string[];
  inputLabels?: Record<string, string>;
  inputs: [string, string][]; outputs: [string, string][];
}
export type NodeCatalog = { nodes: NodeCard[]; partial: boolean };
export function nodeCatalog(value: unknown, moduleName: string): NodeCatalog {
  if (!isRecord(value)) throw new ApiError('schema');
  const nodes: NodeCard[] = [];
  let partial = false;
  for (const [id, def] of Object.entries(value)) {
    if (!isRecord(def) || def.python_module !== moduleName) continue;
    const category = typeof def.category === 'string' ? def.category : '';
    if (id === 'vue-basic' || category.split('/')[0] === 'examples') continue;
    if (!id || def.name !== id) { partial = true; continue; }
    if (typeof def.category !== 'string') partial = true;

    const inputs: NodeCard['inputs'] = [];
    const inputLabels: Record<string, string> = {};
    if (!isRecord(def.input)) partial = true;
    for (const group of ['required', 'optional']) {
      const fields = isRecord(def.input) ? def.input[group] : undefined;
      if (fields !== undefined && !isRecord(fields)) partial = true;
      if (!isRecord(fields)) continue;
      for (const [name, spec] of Object.entries(fields)) {
        if (!Array.isArray(spec)) { partial = true; continue; }
        const type: unknown = spec[0];
        if (isRecord(spec[1]) && typeof spec[1].display_name === 'string') inputLabels[name] = spec[1].display_name;
        if (Array.isArray(type)) inputs.push([name, 'COMBO']);
        else if (typeof type === 'string') inputs.push([name, type]);
        else partial = true;
      }
    }
    const outputs: NodeCard['outputs'] = [];
    if (Array.isArray(def.output)) {
      if (!Array.isArray(def.output_name) || def.output_name.length !== def.output.length) partial = true;
      def.output.forEach((type: unknown, index: number) => {
        if (typeof type !== 'string') { partial = true; return; }
        const name: unknown = Array.isArray(def.output_name) ? def.output_name[index] : undefined;
        if (typeof name !== 'string') partial = true;
        outputs.push([typeof name === 'string' ? name : String(index), type]);
      });
    } else partial = true;
    nodes.push({
      id,
      title: typeof def.display_name === 'string' && def.display_name.trim() ? def.display_name : id,
      description: typeof def.description === 'string' ? def.description : '',
      category,
      aliases: Array.isArray(def.search_aliases) ? def.search_aliases.filter((s): s is string => typeof s === 'string') : [],
      ...(Object.keys(inputLabels).length > 0 ? { inputLabels } : {}),
      inputs,
      outputs,
    });
  }
  return { nodes, partial };
}

export async function fetchNodes(signal?: AbortSignal) {
  // V3 object_info identifies a custom-node pack by its installed directory.
  const pack = new URL(import.meta.url).pathname.match(/\/extensions\/([^/]+)\/main\.js$/)?.[1];
  if (!pack) throw new ApiError('schema');
  const moduleName = `custom_nodes.${decodeURIComponent(pack)}`;
  return nodeCatalog(await getJson('/object_info', signal, 'no-store'), moduleName);
}
