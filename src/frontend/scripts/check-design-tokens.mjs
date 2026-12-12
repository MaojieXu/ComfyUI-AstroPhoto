import { readFile, readdir, writeFile } from 'node:fs/promises';
import { join, relative } from 'node:path';

const root = new URL('../../../', import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1');
const roots = ['src/frontend/src', 'src/astrophoto_software/siril/frontend'];
const skip = new Set(['node_modules', 'vendor', 'dist']);
const baselinePath = join(root, 'src/frontend/scripts/design-tokens-baseline.json');
const write = process.argv.includes('--write-baseline');

const SPACING = new Set([0, 1, 2, 4, 8, 12, 16, 20, 24, 32, 44, 64, 72, 96, 128, 176, 192, 200, 320, 640]);
const FONT = new Set([9, 10, 11, 12, 13, 14, 15, 16, 18]);
const RADIUS = new Set([4, 6, 8, 12, 16, 18, 50]);
const SPACING_PROPS = /^(padding|margin|gap|row-gap|column-gap)(-|$)/;

const files = [];
async function walk(directory) {
  for (const entry of await readdir(directory, { withFileTypes: true })) {
    if (skip.has(entry.name)) continue;
    const path = join(directory, entry.name);
    if (entry.isDirectory()) await walk(path);
    else if (entry.name.endsWith('.css') || entry.name.endsWith('.vue')) files.push(path);
  }
}
for (const directory of roots) await walk(join(root, directory));

function styleBlocks(text) {
  const blocks = [];
  const pattern = /<style[^>]*>([\s\S]*?)<\/style>/g;
  let match;
  while ((match = pattern.exec(text))) blocks.push(match[1]);
  return blocks;
}

const counts = new Map();
const samples = new Map();
function push(file, line, rule, detail) {
  const key = `${file}|${rule}`;
  counts.set(key, (counts.get(key) ?? 0) + 1);
  if (!samples.has(key)) samples.set(key, `${file}:${line} ${detail}`);
}

for (const path of files) {
  const name = relative(root, path).replace(/\\/g, '/');
  const source = await readFile(path, 'utf8');
  const css = path.endsWith('.vue') ? styleBlocks(source).join('\n') : source;

  css.split('\n').forEach((line, index) => {
    const number = index + 1;
    if (line.trim().startsWith('/*') || line.trim().startsWith('*')) return;
    if (/ap-native-(button|input|search)/.test(line)) push(name, number, 'escape-class', '豁免类 ap-native-*');
    if (/^\s*(button|input|select|textarea)\s*[{,:]/.test(line)) push(name, number, 'global-selector', '全局元素选择器');
    if (/(?<!var\()#[0-9a-fA-F]{3,8}\b/.test(line) && !/url\(|data:image/.test(line)) push(name, number, 'literal-color', '硬编码颜色');
    if (/\b\d*\.?\d+(rem|em)\b/.test(line) && !/letter-spacing/.test(line)) push(name, number, 'rem-em', 'rem/em 尺寸');

    const declaration = /([a-z-]+)\s*:\s*([^;{}]+)/g;
    let match;
    while ((match = declaration.exec(line))) {
      const [, property, value] = match;
      if (/var\(|calc\(|url\(|inherit|initial|unset|auto|none|currentColor|transparent/.test(value)) continue;
      const numbers = [...value.matchAll(/(\d+(?:\.\d+)?)px/g)].map(item => Number(item[1]));
      if (property === 'font-size') {
        for (const size of numbers) if (!FONT.has(size)) push(name, number, 'font-size', `font-size ${size}px 不在档位`);
      } else if (property.startsWith('border-radius')) {
        for (const size of numbers) if (!RADIUS.has(size)) push(name, number, 'border-radius', `border-radius ${size}px 不在档位`);
      } else if (SPACING_PROPS.test(property)) {
        for (const size of numbers) if (!SPACING.has(size)) push(name, number, 'spacing', `${property} ${size}px 不在档位`);
      }
    }
  });
}

if (write) {
  const baseline = Object.fromEntries([...counts].sort(([a], [b]) => a.localeCompare(b)));
  await writeFile(baselinePath, JSON.stringify(baseline, null, 2) + '\n', 'utf8');
  console.log(`已写入基线：${Object.keys(baseline).length} 组，共 ${[...counts.values()].reduce((sum, value) => sum + value, 0)} 处`);
  process.exit(0);
}

const baseline = JSON.parse(await readFile(baselinePath, 'utf8'));
const regressions = [];
const improvements = [];
for (const [key, count] of counts) {
  const allowed = baseline[key] ?? 0;
  if (count > allowed) regressions.push(`${key} 实测 ${count} 处，基线允许 ${allowed} 处；例如 ${samples.get(key)}`);
  else if (count < allowed) improvements.push(`${key} ${allowed} → ${count}`);
}
for (const [key, allowed] of Object.entries(baseline)) {
  if (!counts.has(key)) improvements.push(`${key} ${allowed} → 0`);
}

if (regressions.length) {
  console.error(`发现 ${regressions.length} 组超出基线的样式问题：`);
  for (const line of regressions) console.error('  ' + line);
  process.exit(1);
}
console.log(`PASS 检查 ${files.length} 个样式文件，未超出基线`);
if (improvements.length) {
  console.log(`以下项目已低于基线，可下调 design-tokens-baseline.json：`);
  for (const line of improvements) console.log('  ' + line);
}
