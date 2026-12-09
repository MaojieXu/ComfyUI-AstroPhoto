import { defineComponent } from 'vue';
import { useI18n } from 'vue-i18n';
import type { AstroStatus } from '../../api/status';
import './software.css';

type Props = { compatibility: AstroStatus['compatibility'] };

export const CompatibilitySection = defineComponent((props: Props) => {
    const { t } = useI18n();
    const stateText = (state: string) => t(`compatibility.${state}`);
    return () => (
        <section class="ap-software-section ap-compatibility">
            <h3>{t('compatibility.title')}</h3>
            <p role="status">{t(`compatibility.${props.compatibility.state}Hint`)}</p>
            <dl class="ap-software-metadata">
                {props.compatibility.components.map(component => (
                    <div key={component.component}>
                        <dt>{t(`compatibility.component.${component.component}`, component.label)}</dt>
                        <dd>
                            {component.detected || t('compatibility.unverified')}
                            {' · '}
                            {component.state === 'unavailable' && component.detected === null
                                ? t('compatibility.notConfigured')
                                : stateText(component.state)}
                            {' · '}
                            {t('compatibility.range')} {component.range}
                        </dd>
                    </div>
                ))}
            </dl>
            <p class="ap-software-muted">{t('diagnostics.settingsHint')}</p>
        </section>
    );
}, { props: ['compatibility'] });
