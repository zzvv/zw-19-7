import request from './request.js'

export function getPreCheck() {
  return request.get('/night-audit/pre-check')
}

export function executeAudit(force = false, remark = '') {
  return request.post('/night-audit/execute', null, {
    params: { force, remark }
  })
}

export function getAuditList(page = 1, pageSize = 20) {
  return request.get('/night-audit', { params: { page, page_size: pageSize } })
}

export function getAuditDetail(id) {
  return request.get(`/night-audit/${id}`)
}

export function getAuditOverdueRooms(auditId) {
  return request.get(`/night-audit/${auditId}/overdue-rooms`)
}

export function getLatestSnapshot() {
  return request.get('/night-audit/snapshots/latest')
}

export function getSnapshot(date) {
  return request.get(`/night-audit/snapshots/${date}`)
}

export function getOverdueRooms(status) {
  const params = status ? { status } : {}
  return request.get('/night-audit/overdue-rooms', { params })
}

export function resolveOverdueRoom(id, remark = '') {
  return request.put(`/night-audit/overdue-rooms/${id}/resolve`, null, {
    params: { remark }
  })
}
