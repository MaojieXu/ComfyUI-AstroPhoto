const masterTypesByFrame: Readonly<Record<string, readonly string[]>> = {
  light: ['dark', 'bias', 'flat'],
  flat: ['bias', 'dark_flat'],
  dark: ['bias'],
  dark_flat: ['bias'],
};

export function calibrationTypes(frameType: string): readonly string[] {
  return masterTypesByFrame[frameType] ?? [];
}
