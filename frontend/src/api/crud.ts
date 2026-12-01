import { http } from './client'
import type { Row } from './types'

export interface CrudOptions {
  rebuild?: boolean
  comment?: string
}

export interface PatientCrudOptions extends CrudOptions {
  visitId?: string
}

function params(options?: CrudOptions): Record<string, string | boolean> {
  return {
    rebuild: options?.rebuild ?? true,
    ...(options?.comment ? { comment: options.comment } : {})
  }
}

export function updateBloodPressure(
  bpId: string,
  payload: Record<string, string>,
  options?: CrudOptions
): Promise<Row> {
  return http
    .patch<Row>(
      `/clinical/blood-pressures/${encodeURIComponent(bpId)}`,
      payload,
      { params: params(options) }
    )
    .then((response) => response.data)
}

export function deleteBloodPressure(
  bpId: string,
  options?: CrudOptions
): Promise<Row> {
  return http
    .delete<Row>(
      `/clinical/blood-pressures/${encodeURIComponent(bpId)}`,
      { params: params(options) }
    )
    .then((response) => response.data)
}

export function appendBloodPressure(
  visitId: string,
  payload: Record<string, string>,
  options?: CrudOptions
): Promise<Row> {
  return http
    .post<Row>(
      `/visits/${encodeURIComponent(visitId)}/blood-pressures`,
      payload,
      { params: params(options) }
    )
    .then((response) => response.data)
}

export function updateDiagnosis(
  diagnosisId: string,
  payload: Record<string, string>,
  options?: CrudOptions
): Promise<Row> {
  return http
    .patch<Row>(
      `/clinical/diagnoses/${encodeURIComponent(diagnosisId)}`,
      payload,
      { params: params(options) }
    )
    .then((response) => response.data)
}

export function deleteDiagnosis(
  diagnosisId: string,
  options?: CrudOptions
): Promise<Row> {
  return http
    .delete<Row>(
      `/clinical/diagnoses/${encodeURIComponent(diagnosisId)}`,
      { params: params(options) }
    )
    .then((response) => response.data)
}

export function appendDiagnosis(
  visitId: string,
  payload: Record<string, string>,
  options?: CrudOptions
): Promise<Row> {
  return http
    .post<Row>(
      `/visits/${encodeURIComponent(visitId)}/diagnoses`,
      payload,
      { params: params(options) }
    )
    .then((response) => response.data)
}

export function updateLab(
  labId: number,
  payload: Record<string, string>,
  options?: CrudOptions
): Promise<Row> {
  return http
    .patch<Row>(`/clinical/labs/${labId}`, payload, {
      params: params(options)
    })
    .then((response) => response.data)
}

export function deleteLab(
  labId: number,
  options?: CrudOptions
): Promise<Row> {
  return http
    .delete<Row>(`/clinical/labs/${labId}`, { params: params(options) })
    .then((response) => response.data)
}

export function appendLab(
  visitId: string,
  payload: Record<string, string>,
  options?: CrudOptions
): Promise<Row> {
  return http
    .post<Row>(
      `/visits/${encodeURIComponent(visitId)}/labs`,
      payload,
      { params: params(options) }
    )
    .then((response) => response.data)
}

export function updateEvent(
  eventId: string,
  payload: Record<string, string>,
  options?: CrudOptions
): Promise<Row> {
  return http
    .patch<Row>(`/clinical/events/${encodeURIComponent(eventId)}`, payload, {
      params: params(options)
    })
    .then((response) => response.data)
}

export function deleteEvent(
  eventId: string,
  options?: CrudOptions
): Promise<Row> {
  return http
    .delete<Row>(`/clinical/events/${encodeURIComponent(eventId)}`, {
      params: params(options)
    })
    .then((response) => response.data)
}

export function updatePatient(
  patientId: string,
  payload: Record<string, string>,
  options?: PatientCrudOptions
): Promise<Row> {
  return http
    .patch<Row>(
      `/clinical/patients/${encodeURIComponent(patientId)}`,
      payload,
      {
        params: {
          ...params(options),
          ...(options?.visitId ? { visitId: options.visitId } : {})
        }
      }
    )
    .then((response) => response.data)
}

export interface SaveClinicalRowParams {
  entityType: string
  mode: 'create' | 'edit'
  row?: Row | null
  visitId?: string
  patientId?: string
  payload: Record<string, string>
  comment?: string
}

function requireText(value: unknown, label: string): string {
  const text = value === null || value === undefined ? '' : String(value).trim()
  if (!text) {
    throw new Error(`缺少${label}`)
  }
  return text
}

export function saveClinicalRow(
  params: SaveClinicalRowParams
): Promise<Row> {
  const { entityType, mode, row, visitId, patientId, payload, comment } =
    params
  const options: CrudOptions = { comment }
  switch (entityType) {
    case 'BP':
      return mode === 'create'
        ? appendBloodPressure(requireText(visitId, '住院编号'), payload, options)
        : updateBloodPressure(
            requireText(row?.bp_id, '血压 ID'),
            payload,
            options
          )
    case 'DIAGNOSIS':
      return mode === 'create'
        ? appendDiagnosis(requireText(visitId, '住院编号'), payload, options)
        : updateDiagnosis(
            requireText(row?.diagnosis_id, '诊断 ID'),
            payload,
            options
          )
    case 'LAB':
      return mode === 'create'
        ? appendLab(requireText(visitId, '住院编号'), payload, options)
        : updateLab(
            Number(requireText(row?.lab_id, '检验 ID')),
            payload,
            options
          )
    case 'EVENT':
      if (mode === 'create') {
        throw new Error('事件暂不支持新增')
      }
      return updateEvent(
        requireText(row?.event_id, '事件 ID'),
        payload,
        options
      )
    case 'PATIENT':
      return updatePatient(
        requireText(patientId ?? row?.patient_id, '患者编号'),
        payload,
        { ...options, visitId }
      )
    default:
      throw new Error(`不支持的实体类型：${entityType}`)
  }
}

export function deleteClinicalRow(
  entityType: string,
  row: Row,
  options?: CrudOptions
): Promise<Row> {
  switch (entityType) {
    case 'BP':
      return deleteBloodPressure(requireText(row.bp_id, '血压 ID'), options)
    case 'DIAGNOSIS':
      return deleteDiagnosis(
        requireText(row.diagnosis_id, '诊断 ID'),
        options
      )
    case 'LAB':
      return deleteLab(Number(requireText(row.lab_id, '检验 ID')), options)
    case 'EVENT':
      return deleteEvent(requireText(row.event_id, '事件 ID'), options)
    default:
      throw new Error(`不支持的删除类型：${entityType}`)
  }
}
