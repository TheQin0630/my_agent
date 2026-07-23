import {
  Activity,
  Archive,
  ArrowUp,
  Bot,
  Check,
  ChevronRight,
  CircleGauge,
  Clock3,
  Database,
  FileSearch,
  FileText,
  KeyRound,
  LayoutDashboard,
  Menu,
  MessageSquareText,
  MoreHorizontal,
  Plus,
  RefreshCw,
  Route,
  Search,
  ShieldCheck,
  Sparkles,
  Upload,
  UserRound,
  X,
  XCircle,
} from 'lucide-react'
import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ApiError, api } from './api'
import type {
  DocumentRecord,
  Message,
  MetricsSummary,
  PageKey,
  PendingQA,
  Session,
  Trace,
  MetricBucket,
} from './types'

const NAV_ITEMS = [
  { key: 'workspace' as const, label: '会话工作台', icon: MessageSquareText },
  { key: 'knowledge' as const, label: '知识库', icon: Database },
  { key: 'qa' as const, label: 'QA 审核', icon: ShieldCheck },
  { key: 'monitoring' as const, label: '监控中心', icon: CircleGauge },
]

const AGENT_LABELS: Record<string, string> = {
  router: 'Router',
  sales: '售前 Agent',
  after_sale: '售后 Agent',
  tech: '技术 Agent',
  order: '订单 Agent',
  chat: '通用 Agent',
  human: '人工坐席',
  calculator: '计算工具',
  memory: '记忆工具',
}

function agentLabel(agent: string) {
  return AGENT_LABELS[agent] || agent || '待路由'
}

function errorText(error: unknown) {
  if (error instanceof ApiError) {
    return error.requestId ? `${error.message} · 请求 ID ${error.requestId}` : error.message
  }
  return error instanceof Error ? error.message : '发生未知错误'
}

function newestMessage(session: Session) {
  return session.recent_messages.at(-1)?.content || '等待首条消息'
}

function createSessionId() {
  return `console-${new Date().toISOString().replace(/\D/g, '').slice(0, 14)}`
}

