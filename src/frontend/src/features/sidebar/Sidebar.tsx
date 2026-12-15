import { computed, defineComponent, nextTick, onScopeDispose, shallowRef } from 'vue';
import Button from '@comfyorg/design-system/button/Button';
import TabList from '@comfyorg/design-system/tab/TabList';
import Tab from '@comfyorg/design-system/tab/Tab';
import { useI18n } from 'vue-i18n';
import { NodeCatalogView } from '../nodes/NodeCatalogView';
import { hasImportSession } from '../assets/importSession';
import AssetsPanel from '../assets/AssetsPanel.vue';
import type { FrontendBundle } from '../../bundles/types';
import { SettingsPage } from './SettingsPage';
import { useStorageLifecycle } from '../storage/useStorageLifecycle';
import { fetchStatus } from '../../api/status';
import { useResource } from '../../shared/useResource';
import type { EquipmentSession } from '../equipment/pages/EquipmentPage';
import type { ModuleId } from './moduleRegistry';
import TaskPanel from '../tasks/TaskPanel.vue';
import { McpIndicator } from './McpIndicator';
import { postDiagnosticReport } from '../../api/failureReporting';
const views = ['nodes', 'assets', 'settings'] as const;
type View = (typeof views)[number];
type Props = { equipmentSession: EquipmentSession; bundles: readonly FrontendBundle[] };

export const Sidebar = defineComponent(
    (props: Props) => {
        const { t } = useI18n();
        const storageLifecycle = useStorageLifecycle();
        const selected = shallowRef<View>(props.equipmentSession.current && !hasImportSession() ? 'settings' : 'assets');
        const { resource: statusResource, refresh: refreshStatus } = useResource(fetchStatus, true);
        const compatibility = computed(() => statusResource.value.state === 'ready' ? statusResource.value.data.compatibility : null);
        const equipmentGuard = shallowRef<(() => Promise<boolean>) | null>(null);
        let confirmationPending = false;
        let disposed = false;
        onScopeDispose(() => {
            disposed = true;
        });
        // Defer all domain requests until the corresponding view has been visited.
        const nodesVisited = shallowRef(false);
        const assetsVisited = shallowRef(selected.value === 'assets');
        const settingsVisited = shallowRef(selected.value === 'settings');
        const settingsModule = shallowRef<ModuleId | null>(props.equipmentSession.current ? 'equipment' : null);
        const assetsPanel = shallowRef<InstanceType<typeof AssetsPanel> | null>(null);
        const NodesView = defineComponent(() => {
            return () => (
                <NodeCatalogView active={selected.value === 'nodes'} bundles={props.bundles}
                    onRefreshReady={(refresh) => { refreshNodes.value = refresh; }} />
            );
        });
        const refreshNodes = shallowRef<() => void>();
        const settingsRefresh = shallowRef(0);
        async function select(view: View, module: ModuleId | null = null, preserveAssets = false) {
            const previous = selected.value;
            if (confirmationPending) return;
            const guard = previous === 'settings' ? equipmentGuard.value : null;
            confirmationPending = true;
            try {
                if (guard && !await guard()) return;
                if (disposed) return;
                if (view === 'assets' && assetsPanel.value && !preserveAssets && (previous === 'assets' || !hasImportSession())) {
                    const home = assetsPanel.value.goHome();
                    if (home !== true && !await home) return;
                }
                if (disposed) return;
                if (view === 'nodes') nodesVisited.value = true;
                if (view === 'assets') assetsVisited.value = true;
                if (view === 'settings') {
                    if (settingsVisited.value && previous !== 'settings') settingsRefresh.value += 1;
                    settingsVisited.value = true;
                    settingsModule.value = module;
                }
                selected.value = view;
            } finally {
                confirmationPending = false;
            }
        }
        return () => {
            const active = selected.value;
            const storageReady = storageLifecycle.ready.value;
            const refreshLabel = t('actions.refresh');
            return (
                <>
                    <header class="ap-sidebar-header">
                        <div class="ap-sidebar-heading">
                            <strong>{t('nav.title')}</strong>
                        </div>
                        {compatibility.value && compatibility.value.state !== 'supported' && (
                            <Button class="ap-status-trigger ap-compatibility-trigger"
                                {...{ type: 'button', title: t('compatibility.' + compatibility.value.state + 'Hint'),
                                    onClick: () => { void select('settings', 'storage'); } }}
                                variant="muted-textonly" size="sm"
                                aria-label={t('compatibility.title') + ': ' + t('compatibility.' + compatibility.value.state + 'Hint')}>
                                <span class="ap-compatibility-icon" data-state={compatibility.value.state} aria-hidden="true">
                                    {compatibility.value.state === 'unsupported' ? '!' : '?'}
                                </span>
                            </Button>
                        )}
                            <McpIndicator />
                            <Button
                                class="ap-refresh-button"
                                {...{ type: 'button', title: refreshLabel, onClick: async () => {
                                    postDiagnosticReport('/astrophoto/v1/diagnostics/sidebar-refresh', {});
                                    const wasReady = storageLifecycle.ready.value;
                                    await storageLifecycle.refresh(true);
                                    if (disposed || !wasReady || !storageLifecycle.ready.value) return;
                                    refreshNodes.value?.();
                                    assetsPanel.value?.refresh();
                                    settingsRefresh.value += 1;
                                    void refreshStatus();
                                } }}
                                variant="muted-textonly"
                                size="icon"
                                aria-label={refreshLabel}
                            >
                                <i class="icon-[lucide--refresh-cw]" aria-hidden="true" />
                            </Button>
                    </header>
                    <div class="ap-tab-scroll">
                        <TabList modelValue={active} onUpdate:modelValue={select} aria-label={t('nav.label')}>
                            {views.map((view) => (
                                <Tab key={view} value={view}
                                    id={`ap-tab-${view}`} aria-controls={`ap-panel-${view}`}
                                    onClick={() => { if (view === active) void select(view); }}>
                                    {t('nav.' + view)}
                                </Tab>
                            ))}
                        </TabList>
                    </div>
                    {views.map((view) => (
                        <section
                            key={view}
                            id={`ap-panel-${view}`}
                            role="tabpanel"
                            aria-labelledby={`ap-tab-${view}`}
                            hidden={active !== view}
                        >
                            {view === 'nodes' ? (
                                nodesVisited.value && <NodesView />
                            ) : view === 'assets' ? (
                                storageReady ? assetsVisited.value && <AssetsPanel ref={assetsPanel} active={active === 'assets'}
                                    openStorage={() => { void select('settings', 'storage'); }} /> :
                                    <div class="ap-scroll">{t('storageLifecycle.assetsUnavailable')}</div>
                            ) : (
                                settingsVisited.value && <SettingsPage equipmentGuard={equipmentGuard}
                                    equipmentSession={props.equipmentSession} bundles={props.bundles}
                                    selectedModule={settingsModule.value} refreshToken={settingsRefresh.value}
                                    storageLifecycle={storageLifecycle}
                                    selectModule={(id) => { settingsModule.value = id; }} />
                            )}
                        </section>
                    ))}
                    <TaskPanel lifecycle={storageLifecycle}
                        onResume={async (id: string) => {
                            await select('assets', null, true);
                            await nextTick();
                            if (!disposed && selected.value === 'assets') await assetsPanel.value?.openTaskImport(id);
                        }} onSettings={() => { void select('settings', 'storage'); }} />
                </>
            );
        };
    },
    { props: ['equipmentSession', 'bundles'] },
);
