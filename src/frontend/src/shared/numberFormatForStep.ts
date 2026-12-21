export function numberFormatForStep(step: number): Intl.NumberFormatOptions {
  const [mantissa, exponent] = step.toString().split('e')
  const decimals = (mantissa.split('.')[1]?.length ?? 0) - Number(exponent ?? 0)
  return { useGrouping: false, maximumFractionDigits: Math.min(20, Math.max(3, decimals)) }
}
