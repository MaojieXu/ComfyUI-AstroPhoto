import { computed, defineComponent, nextTick, onScopeDispose, shallowRef } from 'vue';
import Button from '@comfyorg/design-system/button/Button';
import PopoverContent from '@comfyorg/design-system/popover/PopoverContent';
import TabList from '@comfyorg/design-system/tab/TabList';
import Tab from '@comfyorg/design-system/tab/Tab';
import { PopoverRoot, PopoverTrigger } from 'reka-ui';
import { useI18n } from 'vue-i18n';
import { NodeCatalogView } from '../nodes/NodeCatalogView';
import AssetsPanel from '../assets/AssetsPanel.vue';
import type { FrontendBundle } from '../../bundles/types';
import { SettingsPage } from './SettingsPage';
import { useStorageLifecycle } from '../storage/useStorageLifecycle';
import { fetchStatus } from '../../api/status';
import { useResource } from '../../shared/useResource';
import type { EquipmentSession } from '../equipment/pages/EquipmentPage';
import type { ModuleId } from './moduleRegistry';
import TaskPanel from '../tasks/TaskPanel.vue';
import { canvasBridgeStatus } from '../../host/canvasBridge';
import { McpIndicator } from './McpIndicator';
import type { McpStatus } from '../../api/mcp';
import { useStatusPopover } from '../../shared/useStatusPopover';
const views = ['nodes', 'assets', 'settings'] as const;
type View = (typeof views)[number];
type Props = { equipmentSession: EquipmentSession; bundles: readonly FrontendBundle[] };