export default function App() {
  const [page, setPage] = useState<PageKey>('workspace')
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [sessions, setSessions] = useState<Session[]>([])
  const [activeId, setActiveId] = useState('')
  const [messages, setMessages] = useState<Message[]>([])
  const [traces, setTraces] = useState<Trace[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [adminKey, setAdminKey] = useState(() => sessionStorage.getItem('agent-flow-admin-key') || '')

  const refreshSessions = useCallback(async () => {
    try {
      const data = await api.listSessions()
      setSessions(data)
      if (!activeId && data.length) setActiveId(data[0].session_id)
      return data
    } catch (caught) {
      setError(errorText(caught))
      return []
    }
  }, [activeId])

  const loadSession = useCallback(async (sessionId: string) => {
    if (!sessionId) {
      setMessages([])
      setTraces([])
      return
    }
    try {
      const [session, traceItems] = await Promise.all([
        api.getSession(sessionId),
        api.listTraces(sessionId),
      ])
      setMessages(session.recent_messages)
      setTraces(traceItems)
    } catch (caught) {
      setError(errorText(caught))
    }
  }, [])

  useEffect(() => {
    refreshSessions().finally(() => setLoading(false))
  }, [refreshSessions])

  useEffect(() => {
    loadSession(activeId)
  }, [activeId, loadSession])

  const startConversation = () => {
    setActiveId(createSessionId())
    setMessages([])
    setTraces([])
    setPage('workspace')
  }

  const saveAdminKey = (value: string) => {
    setAdminKey(value)
    if (value) sessionStorage.setItem('agent-flow-admin-key', value)
    else sessionStorage.removeItem('agent-flow-admin-key')
  }

  return (
    <div className="app-shell">
      <aside className={`sidebar ${sidebarOpen ? 'sidebar-open' : ''}`} aria-label="主导航">
        <div className="brand">
          <span className="brand-mark"><Sparkles size={17} /></span>
          <span className="brand-copy"><strong>Agent Flow</strong><small>智能服务中台</small></span>
          <button className="icon-button sidebar-close" onClick={() => setSidebarOpen(false)} aria-label="关闭导航"><X size={19} /></button>
        </div>
        <nav>
          <p className="nav-caption">工作空间</p>
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon
            return (
              <button
                key={item.key}
                className={`nav-item ${page === item.key ? 'active' : ''}`}
                onClick={() => { setPage(item.key); setSidebarOpen(false) }}
              >
                <Icon size={19} />
                <span>{item.label}</span>
                {item.key === 'qa' && <span className="nav-dot" aria-label="有待审核项目" />}
              </button>
            )
          })}
        </nav>
        <div className="sidebar-status">
          <div className="status-head"><span className="status-dot online" />系统运行中</div>
          <p>单租户 · 生产就绪架构</p>
          <div className="status-meta"><span>API v1</span><span>Qdrant</span></div>
        </div>
        <div className="operator">
          <span className="avatar"><UserRound size={16} /></span>
          <span><strong>运营管理员</strong><small>console-admin</small></span>
          <MoreHorizontal size={17} />
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <button className="icon-button mobile-menu" onClick={() => setSidebarOpen(true)} aria-label="打开导航"><Menu size={20} /></button>
          <div>
            <p className="eyebrow">AGENT FLOW / {NAV_ITEMS.find((item) => item.key === page)?.label}</p>
            <h1>{NAV_ITEMS.find((item) => item.key === page)?.label}</h1>
          </div>
          <div className="topbar-actions">
            <span className="live-status"><span className="status-dot online" />服务正常</span>
            {page === 'workspace' && <button className="primary-button" onClick={startConversation}><Plus size={17} />新建会话</button>}
          </div>
        </header>

        {error && <div className="error-banner" role="alert"><XCircle size={17} /><span>{error}</span><button onClick={() => setError('')} aria-label="关闭错误"><X size={16} /></button></div>}

        {page === 'workspace' && (
          <Workspace
            sessions={sessions}
            activeId={activeId}
            messages={messages}
            traces={traces}
            loading={loading}
            onSelect={setActiveId}
            onSent={async (sessionId) => {
              setActiveId(sessionId)
              await refreshSessions()
              await loadSession(sessionId)
            }}
            onLocalMessages={setMessages}
            onError={(caught) => setError(errorText(caught))}
          />
        )}
        {page === 'knowledge' && <KnowledgePage onError={(caught) => setError(errorText(caught))} />}
        {page === 'qa' && <QAPage adminKey={adminKey} onKeyChange={saveAdminKey} onError={(caught) => setError(errorText(caught))} />}
        {page === 'monitoring' && <MonitoringPage adminKey={adminKey} onKeyChange={saveAdminKey} onError={(caught) => setError(errorText(caught))} />}
      </main>

      <nav className="bottom-nav" aria-label="移动端导航">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon
          return <button key={item.key} className={page === item.key ? 'active' : ''} onClick={() => setPage(item.key)}><Icon size={19} /><span>{item.label.replace('中心', '')}</span></button>
        })}
      </nav>
    </div>
  )
}

interface WorkspaceProps {
  sessions: Session[]
  activeId: string
  messages: Message[]
  traces: Trace[]
  loading: boolean
  onSelect: (id: string) => void
  onSent: (id: string) => Promise<void>
  onLocalMessages: (messages: Message[]) => void
  onError: (error: unknown) => void
}

