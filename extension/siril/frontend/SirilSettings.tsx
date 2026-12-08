import { defineComponent, nextTick, onUnmounted, ref, shallowRef } from 'vue';
import { useI18n } from 'vue-i18n';
import { Button, Input, Switch } from '../../../frontend/src/shared/designSystem';
import {
    clearSiril,
    discoverSiril,
    getSiril,
    saveSiril,
    setSirilEnabled,
    type Candidate,
    type SoftwareStatus,
} from './api';
import { displayError } from '../../../frontend/src/api/client';
import { useIssueNotice } from '../../../frontend/src/shared/IssueNotice';
import { nativePicker } from '../../../frontend/src/features/storage/nativePicker';
import { useResource } from '../../../frontend/src/shared/useResource';
import { DetailAccordion } from '../../../frontend/src/shared/DetailAccordion';
import { errorText } from '../../../frontend/src/i18n/errorText';

type SummaryProps = { onOpen: () => void };

export const SirilSummary = defineComponent(
    (props: SummaryProps) => {
        const { t } = useI18n();
        const { resource } = useResource(getSiril, true);
        useIssueNotice(() => resource.value.state === 'error' ? { title: errorText(t, resource.value.error.code) } : undefined);
        const status = shallowRef<SoftwareStatus>();
        const error = ref<string>();
        useIssueNotice(() => error.value ? { title: errorText(t, error.value) } : undefined);
        let running: AbortController | undefined;
        const busy = ref(false);
        onUnmounted(() => running?.abort());

        async function toggle(enabled: boolean, focusTarget: HTMLElement | null) {
            if (busy.value) return;
            const controller = new AbortController();
            running = controller;
            busy.value = true;
            error.value = undefined;
            try {
                const next = await setSirilEnabled(enabled, controller.signal);
                if (!controller.signal.aborted) status.value = next;
            } catch (err) {
                if (!controller.signal.aborted) error.value = displayError(err).code;
            } finally {
                if (!controller.signal.aborted) {
                    busy.value = false;
                    running = undefined;
                    await nextTick();
                    if (document.activeElement === document.body && focusTarget?.isConnected) focusTarget.focus();
                }
            }
        }

        return () => {
            const current =
                status.value ?? (resource.value.state === 'ready' ? resource.value.data : undefined);
            return (
                <>
                    <div class="ap-software-item">
                        <button type="button" class="ap-software-open" onClick={props.onOpen}>
                            <span class="ap-software-item-icon" aria-hidden="true">
                                <i class="icon-[lucide--app-window]" />
                            </span>
                            <span class="ap-software-item-copy">
                                <strong>Siril</strong>
                                <small>{t('siril.purpose')}</small>
                                <small class="ap-software-status">
                                    <span
                                        class="ap-software-dot"
                                        data-state={
                                            !current
                                                ? 'unknown'
                                                : current.state === 'ready'
                                                  ? 'ready'
                                                  : 'error'
                                        }
                                    />
                                    {!current
                                        ? resource.value.state === 'error'
                                              ? errorText(t, resource.value.error.code)
                                              : t('states.loading')
                                        : current.state === 'ready'
                                          ? t('software.ready')
                                          : current.state ? errorText(t, current.state) : t('states.unknown')}
                                </small>
                            </span>
                        </button>
                        <div class="ap-software-switch">
                            <span class="ap-software-switch-label">{t('software.enabled')}</span>
                            <Switch
                                class="ap-native-button"
                                aria-label={t('software.enableNamed', { name: 'Siril' })}
                                modelValue={Boolean(current?.enabled)}
                                disabled={
                                    busy.value || !current || (current.state !== 'ready' && !current.enabled)
                                }
                                onUpdate:modelValue={(enabled: boolean) => void toggle(enabled,
                                    document.activeElement instanceof HTMLElement ? document.activeElement : null)}
                            />
                        </div>
                    </div>
                </>
            );
        };
    },
    { props: ['onOpen'] },
);

