import { defineComponent } from 'vue';
import { useI18n } from 'vue-i18n';
import Button from '@comfyorg/design-system/button/Button';

export const DetailActions = defineComponent((props: {
  editLabel: string; pending: boolean; onEdit?: () => void;
  onDelete: () => void;
}) => {
  const { t } = useI18n();
  return () => {
    const { editLabel, pending, onEdit, onDelete } = props;
    return <div class="ap-equipment-actions ap-equipment-detail-actions">
      {onEdit && <Button variant="primary" size="md" disabled={pending} {...{ type: 'button', onClick: onEdit }}>{editLabel}</Button>}
      <Button variant="destructive-textonly" size="md" disabled={pending} {...{ type: 'button', onClick: onDelete }}>{t('equipment.deleteAction')}</Button>
    </div>;
  };
}, { props: ['editLabel', 'pending', 'onEdit', 'onDelete'] });
