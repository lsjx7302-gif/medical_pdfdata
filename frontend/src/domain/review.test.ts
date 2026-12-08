import { describe, expect, it } from 'vitest'
import {
  reviewEntityLabel,
  reviewRuleLabel,
  reviewSeverityLabel,
  reviewStatusLabel,
  reviewTaskTypeLabel
} from './review'

describe('review display labels', () => {
  it('translates task, entity, status and severity labels', () => {
    expect(reviewTaskTypeLabel('BP_REVIEW')).toBe('血压复核')
    expect(reviewTaskTypeLabel('DIAGNOSIS_ICD11')).toBe('诊断编码')
    expect(reviewEntityLabel('DIAGNOSIS_ICD11')).toBe('诊断编码')
    expect(reviewStatusLabel('OPEN')).toBe('待处理')
    expect(reviewSeverityLabel('HIGH')).toBe('高危')
  })

  it('translates rule codes and falls back to the raw code', () => {
    expect(reviewRuleLabel('LAB_MISSING_TIME')).toBe('检测时间缺失')
    expect(reviewRuleLabel('DX_ICD11_UNMATCHED')).toBe('ICD-11 未匹配')
    expect(reviewRuleLabel('UNKNOWN_RULE')).toBe('UNKNOWN_RULE')
  })
})
