import { createContext, type ReactNode, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { AlertCircle, CheckCircle2, CircleDot, Info, TriangleAlert, X } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { request } from './api'

type Tone = 'info' | 'warning' | 'danger' | 'success'
const toneIcons = { info: Info, warning: TriangleAlert, danger: AlertCircle, success: CheckCircle2 }

export function useApi<T>(path: string, interval?: number) {
  return useQuery({
    queryKey: [path],
    queryFn: ({ signal }) => request<T>(path, { signal: AbortSignal.any([signal, AbortSignal.timeout(20_000)]) }),
    refetchInterval: interval,
  })
}

export function PageTitle({ title, description, action, eyebrow }: {
  title: string; description?: string; action?: ReactNode; eyebrow?: string
}) {
  return <header className="page-title">
    <div>{eyebrow && <p className="eyebrow">{eyebrow}</p>}<h1>{title}</h1>{description && <p>{description}</p>}</div>
    {action}
  </header>
}

export function Panel({ title, description, action, children, className = '', eyebrow, icon }: {
  title: string; description?: string; action?: ReactNode; children: ReactNode; className?: string
  eyebrow?: string; icon?: ReactNode
}) {
  return <section className={`panel ${className}`}>
    <header className="panel-header">
      <div className="panel-heading">
        {icon && <span className="card-icon" aria-hidden="true">{icon}</span>}
        <div>{eyebrow && <p className="eyebrow">{eyebrow}</p>}<h2>{title}</h2>{description && <p>{description}</p>}</div>
      </div>
      {action}
    </header>
    {children}
  </section>
}

export function Notice({ children, error = false, tone = error ? 'danger' : 'info' }: {
  children: ReactNode; error?: boolean; tone?: Tone
}) {
  const Icon = toneIcons[tone]
  return <div className={`notice notice-${tone}`} role={tone === 'danger' ? 'alert' : 'status'}>
    <Icon size={17} aria-hidden="true" /><div>{children}</div>
  </div>
}

export function Waiting() {
  return <div className="skeleton-state" role="status" aria-label="Loading workspace data">
    <span className="skeleton-bar" /><span className="skeleton-bar" /><span className="skeleton-bar" />
  </div>
}

export function Empty({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return <div className="empty-state">
    <span className="empty-icon"><CircleDot size={19} aria-hidden="true" /></span><div>{children}</div>{action}
  </div>
}

export function ErrorNotice({ error }: { error: Error }) {
  return <Notice error>{error.message}</Notice>
}

export function Pill({ children, good = false, tone = good ? 'success' : 'neutral' }: {
  children: ReactNode; good?: boolean; tone?: 'warning' | 'danger' | 'success' | 'neutral'
}) {
  return <span className={`pill pill-${tone}`}><i aria-hidden="true" />{children}</span>
}

type Toast = { id: number; message: string; tone: Tone }
const ToastContext = createContext<(message: string, tone?: Tone) => void>(() => {})

function ToastItem({ toast, dismiss }: { toast: Toast; dismiss: (id: number) => void }) {
  const Icon = toneIcons[toast.tone]
  const [paused, setPaused] = useState(false)
  useEffect(() => {
    if (!paused) {
      const timeout = window.setTimeout(() => dismiss(toast.id), 6_000)
      return () => window.clearTimeout(timeout)
    }
  }, [dismiss, paused, toast.id])
  return <div className={`toast toast-${toast.tone}`} onPointerEnter={() => setPaused(true)} onPointerLeave={() => setPaused(false)}
    onFocus={() => setPaused(true)} onBlur={() => setPaused(false)}>
    <Icon size={17} aria-hidden="true" /><span>{toast.message}</span>
    <button type="button" className="icon-button" aria-label="Dismiss notification" onClick={() => dismiss(toast.id)}><X size={16} /></button>
  </div>
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([])
  const nextId = useRef(0)
  const add = useCallback((message: string, tone: Tone = 'success') => {
    const id = ++nextId.current
    setToasts(current => [...current.slice(-3), { id, message, tone }])
  }, [])
  const dismiss = useCallback((id: number) => setToasts(current => current.filter(toast => toast.id !== id)), [])
  return <ToastContext.Provider value={add}>{children}
    <div className="toast-region" aria-live="polite" aria-atomic="false">
      {toasts.map(toast => <ToastItem key={toast.id} toast={toast} dismiss={dismiss} />)}
    </div>
  </ToastContext.Provider>
}

export function useToast() { return useContext(ToastContext) }
