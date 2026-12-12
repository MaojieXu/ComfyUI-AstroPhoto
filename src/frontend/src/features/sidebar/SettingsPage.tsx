import { defineComponent, watch } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import { modules, type ModuleId } from './moduleRegistry';
import { Feedback } from '../../shared/Feedback';
import { BackButton } from '../../shared/BackButton';
import { useResource } from '../../shared/useResource';
import { fetchStatus } from '../../api/status';
import { fetchStorage } from '../../api/storage';
import StoragePage from '../storage/StoragePage.vue';
import StorageLifecyclePanel from '../storage/StorageLifecyclePanel.vue';
import type { StorageLifecycleController } from '../storage/useStorageLifecycle';
import type { FrontendBundle } from '../../bundles/types';
import { SoftwarePage } from './SoftwarePage';
import { EquipmentPage, type EquipmentSession, type LeaveGuard } from '../equipment/pages/EquipmentPage';
type Props = {
    equipmentGuard: LeaveGuard;
    equipmentSession: EquipmentSession;
    bundles: readonly FrontendBundle[];
    selectedModule: ModuleId | null;
    selectModule: (id: ModuleId | null) => void;
    refreshToken: number;
    storageLifecycle: StorageLifecycleController;
};

export const SettingsPage = defineComponent(
    (props: Props) => {
        const { t } = useI18n();
        const { resource: status, refresh: refreshStatus } = useResource(fetchStatus, true);
        const { resource: storage, refresh: refreshStorage } = useResource(fetchStorage, true);
        watch(() => props.refreshToken, () => { refreshStatus(); refreshStorage(); });
        watch(() => props.storageLifecycle.phase.value, (phase) => {
            refreshStatus();
            if (phase === 'ready') refreshStorage();
        });
        return () => {
            const { equipmentGuard, equipmentSession, bundles,
                selectedModule: selected, selectModule } = props;
            const statusResource = status.value;
            const storageResource = storage.value;
            const activeModule = selected && selected !== 'equipment' ? selected : null;
            const availability = (id: ModuleId) => {
                if (id === 'storage')
                    return storageResource.state === 'ready' ? 'available' : storageResource.state;
                if ((id === 'equipment' || (id === 'software' && bundles.length > 0)) && statusResource.state !== 'ready')
                    return statusResource.state;
                if (id === 'software')
                    return bundles.length > 0 &&
                        statusResource.state === 'ready' &&
                        statusResource.data.capabilities.software?.available
                        ? 'available'
                        : 'unavailable';
                            return props.storageLifecycle.ready.value && statusResource.state === 'ready'
                                && statusResource.data.capabilities.equipment?.available
                    ? 'available'
                    : 'unavailable';
            };
            return (
                <>
                    <div hidden={selected !== null} class="ap-scroll">
                        {selected === null && statusResource.state === 'error' &&
                            <Feedback error={statusResource.error} retry={refreshStatus} detailsFirst logOnly />}
                        {modules.map((id) => (
                            <button class="ap-module ap-row ap-row-stack" key={id} onClick={() => selectModule(id)}>
                                <strong>{t(`modules.${id}.title`)}</strong>
                                <small>{t(`modules.${id}.description`)}</small>
                                <small>{t(`states.${availability(id)}`)}</small>
                            </button>
                        ))}
                    </div>
                    {selected === 'equipment' &&
                        (props.storageLifecycle.ready.value && statusResource.state === 'ready'
                            && statusResource.data.capabilities.equipment?.available ? (
                            <EquipmentPage
                                guard={equipmentGuard}
                                session={equipmentSession}
                                trainAvailable={Boolean(statusResource.data.capabilities.optical_trains?.available)}
                                onBack={() => selectModule(null)}
                            />
                        ) : (
                            <div class="ap-scroll">
                                <BackButton onBack={() => selectModule(null)} />
                                <h2>{t('modules.equipment.title')}</h2>
                                {statusResource.state === 'error' ? (
                                    <Feedback error={statusResource.error} retry={refreshStatus} logOnly />
                                ) : (
                                    <p role="status">
                                        {t(
                                            statusResource.state === 'loading'
                                                ? 'states.loading'
                                                : 'equipment.unavailable',
                                        )}
                                        {statusResource.state === 'ready' &&
                                            statusResource.data.capabilities.equipment?.reason && (
                                                <>
                                                    {' '}
                                                    · <code>{statusResource.data.capabilities.equipment.reason}</code>
                                                </>
                                            )}
                                    </p>
                                )}
                                <Button variant="secondary" size="md" {...{ type: 'button', onClick: refreshStatus }}>
                                    {t('actions.refresh')}
                                </Button>
                            </div>
                        ))}
                    {activeModule === 'software' && (
                        <div class="ap-scroll">
                            <SoftwarePage bundles={bundles} onBack={() => selectModule(null)} />
                        </div>
                    )}
                    {activeModule && activeModule !== 'software' && (
                        <div class={activeModule === 'storage' ? 'ap-scroll ap-storage-detail' : 'ap-scroll'}>
                            <div class="ap-page-heading">
                                <BackButton onBack={() => selectModule(null)} />
                                <h2>{t('modules.' + String(activeModule) + '.title')}</h2>
                            </div>
                            {activeModule !== 'storage' && (
                                <>
                                    <p>{t('modules.' + String(activeModule) + '.description')}</p>
                                    <p>{t('states.' + availability(activeModule))}</p>
                                </>
                            )}
                            {activeModule === 'storage' && (
                                <>
                                    <StorageLifecyclePanel controller={props.storageLifecycle} showReset={false} />
                                    {props.storageLifecycle.ready.value &&
                                        <StoragePage resource={storageResource} refresh={refreshStorage} />}
                                </>
                            )}
                        </div>
                    )}
                </>
            );
        };
    },
    {
        props: [
            'equipmentGuard',
            'equipmentSession',
            'bundles',
            'selectedModule',
            'selectModule',
            'refreshToken',
            'storageLifecycle',
        ],
    },
);
