import { defineComponent, type SetupContext } from 'vue';
import { CollapsibleContent, CollapsibleRoot, CollapsibleTrigger } from 'reka-ui';
import { DisclosureChevron } from '../../../shared/DisclosureChevron';
import './detail-accordion.css';

export const DetailAccordion = defineComponent((props: { title: string; count?: string; initiallyOpen?: boolean }, { slots }: SetupContext) => {
  return () => <CollapsibleRoot as="section" class="ap-detail-section" defaultOpen={props.initiallyOpen ?? false} unmountOnHide={false}>
    <CollapsibleTrigger asChild>
    <button type="button" class="ap-detail-toggle ap-tree-row ap-tree-folder"
    >
      <DisclosureChevron /><span>{props.title}</span>{props.count && <small>{props.count}</small>}
    </button>
    </CollapsibleTrigger>
    <CollapsibleContent class="ap-detail-content">{slots.default?.()}</CollapsibleContent>
  </CollapsibleRoot>;
}, { props: ['title', 'count', 'initiallyOpen'] });
