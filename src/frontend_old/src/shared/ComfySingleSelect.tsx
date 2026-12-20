import { defineComponent } from 'vue';
import SingleSelect from '../vendor/comfyui/single-select/SingleSelect.vue';

type Props = {
    id: string;
    label: string;
    value: string;
    options: { value: string; label: string; description?: string; disabled?: boolean }[];
    disabled?: boolean;
    invalid?: boolean;
    compact?: boolean;
    searchLabel?: string;
    emptyText?: string;
    onChange: (value: string) => void;
};

// Reka reserves the empty string for clearing the selection.
const empty = 'unspecified';
const encode = (value: string) => (value === '' ? empty : 'value:' + value);

export const ComfySingleSelect = defineComponent(
    (props: Props) => () => (
        <SingleSelect
            class="ap-comfy-select"
            accessibleLabel={props.label}
            searchable={!!props.searchLabel}
            searchLabel={props.searchLabel ?? props.label}
            searchPlaceholder={props.searchLabel}
            emptyText={props.emptyText ?? '—'}
            aria-describedby={props.invalid ? `${props.id}-error` : undefined}
            disabled={props.disabled}
            invalid={props.invalid}
            contentClass={props.compact ? 'ap-calibration-select-content' : undefined}
            modelValue={
                props.options.some((option) => option.value === props.value) ? encode(props.value) : empty
            }
            options={props.options.map((option) => ({
                value: encode(option.value),
                name: option.label,
                description: option.description,
                disabled: option.disabled,
            }))}
            {...{
                id: props.id,
                'onUpdate:modelValue': (selection: string | number | undefined) => {
                    if (typeof selection === 'string')
                        props.onChange(selection === empty ? '' : selection.slice('value:'.length));
                },
            }}
        />
    ),
    { props: ['id', 'label', 'value', 'options', 'disabled', 'invalid', 'compact', 'searchLabel', 'emptyText', 'onChange'] },
);
