import { defineComponent, type VNodeChild } from 'vue';
import { useI18n } from 'vue-i18n';
import './imagePreview.css';

type Props = { src?: string; status?: string; overlay?: VNodeChild };

export const ImagePreview = defineComponent((props: Props) => {
  const { t } = useI18n();
  return () => <div class="ap-node-component-preview">
    {props.src && <div class="ap-node-component-image">
      <img src={props.src} alt={t('nodePreview.preview')} draggable={false} />
      {props.overlay}
    </div>}
    {props.status && <span role="status">{props.status}</span>}
  </div>;
}, { props: ['src', 'status', 'overlay'] });
