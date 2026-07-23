import type {
  ChatResult,
  DocumentRecord,
  MetricsSummary,
  PendingQA,
  Session,
  Trace,
} from './types'

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
    public readonly requestId?: string,
  ) {
    super(message)
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init)
  if (!response.ok) {
    let body: { message?: string; detail?: string; request_id?: string } = {}
    try {
      body = await response.json()
    } catch {
      body = {}
    }
    throw new ApiError(
      body.message || body.detail || `请求失败（${response.status}）`,
      response.status,
      body.request_id || response.headers.get('X-Request-ID') || undefined,
    )
  }
  return response.json() as Promise<T>
}

const jsonHeaders = { 'Content-Type': 'application/json' }

export const api = {
  listSessions: () => request<Session[]>('/api/v1/sessions'),
  getSession: (id: string) => request<Session>(`/api/v1/sessions/${encodeURIComponent(id)}`),
  listTraces: async (id: string) => {
    const result = await request<{ items: Trace[] }>(
      `/api/v1/sessions/${encodeURIComponent(id)}/traces`,
    )
    return result.items
  },
  chat: (sessionId: string, message: string) =>
    request<ChatResult>('/api/v1/chat', {
      method: 'POST',
      headers: jsonHeaders,
      body: JSON.stringify({ session_id: sessionId, message }),
    }),
  listDocuments: () => request<DocumentRecord[]>('/api/v1/knowledge/documents'),
  uploadDocument: (file: File) => {
    const data = new FormData()
    data.append('file', file)
    return request<DocumentRecord>('/api/v1/knowledge/documents', {
      method: 'POST',
      body: data,
    })
  },
  listQA: (adminKey: string, status = 'pending') =>
    request<PendingQA[]>(`/api/v1/admin/qa?status=${status}`, {
      headers: { 'X-Admin-Key': adminKey },
    }),
  reviewQA: (
    id: number,
    decision: 'approved' | 'rejected',
    adminKey: string,
    note?: string,
  ) =>
    request<PendingQA>(`/api/v1/admin/qa/${id}/review`, {
      method: 'POST',
      headers: {
        ...jsonHeaders,
        'X-Admin-Key': adminKey,
        'X-Admin-ID': 'console-admin',
      },
      body: JSON.stringify({ decision, note: note || null }),
    }),
  getMetrics: (adminKey: string) =>
    request<MetricsSummary>('/api/v1/admin/metrics/summary?window_minutes=15', {
      headers: { 'X-Admin-Key': adminKey },
    }),
}