function Workspace(props: WorkspaceProps) {
  const [query, setQuery] = useState('')
  const [sending, setSending] = useState(false)
  const [filter, setFilter] = useState('')
  const endRef = useRef<HTMLDivElement>(null)
  const sessionId = props.activeId || createSessionId()
  const activeSession = props.sessions.find((item) => item.session_id === props.activeId)
  const visibleSessions = props.sessions.filter((item) =>
    `${item.session_id} ${newestMessage(item)}`.toLowerCase().includes(filter.toLowerCase()),
  )

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [props.messages])

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    const text = query.trim()
    if (!text || sending) return
    setQuery('')
    setSending(true)
    props.onLocalMessages([...props.messages, { role: 'user', content: text }])
    try {
      await api.chat(sessionId, text)
      await props.onSent(sessionId)
    } catch (caught) {
      props.onError(caught)
      props.onLocalMessages(props.messages)
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="workspace-page">
      <section className="session-rail" aria-label="会话列表">
        <div className="section-heading">
          <div><span className="section-kicker">ACTIVE QUEUE</span><h2>最近会话</h2></div>
          <span className="count-badge">{props.sessions.length}</span>
        </div>
        <label className="search-box"><Search size={16} /><input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="搜索会话或内容" /></label>
        <div className="session-list">
          {props.loading && [...Array(4)].map((_, i) => <div className="session-skeleton" key={i} />)}
          {!props.loading && !visibleSessions.length && <EmptyState icon={MessageSquareText} title="暂无历史会话" text="发送第一条消息后，会话会出现在这里。" compact />}
          {visibleSessions.map((session) => (
            <button key={session.session_id} className={`session-row ${session.session_id === props.activeId ? 'selected' : ''}`} onClick={() => props.onSelect(session.session_id)}>
              <span className="agent-avatar"><Bot size={17} /></span>
              <span className="session-copy">
                <span className="session-title">{session.session_id}</span>
                <span className="session-preview">{newestMessage(session)}</span>
                <span className="session-meta"><span className="status-dot online" />{agentLabel(session.current_agent)} · {session.trace_count} 步</span>
              </span>
              <ChevronRight size={15} />
            </button>
          ))}
        </div>
      </section>

      <section className="chat-panel">
        <div className="panel-toolbar">
          <div className="conversation-identity">
            <span className="agent-avatar large"><Bot size={20} /></span>
            <span><strong>{activeSession ? activeSession.session_id : '新会话'}</strong><small>{activeSession ? `${agentLabel(activeSession.current_agent)} 正在处理` : '等待输入并自动路由'}</small></span>
          </div>
          <span className="route-chip"><Route size={14} />动态路由已启用</span>
        </div>
        <div className="messages" aria-live="polite">
          {!props.messages.length && (
            <div className="chat-welcome">
              <span className="welcome-mark"><Sparkles size={24} /></span>
              <h2>今天需要处理什么？</h2>
              <p>系统会改写问题、识别意图，并将任务交给最合适的业务 Agent。</p>
              <div className="prompt-grid">
                {['查询 ORD-1001 的物流状态', '退款申请需要什么条件？', '产品 API 如何配置？'].map((item) => <button key={item} onClick={() => setQuery(item)}>{item}<ArrowUp size={14} /></button>)}
              </div>
            </div>
          )}
          {props.messages.map((message, index) => (
            <div key={`${message.role}-${index}`} className={`message ${message.role === 'user' ? 'user-message' : 'agent-message'}`}>
              <span className="message-avatar">{message.role === 'user' ? <UserRound size={16} /> : <Bot size={16} />}</span>
              <div><span className="message-author">{message.role === 'user' ? '用户' : agentLabel(activeSession?.current_agent || 'chat')}</span><p>{message.content}</p></div>
            </div>
          ))}
          {sending && <div className="message agent-message"><span className="message-avatar"><Bot size={16} /></span><div><span className="message-author">正在处理</span><div className="typing"><i /><i /><i /></div></div></div>}
          <div ref={endRef} />
        </div>
        <form className="composer" onSubmit={submit}>
          <textarea value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); e.currentTarget.form?.requestSubmit() } }} placeholder="输入问题，系统将自动判断意图与目标 Agent…" aria-label="消息内容" rows={2} />
          <div className="composer-footer"><span><Sparkles size={13} />本地工具与知识优先</span><button className="send-button" type="submit" disabled={!query.trim() || sending} aria-label="发送消息"><ArrowUp size={18} /></button></div>
        </form>
      </section>

      <aside className="trace-panel" aria-label="执行轨迹">
        <div className="section-heading trace-heading">
          <div><span className="section-kicker">LIVE TRACE</span><h2>执行轨迹</h2></div>
          <button className="icon-button" aria-label="刷新轨迹" onClick={() => props.onSent(sessionId)}><RefreshCw size={16} /></button>
        </div>
        {!props.traces.length ? <EmptyState icon={Route} title="等待执行" text="路由、工具、检索与模型步骤将在此实时呈现。" compact /> : (
          <div className="timeline">
            {props.traces.map((trace, index) => (
              <article className="trace-item" key={`${trace.trace_id}-${index}`}>
                <span className={`trace-node ${trace.success ? 'success' : 'danger'}`}>{trace.success ? <Check size={12} /> : <X size={12} />}</span>
                <div className="trace-copy">
                  <div><strong>{trace.step_name}</strong><span>{trace.cost_time_ms} ms</span></div>
                  <p>{agentLabel(trace.agent_name)}</p>
                  <small>{trace.output_text || trace.input_text}</small>
                </div>
              </article>
            ))}
          </div>
        )}
        <div className="trace-summary">
          <div><span>总步骤</span><strong>{props.traces.length}</strong></div>
          <div><span>累计耗时</span><strong>{props.traces.reduce((sum, item) => sum + item.cost_time_ms, 0)} ms</strong></div>
          <div><span>成功率</span><strong>{props.traces.length ? Math.round(props.traces.filter((item) => item.success).length / props.traces.length * 100) : 100}%</strong></div>
        </div>
      </aside>
    </div>
  )
}

