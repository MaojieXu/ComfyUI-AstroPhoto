import { defineComponent } from 'vue';
import { useI18n } from 'vue-i18n';
import { imagePosition, type ImageSize, type Point } from './coordinates';

type Props = { image: ImageSize; value?: Point; onSelect: (value: Point) => void };

export const PointSelect = defineComponent((props: Props) => {
  const { t } = useI18n();
  return () => <div class="ap-node-selection" aria-label={t('nodeComponents.point')}
    onPointerdown={event => { if (event.button === 0) event.stopPropagation(); }}
    onPointerup={event => {
      if (event.button === 0) props.onSelect(imagePosition(event,
        (event.currentTarget as HTMLElement).getBoundingClientRect(), props.image));
    }}>
    {props.value && <span class="ap-node-selection-point" style={{
      left: `${100 * (props.value.x + 0.5) / props.image.width}%`,
      top: `${100 * (props.value.y + 0.5) / props.image.height}%`,
    }} />}
  </div>;
}, { props: ['image', 'value', 'onSelect'] });
