/** Rules that keep the English and Chinese interface dictionaries in step. */

export type Catalog = Record<string, unknown>;

export type CatalogPair = { name: string; en: Catalog; zh: Catalog };

/** Values both dictionaries may share: technical names, units and formats. */
export const SHARED_VALUES: ReadonlySet<string> = new Set([
  '1/2', '1/4', '1/8', '1/16', 'APASS', 'B', 'CFA', 'ComfyUI', 'Drizzle', 'FWHM', 'G', 'Gaia', 'Hα', 'ISO', 'L',
  'Lanczos2', 'Lanczos3', 'Lanczos4', 'NOMAD', 'OIII', 'R', 'RBF', 'Rec. 2020', 'SII', 'Siril', 'Turbo',
  'k-MAD', 'sRGB', '{scope} · {name}',
]);

const PLACEHOLDER = /\{(\w+)\}/g;
const LITERAL_KEY = /\bt\(\s*['"]([\w.]+)['"](?=\s*[,)])/g;

/** Flattens a dictionary into dotted keys; scalars and arrays become leaves. */
export function messageLeaves(value: Catalog): Map<string, string> {
  const leaves = new Map<string, string>();
  const walk = (entry: Catalog, prefix: string) => {
    for (const [key, nested] of Object.entries(entry)) {
      if (nested && typeof nested === 'object' && !Array.isArray(nested))
        walk(nested as Catalog, `${prefix}${key}.`);
      else leaves.set(`${prefix}${key}`, String(nested));
    }
  };
  walk(value, '');
  return leaves;
}

/** Interface keys requested by literal translation calls in one source file. */
export function sourceKeys(source: string): string[] {
  return [...source.matchAll(LITERAL_KEY)].map(match => match[1]);
}

function placeholders(value: string): string {
  return [...value.matchAll(PLACEHOLDER)].map(match => match[1]).sort().join(',');
}

/** Keys, text and placeholders that make one translated pair unusable. */
export function catalogProblems({ name, en, zh }: CatalogPair): string[] {
  const english = messageLeaves(en);
  const chinese = messageLeaves(zh);
  const problems: string[] = [];
  for (const key of english.keys())
    if (!chinese.has(key)) problems.push(`${name}.${key} has no Chinese text`);
  for (const key of chinese.keys())
    if (!english.has(key)) problems.push(`${name}.${key} has no English source`);
  for (const [key, value] of english) {
    if (!value.trim()) problems.push(`${name}.${key} is empty in English`);
    const translated = chinese.get(key);
    if (translated === undefined) continue;
    if (!translated.trim()) problems.push(`${name}.${key} is empty in Chinese`);
    else if (placeholders(value) !== placeholders(translated))
      problems.push(`${name}.${key} keeps different placeholders`);
    else if (translated === value && !SHARED_VALUES.has(value))
      problems.push(`${name}.${key} repeats the English text`);
  }
  return problems;
}

/** Keys the sources request that a dictionary does not define. */
export function coverageProblems(
  english: ReadonlyMap<string, string>,
  chinese: ReadonlyMap<string, string>,
  keys: Iterable<string>,
): string[] {
  const problems: string[] = [];
  for (const key of keys) {
    if (!english.has(key)) problems.push(`${key} is used but has no English text`);
    if (!chinese.has(key)) problems.push(`${key} is used but has no Chinese text`);
  }
  return problems;
}