function KnowledgePage({ onError }: { onError: (error: unknown) => void }) {
  const [documents, setDocuments] = useState<DocumentRecord[]>([])
  const [uploading, setUploading] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)
  const refresh = useCallback(() => api.listDocuments().then(setDocuments).catch(onError), [onError])
  useEffect(() => { refresh() }, [refresh])

  const upload = async (file?: File) => {
    if (!file) return
    setUploading(true)
    try { await api.uploadDocument(file); await refresh() } catch (caught) { onError(caught) } finally { setUploading(false) }
  }

  return (
    <div className="content-page">
      <div className="page-intro"><div><span className="section-kicker">KNOWLEDGE OPERATIONS</span><h2>企业知识资产</h2><p>上传文档后自动解析、OCR、分段并写入向量索引。</p></div><button className="primary-button" onClick={() => inputRef.current?.click()} disabled={uploading}><Upload size={17} />{uploading ? '正在处理…' : '上传文档'}</button><input ref={inputRef} type="file" accept=".md,.txt,.csv,.docx,.pdf" hidden onChange={(event) => upload(event.target.files?.[0])} /></div>
      <div className="stat-strip">
        <Stat label="已处理文档" value={documents.length} hint="当前运行实例" icon={FileText} />
        <Stat label="知识片段" value={documents.reduce((sum, item) => sum + item.chunk_count, 0)} hint="可供 RAG 检索" icon={FileSearch} />
        <Stat label="OCR 文档" value={documents.filter((item) => item.used_ocr).length} hint="中文 + 英文识别" icon={Sparkles} />
      </div>
      <section className="data-section">
        <div className="data-section-head"><div><h3>文档列表</h3><p>支持 Markdown、TXT、CSV、DOCX 与 PDF</p></div><button className="secondary-button" onClick={refresh}><RefreshCw size={15} />刷新</button></div>
        {!documents.length ? <EmptyState icon={Archive} title="知识库还是空的" text="上传首个产品、售后或技术文档以启动检索。" /> : <div className="table-wrap"><table><thead><tr><th>文档</th><th>类型</th><th>处理状态</th><th>片段</th><th>OCR</th></tr></thead><tbody>{documents.map((doc) => <tr key={doc.document_id}><td><div className="document-name"><span><FileText size={17} /></span><div><strong>{doc.filename}</strong><small>{doc.document_id}</small></div></div></td><td>{doc.document_type.toUpperCase()}</td><td><StatusPill tone="success" label="已完成" /></td><td>{doc.chunk_count}</td><td>{doc.used_ocr ? '已使用' : '无需'}</td></tr>)}</tbody></table></div>}
      </section>
    </div>
  )
}

