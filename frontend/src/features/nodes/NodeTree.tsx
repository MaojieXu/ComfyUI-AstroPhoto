import { defineComponent, shallowRef, watch } from 'vue';
import Button from '@comfyorg/design-system/button/Button';
import Tree from '@comfyorg/design-system/tree/Tree';
import TreeItem from '@comfyorg/design-system/tree/TreeItem';
import type { NodeCard } from '../../api/nodes';
import { NodeHoverPreview } from './NodeHoverPreview';

type Folder = { kind: 'folder'; key: string; label: string; children: Entry[] };
type Leaf = { kind: 'node'; key: string; label: string; node: NodeCard; bookmarkPath: string };
type Entry = Folder | Leaf;

export function buildNodeTree(nodes: (NodeCard & { bookmarkPath?: string })[], compare?: (a: string, b: string) => number, categoryLabel: (label: string) => string = label => label) {
    const root: Entry[] = [];
    const folders = new Map<string, Folder>();
    for (const node of nodes) {
        let children = root;
        let path = '';
        const segments = node.bookmarkPath === undefined ? node.category.split('/').filter(Boolean) : node.bookmarkPath.split('/').slice(0, -1);
        if (node.bookmarkPath === undefined && segments[0] === 'AstroPhoto') segments.shift();
        for (const label of segments) {
            path += `/${label}`;
            let folder = folders.get(path);
            if (!folder) {
                folder = { kind: 'folder', key: path, label: categoryLabel(label), children: [] };
                folders.set(path, folder);
                children.push(folder);
            }
            children = folder.children;
        }
        const bookmarkPath = node.bookmarkPath ?? node.id;
        children.push({ kind: 'node', key: bookmarkPath, label: node.title, node, bookmarkPath });
    }
    if (compare) {
        const sortEntries = (entries: Entry[]) => entries.sort((a, b) => compare(a.label, b.label));
        sortEntries(root);
        for (const folder of folders.values()) sortEntries(folder.children);
    }
    const numbered = (entry: Entry) => entry.kind === 'folder' && /^\d{2} /.test(entry.key.split('/').at(-1) ?? '');
    for (const entries of [root, ...Array.from(folders.values(), folder => folder.children)]) {
        const ordered = entries.filter(numbered).sort((a, b) => a.key.localeCompare(b.key));
        let index = 0;
        for (const [position, entry] of entries.entries()) {
            if (numbered(entry)) entries[position] = ordered[index++];
        }
    }
    return root;
}

interface TreeProps {
    entries: Entry[];
    label: string;
    isExpanded: (path: string) => boolean;
    setExpanded: (path: string, open: boolean) => void;
    selectNode: (id: string, trigger: HTMLElement) => void;
    startDrag: (data: DataTransfer, id: string) => boolean;
    previewEnabled: boolean;
    isBookmarked: (path: string) => boolean;
    toggleBookmark: (id: string, path: string, trigger: HTMLElement) => void;
    bookmarkPending: boolean;
    bookmarkLabel: (bookmarked: boolean) => string;
}