export const SirilSettings = defineComponent(() => {
    const { t, locale } = useI18n();
    const { resource, refresh } = useResource(getSiril, true);
    useIssueNotice(() => resource.value.state === 'error' ? { title: errorText(t, resource.value.error.code) } : undefined);
    const saved = shallowRef<SoftwareStatus>();
    const editing = ref(false);
    const manual = ref(false);
    const path = ref('');
    const candidates = shallowRef<Candidate[]>();
    const busy = ref(false);
    const activity = ref<'detect' | 'save' | 'picker' | 'clear'>();
    const pickerMessage = ref('');
    const error = shallowRef<{ code: string; detected?: string }>();
    let running: AbortController | undefined;
    onUnmounted(() => running?.abort());
    const stateText = (state: string) => state === 'ready' ? t('siril.states.ready') : errorText(t, state);
    useIssueNotice(() => error.value ? { title: stateText(error.value.code), details: error.value.detected ? [t('siril.version') + ' ' + error.value.detected] : undefined } : undefined);
    useIssueNotice(() => pickerMessage.value ? { kind: 'warning', title: pickerMessage.value } : undefined);
    async function perform(kind: 'detect' | 'save' | 'picker' | 'clear', action: (signal: AbortSignal) => Promise<void>) {
        if (busy.value) return;
        const controller = new AbortController();
        running = controller;
        error.value = undefined;
        pickerMessage.value = '';
        busy.value = true;
        activity.value = kind;
        try { await action(controller.signal); }
        catch (err) {
            if (!controller.signal.aborted) {
                const problem = displayError(err);
                if (kind === 'picker' && problem.code !== 'unknown') pickerMessage.value = t('siril.pickerUnavailable');
                else {
                    const detected = problem.details?.detected;
                    error.value = { code: problem.code,
                        detected: typeof detected === 'string' ? detected : undefined };
                }
            }
        } finally {
            if (running === controller) { running = undefined; busy.value = false; activity.value = undefined; }
        }
    }
    async function connect(value: string, signal: AbortSignal) {
        const result = await saveSiril(value, signal);
        if (signal.aborted) return;
        saved.value = result;
        path.value = result.path ?? value;
        editing.value = false;
        manual.value = false;
        candidates.value = undefined;
    }
    return () => {
        const status = saved.value ?? (resource.value.state === 'ready' ? resource.value.data : undefined);
        const configured = Boolean(status?.path);
        const formVisible = !configured || editing.value;
        const installKey = status?.os === 'Windows' ? 'siril.installWindows' : status?.os === 'Darwin'
            ? 'siril.installMac' : status?.os === 'Linux' ? 'siril.installLinux' : 'siril.installUnknown';
        return <>
            <section class="ap-software-section ap-siril-connect">
                <h3>{t('siril.connect')}</h3>
                <dl class="ap-siril-fields">
                    <div class="ap-siril-field">
                        <dt>{t('siril.status')}</dt>
                        <dd role="status">
                            {status ? stateText(status.state === 'ready' && !status.enabled ? 'SIRIL_DISABLED' : status.state) : resource.value.state === 'error' ? errorText(t, resource.value.error.code) : t('states.loading')}
                        </dd>
                    </div>
                    {status?.version && <div class="ap-siril-field">
                        <dt>{t('siril.version')}</dt><dd>{status.version}</dd>
                    </div>}
                    <div class="ap-siril-field">
                        <dt>{t('siril.targetVersion')}</dt><dd>{status?.target_version ?? '1.4.5'}</dd>
                    </div>
                    {status?.verified_at && <div class="ap-siril-field">
                        <dt>{t('siril.verified')}</dt><dd>{new Intl.DateTimeFormat(locale.value === 'zh' ? 'zh-CN' : 'en-US', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(status.verified_at))}</dd>
                    </div>}
                    {status?.path && <div class="ap-siril-field ap-siril-active-path">
                        <dt>{t('siril.activePath')}</dt><dd><code>{status.path}</code></dd>
                    </div>}
                </dl>
                {configured && <>
                    {!editing.value && <div class="ap-siril-actions">
                        <Button class="ap-native-button" variant="secondary" size="md" {...{ type: 'button' }} disabled={busy.value}
                            {...{ onClick: () => { path.value = status?.path ?? ''; editing.value = true; manual.value = false; } }}>{t('siril.change')}</Button>
                        <Button class="ap-native-button" variant="secondary" size="md" {...{ type: 'button' }} disabled={busy.value}
                            {...{ onClick: () => void perform('clear', async signal => {
                                saved.value = await clearSiril(signal); path.value = ''; candidates.value = undefined; editing.value = false;
                            }) }}>{t('siril.clear')}</Button>
                    </div>}
                </>}
                {formVisible && <>
                    <div class="ap-siril-actions">
                        <Button class="ap-native-button" variant="secondary" size="md" {...{ type: 'button' }} disabled={busy.value}
                            {...{ onClick: () => void perform('detect', async signal => {
                                candidates.value = undefined;
                                const found = await discoverSiril(signal);
                                if (signal.aborted) return;
                                const usable = found.filter(row => row.state === 'ready');
                                if (usable.length === 1) {
                                    await connect(usable[0].path, signal);
                                } else {
                                    candidates.value = usable.length ? usable : found.filter(row => row.state !== 'SIRIL_GUI_ONLY');
                                    if (!usable.length) manual.value = true;
                                }
                            }) }}>
                            {t('siril.detect')}
                        </Button>
                        {resource.value.state === 'error' && <Button class="ap-native-button" variant="secondary" size="md" {...{ type: 'button' }} disabled={busy.value}
                            {...{ onClick: () => { saved.value = undefined; refresh(); } }}>{t('actions.refresh')}</Button>}
                    </div>
                    {candidates.value && (candidates.value.length ? <><p role="status">{t(candidates.value.some(row => row.state === 'ready') ? 'siril.chooseCandidate' : 'siril.noUsable')}</p><ul class="ap-software-candidates">
                        {candidates.value.map(row => <li key={row.path}>
                            <code>{row.path}</code> · {row.version ?? row.detected ?? '—'} · {row.state === 'ready' ? t('siril.candidateReady') : stateText(row.state)}{' '}
                            {row.state === 'ready' && <Button class="ap-native-button" variant="secondary" size="md" {...{ type: 'button' }} disabled={busy.value}
                                {...{ onClick: () => void perform('save', async signal => { await connect(row.path, signal); }) }}>{t('siril.connectAction')}</Button>}
                        </li>)}
                    </ul></> : <p class="ap-software-muted" role="status">{t('siril.noUsable')}</p>)}
                    {!manual.value && <Button class="ap-native-button" variant="secondary" size="md" {...{ type: 'button' }} disabled={busy.value}
                        {...{ onClick: () => { manual.value = true; } }}>{t('siril.manual')}</Button>}
                    {manual.value && <form onSubmit={event => {
                        event.preventDefault();
                        void perform('save', async signal => {
                            await connect(path.value.trim(), signal);
                        });
                    }}>
                        <label for="ap-siril-path">{t('siril.path')}</label>
                        <div class="ap-siril-path-row">
                            <Input {...{ id: 'ap-siril-path', disabled: busy.value }} class="ap-native-input" modelValue={path.value} onUpdate:modelValue={(value: string | number | undefined) => { path.value = String(value ?? ''); }} />
                            <Button class="ap-native-button" variant="secondary" size="md" {...{ type: 'button' }} disabled={busy.value}
                                {...{ onClick: () => void perform('picker', async signal => {
                                    const result = await nativePicker('file', signal, locale.value.startsWith('zh') ? 'zh' : 'en');
                                    if (result.status === 'selected' && result.path) path.value = result.path;
                                    else if (result.status === 'busy') pickerMessage.value = t('siril.pickerBusy');
                                    else if (result.status !== 'cancelled') pickerMessage.value = t('siril.pickerUnavailable');
                                }) }}>{t('siril.browse')}</Button>
                        </div>
                        <small>{t('siril.pathHelp')}</small>
                        <div class="ap-siril-actions">
                            <Button class="ap-native-button" variant="primary" size="md" {...{ type: 'submit' }} disabled={busy.value || !path.value.trim()}>{t('siril.save')}</Button>
                            {configured && <Button class="ap-native-button" variant="textonly" size="md" {...{ type: 'button' }} disabled={busy.value}
                                {...{ onClick: () => { editing.value = false; error.value = undefined; } }}>{t('siril.cancelChange')}</Button>}
                        </div>
                    </form>}
                </>}
                {busy.value && activity.value !== 'picker' && <p role="status">{t(activity.value === 'detect' ? 'siril.detecting' : activity.value === 'clear' ? 'siril.clearing' : 'siril.verifying')}</p>}
            </section>
            <section class="ap-software-section ap-software-guide">
                <h3>{t('siril.getSiril')}</h3>
                <a class="ap-siril-guide-link" href="https://siril.org/download/" target="_blank" rel="noreferrer">
                    {t('siril.download')}<i class="icon-[lucide--external-link] size-4" aria-hidden="true" />
                </a>
                <a class="ap-siril-guide-link" href="https://siril.org/download/2026-10-28-siril-1-4-5/" target="_blank" rel="noreferrer">
                    {t('siril.release')}<i class="icon-[lucide--external-link] size-4" aria-hidden="true" />
                </a>
                <DetailAccordion title={t('siril.install')} v-slots={{ default: () => <p>{t(installKey)}</p> }} />
            </section>
        </>;
    };
});