function QAPage({ adminKey, onKeyChange, onError }: { adminKey: string; onKeyChange: (value: string) => void; onError: (error: unknown) => void }) {
  const [items, setItems] = useState<PendingQA[]>([])
  const [status, setStatus] = useState('pending')
  const [busy, setBusy] = useState<number | null>(null)
  const refresh = useCallback(async () => { if (!adminKey) return; try { setItems(await api.listQA(adminKey, status)) } catch (caught) { onError(caught) } }, [adminKey, status, onError])
  useEffect(() => { refresh() }, [refresh])
  const review = async (id: number, decision: 'approved' | 'rejected') => { setBusy(id); try { await api.reviewQA(id, decision, adminKey); await refresh() } catch (caught) { onError(caught) } finally { setBusy(null) } }

  if (!adminKey) return <AdminGate title="解锁 QA 审核" text="管理密钥只保存在当前浏览器会话中，不会写入构建产物。" onSubmit={onKeyChange} />
  return (
    <div className="content-page">
      <div className="page-intro"><div><span className="section-kicker">HUMAN IN THE LOOP</span><h2>候选问答审核</h2><p>人工确认高频 RAG 答案后，才会进入快速 QA 缓存。</p></div><button className="secondary-button" onClick={() => onKeyChange('')}><KeyRound size={16} />更换密钥</button></div>
      <div className="filter-tabs" role="tablist">{[['pending','待审核'],['approved','已通过'],['rejected','已拒绝']].map(([key,label]) => <button key={key} role="tab" aria-selected={status === key} className={status === key ? 'active' : ''} onClick={() => setStatus(key)}>{label}</button>)}</div>
      <section className="review-list">
        {!items.length && <EmptyState icon={ShieldCheck} title="当前队列已清空" text="新的 RAG 候选问答出现后，会进入此审核队列。" />}
        {items.map((item) => <article className="review-row" key={item.id}><div className="review-main"><div className="review-meta"><StatusPill tone={item.status === 'approved' ? 'success' : item.status === 'rejected' ? 'danger' : 'warning'} label={item.status === 'pending' ? '待审核' : item.status === 'approved' ? '已通过' : '已拒绝'} /><span>QA-{String(item.id).padStart(4,'0')}</span>{item.source_document_id && <span>来源 {item.source_document_id}</span>}</div><h3>{item.question}</h3><p>{item.answer}</p></div>{item.status === 'pending' && <div className="review-actions"><button className="reject-button" disabled={busy === item.id} onClick={() => review(item.id, 'rejected')}><X size={16} />拒绝</button><button className="approve-button" disabled={busy === item.id} onClick={() => review(item.id, 'approved')}><Check size={16} />通过并启用</button></div>}</article>)}
      </section>
    </div>
  )
}

