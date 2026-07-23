export type PageKey = 'workspace' | 'knowledge' | 'qa' | 'monitoring'

export interface Message {
  role: 'user' | 'assistant' | string
  content: string
}

export interface Session {
  session_id: string
  current_agent: string
  recent_messages: Message[]
  trace_count: number
}

export interface RouteResult {
  rewritten_query: string
  intent: string
  target_agent: string
  confidence: number
  need_switch: boolean
  reason: string
}

export interface Trace {
  trace_id: string
  step_name: string
  agent_name: string
  input_text: string
  output_text: string
  success: boolean
  cost_time_ms: number
  details: Record<string, unknown>
}

export interface ChatResult {
  session_id: string
  answer: string
  route: RouteResult
  trace: Trace[]
}

export interface DocumentRecord {
  document_id: string
  filename: string
  status: string
  document_type: string
  chunk_count: number
  used_ocr: boolean
}

export interface PendingQA {
  id: number
  tenant_id: string
  question: string
  answer: string
  source_document_id: string | null
  status: 'pending' | 'approved' | 'rejected'
  reviewer_id: string | null
  review_note: string | null
  created_at: string
  reviewed_at: string | null
}

export interface MetricGroup {
  total?: number
  errors?: number
  error_rate?: number
  rate_per_minute?: number
  p50?: number
  p95?: number
  p99?: number
}

export interface MetricBucket {
  total: number
  errors: number
  p95_ms?: number
}

export interface MetricsSummary {
  window_minutes: number
  generated_at: string
  requests: MetricGroup
  latency_ms: MetricGroup
  workflow: {
    total_steps: number
    failed_steps: number
    by_agent: Record<string, MetricBucket>
    by_step: Record<string, MetricBucket>
  }
  dependencies: {
    total_calls: number
    failed_calls: number
    by_dependency: Record<string, MetricBucket>
  }
}
