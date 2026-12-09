import { computed, defineComponent, nextTick, onScopeDispose, ref, shallowRef, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import type { NodeCatalog } from './api';
import { ApiError } from '../../api/client';
import type { Resource } from '../../shared/useResource';
import { SearchField } from '../../shared/SearchField';
import { SearchOptions } from '../../shared/SearchOptions';
import { useStoredChoice } from '../../shared/useStoredChoice';
import { Feedback } from '../../shared/Feedback';
import { createCanvasNode } from '../../host/canvas';
import { notifyHost } from '../../host/notify';
import { errorText } from '../../i18n/errorText';
import { attachCanvasDrop } from '../../host/dragDrop';
import { buildNodeTree, NodeTree } from './NodeTree';
import { bookmarkSetting, readNodeBookmarks, readPersistedNodeBookmarks, setNodeBookmark } from '../../host/nodeBookmarks';
import { app } from '../../host/comfy';

import { localizeNodeCard, loadNodeTranslations, nodeCategoryLabel } from '../../i18n/nodeDefinitions';

const sortOrders = ['original', 'alphabetical'] as const;

type Props = { active: boolean; resource: Resource<NodeCatalog>; refresh: () => void };

export const NodesPage = defineComponent(
    (props: Props) => {
        const { t, locale } = useI18n();
        const query = ref('');
        const expanded = shallowRef(new Set<string>());
        const collapsedMatches = shallowRef(new Set<string>());
        const selectedCategories = shallowRef<string[]>([]);
        const [order, setOrder] = useStoredChoice('AstroPhoto.Nodes.Sort', sortOrders);
        const bookmarks = shallowRef(readNodeBookmarks());
        const bookmarkPending = ref(false);
        let bookmarkRead = 0;
        const nodes = computed(() => props.resource.state === 'ready' ? props.resource.data.nodes.map(node => localizeNodeCard(node, locale.value)) : []);
        const byId = computed(() => new Map(nodes.value.map(node => [node.id, node])));
        let disposed = false;
        const canvasIssue = shallowRef<ApiError | null>(null);
        const allows = (id: string) => !disposed && props.active && byId.value.has(id);
        const showNodeFeedback = (error: unknown | null) => {
            if (error === null) {
                canvasIssue.value = null;
                notifyHost('success', t('nodes.created'), {}, { area: 'nodes', key: 'create-node' });
                return;
            }
            if (error instanceof ApiError) {
                canvasIssue.value = error;
                return;
            }
            const code = error instanceof Error ? error.message : '';
            const reasons: Record<string, string> = {
                CANVAS_UNAVAILABLE: 'state_conflict',
                CANVAS_UNSUPPORTED: 'state_conflict',
                NODE_NOT_REGISTERED: 'lookup_missing',
                INVALID_DRAG: 'validate_input',
                INVALID_POSITION: 'validate_input',
                GRAPH_ADD_FAILED: 'write_failed',
            };
            const known = Object.hasOwn(reasons, code);
            canvasIssue.value = new ApiError(known ? code : 'unexpected', undefined, undefined, undefined, undefined,
                undefined, 'create_canvas_node', known ? reasons[code] : 'handler_exception');
        };
        const drag = attachCanvasDrop(allows, showNodeFeedback);
        onScopeDispose(() => { disposed = true; drag.dispose(); });
        const searchField = shallowRef<{ focus: () => void } | null>(null);
        const handleSearch = (value: string) => {
            query.value = value;
            collapsedMatches.value = new Set();
        };
        watch(
            () => props.active,
            (active, _, onCleanup) => {
                if (!active) return;
                void loadNodeTranslations();
                const sync = async () => {
                    if (bookmarkPending.value) return;
                    const read = ++bookmarkRead;
                    try {
                        const next = await readPersistedNodeBookmarks();
                        if (read === bookmarkRead) {
                            bookmarks.value = next;
                        }
                    } catch { /* Keep the last observed value until the next refresh. */ }
                };
                const hostChanged = () => {
                    if (bookmarkPending.value) return;
                    bookmarkRead++;
                    bookmarks.value = readNodeBookmarks();
                };
                void sync();
                app.ui.settings.addEventListener(`${bookmarkSetting}.change`, hostChanged);
                window.addEventListener('focus', sync);
                window.addEventListener('online', sync);
                onCleanup(() => {
                    bookmarkRead++;
                    app.ui.settings.removeEventListener(`${bookmarkSetting}.change`, hostChanged);
                    window.removeEventListener('focus', sync);
                    window.removeEventListener('online', sync);
                });
            },
            { immediate: true },
        );
        watch(
            [() => props.active, () => props.resource],
            () => drag.cancel(),
            { flush: 'sync' },
        );
        async function toggleBookmark(id: string, path: string, trigger: HTMLElement) {
            if (!allows(id) || bookmarkPending.value) return;
            bookmarkRead++;
            bookmarkPending.value = true;
            const authorizedResource = props.resource;
            try {
                await setNodeBookmark(path, !bookmarks.value.includes(path),
                    () => props.resource === authorizedResource && allows(id),
                    persisted => { if (!disposed) bookmarks.value = persisted; });
            } catch (error) {
                const code = error instanceof ApiError &&
                    (error.code === 'bookmarkUnsupported' || error.code === 'bookmarkUnverified') ? error.code : 'bookmark';
                notifyHost('error', errorText(t, code), {}, { area: 'nodes', key: code, errorCode: code });
            } finally {
                bookmarkPending.value = false;
                await nextTick();
                if (!disposed && props.active && document.activeElement === document.body) {
                    if (trigger.isConnected) trigger.focus({ preventScroll: true });
                    else searchField.value?.focus();
                }
            }
        }

        return () => {
            const { active, resource, refresh } = props;
            const categories = [...new Set(nodes.value.map((node) => node.category))];
            const enabledCategories = categories.filter((category) =>
                selectedCategories.value.includes(category),
            );
            const categorySegment = (segment: string) => nodeCategoryLabel(segment, locale.value);
            const categoryLabel = (category: string) =>
                category
                    .split('/')
                    .filter((segment, index) => segment && (index !== 0 || segment !== 'AstroPhoto'))
                    .map(categorySegment)
                    .join(' / ') || t('nodes.uncategorized');
            const search = query.value.trim().toLocaleLowerCase();
            const filtered = nodes.value.filter(
                (node) =>
                    (enabledCategories.length === 0 || enabledCategories.includes(node.category)) &&
                    [
                        node.id,
                        node.title,
                        node.category,
                        categoryLabel(node.category),
                        ...node.aliases,
                        node.description,
                    ]
                        .join(' ')
                        .toLocaleLowerCase()
                        .includes(search),
            );
            const entries = buildNodeTree(
                filtered,
                order.value === 'alphabetical' ? (a, b) => a.localeCompare(b, locale.value) : undefined,
                categorySegment,
            );
            const filteredIds = new Set(filtered.map(node => node.id));
            const favoriteNodes = [...new Set(bookmarks.value)].flatMap((path) => {
                if (path.endsWith('/')) return [];
                const node = byId.value.get(path.slice(path.lastIndexOf('/') + 1));
                return node && filteredIds.has(node.id) ? [{ ...node, bookmarkPath: path }] : [];
            });
            const updateExpansion = (path: string, open: boolean) => {
                const target = search ? collapsedMatches : expanded;
                const next = new Set(target.value);
                if (search ? !open : open) next.add(path);
                else next.delete(path);
                target.value = next;
            };
            const add = (id: string) => {
                if (!allows(id)) return;
                try {
                    createCanvasNode(id);
                    showNodeFeedback(null);
                } catch (error) {
                    showNodeFeedback(error);
                }
            };
            const treeActions = {
                isExpanded: (path: string) => search ? !collapsedMatches.value.has(path) : expanded.value.has(path),
                setExpanded: updateExpansion,
                addNode: add,
                startDrag: drag.start,
                previewEnabled: active,
                isBookmarked: (path: string) => bookmarks.value.includes(path),
                toggleBookmark,
                bookmarkPending: bookmarkPending.value,
                bookmarkLabel: (bookmarked: boolean) => t(bookmarked ? 'nodes.removeBookmark' : 'nodes.addBookmark'),
            };
            return (
                <>
                    {active && canvasIssue.value && <Feedback error={canvasIssue.value}
                        title={canvasIssue.value.code === 'CANVAS_UNSUPPORTED' ? t('nodes.canvasUnsupported') : undefined} />}
                    <div class="ap-search-toolbar" hidden={resource.state !== 'ready'}>
                        <SearchField
                            ref={searchField}
                            label={t('nodes.search')}
                            clearLabel={t('browse.clear')}
                            onSearch={handleSearch}
                        />
                        <SearchOptions
                            icon="filter"
                            label={t('browse.filter')}
                            multiple
                            disabled={categories.length === 0}
                            options={[
                                {
                                    id: 'all',
                                    label: t('browse.allCategories'),
                                    checked: enabledCategories.length === 0,
                                    select: () => (selectedCategories.value = []),
                                },
                                ...categories.map((category) => ({
                                    id: `category:${category}`,
                                    label: categoryLabel(category),
                                    checked: enabledCategories.includes(category),
                                    select: () => {
                                        selectedCategories.value = enabledCategories.includes(category)
                                            ? enabledCategories.filter((value) => value !== category)
                                            : [...enabledCategories, category];
                                    },
                                })),
                            ]}
                        />
                        <SearchOptions
                            icon="sort"
                            label={t('browse.sort')}
                            options={sortOrders.map((value) => ({
                                id: value,
                                label: t(`browse.${value}`),
                                checked: order.value === value,
                                select: () => setOrder(value),
                            }))}
                        />
                    </div>
                    {resource.state === 'loading' && <p role="status">{t('states.loading')}</p>}
                    {resource.state === 'error' && <Feedback error={resource.error} retry={refresh} />}
                    {resource.state === 'ready' && (
                        <>
                            <div class="ap-scroll">
                                {resource.data.partial && <p role="status">{t('nodes.partial')}</p>}
                                <h3 class="ap-bookmarks-heading">{t('nodes.bookmarks')}</h3>
                                {favoriteNodes.length === 0 ? (
                                    <div class="ap-bookmarks-empty">{t('nodes.noBookmarks')}</div>
                                ) : (
                                    <NodeTree
                                        entries={buildNodeTree(favoriteNodes)}
                                        label={t('nodes.bookmarks')}
                                        {...treeActions}
                                    />
                                )}
                                {nodes.value.length === 0 && !resource.data.partial ? (
                                    <p>{t('nodes.empty')}</p>
                                ) : nodes.value.length > 0 && filtered.length === 0 ? (
                                    <p>{t('nodes.noResults')}</p>
                                ) : filtered.length > 0 ? (
                                    <NodeTree
                                        entries={entries}
                                        label={t('nav.nodes')}
                                        {...treeActions}
                                    />
                                ) : null}
                            </div>
                        </>
                    )}

                </>
            );
        };
    },
    { props: ['active', 'resource', 'refresh'] },
);