function MonitoringPage({ adminKey, onKeyChange, onError }: { adminKey: string; onKeyChange: (value: string) => void; onError: (error: unknown) => void }) {
  const [metrics, setMetrics] = useState<MetricsSummary | null>(null)
  const refresh = useCallback(async () => { if (!adminKey) return; try { setMetrics(await api.getMetrics(adminKey)) } catch (caught) { onError(caught) } }, [adminKey, onError])
  useEffect(() => { refresh() }, [refresh])
  const dependencies = useMemo(
    () => Object.entries(metrics?.dependencies.by_dependency || {}).sort((a, b) => b[1].total - a[1].total),
    [metrics],
  )
  if (!adminKey) return <AdminGate title="查看运行指标" text="输入管理密钥以读取受保护的指标摘要。" onSubmit={onKeyChange} />
  return (
    <div className="content-page">
      <div className="page-intro"><div><span className="section-kicker">OBSERVABILITY</span><h2>全链路健康概览</h2><p>最近 {metrics?.window_minutes || 15} 分钟 · HTTP、工作流与外部依赖统一观测。</p></div><button className="secondary-button" onClick={refresh}><RefreshCw size={15} />刷新数据</button></div>
      <div className="metric-grid">
        <Metric label="请求总量" value={metrics?.requests.total ?? 0} suffix="次" trend="窗口累计" />
        <Metric label="P95 延迟" value={Math.round(metrics?.latency_ms.p95 ?? 0)} suffix="ms" trend="服务端耗时" />
        <Metric label="错误率" value={((metrics?.requests.error_rate ?? 0) * 100).toFixed(2)} suffix="%" trend="目标 < 1%" />
        <Metric label="工作流步骤" value={metrics?.workflow.total_steps ?? 0} suffix="步" trend={`${metrics?.workflow.failed_steps ?? 0} 步失败`} />
      </div>
      <div className="monitor-grid">
        <section className="data-section chart-section"><div className="data-section-head"><div><h3>Agent 调用分布</h3><p>按当前观测窗口聚合</p></div><Activity size={18} /></div><BarList values={metrics?.workflow.by_agent || {}} /></section>
        <section className="data-section"><div className="data-section-head"><div><h3>依赖健康</h3><p>Qdrant、Embedding、LLM 与业务接口</p></div><StatusPill tone={(metrics?.dependencies.failed_calls || 0) > 0 ? 'danger' : 'success'} label={(metrics?.dependencies.failed_calls || 0) > 0 ? '存在失败' : '全部正常'} /></div><div className="dependency-list">{dependencies.length ? dependencies.map(([name,bucket]) => <div key={name}><span className="dependency-icon"><Database size={16} /></span><span><strong>{name}</strong><small>{bucket.total} 次调用</small></span><span className={`health-value ${bucket.errors ? 'unhealthy' : ''}`}>{bucket.errors ? `${bucket.errors} 次失败` : '正常'}</span></div>) : <EmptyState icon={Activity} title="暂无依赖调用" text="产生业务请求后将在此汇总。" compact />}</div></section>
      </div>
    </div>
  )
}

function AdminGate({ title, text, onSubmit }: { title: string; text: string; onSubmit: (value: string) => void }) {
  const [value, setValue] = useState('')
  return <div className="admin-gate"><span><KeyRound size={24} /></span><h2>{title}</h2><p>{text}</p><form onSubmit={(event) => { event.preventDefault(); if (value.trim()) onSubmit(value.trim()) }}><input type="password" value={value} onChange={(event) => setValue(event.target.value)} placeholder="输入 X-Admin-Key" aria-label="管理密钥" autoComplete="off" /><button className="primary-button" type="submit">进入控制台<ChevronRight size={16} /></button></form></div>
}

function EmptyState({ icon: Icon, title, text, compact = false }: { icon: typeof Archive; title: string; text: string; compact?: boolean }) {
  return <div className={`empty-state ${compact ? 'compact' : ''}`}><span><Icon size={compact ? 19 : 24} /></span><h3>{title}</h3><p>{text}</p></div>
}

function StatusPill({ tone, label }: { tone: 'success' | 'warning' | 'danger'; label: string }) {
  return <span className={`status-pill ${tone}`}><i />{label}</span>
}

function Stat({ label, value, hint, icon: Icon }: { label: string; value: number; hint: string; icon: typeof FileText }) {
  return <div className="stat-item"><span className="stat-icon"><Icon size={18} /></span><div><small>{label}</small><strong>{value}</strong><p>{hint}</p></div></div>
}

function Metric({ label, value, suffix, trend }: { label: string; value: string | number; suffix: string; trend: string }) {
  return <div className="metric-item"><div><span>{label}</span><Activity size={16} /></div><strong>{value}<small>{suffix}</small></strong><p><Clock3 size={13} />{trend}</p></div>
}

function BarList({ values }: { values: Record<string, MetricBucket> }) {
  const entries = Object.entries(values).sort((a,b) => b[1].total - a[1].total)
  const max = Math.max(1, ...entries.map(([,bucket]) => bucket.total))
  if (!entries.length) return <EmptyState icon={LayoutDashboard} title="暂无工作流数据" text="发送会话消息后即可查看调用分布。" compact />
  return <div className="bar-list">{entries.map(([name,bucket]) => <div key={name}><div><span>{agentLabel(name)}</span><strong>{bucket.total}</strong></div><span className="bar-track"><i style={{ width: `${Math.max(8, bucket.total / max * 100)}%` }} /></span></div>)}</div>
}
