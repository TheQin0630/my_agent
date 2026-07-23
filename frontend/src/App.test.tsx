import { cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'

function json(data: unknown, status = 200) {
  return Promise.resolve(new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  }))
}

describe('Agent Flow console', () => {
  beforeEach(() => {
    sessionStorage.clear()
    vi.stubGlobal('fetch', vi.fn((input: RequestInfo | URL) => {
      const url = String(input)
      if (url === '/api/v1/sessions') return json([])
      if (url === '/api/v1/knowledge/documents') return json([])
      return json({ code: 'NOT_FOUND', message: 'not found' }, 404)
    }))
  })

  afterEach(() => {
    cleanup()
    vi.unstubAllGlobals()
  })

  it('renders the primary operations workspace and empty conversation state', async () => {
    render(<App />)

    expect(screen.getAllByText('会话工作台').length).toBeGreaterThan(0)
    expect(screen.getByText('今天需要处理什么？')).toBeInTheDocument()
    await waitFor(() => expect(fetch).toHaveBeenCalledWith('/api/v1/sessions', undefined))
  })

  it('opens knowledge operations and loads the real document endpoint', async () => {
    const user = userEvent.setup()
    render(<App />)

    await user.click(screen.getAllByRole('button', { name: '知识库' })[0])

    expect(screen.getByText('企业知识资产')).toBeInTheDocument()
    await waitFor(() => expect(fetch).toHaveBeenCalledWith('/api/v1/knowledge/documents', undefined))
  })

  it('protects QA review with a session-only admin key gate', async () => {
    const user = userEvent.setup()
    render(<App />)

    await user.click(screen.getAllByRole('button', { name: /QA 审核/ })[0])

    expect(screen.getByText('解锁 QA 审核')).toBeInTheDocument()
    expect(screen.getByLabelText('管理密钥')).toHaveAttribute('type', 'password')
  })

  it('renders nested backend metric buckets without crashing', async () => {
    sessionStorage.setItem('agent-flow-admin-key', 'test-admin')
    vi.mocked(fetch).mockImplementation((input: RequestInfo | URL) => {
      const url = String(input)
      if (url === '/api/v1/sessions') return json([])
      if (url.startsWith('/api/v1/admin/metrics/summary')) {
        return json({
          window_minutes: 15,
          generated_at: '2026-07-23T00:00:00Z',
          requests: { total: 12, errors: 0, error_rate: 0, rate_per_minute: 0.8 },
          latency_ms: { p50: 8, p95: 15, p99: 21 },
          workflow: {
            total_steps: 20,
            failed_steps: 0,
            by_agent: { RouterAgent: { total: 5, errors: 0 } },
            by_step: { route_intent: { total: 5, errors: 0, p95_ms: 3 } },
          },
          dependencies: {
            total_calls: 3,
            failed_calls: 0,
            by_dependency: { qdrant: { total: 3, errors: 0 } },
          },
        })
      }
      return json({ code: 'NOT_FOUND', message: 'not found' }, 404)
    })
    const user = userEvent.setup()
    render(<App />)

    const sidebar = screen.getByRole('complementary', { name: '主导航' })
    await user.click(within(sidebar).getByRole('button', { name: '监控中心' }))

    expect(await screen.findByText('全链路健康概览')).toBeInTheDocument()
    expect(await screen.findByText('Qdrant')).toBeInTheDocument()
  })
})
