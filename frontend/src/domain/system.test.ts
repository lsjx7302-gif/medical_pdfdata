import { describe, expect, it } from 'vitest'
import {
  formatUptime,
  systemStatusLabel,
  systemStatusType
} from './system'

describe('system status helpers', () => {
  it('translates component status labels', () => {
    expect(systemStatusLabel('ok')).toBe('正常')
    expect(systemStatusLabel('degraded')).toBe('降级')
    expect(systemStatusLabel('unreachable')).toBe('不可达')
    expect(systemStatusLabel('unavailable')).toBe('不可用')
    expect(systemStatusLabel('unknown')).toBe('未知')
  })

  it('maps statuses to tag types', () => {
    expect(systemStatusType('ok')).toBe('success')
    expect(systemStatusType('degraded')).toBe('warning')
    expect(systemStatusType('down')).toBe('danger')
    expect(systemStatusType('unreachable')).toBe('danger')
  })

  it('formats uptime at second, minute, hour and day scale', () => {
    expect(formatUptime(42)).toBe('42 秒')
    expect(formatUptime(125)).toBe('2 分钟')
    expect(formatUptime(3600)).toBe('1 小时')
    expect(formatUptime(3660)).toBe('1 小时 1 分钟')
    expect(formatUptime(90000)).toBe('1 天 1 小时')
    expect(formatUptime(null)).toBe('—')
  })
})