export const Sidebar = defineComponent(
    (props: Props) => {
        const { t } = useI18n();
        const storageLifecycle = useStorageLifecycle();
        const selected = shallowRef<View>(props.equipmentSession.current ? 'settings' : 'assets');
        const canvasDetails = useStatusPopover();
        const agentDetails = useStatusPopover();
        const mcpStatus = shallowRef<McpStatus | null>(null);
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
        const nodesHome = shallowRef(0);
        const assetsPanel = shallowRef<InstanceType<typeof AssetsPanel> | null>(null);
        const NodesView = defineComponent(() => {
            return () => (
                <NodeCatalogView active={selected.value === 'nodes'} bundles={props.bundles}
                    homeActivation={nodesHome.value} onRefreshReady={(refresh) => { refreshNodes.value = refresh; }} />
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
                if (view === 'assets' && assetsPanel.value && !preserveAssets) {
                    const home = assetsPanel.value.goHome();
                    if (home !== true && !await home) return;
                }
                if (disposed) return;
                if (view === 'nodes') {
                    nodesVisited.value = true;
                    nodesHome.value += 1;
                }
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
            const storageReady = storageLifecycle.phase.value === 'ready';
            const refreshLabel = t('actions.refresh');
            return (
                <>
                    <header class="ap-sidebar-header">
                        <div class="ap-sidebar-heading">
                            <strong>{t('nav.title')}</strong>
                        </div>
                        {compatibility.value && compatibility.value.state !== 'supported' && (
                            <Button class="ap-native-button ap-status-trigger ap-compatibility-trigger"
                                {...{ type: 'button', title: t('compatibility.' + compatibility.value.state + 'Hint'),
                                    onClick: () => { void select('settings', 'storage'); } }}
                                variant="muted-textonly" size="sm"
                                aria-label={t('compatibility.title') + ': ' + t('compatibility.' + compatibility.value.state + 'Hint')}>
                                <span class="ap-compatibility-icon" data-state={compatibility.value.state} aria-hidden="true">
                                    {compatibility.value.state === 'unsupported' ? '!' : '?'}
                                </span>
                            </Button>
                        )}
                            <McpIndicator onStatus={(status: McpStatus | null) => { mcpStatus.value = status; }} />
                            <div class="ap-agent-canvas-status">
                                <PopoverRoot open={canvasDetails.open.value} onUpdate:open={canvasDetails.setOpen}>
                                    <PopoverTrigger asChild>
                                      <Button class="ap-native-button ap-status-trigger ap-canvas-details" {...{ type: 'button', title: t('canvasBridge.details'), onPointerenter: canvasDetails.enter, onPointerleave: canvasDetails.leave, onFocus: canvasDetails.focus, onBlur: canvasDetails.blur, onClick: canvasDetails.click }} variant="muted-textonly" size="sm" aria-label={t('canvasBridge.details') + ': ' + t(!canvasBridgeStatus.value.connected ? 'canvasBridge.disconnected' : canvasBridgeStatus.value.scope ? 'canvasBridge.connected' : 'canvasBridge.unavailable')}>
                                        <span>{t('canvasBridge.label')}</span>
                                        <span class={['ap-mcp-dot', canvasBridgeStatus.value.connected && canvasBridgeStatus.value.scope ? 'ap-mcp-dot-ready' : 'ap-status-dot-inactive']} aria-hidden="true" />
                                      </Button>
                                    </PopoverTrigger>
                                    <PopoverContent class="ap-canvas-details-panel" align="end" sideOffset={4} onOpenAutoFocus={(event: Event) => event.preventDefault()}
                                        onEscapeKeyDown={canvasDetails.escape} onCloseAutoFocus={(event: Event) => canvasDetails.closeAutoFocus(event, '.ap-canvas-details-panel')}>
                                      <div onPointerenter={canvasDetails.enter} onPointerleave={canvasDetails.leave} onFocusin={canvasDetails.focusIn} onFocusout={canvasDetails.blur}>
                                        <div>{t(!canvasBridgeStatus.value.connected ? 'canvasBridge.disconnected'
                                            : canvasBridgeStatus.value.scope ? 'canvasBridge.connected' : 'canvasBridge.unavailable')}</div>
                                        {canvasBridgeStatus.value.connected && canvasBridgeStatus.value.scope && <div>{t('canvasBridge.target', {
                                            name: canvasBridgeStatus.value.workflow || t('canvasBridge.untitled'),
                                            scope: t('canvasBridge.' + canvasBridgeStatus.value.scope),
                                        })}</div>}
                                        {canvasBridgeStatus.value.connected && canvasBridgeStatus.value.scope &&
                                            (canvasBridgeStatus.value.modified || canvasBridgeStatus.value.editable === false) &&
                                            <div>{[
                                                canvasBridgeStatus.value.modified && t('canvasBridge.unsaved'),
                                                canvasBridgeStatus.value.editable === false && t('canvasBridge.readOnly'),
                                            ].filter(Boolean).join(' · ')}</div>}
                                      </div>
                                    </PopoverContent>
                                </PopoverRoot>
                            </div>
                            <PopoverRoot open={agentDetails.open.value} onUpdate:open={agentDetails.setOpen}>
                                <PopoverTrigger asChild>
                                  <Button class="ap-native-button ap-status-trigger" {...{ type: 'button', onPointerenter: agentDetails.enter, onPointerleave: agentDetails.leave, onFocus: agentDetails.focus, onBlur: agentDetails.blur, onClick: agentDetails.click }} variant="muted-textonly" size="sm" aria-label={t('mcp.agentDetails') + ': ' + t(!mcpStatus.value || mcpStatus.value.status !== 'running' ? 'mcp.unknown' : mcpStatus.value.registrations.length ? 'mcp.registered' : mcpStatus.value.unassociated_registration ? 'mcp.unknown' : 'mcp.notRegistered')}>
                                    <span>Agent</span>
                                    <span class={['ap-mcp-dot', !mcpStatus.value || mcpStatus.value.status !== 'running' ? 'ap-mcp-dot-unknown' : mcpStatus.value.registrations.length ? 'ap-mcp-dot-ready' : mcpStatus.value.unassociated_registration ? 'ap-mcp-dot-unknown' : 'ap-status-dot-inactive']} aria-hidden="true" />
                                  </Button>
                                </PopoverTrigger>
                                <PopoverContent class="ap-canvas-details-panel" align="end" sideOffset={4} onOpenAutoFocus={(event: Event) => event.preventDefault()} onEscapeKeyDown={agentDetails.escape} onCloseAutoFocus={(event: Event) => agentDetails.closeAutoFocus(event, '.ap-canvas-details-panel')}>
                                  <div onPointerenter={agentDetails.enter} onPointerleave={agentDetails.leave} onFocusin={agentDetails.focusIn} onFocusout={agentDetails.blur}>
                                    {mcpStatus.value?.unassociated_registration && !mcpStatus.value.registrations.length && <div>{t('mcp.registrationUnknown')}</div>}
                                    <div>{t('mcp.lastAgent')}</div>
                                    <div>{(() => {
                                        const canvas = canvasBridgeStatus.value;
                                        if (!mcpStatus.value || mcpStatus.value.status !== 'running' || !canvas.sessionId || !canvas.targetId)
                                            return t('mcp.unknown');
                                        const change = mcpStatus.value.canvas_changes.find(item => item.session_id === canvas.sessionId && item.target_id === canvas.targetId);
                                        return change ? change.role || t('mcp.unknownAgent') : t('mcp.noAgentAction');
                                    })()}</div>
                                  </div>
                                </PopoverContent>
                            </PopoverRoot>
                            <Button
                                class="ap-native-button ap-refresh-button"
                                {...{ type: 'button', title: refreshLabel, onClick: () => {
                                    canvasDetails.setOpen(false);
                                    const ready = storageLifecycle.phase.value === 'ready';
                                    void storageLifecycle.refresh(true);
                                    if (!ready) return;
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
                                <Tab key={view} value={view} class="ap-native-button"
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
                    <TaskPanel lifecycle={storageLifecycle} enabled={storageReady || storageLifecycle.phase.value === 'resetting'}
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
