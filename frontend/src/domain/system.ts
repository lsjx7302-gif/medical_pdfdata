export type SystemTagType = '' | 'success' | 'info' | 'warning' | 'danger'

const STATUS_LABELS: Record<string, string> = {
  ok: '正常',
  degraded: '降级',
  down: '不可用',
  unreachable: '不可达',
  unavailable: '不可用',
  unknown: '未知',
  error: '异常'
}

export function systemStatusLabel(value: unknown): string {
  const key = String(value ?? '')
  return STATUS_LABELS[key] ?? key
}

export function systemStatusType(value: unknown): SystemTagType {
  switch (String(value ?? '')) {
    case 'ok':
      return 'success'
    case 'degraded':
      return 'warning'
    case 'down':
    case 'unreachable':
    case 'unavailable':
    case 'error':
      return 'danger'
    default:
      return 'info'
  }
}

export function formatUptime(value: unknown): string {
  if (value === null || value === undefined || value === '') {
    return '—'
  }
  const seconds = Number(value)
  if (!Number.isFinite(seconds) || seconds < 0) {
    return '—'
  }
  const total = Math.floor(seconds)
  if (total < 60) {
    return `${total} 秒`
  }
  const minutes = Math.floor(total / 60)
  if (minutes < 60) {
    return `${minutes} 分钟`
  }
  const hours = Math.floor(minutes / 60)
  if (hours < 24) {
    const remainder = minutes % 60
    return remainder ? `${hours} 小时 ${remainder} 分钟` : `${hours} 小时`
  }
  const days = Math.floor(hours / 24)
  return `${days} 天 ${hours % 24} 小时`
}
