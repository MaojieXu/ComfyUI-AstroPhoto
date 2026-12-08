import { defineComponent, shallowRef } from 'vue';
import { useI18n } from 'vue-i18n';
import { imagePosition, type ImageSize, type Point, type Rectangle } from './coordinates';

type Props = { image: ImageSize; value?: Rectangle; onSelect: (value: Rectangle) => void };

export const RectangleSelect = defineComponent((props: Props) => {
  const { t } = useI18n();
  const draft = shallowRef<Rectangle>();
  let drag: { id: number; start: Point } | undefined;
  const position = (event: PointerEvent) =>
    imagePosition(event, (event.currentTarget as HTMLElement).getBoundingClientRect(), props.image, true);
  const move = (event: PointerEvent) => {
    if (drag?.id !== event.pointerId) return;
    const end = position(event);
    const { start } = drag;
    draft.value = { x: Math.min(start.x, end.x), y: Math.min(start.y, end.y),
      width: Math.abs(start.x - end.x), height: Math.abs(start.y - end.y) };
  };
  return () => {
    const box = draft.value ?? props.value;
    return <div class="ap-node-selection" aria-label={t('nodeComponents.rectangle')}
      onPointerdown={event => {
        if (event.button !== 0 || drag) return;
        event.stopPropagation();
        drag = { id: event.pointerId, start: position(event) };
        (event.currentTarget as HTMLElement).setPointerCapture(event.pointerId);
      }}
      onPointermove={move}
      onPointerup={event => {
        if (drag?.id !== event.pointerId) return;
        move(event);
        const result = draft.value;
        drag = undefined;
        draft.value = undefined;
        if (result?.width && result.height) props.onSelect(result);
      }}
      onLostpointercapture={() => { drag = undefined; draft.value = undefined; }}>
      {box && <span class="ap-node-selection-rectangle" style={{
        left: `${100 * box.x / props.image.width}%`, top: `${100 * box.y / props.image.height}%`,
        width: `${100 * box.width / props.image.width}%`, height: `${100 * box.height / props.image.height}%`,
      }} />}
    </div>;
  };
}, { props: ['image', 'value', 'onSelect'] });
