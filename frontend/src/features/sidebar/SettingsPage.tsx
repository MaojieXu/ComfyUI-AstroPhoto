import { defineComponent } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import { modules, type ModuleId, capabilityFor } from './moduleRegistry';
import type { AstroStatus } from '../../api/status';
import type { Resource } from '../../shared/useResource';
import { Feedback } from '../../shared/Feedback';
import { BackButton } from '../../shared/BackButton';
import StoragePage from '../storage/StoragePage.vue';
import type { FrontendBundle } from '../../bundles/types';
import { SoftwarePage } from './SoftwarePage';
import EnvironmentPage from '../storage/EnvironmentPage.vue';
import { EquipmentPage, type EquipmentSession, type LeaveGuard } from '../library/pages/EquipmentPage';
import type { Storage } from '../../api/storage';
type Props = {
    status: Resource<AstroStatus>;
    refresh: () => void;
    storage: Resource<Storage>;
    refreshStorage: () => void;
    equipmentGuard: LeaveGuard;
    equipmentSession: EquipmentSession;
    bundles: readonly FrontendBundle[];
    selectedModule: ModuleId | null;
    selectModule: (id: ModuleId | null) => void;
};

export const SettingsPage = defineComponent(
    (props: Props) => {
        const { t } = useI18n();
        return () => {
            const { status, refresh, storage, refreshStorage, equipmentGuard, equipmentSession, bundles,
                selectedModule: selected, selectModule } = props;
            const availability = (id: ModuleId) => {
                if (id === 'storage')
                    return storage.state === 'ready' ? 'available' : storage.state;
                if ((id === 'equipment' || (id === 'software' && bundles.length > 0)) && status.state !== 'ready')
                    return status.state;
                if (id === 'software')
                    return bundles.length > 0 &&
                        status.state === 'ready' &&
                        status.data.capabilities.software?.available
                        ? 'available'
                        : 'unavailable';
                if (id === 'equipment')
                    return status.state === 'ready' && status.data.capabilities.equipment?.available
                        ? 'available'
                        : 'unavailable';
                if (id === 'system') return status.state === 'ready' ? 'partial' : status.state;
                return 'planned';
            };
            return (
                <>
                    <div hidden={selected !== null} class="ap-scroll">
                        {modules.map((id) => (
                            <button class="ap-module" key={id} onClick={() => selectModule(id)}>
                                <strong>{t(`modules.${id}.title`)}</strong>
                                <small>{t(`modules.${id}.description`)}</small>
                                <small>{t(`states.${availability(id)}`)}</small>
                            </button>
                        ))}
                    </div>
                    {selected === 'equipment' &&
                        (status.state === 'ready' && status.data.capabilities.equipment?.available ? (
                            <EquipmentPage
                                guard={equipmentGuard}
                                session={equipmentSession}
                                trainAvailable={Boolean(status.data.capabilities.optical_trains?.available)}
                                onBack={() => selectModule(null)}
                            />
                        ) : (
                            <div class="ap-scroll">
                                <BackButton onBack={() => selectModule(null)} />
                                <h2>{t('modules.equipment.title')}</h2>
                                {status.state === 'error' ? (
                                    <Feedback error={status.error} retry={refresh} />
                                ) : (
                                    <p role="status">
                                        {t(
                                            status.state === 'loading'
                                                ? 'states.loading'
                                                : 'equipment.unavailable',
                                        )}
                                        {status.state === 'ready' &&
                                            status.data.capabilities.equipment?.reason && (
                                                <>
                                                    {' '}
                                                    · <code>{status.data.capabilities.equipment.reason}</code>
                                                </>
                                            )}
                                    </p>
                                )}
                                <Button class="ap-native-button" variant="secondary" size="md" {...{ type: 'button', onClick: refresh }}>
                                    {t('actions.refresh')}
                                </Button>
                            </div>
                        ))}
                    {selected && selected !== 'equipment' && (
                        <div class={selected === 'storage' ? 'ap-scroll ap-storage-detail' : 'ap-scroll'}>
                            <div class="ap-equipment-heading ap-settings-heading">
                                <BackButton onBack={() => selectModule(null)} />
                                <h2>{t(`modules.${selected}.title`)}</h2>
                            </div>
                            {selected !== 'storage' &&
                                selected !== 'software' && (
                                    <>
                                        <p>{t(`modules.${selected}.description`)}</p>
                                        <p>{t(`states.${availability(selected)}`)}</p>
                                    </>
                                )}
                            {selected === 'storage' && (
                                <>
                                    <StoragePage resource={storage} refresh={refreshStorage} />
                                    <EnvironmentPage
                                        settingsRevision={storage.state === 'ready' ? storage.data.settings_revision : undefined}
                                        onSaved={refreshStorage}
                                    />
                                </>
                            )}
                            {selected === 'software' && <SoftwarePage bundles={bundles} />}
                            {selected !== 'system' &&
                                selected !== 'storage' &&
                                selected !== 'software' && (
                                    <p>
                                        {t(
                                            selected === 'agent'
                                                ? 'settings.agentNote'
                                                : 'settings.plannedNote',
                                        )}
                                    </p>
                                )}
                            {selected !== 'system' &&
                                selected !== 'software' &&
                                capabilityFor[selected] &&
                                status.state === 'ready' && (
                                    <p>
                                        {t('settings.backendCapability')}: {capabilityFor[selected]} —{' '}
                                        {t(
                                            status.data.capabilities[capabilityFor[selected]!]?.available
                                                ? 'states.available'
                                                : 'states.unavailable',
                                        )}
                                    </p>
                                )}
                            {selected === 'system' && (
                                <>
                                    <Button class="ap-native-button" variant="secondary" size="md" {...{ type: 'button', onClick: refresh }}>{t('actions.refresh')}</Button>
                                    {status.state === 'error' && (
                                        <Feedback error={status.error} retry={refresh} />
                                    )}
                                    {status.state === 'loading' && <p role="status">{t('states.loading')}</p>}
                                    {status.state === 'ready' && (
                                        <>
                                            <dl>
                                                <div>
                                                    <dt>{t('settings.version')}</dt>
                                                    <dd>{status.data.extension.version}</dd>
                                                </div>
                                                <div>
                                                    <dt>{t('settings.api')}</dt>
                                                    <dd>{status.data.api_version}</dd>
                                                </div>
                                                <div>
                                                    <dt>{t('settings.status')}</dt>
                                                    <dd>{status.data.status}</dd>
                                                </div>
                                                <div>
                                                    <dt>{t('settings.nodeRegistered')}</dt>
                                                    <dd>
                                                        {t(
                                                            status.data.runtime.node_registered
                                                                ? 'states.available'
                                                                : 'states.unavailable',
                                                        )}
                                                    </dd>
                                                </div>
                                            </dl>
                                            <h3>{t('settings.capabilities')}</h3>
                                            {Object.entries(status.data.capabilities).map(([id, cap]) => (
                                                <p key={id}>
                                                    <code>{id}</code> —{' '}
                                                    {t(
                                                        cap.available
                                                            ? 'states.available'
                                                            : 'states.unavailable',
                                                    )}
                                                    {cap.reason && ` (${cap.reason})`}
                                                </p>
                                            ))}
                                            <p>{t('settings.statusBoundary')}</p>
                                        </>
                                    )}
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
            'status',
            'refresh',
            'storage',
            'refreshStorage',
            'equipmentGuard',
            'equipmentSession',
            'bundles',
            'selectedModule',
            'selectModule',
        ],
    },
);
