export const numberFormat = new Intl.NumberFormat('en-US', {
  maximumFractionDigits: 2,
})

export const integerFormat = new Intl.NumberFormat('en-US', {
  maximumFractionDigits: 0,
})

export function formatMillions(value) {
  return `${(Number(value) / 1_000_000).toFixed(2)}M`
}

export function formatNumber(value) {
  return integerFormat.format(Number(value || 0))
}

export function formatPercentage(value) {
  return `${Number(value || 0).toFixed(2)}%`
}

export function formatMonth(month) {
  const [year, monthNumber] = month.split('-')
  const date = new Date(Number(year), Number(monthNumber) - 1)

  return date.toLocaleString('en-US', {
    month: 'short',
    year: '2-digit',
  })
}