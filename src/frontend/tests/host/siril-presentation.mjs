import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { chromium } from 'playwright';

const { COMFYUI_TEST_URL: url } = process.env;
assert(url && ['localhost', '127.0.0.1'].includes(new URL(url).hostname), 'Use a local ComfyUI test host');
const current = process.argv.includes('--current');
const expectedIds = Object.keys(JSON.parse(await readFile(new URL('../../../astrophoto_software/siril/tests/fixtures/siril_schema.json', import.meta.url), 'utf8'))).sort();
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1440, height: 960 } });
const sidebarButton = page.locator('button').filter({ has: page.locator('.astrophoto-sidebar-icon') });
const tab = page.getByRole('tab', { name: /^(Nodes|节点)$/ });
const languageKey = 'Comfy.Locale';
const renderKey = 'Comfy.VueNodes.Enabled';
let saved;

const text = {
    en: { stage: '02 Basic Processing', group: '01 Geometry and Composition', title: 'Crop Image' },
    zh: { stage: '02 基础处理', group: '01 几何与构图', title: '裁剪图像' },
};

async function ready() {
    await page.waitForFunction(() => window.comfyAPI?.app?.app?.extensionManager?.getSidebarTabs?.()
        .some(entry => entry.id === 'astrophoto.sidebar'), undefined, { timeout: 60000 });
    await page.keyboard.press('Escape');
    await sidebarButton.waitFor({ timeout: 60000 });
}

async function verify(locale, nodes2, commands) {
    const words = text[locale];
    if (!current) {
        await page.evaluate(([language, mode, nextLocale, nextMode]) => {
            const setting = window.comfyAPI.app.app.extensionManager.setting;
            setting.set(language, nextLocale);
            setting.set(mode, nextMode);
        }, [languageKey, renderKey, locale, nodes2]);
        await page.reload();
        await ready();
    }

    await page.keyboard.press('Escape');
    if (!(await tab.isVisible())) await sidebarButton.click();
    await tab.click();
    const catalogTree = page.getByRole('tabpanel', { name: /^(Nodes|节点)$/ }).getByRole('tree');
    const root = catalogTree.getByRole('treeitem', { name: 'Siril', exact: true });
    if (await root.getAttribute('aria-expanded') !== 'true') await root.click();
    const stage = catalogTree.getByRole('treeitem', { name: words.stage, exact: true });
    if (await stage.getAttribute('aria-expanded') !== 'true') await stage.click();
    const group = catalogTree.getByRole('treeitem', { name: words.group, exact: true });
    if (await group.getAttribute('aria-expanded') !== 'true') await group.click();
    await catalogTree.getByRole('treeitem', { name: words.title, exact: true }).waitFor();

    const nativeCategories = await page.evaluate(() => Object.entries(window.LiteGraph.registered_node_types)
        .flatMap(([id, node]) => id.startsWith('AstroPhotoSiril') && node.nodeData
            ? [[id, node.nodeData.category]] : []));
    const byId = new Map(nativeCategories);
    assert.deepEqual([...byId.keys()].sort(), expectedIds);
    for (const command of commands) {
        assert.equal(byId.get(command.node_id), locale === 'zh' ? 'AstroPhoto/Siril/' + command.category_zh : command.category);
    }
    if (await tab.isVisible()) await sidebarButton.click();

    const restored = await page.evaluate(async () => {
        const app = window.comfyAPI.app.app;
        const crop = window.LiteGraph.createNode('AstroPhotoSiril_crop');
        const custom = window.LiteGraph.createNode('AstroPhotoSiril_crop');
        crop.id = 1;
        custom.id = 2;
        crop.pos = [350, 225];
        custom.pos = [750, 225];
        custom.title = 'Keep my custom title';
        crop.widgets.find(widget => widget.name === 'rectangle').value = '[0, 0, 20, 20]';
        await app.loadGraphData({
            last_node_id: 2, last_link_id: 0, nodes: [crop.serialize(), custom.serialize()],
            links: [], groups: [], config: {}, extra: {}, version: 0.4,
        });
        app.canvas.ds.scale = 1;
        app.canvas.ds.offset = [0, 0];
        app.canvas.setDirty(true, true);
        const definition = window.LiteGraph.registered_node_types.AstroPhotoSiril_crop.nodeData;
        return { category: definition.category, displayName: definition.display_name };
    });

    const nodes = await page.evaluate(() => window.comfyAPI.app.app.rootGraph.nodes.map(node => ({
        title: node.title,
        rectangle: node.widgets.find(widget => widget.name === 'rectangle')?.value,
        paths: node.outputs.map(output => output.type),
        saved: node.serialize().widgets_values,
    })));
    assert.equal(restored.displayName, words.title);
    assert.ok(restored.category.endsWith('/' + words.group), restored.category);
    assert.equal(nodes[0].title, words.title);
    assert.deepEqual(JSON.parse(nodes[0].rectangle), [0, 0, 20, 20]);
    assert.deepEqual(nodes[0].paths, ['IMAGE_PATH', 'FOLDER_PATH']);
    assert.equal(nodes[1].title, 'Keep my custom title');
    assert.equal(nodes[0].saved.length, nodes[1].saved.length);
    console.log(`PASS ${locale} ${nodes2 ? 'Nodes 2.0' : 'classic'} categories, crop rectangle and workflow title persistence`);
}

try {
    const info = await (await page.request.get(new URL('/object_info', url).href)).json();
    const defs = Object.values(info).filter(node => node.name.startsWith('AstroPhotoSiril'));
    assert.deepEqual(defs.map(node => node.name).sort(), expectedIds);
    assert.ok(defs.every(node => !node.display_name.startsWith('Siril · ') && node.description));
    const response = await page.request.get(new URL('/astrophoto/v1/software/siril/commands', url).href,
        { headers: { 'X-AstroPhoto-Local': '1' } });
    assert.ok(response.ok(), 'Siril command catalogue must be available on the local host');
    const { commands } = await response.json();
    assert.deepEqual(commands.map(command => command.node_id).sort(), expectedIds);
    await page.goto(url);
    await ready();
    saved = await page.evaluate(keys => keys.map(key => window.comfyAPI.app.app.extensionManager.setting.get(key)),
        [languageKey, renderKey]);
    if (current) {
        await verify(String(saved[0]).startsWith('zh') ? 'zh' : 'en', Boolean(saved[1]), commands);
    } else {
        for (const locale of ['en', 'zh']) {
            for (const nodes2 of [false, true]) await verify(locale, nodes2, commands);
        }
    }
} finally {
    if (saved && !current) {
        await page.evaluate(([language, mode, values]) => {
            const setting = window.comfyAPI.app.app.extensionManager.setting;
            setting.set(language, values[0]);
            setting.set(mode, values[1]);
        }, [languageKey, renderKey, saved]).catch(() => {});
    }
    await browser.close();
}
