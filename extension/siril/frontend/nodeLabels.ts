import en from './locales/en/siril.json';
import zh from './locales/zh/siril.json';

type Locale = 'en' | 'zh';

type Table = {
    portLabels: Record<string, string>;
    suffixes: Record<string, string>;
    messages: Record<string, string>;
    spectralSensors: Record<string, string>;
    crop: Record<string, string>;
};

const tables: Record<Locale, Table> = { en, zh };

export type PortSubject = keyof typeof en.portLabels;
export type PortKind = 'file' | 'folder';
export type SuffixKey = keyof typeof en.suffixes;
export type MessageKey = keyof typeof en.messages;
export type CropKey = keyof typeof en.crop;

/** Port label such as "待校准 · 文件路径" for the active locale. */
export function portLabel(locale: Locale, subject: PortSubject, kind: PortKind) {
    const labels = tables[locale].portLabels;
    return `${labels[subject]} · ${labels[kind]}`;
}

/** Single port label fragment, for composed labels like "CFA0 · 文件路径". */
export function portWord(locale: Locale, key: PortSubject) {
    return tables[locale].portLabels[key];
}

/** Trailing state marker appended to a port label. */
export function suffixLabel(locale: Locale, key: SuffixKey) {
    return tables[locale].suffixes[key];
}

/** Message with `{name}` placeholders replaced by the given values. */
export function message(locale: Locale, key: MessageKey, values: Record<string, string | number> = {}) {
    return tables[locale].messages[key].replace(/\{(\w+)\}/g, (_, name: string) => String(values[name] ?? ''));
}

/** Crop widget copy with `{name}` placeholders replaced by the given values. */
export function cropMessage(locale: Locale, key: CropKey, values: Record<string, string | number> = {}) {
    return tables[locale].crop[key].replace(/\{(\w+)\}/g, (_, name: string) => String(values[name] ?? ''));
}

/** SPCC spectral reference sensor name; unknown names fall back to the raw value. */
export function spectralSensor(locale: Locale, name: string) {
    return tables[locale].spectralSensors[name] ?? name;
}