const NodeRow = defineComponent((props: TreeProps & { entry: Leaf }) => {
    const anchor = shallowRef<HTMLElement | null>(null);
    let dragging = false;
    watch(() => props.previewEnabled, enabled => { if (!enabled) anchor.value = null; });
    return () => {
        const { entry, isBookmarked, bookmarkLabel } = props;
        return <div class="ap-tree-leaf" onPointerenter={event => {
            if (event.pointerType === 'mouse' && props.previewEnabled && !dragging) anchor.value = event.currentTarget as HTMLElement;
        }} onPointerleave={() => { anchor.value = null; }}>
            <span class="ap-node-drag" draggable onDragstart={event => {
                dragging = !!event.dataTransfer && props.startDrag(event.dataTransfer, entry.node.id);
                if (!dragging) event.preventDefault();
                anchor.value = null;
            }} onDragend={() => { dragging = false; }}>
                <svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true"><path stroke="currentColor" stroke-linecap="round" stroke-width="1.3" d="m11.2667 10.45-.0842.3156c-.143.5363-.6286.9094-1.18362.9094H4.6945c-.80486 0-1.39102-.7629-1.18364-1.5406l1.30667-4.90002c.143-.53625.62865-.90937 1.18364-.90937h5.46393c.7243 0 1.2518.68663 1.0652 1.38652l-.0301.11275M15.35 8.00001h-4.9m-6.73748 0H.65002" /></svg>
                <span>{entry.label}</span>
            </span>
            <Button class="ap-native-button ap-tree-bookmark" variant="muted-textonly" size="icon-sm"
                aria-label={bookmarkLabel(isBookmarked(entry.bookmarkPath))} aria-pressed={isBookmarked(entry.bookmarkPath)} disabled={props.bookmarkPending}
                {...{ type: 'button', draggable: false, title: bookmarkLabel(isBookmarked(entry.bookmarkPath)), onClick: (event: MouseEvent) => {
                    event.stopPropagation(); anchor.value = null;
                    props.toggleBookmark(entry.node.id, entry.bookmarkPath, event.currentTarget as HTMLElement);
                }, onKeydown: (event: KeyboardEvent) => event.stopPropagation() }}>
                <i class={isBookmarked(entry.bookmarkPath) ? 'pi pi-bookmark-fill' : 'pi pi-bookmark'} aria-hidden="true" />
            </Button>
            {props.previewEnabled && anchor.value && <NodeHoverPreview anchor={anchor.value} node={entry.node} dismiss={() => { anchor.value = null; }} />}
        </div>;
    };
}, { props: ['entry', 'entries', 'label', 'isExpanded', 'setExpanded', 'selectNode', 'startDrag', 'previewEnabled', 'isBookmarked', 'toggleBookmark', 'bookmarkPending', 'bookmarkLabel'] });

export function NodeTree(props: TreeProps) {
    const folders: Folder[] = [];
    const collect = (entries: Entry[]) => entries.forEach(entry => { if (entry.kind === 'folder') { folders.push(entry); collect(entry.children); } });
    collect(props.entries);
    const expanded = folders.filter(folder => props.isExpanded(folder.key)).map(folder => `folder:${folder.key}`);
    return <Tree class="ap-node-tree" aria-label={props.label} items={props.entries} expanded={expanded}
        getKey={(entry: Entry) => `${entry.kind}:${entry.key}`}
        getChildren={(entry: Entry) => entry.kind === 'folder' ? entry.children : undefined}
        onUpdate:expanded={(keys: string[]) => {
            for (const folder of folders) {
                const open = keys.includes(`folder:${folder.key}`);
                if (props.isExpanded(folder.key) !== open) props.setExpanded(folder.key, open);
            }
        }}>
        {{ default: ({ flattenItems }: { flattenItems: { value: Entry; level: number }[] }) => flattenItems.map(({ value: entry, level }) =>
            <TreeItem key={`${entry.kind}:${entry.key}`} value={entry} level={level} aria-label={entry.label}
                class={entry.kind === 'folder' ? 'ap-tree-folder' : 'ap-tree-item-leaf'}
                onSelect={(event: Event) => {
                    if (entry.kind === 'node') {
                        const target = event.currentTarget as HTMLElement;
                        props.selectNode(entry.node.id, target.closest<HTMLElement>('[role=treeitem]') ?? target);
                    } else if ((event as CustomEvent).detail?.originalEvent instanceof KeyboardEvent) {
                        props.setExpanded(entry.key, !props.isExpanded(entry.key));
                    }
                }}
                onClick={() => { if (entry.kind === 'folder') props.setExpanded(entry.key, !props.isExpanded(entry.key)); }}>
                {{ default: () => entry.kind === 'folder' ? <><i class="icon-[lucide--folder]" aria-hidden="true" /><span class="ap-tree-folder-label">{entry.label}</span></> : <NodeRow {...props} entry={entry} /> }}
            </TreeItem>) }}
    </Tree>;
}

NodeTree.inheritAttrs = false;
