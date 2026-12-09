import { defineComponent, useId, type Ref } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';
import { ComfySingleSelect } from '@/shared/ComfySingleSelect';
import { Switch } from '@/shared/designSystem';
import { stretchModes, type StretchMode } from './fitsPreview';
import { isDisplayFactor, previewFactorLabels, previewFactors, type DisplayFactor } from './settings';

/** Every parameter control the renderer knows; the backend declaration must stay inside it. */
export const PARAMETER_KINDS = ['stretch_mode', 'linked', 'factor'] as const;

export type ParametersState = {
    stretchMode: Ref<StretchMode>;
    linked: Ref<boolean>;
    factor: Ref<DisplayFactor>;
    setStretchMode: (mode: StretchMode) => void;
    setLinked: (linked: boolean) => void;
    setFactor: (factor: DisplayFactor) => void;
    readonly: boolean;
};

/** Render the preview parameters a node declares, for the card toolbar and the detail window. */
export const ParameterControls = defineComponent(
    (props: { kinds: string[]; state: ParametersState; linkable: boolean; inline?: boolean }) => {
        const { t } = useI18n();
        const panelId = useId();
        return () => (
            <div class={props.inline ? 'ap-inspector-fields ap-inspector-fields-inline' : 'ap-inspector-fields'}>
                {props.kinds.filter(kind => (PARAMETER_KINDS as readonly string[]).includes(kind)).map(kind => {
                    if (kind === 'stretch_mode') return (
                        <div class="ap-parameter-modes" role="group" aria-label={t('nodePreview.stretch')} key={kind}>
                            {stretchModes.map(mode => (
                                <Button key={mode} variant="secondary" size="md"
                                    aria-pressed={props.state.stretchMode.value === mode} disabled={props.state.readonly}
                                    {...{ type: 'button', onClick: () => props.state.setStretchMode(mode) }}>
                                    {t('nodePreview.stretchModes.' + mode)}
                                </Button>
                            ))}
                        </div>
                    );
                    if (kind === 'linked') return (
                        <label class="ap-inspector-toggle" key={kind}>
                            <span>{t('nodePreview.linkChannels')}</span>
                            <Switch aria-label={t('nodePreview.linkChannels')} modelValue={props.state.linked.value}
                                disabled={props.state.readonly || !props.linkable}
                                onUpdate:modelValue={(next: boolean) => props.state.setLinked(next)} />
                        </label>
                    );
                    if (kind === 'factor') return (
                        <ComfySingleSelect id={panelId + '-factor'} key={kind} label={t('environment.previewResolution')} compact
                            value={String(props.state.factor.value)} disabled={props.state.readonly}
                            options={previewFactors.map(value => ({ value: String(value), label: t(previewFactorLabels[value]) }))}
                            onChange={value => {
                                const factor = Number(value);
                                if (isDisplayFactor(factor)) props.state.setFactor(factor);
                            }} />
                    );
                    return null;
                })}
            </div>
        );
    },
    { props: ['kinds', 'state', 'linkable', 'inline'] },
);
